"""Import matched TMDB movie audience scores from the official API."""
import argparse
import json
import os
import re
import time
from datetime import date
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import artwork_index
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
    index = artwork_index()
    with connect() as connection:
        titles = connection.execute("""
            SELECT title_id,name,release_year FROM title
            WHERE format='Movie' AND release_year IS NOT NULL AND title_id>%s
            ORDER BY title_id
        """, (args.after_title_id,)).fetchall()
    count = checked = 0
    last_id = args.after_title_id
    for title in titles:
        asset = index.get(str(title["title_id"])) or index.get(title["name"]) or {}
        source = asset.get("source","")
        imdb = re.fullmatch(r"https://www\.imdb\.com/title/(tt\d+)/?", source)
        tmdb = re.fullmatch(r"https://www\.themoviedb\.org/movie/(\d+)(?:-[^/?]+)?/?", source)
        box_office = re.fullmatch(r"https://www\.boxofficemojo\.com/title/(tt\d+)/?", source)
        match = imdb or box_office or tmdb
        if not match:
            continue
        result = movie_data(match[1],token,by_imdb=bool(imdb or box_office))
        checked += 1
        last_id = title["title_id"]
        if result and not result.get("adult") and result.get("vote_count",0)>0:
            matches_year = (result.get("release_date") or "")[:4] == str(title["release_year"])
            if matches_year:
                with connect() as connection:
                    source_url=f'https://www.themoviedb.org/movie/{result["id"]}'
                    row = connection.execute("""
                        INSERT INTO external_rating (title_id,provider,score,vote_count,source_url,retrieved_on)
                        SELECT %s,'TMDB',%s,%s,%s,%s WHERE NOT EXISTS (
                            SELECT FROM external_rating WHERE provider='TMDB' AND source_url=%s AND title_id<>%s
                        )
                        ON CONFLICT (title_id,provider) DO UPDATE SET score=excluded.score,
                            vote_count=excluded.vote_count, source_url=excluded.source_url, retrieved_on=excluded.retrieved_on
                        WHERE external_rating.retrieved_on<=excluded.retrieved_on
                    """,(last_id,result["vote_average"],result["vote_count"],source_url,date.today(),source_url,last_id))
                    count += row.rowcount
        if checked == args.limit:
            break
        time.sleep(.12)
    print(f"Checked {checked} titles. Saved {count} TMDB scores. Last title ID: {last_id}.")


if __name__ == "__main__":
    main()
