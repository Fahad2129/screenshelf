"""Import matched TMDB movie audience scores from the official API."""
import argparse
import json
import os
import time
from datetime import date
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from db import connect


def movie_data(identifier, token, by_imdb):
    endpoint = f"find/{identifier}?external_source=imdb_id" if by_imdb else f"movie/{identifier}"
    request = Request("https://api.themoviedb.org/3/" + endpoint, headers={
        "Authorization": "Bearer " + token, "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=15) as response:
            result = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if not by_imdb:
        return result
    matches = result["movie_results"]
    return matches[0] if len(matches) == 1 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help="Maximum verified movie IDs to look up")
    parser.add_argument("--after-title-id", type=int, default=-9223372036854775808,
                        help="Resume after the last title ID printed by an earlier run")
    args = parser.parse_args()
    token = os.getenv("TMDB_READ_TOKEN")
    if not token:
        parser.error("Set TMDB_READ_TOKEN to your TMDB API Read Access Token.")
    if args.limit < 1:
        parser.error("--limit must be positive.")
    with connect() as connection:
        titles = connection.execute("""
            SELECT t.title_id,t.release_year,identity.provider,identity.provider_title_id
            FROM title t JOIN LATERAL (
                SELECT provider,provider_title_id FROM title_provider_identity
                WHERE title_id=t.title_id AND provider IN ('TMDB Movie','IMDb')
                ORDER BY provider DESC LIMIT 1
            ) identity ON true
            WHERE t.format='Movie' AND t.release_year IS NOT NULL AND t.title_id>%s
            ORDER BY t.title_id LIMIT %s
        """, (args.after_title_id,args.limit)).fetchall()
    count = checked = 0
    last_id = args.after_title_id
    for title in titles:
        result = movie_data(title["provider_title_id"],token,by_imdb=title["provider"]=="IMDb")
        checked += 1
        last_id = title["title_id"]
        if result and not result.get("adult") and result.get("vote_count",0)>0:
            matches_year = (result.get("release_date") or "")[:4] == str(title["release_year"])
            if matches_year:
                with connect() as connection:
                    source_url=f'https://www.themoviedb.org/movie/{result["id"]}'
                    identity=str(result["id"])
                    connection.execute("""
                        INSERT INTO title_provider_identity (title_id,provider,provider_title_id)
                        VALUES (%s,'TMDB Movie',%s) ON CONFLICT DO NOTHING
                    """,(last_id,identity))
                    row = connection.execute("""
                        INSERT INTO external_rating (title_id,provider,score,vote_count,source_url,retrieved_on)
                        SELECT %s,'TMDB',%s,%s,%s,%s WHERE EXISTS (
                            SELECT FROM title_provider_identity WHERE title_id=%s
                            AND provider='TMDB Movie' AND provider_title_id=%s
                        ) AND NOT EXISTS (
                            SELECT FROM external_rating WHERE provider='TMDB' AND source_url=%s AND title_id<>%s
                        )
                        ON CONFLICT (title_id,provider) DO UPDATE SET score=excluded.score,
                            vote_count=excluded.vote_count, source_url=excluded.source_url, retrieved_on=excluded.retrieved_on
                        WHERE external_rating.retrieved_on<=excluded.retrieved_on
                    """,(last_id,result["vote_average"],result["vote_count"],source_url,date.today(),
                         last_id,identity,source_url,last_id))
                    count += row.rowcount
        if checked == args.limit:
            break
        time.sleep(.12)
    print(f"Checked {checked} titles. Saved {count} TMDB scores. Last title ID: {last_id}.")


if __name__ == "__main__":
    main()
