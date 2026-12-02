"""Load unambiguous provider identities from the catalog's attributed source links."""
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

SOURCES = {
    ("www.imdb.com", "title"): "IMDb",
    ("www.boxofficemojo.com", "title"): "IMDb",
    ("www.themoviedb.org", "movie"): "TMDB Movie",
    ("www.themoviedb.org", "tv"): "TMDB TV",
    ("www.tvmaze.com", "shows"): "TVmaze",
    ("myanimelist.net", "anime"): "MyAnimeList",
    ("anilist.co", "anime"): "AniList",
    ("kitsu.app", "anime"): "Kitsu",
    ("kitsu.io", "anime"): "Kitsu",
}


def provider_identity(url, title_format, is_anime):
    parsed = urlparse(url)
    parts = parsed.path.strip("/").split("/")
    if parsed.scheme != "https" or len(parts) < 2:
        return None
    provider = SOURCES.get((parsed.hostname, parts[0]))
    if not provider:
        return None
    if provider in ("TMDB Movie",) and title_format != "Movie":
        return None
    if provider in ("TMDB TV", "TVmaze") and title_format != "Series":
        return None
    if provider in ("MyAnimeList", "AniList", "Kitsu") and not is_anime:
        return None
    pattern = r"tt[0-9]+" if provider == "IMDb" else r"[0-9]+"
    identifier = parts[1].split("-", 1)[0]
    return (provider, identifier) if re.fullmatch(pattern, identifier) else None


def load_provider_identities(connection):
    path = Path(__file__).resolve().parent / "database" / "catalog_artwork.json"
    artwork = json.loads(path.read_text(encoding="utf-8"))
    connection.execute("""
        CREATE TEMP TABLE candidate_identity
        (provider text, provider_title_id text, title_id bigint) ON COMMIT DROP
    """)
    titles = connection.execute("""
        SELECT title_id,name,format,is_anime,count(*) OVER (PARTITION BY name) AS name_count FROM title
    """).fetchall()
    candidates = defaultdict(set)
    for title in titles:
        asset = artwork.get(str(title["title_id"]))
        if asset is None and title["name_count"] == 1:
            asset = artwork.get(title["name"])
        if asset and (key := provider_identity(asset.get("source", ""), title["format"], title["is_anime"])):
            candidates[key].add(title["title_id"])
    with connection.cursor() as cursor, cursor.copy("COPY candidate_identity FROM STDIN") as copy:
        for (provider, identifier), linked in sorted(candidates.items()):
            if len(linked) == 1:
                copy.write_row((provider, identifier, next(iter(linked))))
    result = connection.execute("""
        INSERT INTO title_provider_identity (provider,provider_title_id,title_id)
        SELECT provider,provider_title_id,title_id FROM candidate_identity
        ON CONFLICT DO NOTHING
    """)
    return result.rowcount, sum(len(linked) > 1 for linked in candidates.values())
