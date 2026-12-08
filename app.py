"""ScreenShelf local application. Run python app.py or python manage.py --help."""
import getpass
from itertools import count
from time import perf_counter
import json
import os
import re
import secrets
from datetime import timedelta
from functools import cache, wraps
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request, session, g
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import HTTPException
from db import connect, catalog, psycopg
from account_security import consume_attempt
from recommendation_model import recommendations_for_member

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SCREENSHELF_SECRET") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SCREENSHELF_SECURE_COOKIES") == "1" or os.getenv("VERCEL")=="1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8), MAX_CONTENT_LENGTH=65536,
    TEMPLATES_AUTO_RELOAD=True,
)
DUMMY_PASSWORD_HASH = generate_password_hash(secrets.token_hex(32))
AUTH_LIMIT_MESSAGE = "Too many attempts. Try again later."
MEDIA_CATEGORIES = {"all": "TRUE", "movies": "t.format='Movie' AND NOT t.is_anime",
                    "series": "t.format='Series' AND NOT t.is_anime", "anime": "t.is_anime"}
LEGACY_GENRES = {"sci-fi":"Science Fiction", "science-fiction":"Science Fiction", "sports":"Sport"}

def genre_rows(connection, category, selected=None):
    names = LEGACY_GENRES.get(selected.lower(), selected) if selected else None
    return connection.execute(f"""
        SELECT g.genre_id,g.genre_name FROM genre g
        WHERE lower(btrim(g.genre_name)) NOT IN ('adult','ecchi','hentai')
          AND (%(name)s::text IS NULL OR lower(g.genre_name)=lower(%(name)s) OR g.genre_id::text=%(name)s)
          AND EXISTS (SELECT FROM title_genre tg JOIN title t USING (title_id)
                      WHERE tg.genre_id=g.genre_id AND ({MEDIA_CATEGORIES[category]}))
        ORDER BY g.genre_name,g.genre_id
    """, {"name":names}).fetchall()

def filter_genre_ids(connection, category, genre):
    return [row["genre_id"] for row in genre_rows(connection,category,genre)] if genre else []

def fail(message, status=400):
    return jsonify(error=message), status

def data():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise ValueError("Provide a JSON object.")
    return value

def text_value(value, maximum=5000, required=False):
    if not isinstance(value, str):
        raise ValueError("Enter valid text.")
    value = value.strip()
    if len(value) > maximum or (required and not value):
        raise ValueError("Text is empty or too long.")
    return value

def integer(value):
    if isinstance(value, bool) or isinstance(value, float) and not value.is_integer():
        raise ValueError("Enter a whole number.")
    return int(value)

_worker_requests = count()

@app.before_request
def start_request_timing():
    g.first_worker_request = next(_worker_requests) == 0
    g.request_started = perf_counter()

@app.after_request
def report_request_timing(response):
    elapsed = (perf_counter() - g.request_started) * 1000
    response.headers.add("Server-Timing", f"app;dur={elapsed:.1f}")
    response.headers["X-ScreenShelf-Worker"] = "first-request" if g.first_worker_request else "warm"
    return response

@app.before_request
def protect():
    if not request.path.startswith("/api/"):
        return
    if request.endpoint == "home_catalog":
        return
    session.setdefault("csrf", secrets.token_hex(24))
    g.user = None
    if session.get("user_id"):
        with connect() as connection:
            g.user = connection.execute(
                """SELECT user_id,username,email,country,role FROM users WHERE user_id=%s""",
                (session["user_id"],),
            ).fetchone()
        if not g.user:
            # Retain the current CSRF token so an expired user can sign in from this page.
            session.pop("user_id", None)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        token = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(token, session["csrf"]):
            return fail("Your session expired. Reload and try again.", 403)

def member(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if not g.user:
            return fail("Sign in to continue.", 401)
        return function(*args, **kwargs)
    return wrapped

def admin(function):
    @wraps(function)
    @member
    def wrapped(*args, **kwargs):
        if g.user["role"] != "Admin":
            return fail("Administrator access required.", 403)
        return function(*args, **kwargs)
    return wrapped

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/api/session")
def current_session():
    response = jsonify(user=g.user, csrf=session["csrf"])
    response.headers["Cache-Control"] = "no-store"
    return response

def start_session(user):
    session.clear()
    session.update(user_id=user["user_id"], csrf=secrets.token_hex(24))
    session.permanent = True

def valid_new_password(value):
    return isinstance(value,str) and 12 <= len(value) <= 128 and bool(value.strip())

def email_value(value):
    email = text_value(value,254,True).lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
        raise ValueError("Enter a valid email address.")
    return email

@app.post("/api/register")
def register():
    form = data()
    username = text_value(form.get("username"), 40, True)
    email = email_value(form.get("email"))
    password = form.get("password")
    if not valid_new_password(password):
        return fail("Use a password of 12–128 characters.")
    with connect() as connection:
        if not consume_attempt(connection,"register",8,3600):
            return fail(AUTH_LIMIT_MESSAGE,429)
        user = connection.execute(
            """INSERT INTO users(username,email,password_hash)
            VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING user_id""",
            (username, email, generate_password_hash(password)),
        ).fetchone()
    if not user:
        return fail("This username or email is unavailable.",409)
    start_session(user)
    return jsonify(ok=True), 201

@app.post("/api/login")
def login():
    form = data()
    email = text_value(form.get("email"),254,True).lower()
    password = form.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        return fail("Enter your password.")
    with connect() as connection:
        if (not consume_attempt(connection,"login",30,600)
                or not consume_attempt(connection,"login-account",8,600,email)):
            return fail(AUTH_LIMIT_MESSAGE,429)
        user = connection.execute("""SELECT user_id,password_hash
            FROM users WHERE lower(email)=%s""",(email,)).fetchone()
    valid = check_password_hash(user["password_hash"] if user else DUMMY_PASSWORD_HASH,password)
    if not user or not valid:
        return fail("Email or password is incorrect.", 401)
    start_session(user)
    return jsonify(ok=True)

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.patch("/api/profile")
@member
def profile():
    form = data()
    with connect() as connection:
        connection.execute(
            "UPDATE users SET username=%s,country=%s WHERE user_id=%s",
            (text_value(form.get("username"),40,True),text_value(form.get("country",""),80),g.user["user_id"]),
        )
    return jsonify(ok=True)

@app.get("/api/titles")
def titles():
    with connect() as connection:
        return jsonify(catalog(connection, g.user["user_id"] if g.user else None))

@cache
def artwork_index():
    path = Path(__file__).resolve().parent / "database" / "catalog_artwork.json"
    return json.loads(path.read_text(encoding="utf-8"))

def add_artwork(rows):
    index = artwork_index()
    for row in rows:
        # Anime posters now come from the database-backed poster_override path.
        # Keep the legacy artwork index as a fallback for non-anime titles only.
        legacy = None if row.get("is_anime") else (index.get(str(row["title_id"])) or index.get(row["name"]))
        asset = legacy
        if row.get("poster_url"):
            asset = {"url":row["poster_url"],"source":row["poster_source"],
                     "fallback_url":legacy.get("url") if legacy else None}
        if asset:
            row["artwork"] = asset
    return rows

@app.get("/api/home")
def home_catalog():
    with connect() as connection:
        rows = connection.execute("""
            WITH featured AS (
                SELECT DISTINCT ON (t.name) t.title_id, array_position(%(names)s,t.name) AS position
                FROM title t WHERE t.name=ANY(%(names)s)
                ORDER BY t.name,t.title_id
            ), rated AS (
                SELECT title_id, row_number() OVER (ORDER BY avg_rating DESC NULLS LAST,name,title_id) AS position
                FROM title ORDER BY avg_rating DESC NULLS LAST,name,title_id LIMIT 6
            ), latest AS (
                SELECT title_id, row_number() OVER (ORDER BY release_year DESC NULLS LAST,name,title_id) AS position
                FROM title ORDER BY release_year DESC NULLS LAST,name,title_id LIMIT 6
            ), anime AS (
                SELECT title_id, row_number() OVER (ORDER BY avg_rating DESC NULLS LAST,name,title_id) AS position
                FROM title WHERE is_anime ORDER BY avg_rating DESC NULLS LAST,name,title_id LIMIT 6
            ), picks AS (
                SELECT 'featured' AS shelf, * FROM featured
                UNION ALL SELECT 'rated', * FROM rated
                UNION ALL SELECT 'latest', * FROM latest
                UNION ALL SELECT 'anime', * FROM anime
            )
            SELECT picks.shelf,t.title_id,t.name,t.format,t.is_anime,t.release_year,t.avg_rating,
                   c.synopsis,c.genres,c.poster_url,c.poster_source
            FROM picks JOIN title t USING (title_id)
            LEFT JOIN catalog c ON c.title_id=t.title_id
            ORDER BY picks.shelf,picks.position
        """, {"names":["Inception","The Last of Us","Attack on Titan"]}).fetchall()
    shelves = {key:[] for key in ("featured","rated","latest","anime")}
    for row in add_artwork(rows):
        shelves[row.pop("shelf")].append(row)
    response = jsonify(shelves)
    response.headers["Cache-Control"] = "public, max-age=30"
    response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=120, stale-while-revalidate=300"
    return response

@app.get("/api/catalog")
def browse_catalog():
    user_id = g.user["user_id"] if g.user else None
    watchlist_only = request.args.get("watchlist") == "1"
    if watchlist_only and user_id is None:
        return fail("Sign in to view your watchlist.", 401)
    category = request.args.get("category", "all")
    if category not in MEDIA_CATEGORIES:
        return fail("Choose movies, series, anime, or all.")
    orders = {"name": "exact_title DESC, name, title_id", "new": "release_year DESC NULLS LAST, name, title_id",
              "rating": "avg_rating DESC NULLS LAST, name, title_id",
              "external": "external_score DESC NULLS LAST, name, title_id"}
    if watchlist_only:
        orders.update(added="watch_added DESC, title_id", updated="watch_updated DESC, title_id")
    order = orders.get(request.args.get("sort"), orders["name"])
    external = "(SELECT avg(score) FROM external_rating er WHERE er.title_id=t.title_id)" if request.args.get("sort") == "external" else "NULL::numeric"
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    person_id = request.args.get("person", type=int)
    genre = request.args.get("genre") or None
    filters = {key:request.args.get(key, type=int) for key in ("year_from","year_to","runtime_min","runtime_max")}
    if any(value is not None and not 1 <= value <= 9999 for value in filters.values()):
        return fail("Use a year or runtime between 1 and 9999.")
    if any(filters[low] and filters[high] and filters[low] > filters[high]
           for low,high in (("year_from","year_to"),("runtime_min","runtime_max"))):
        return fail("The minimum must be at or below the maximum.")
    has_box = request.args.get("box_office") == "1"
    status = request.args.get("status") if watchlist_only else None
    if status not in ("Plan to Watch", "Watching", "Completed", "Dropped"):
        status = None
    exact = request.args.get("q", "").strip()[:150]
    term = exact.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    pattern = "%" + term + "%"
    if term:
        order = "exact_title DESC, search_score DESC, " + order.replace("exact_title DESC, ", "", 1)
    with connect() as connection:
        genre_ids=filter_genre_ids(connection,category,genre)
        if genre and not genre_ids:
            return fail("That genre is not available for the selected media type.")
        if (request.args.get("shelves") == "1" and not watchlist_only and not term and
                person_id is None and genre is None and not has_box and not any(filters.values())):
            shelves = connection.execute(f"""
                WITH grouped AS (
                    SELECT t.title_id,
                        CASE WHEN t.is_anime THEN 'anime' WHEN t.format='Movie' THEN 'movies' ELSE 'series' END AS category,
                        first_genre.genre_name AS shelf_genre,
                        t.release_year
                    FROM title t
                    JOIN LATERAL (
                        SELECT g.genre_name FROM title_genre tg JOIN genre g USING (genre_id)
                        WHERE tg.title_id=t.title_id ORDER BY g.genre_name LIMIT 1
                    ) first_genre ON true
                    WHERE ({MEDIA_CATEGORIES[category]})
                ), ranked AS (
                    SELECT *, row_number() OVER (
                        PARTITION BY category,shelf_genre ORDER BY release_year DESC NULLS LAST,title_id
                    ) AS position FROM grouped
                ), shelves AS (
                    SELECT category,shelf_genre,
                        row_number() OVER (PARTITION BY category ORDER BY count(*) DESC,shelf_genre) AS shelf_rank
                    FROM grouped GROUP BY category,shelf_genre HAVING count(*)>=6
                )
                SELECT c.*,r.shelf_genre,w.status AS watch_status,w.last_episode_id
                FROM ranked r JOIN shelves s USING (category,shelf_genre)
                JOIN catalog c USING (title_id)
                LEFT JOIN watchlist_entry w ON w.title_id=r.title_id AND w.user_id=%s
                WHERE s.shelf_rank<=3 AND r.position<=6
                ORDER BY r.category,s.shelf_rank,r.position
            """,(user_id,)).fetchall()
        else:
            shelves = []
        result = connection.execute(f"""
            WITH matches AS (
                SELECT t.title_id,t.name,t.release_year,t.avg_rating,w.status AS watch_status,w.last_episode_id,
                    {external} AS external_score,
                    (lower(t.name)=lower(%(exact)s) OR t.title_id IN (SELECT title_id FROM title_alias WHERE lower(alias)=lower(%(exact)s))) AS exact_title,
                    CASE WHEN %(empty)s THEN 0.0::real ELSE greatest(
                        public.similarity(lower(t.name),lower(%(exact)s)),
                        public.word_similarity(lower(%(exact)s),lower(t.name)),
                        COALESCE((SELECT max(greatest(public.similarity(lower(a.alias),lower(%(exact)s)),
                            public.word_similarity(lower(%(exact)s),lower(a.alias))))
                            FROM title_alias a WHERE a.title_id=t.title_id),0.0),
                        COALESCE((SELECT max(greatest(public.similarity(lower(g.genre_name),lower(%(exact)s)),
                            public.word_similarity(lower(%(exact)s),lower(g.genre_name))))
                            FROM title_genre tg JOIN genre g USING (genre_id) WHERE tg.title_id=t.title_id),0.0),
                        COALESCE((SELECT max(greatest(public.similarity(lower(p.name),lower(%(exact)s)),
                            public.word_similarity(lower(%(exact)s),lower(p.name))))
                            FROM credit cr JOIN person p USING (person_id) WHERE cr.title_id=t.title_id),0.0)
                    ) END AS search_score,
                    w.added_at AS watch_added, COALESCE(w.updated_at,w.added_at) AS watch_updated
                FROM title t
                LEFT JOIN watchlist_entry w ON w.title_id=t.title_id AND w.user_id=%(user)s
                WHERE ({MEDIA_CATEGORIES[category]})
                  AND (%(year_from)s::int IS NULL OR t.release_year >= %(year_from)s)
                  AND (%(year_to)s::int IS NULL OR t.release_year <= %(year_to)s)
                  AND (%(runtime_min)s::int IS NULL OR t.runtime_min >= %(runtime_min)s)
                  AND (%(runtime_max)s::int IS NULL OR t.runtime_min <= %(runtime_max)s)
                  AND (NOT %(has_box)s OR EXISTS (SELECT FROM box_office b WHERE b.title_id=t.title_id))
                  AND (NOT %(watchlist)s OR w.user_id IS NOT NULL)
                  AND (%(status)s::text IS NULL OR w.status::text=%(status)s)
                  AND (%(person)s::bigint IS NULL OR EXISTS (
                      SELECT FROM credit WHERE title_id=t.title_id AND person_id=%(person)s))
                  AND (%(genre)s::text IS NULL OR EXISTS (
                      SELECT FROM title_genre tg WHERE tg.title_id=t.title_id AND tg.genre_id=ANY(%(genre_ids)s::bigint[])))
                  AND (%(empty)s OR lower(t.name) LIKE lower(%(pattern)s) ESCAPE '!'
                    OR (length(%(exact)s)>=4 AND lower(t.name) OPERATOR(public.%%) lower(%(exact)s))
                    OR t.title_id IN (SELECT title_id FROM title_alias WHERE lower(alias) LIKE lower(%(pattern)s) ESCAPE '!' OR (length(%(exact)s)>=4 AND lower(alias) OPERATOR(public.%%) lower(%(exact)s)))
                    OR t.title_id IN (
                        SELECT tg.title_id FROM title_genre tg JOIN genre g USING (genre_id)
                        WHERE g.genre_name ILIKE %(pattern)s ESCAPE '!' OR (length(%(exact)s)>=4 AND lower(g.genre_name) OPERATOR(public.%%) lower(%(exact)s)))
                    OR t.title_id IN (
                        SELECT credit.title_id FROM credit JOIN person USING (person_id)
                        WHERE person.name ILIKE %(pattern)s ESCAPE '!' OR (length(%(exact)s)>=4 AND lower(person.name) OPERATOR(public.%%) lower(%(exact)s))))
            ), page_rows AS (
                SELECT *, row_number() OVER (ORDER BY {order}) AS position
                FROM matches ORDER BY {order} LIMIT 30 OFFSET %(offset)s
            )
            SELECT (SELECT count(*) FROM matches) AS total,
                COALESCE(json_agg(c ORDER BY p.position) FILTER (WHERE p.title_id IS NOT NULL),'[]') AS items
            FROM page_rows p
            CROSS JOIN LATERAL (
                SELECT catalog.*,p.watch_status,p.last_episode_id,p.external_score
                FROM catalog WHERE catalog.title_id=p.title_id
            ) c
        """, {"user": user_id, "watchlist": watchlist_only, "person": person_id, "status": status, "genre": genre,
              "genre_ids":genre_ids,
              "empty": not term, "exact": exact, "pattern": pattern, "has_box": has_box,
              "offset": (page - 1) * 30, **filters}).fetchone()
        dashboard = connection.execute("""
            SELECT status, count(*) AS total FROM watchlist_entry
            WHERE user_id=%s GROUP BY status ORDER BY status
        """, (user_id,)).fetchall() if user_id is not None else []
    result["items"] = add_artwork(result["items"])
    return jsonify(**result, shelves=add_artwork(shelves), dashboard=dashboard, page=page, page_size=30)

@app.get("/api/genres")
def genres():
    category = request.args.get("category", "all")
    if category not in MEDIA_CATEGORIES:
        return fail("Choose movies, series, anime, or all.")
    with connect() as connection:
        return jsonify(genre_rows(connection,category))

@app.get("/api/box-office")
def box_office_explorer():
    market = request.args.get("market", "Worldwide")[:100]
    currency = request.args.get("currency", "USD")[:3].upper()
    genre = request.args.get("genre") or None
    query = request.args.get("q", "").strip()[:120]
    year_from = request.args.get("year_from", type=int)
    year_to = request.args.get("year_to", type=int)
    page = max(1, min(1000, request.args.get("page", 1, type=int)))
    sort = request.args.get("sort", "gross")
    if sort not in ("gross", "recent", "title"):
        sort = "gross"
    if any(year is not None and not 1 <= year <= 9999 for year in (year_from, year_to)):
        return fail("Use a release year between 1 and 9999.")
    if year_from and year_to and year_from > year_to:
        return fail("The first year must be at or before the last year.")
    escaped = query.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    pattern = "%" + escaped + "%"
    with connect() as connection:
        genre_ids = filter_genre_ids(connection, "movies", genre)
        if genre and not genre_ids:
            return fail("That genre is not available for the selected media type.")
        filters = """
            WHERE t.format='Movie'
              AND (%(market)s::text IS NULL OR b.region=%(market)s)
              AND (%(currency)s::text IS NULL OR b.currency=%(currency)s)
              AND b.source='TMDB'
              AND (%(year_from)s::int IS NULL OR t.release_year >= %(year_from)s)
              AND (%(year_to)s::int IS NULL OR t.release_year <= %(year_to)s)
              AND (%(genre)s::text IS NULL OR EXISTS (
                  SELECT FROM title_genre tg WHERE tg.title_id=t.title_id
                    AND tg.genre_id=ANY(%(genre_ids)s::bigint[])))
              AND (%(query)s::text='' OR t.name ILIKE %(pattern)s ESCAPE '!'
                   OR (length(%(query)s)>=3 AND public.similarity(lower(t.name),lower(%(query)s))>=0.12))
        """
        latest = """
            WITH latest AS (
                SELECT DISTINCT ON (b.title_id)
                       b.box_office_id,b.title_id,t.name,t.release_year,b.region,b.gross_amount,
                       b.currency,b.as_of_date,b.retrieved_on,b.source,c.poster_url,c.poster_source,
                       CASE WHEN %(query)s='' THEN 0.0
                            ELSE greatest(public.similarity(lower(t.name),lower(%(query)s)),
                                          public.word_similarity(lower(%(query)s),lower(t.name))) END AS search_score
                FROM box_office b JOIN title t USING (title_id)
                LEFT JOIN catalog c USING (title_id)
                """ + filters + """
                ORDER BY b.title_id,CASE WHEN b.region='Worldwide' THEN 0 ELSE 1 END,
                         CASE WHEN b.currency='USD' THEN 0 ELSE 1 END,
                         b.retrieved_on DESC,b.as_of_date DESC NULLS LAST,b.box_office_id DESC
            )
        """
        params = {"market": market or None, "currency": currency or None,
                  "year_from": year_from, "year_to": year_to, "genre": genre,
                  "genre_ids": genre_ids, "query": query, "pattern": pattern}
        total = connection.execute(latest + "SELECT count(*) AS records,count(DISTINCT title_id) AS movies FROM latest", params).fetchone()
        order = {"gross": "gross_amount DESC,name,title_id,source",
                 "recent": "retrieved_on DESC,gross_amount DESC,name,title_id",
                 "title": "name,title_id,gross_amount DESC,source"}[sort]
        rows = connection.execute(latest + """
            SELECT latest.*,dense_rank() OVER (ORDER BY gross_amount DESC) AS gross_rank
            FROM latest
            ORDER BY """ + order + " LIMIT 48 OFFSET %(offset)s",
            {**params, "offset": (page - 1) * 48}).fetchall()
        options = connection.execute("""
            SELECT array(SELECT DISTINCT region FROM box_office WHERE source='TMDB' ORDER BY region) AS markets,
                   array(SELECT DISTINCT currency FROM box_office WHERE source='TMDB' ORDER BY currency) AS currencies,
                   ARRAY['TMDB']::text[] AS sources
        """).fetchone()
    items = add_artwork(rows)
    return jsonify(items=items, records=total["records"], movies=total["movies"],
                   markets=options["markets"], currencies=options["currencies"], sources=options["sources"],
                   page=page, page_size=48, pages=max(1, (total["records"] + 47) // 48), sort=sort)

@app.get("/api/continue-watching")
@member
def continue_watching():
    with connect() as connection:
        rows = connection.execute("""
            SELECT t.title_id,t.name,t.format,w.last_episode_id,last.name AS last_name,
                   upcoming.episode_id AS next_episode_id,upcoming.name AS next_name,
                   upcoming.season_no,upcoming.episode_no,progress.*
            FROM watchlist_entry w JOIN title t USING (title_id)
            LEFT JOIN episode last ON last.episode_id=w.last_episode_id
            CROSS JOIN LATERAL (
                SELECT count(*) AS episodes_in_catalog,
                       count(*) FILTER (WHERE (e.season_no,e.episode_no) <=
                           (last.season_no,last.episode_no)) AS episodes_watched
                FROM episode e WHERE e.title_id=w.title_id
            ) progress
            LEFT JOIN LATERAL (
                SELECT episode_id,name,season_no,episode_no FROM episode e
                WHERE e.title_id=w.title_id AND (last.episode_id IS NULL
                    OR (e.season_no,e.episode_no)>(last.season_no,last.episode_no))
                ORDER BY e.season_no,e.episode_no LIMIT 1
            ) upcoming ON true
            WHERE w.user_id=%s AND w.status='Watching'
            ORDER BY COALESCE(w.updated_at,w.added_at) DESC,w.entry_id DESC LIMIT 6
        """, (g.user["user_id"],)).fetchall()
    return jsonify(add_artwork(rows))

@app.get("/api/recommendations")
@member
def recommendations():
    user_id = g.user["user_id"]
    similar_title_id = request.args.get("similar", type=int)
    with connect() as connection:
        response = recommendations_for_member(connection, user_id, similar_title_id)
        add_artwork(response["items"])
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.executemany(
                        """INSERT INTO interaction_event (user_id,title_id,event_type)
                           VALUES (%s,%s,'impression')""",
                        [(user_id, title_id) for title_id in sorted({
                            int(item["title_id"]) for item in response["items"]
                        })],
                    )
        except psycopg.Error as error:
            app.logger.warning("Recommendation impression recording failed (%s)", type(error).__name__)
    return jsonify(response)

@app.route("/api/recommendations/<int(signed=True):title_id>/dismiss", methods=["PUT","DELETE"])
@member
def dismiss_recommendation(title_id):
    with connect() as connection:
        values=(g.user["user_id"],title_id)
        if request.method == "PUT":
            connection.execute("INSERT INTO recommendation_dismissal VALUES (%s,%s) ON CONFLICT DO NOTHING",values)
        else:
            connection.execute("DELETE FROM recommendation_dismissal WHERE user_id=%s AND title_id=%s",values)
    return jsonify(ok=True)

@app.post("/api/titles/<int(signed=True):title_id>/issues")
@member
def report_catalog_issue(title_id):
    form=data()
    kind=form.get("kind")
    if kind not in ("Poster","Duplicate","Rating","Episodes","Other"):
        return fail("Choose an issue type.")
    description=text_value(form.get("description"),500,True)
    with connect() as connection:
        connection.execute("""
            INSERT INTO catalog_issue (title_id,user_id,kind,description) VALUES (%s,%s,%s,%s)
            ON CONFLICT (user_id,title_id,kind) DO UPDATE SET description=excluded.description,
                reported_at=now(), resolved_at=NULL
        """,(title_id,g.user["user_id"],kind,description))
    return jsonify(ok=True),201

@app.get("/api/titles/<int(signed=True):title_id>")
def detail(title_id):
    with connect() as connection:
        title = connection.execute("""SELECT c.*,w.status AS watch_status,w.last_episode_id,
                   summary.avg_rating AS live_avg_rating, summary.review_count AS live_review_count
            FROM catalog c LEFT JOIN watchlist_entry w ON w.title_id=c.title_id AND w.user_id=%s
            JOIN title_review_summary summary ON summary.title_id=c.title_id
            WHERE c.title_id=%s""",(g.user["user_id"] if g.user else None,title_id)).fetchone()
        if not title:
            return fail("Title not found.",404)
        title["avg_rating"]=title.pop("live_avg_rating")
        title["review_count"]=title.pop("live_review_count")
        if g.user:
            try:
                with connection.transaction():
                    connection.execute(
                        """INSERT INTO interaction_event (user_id,title_id,event_type)
                           SELECT %s,%s,'title_open'
                           WHERE NOT EXISTS (
                               SELECT FROM interaction_event
                               WHERE user_id=%s AND title_id=%s
                                 AND event_type='title_open'
                                 AND created_at >= now()-interval '30 minutes'
                           )""",
                        (g.user["user_id"], title_id, g.user["user_id"], title_id),
                    )
            except psycopg.Error as error:
                app.logger.warning("Title-open recording failed (%s)", type(error).__name__)
        episodes = connection.execute("SELECT * FROM episode WHERE title_id=%s ORDER BY season_no,episode_no",(title_id,)).fetchall()
        credits = connection.execute(
            "SELECT c.*,p.name FROM credit c JOIN person p USING(person_id) WHERE c.title_id=%s ORDER BY role_type,name",
            (title_id,),
        ).fetchall()
        box = connection.execute("SELECT DISTINCT ON (region,currency) * FROM box_office WHERE title_id=%s AND source='TMDB' ORDER BY region,currency,retrieved_on DESC,as_of_date DESC NULLS LAST,box_office_id DESC",(title_id,)).fetchall()
        reviews = connection.execute("SELECT * FROM review_history WHERE title_id=%s ORDER BY created_at DESC",(title_id,)).fetchall()
        ratings = connection.execute("SELECT rating,count(*) AS total FROM review WHERE title_id=%s GROUP BY rating ORDER BY rating",
                                     (title_id,)).fetchall()
        external_ratings = connection.execute("""
            SELECT provider, score, vote_count, source_url, retrieved_on
            FROM external_rating WHERE title_id=%s ORDER BY provider
        """, (title_id,)).fetchall()
    add_artwork([title])
    return jsonify(title=title,episodes=episodes,credits=credits,box_office=box,reviews=reviews,
                   ratings=ratings,external_ratings=external_ratings)

@app.get("/api/reviews")
@member
def history():
    with connect() as connection:
        return jsonify(connection.execute(
            "SELECT * FROM review_history WHERE user_id=%s ORDER BY created_at DESC",(g.user["user_id"],),
        ).fetchall())

@app.route("/api/watchlist/<int(signed=True):title_id>",methods=["PUT","DELETE"])
@member
def watchlist(title_id):
    with connect() as connection:
        if request.method == "DELETE":
            connection.execute("DELETE FROM watchlist_entry WHERE user_id=%s AND title_id=%s",(g.user["user_id"],title_id))
        else:
            form = data()
            status = form.get("status","Plan to Watch")
            episode_id = form.get("last_episode_id")
            if status not in ("Plan to Watch","Watching","Completed","Dropped"):
                return fail("Choose a valid watch status.")
            if episode_id is not None:
                episode_id = integer(episode_id)
            if "previous_episode_id" in form:
                previous_id = form["previous_episode_id"]
                changed = connection.execute("""
                    UPDATE watchlist_entry SET last_episode_id=%s
                    WHERE user_id=%s AND title_id=%s AND status='Watching'
                    AND last_episode_id IS NOT DISTINCT FROM %s
                """,(episode_id,g.user["user_id"],title_id,
                     integer(previous_id) if previous_id is not None else None))
                if not changed.rowcount:
                    return fail("Your progress has changed. Refresh and try again.",409)
                return jsonify(ok=True)
            connection.execute("""
                INSERT INTO watchlist_entry(user_id,title_id,status,last_episode_id) VALUES (%s,%s,%s,%s)
                ON CONFLICT(user_id,title_id) DO UPDATE
                SET status=excluded.status,last_episode_id=CASE WHEN %s THEN excluded.last_episode_id
                                                          ELSE watchlist_entry.last_episode_id END
            """,(g.user["user_id"],title_id,status,episode_id,"last_episode_id" in form))
    return jsonify(ok=True)

@app.post("/api/watchlist/<int(signed=True):title_id>/next")
@member
def mark_next(title_id):
    previous_id=data().get("previous_episode_id")
    with connect() as connection:
        episode=connection.execute(
            "CALL advance_watch_progress(%s::bigint,%s::bigint,%s::bigint,NULL)",
            (g.user["user_id"],title_id,integer(previous_id) if previous_id is not None else None),
        ).fetchone()
        if not episode["last_episode_id"]:
            return fail("No next catalog episode is available, or your progress has changed.",409)
    return jsonify(episode)

@app.route("/api/reviews/<int(signed=True):title_id>",methods=["POST","PATCH","DELETE"])
@member
def review(title_id):
    with connect() as connection:
        # A title lock serializes review writes and the aggregate trigger.
        if not connection.execute("SELECT title_id FROM title WHERE title_id=%s FOR NO KEY UPDATE",(title_id,)).fetchone():
            return fail("Title not found.",404)
        if request.method == "DELETE":
            connection.execute("DELETE FROM review WHERE user_id=%s AND title_id=%s",(g.user["user_id"],title_id))
        else:
            form=data()
            rating=integer(form.get("rating"))
            comment=text_value(form.get("comment",""),3000)
            if not 1 <= rating <= 10:
                return fail("Choose a rating between 1 and 10.")
            if request.method == "POST":
                connection.execute("CALL add_review(%s::bigint,%s::bigint,%s::integer,%s::text)",(g.user["user_id"],title_id,rating,comment))
            else:
                result=connection.execute(
                    "UPDATE review SET rating=%s,comment=%s WHERE user_id=%s AND title_id=%s",
                    (rating,comment,g.user["user_id"],title_id),
                )
                if not result.rowcount:
                    return fail("Review not found.",404)
    return jsonify(ok=True)

# Fixed definitions control table and column identifiers. Values remain bound parameters.
RESOURCES = {
    "titles": ("title","title_id",["name","format","is_anime","release_year","synopsis","runtime_min","age_rating","status"]),
    "episodes": ("episode","episode_id",["title_id","season_no","episode_no","name","duration_min","air_date"]),
    "genres": ("genre","genre_id",["genre_name"]),
    "people": ("person","person_id",["name","birth_date","nationality"]),
    "credits": ("credit","credit_id",["title_id","person_id","role_type","character_name"]),
    "box-office": ("box_office","box_office_id",["title_id","region","gross_amount","currency","as_of_date","source"]),
    "users": ("users","user_id",["username","email","country"]),
    "reviews": ("review","review_id",[]),
}

@app.get("/api/admin/catalog-quality")
@admin
def catalog_quality():
    check=request.args.get("check","reports")
    queries={
        "reports":"""SELECT i.issue_id,t.title_id,t.name,t.release_year,i.kind,i.description
                     FROM catalog_issue i JOIN title t USING (title_id)
                     WHERE i.resolved_at IS NULL ORDER BY i.reported_at DESC LIMIT 100""",
        "duplicates":"""SELECT t.title_id,t.name,t.release_year,'Possible duplicate' AS kind,
                         'Same normalized name, release year, format, and anime flag' AS description
                         FROM title t JOIN (
                           SELECT lower(regexp_replace(name,'[^[:alnum:]]','','g')) AS normalized,
                                  release_year,format,is_anime FROM title WHERE release_year IS NOT NULL
                           GROUP BY 1,2,3,4 HAVING count(*)>1
                         ) d ON d.normalized=lower(regexp_replace(t.name,'[^[:alnum:]]','','g'))
                            AND (d.release_year,d.format,d.is_anime)=(t.release_year,t.format,t.is_anime)
                         ORDER BY t.name,t.title_id LIMIT 100""",
        "ratings":"""SELECT title_id,name,release_year,'Missing external rating' AS kind
                      FROM title t WHERE NOT EXISTS (SELECT FROM external_rating e WHERE e.title_id=t.title_id)
                      ORDER BY release_year DESC NULLS LAST,name,title_id LIMIT 100""",
        "episodes":"""SELECT t.title_id,t.name,t.release_year,'Limited episode metadata' AS kind,
                       count(e.episode_id)::text || ' episode(s) listed' AS description
                       FROM title t LEFT JOIN episode e USING (title_id)
                       WHERE t.format='Series' AND t.status<>'Upcoming'
                       GROUP BY t.title_id HAVING count(e.episode_id)<=3
                       ORDER BY count(e.episode_id),t.release_year DESC NULLS LAST,t.name,t.title_id LIMIT 100""",
    }
    if check not in (*queries,"posters"):
        return fail("Choose a catalog quality check.")
    with connect() as connection:
        if check=="posters":
            index=artwork_index()
            rows=[{**row,"kind":"Missing poster link"} for row in connection.execute(
                "SELECT title_id,name,release_year FROM title WHERE NOT EXISTS (SELECT FROM poster_override p WHERE p.title_id=title.title_id) ORDER BY name,title_id"
            ) if str(row["title_id"]) not in index and row["name"] not in index][:100]
        else:
            rows=connection.execute(queries[check]).fetchall()
    return jsonify(rows)

@app.post("/api/admin/catalog-quality/repair/<int(signed=True):title_id>")
@admin
def repair_title(title_id):
    form=data()
    synopsis=text_value(form.get("synopsis",""),20000)
    poster=text_value(form.get("poster",""),2048)
    source=text_value(form.get("source",""),2048)
    if poster or source:
        if any(urlparse(url).scheme!="https" or not urlparse(url).hostname for url in (poster,source)):
            return fail("Enter HTTPS links for both the poster and its source.")
    if not (synopsis or poster):
        return fail("Enter a correction before saving.")
    with connect() as connection:
        connection.execute("SELECT set_config('screenshelf.admin_id', %s, true)",(str(g.user["user_id"]),))
        if not connection.execute("SELECT title_id FROM title WHERE title_id=%s FOR UPDATE",(title_id,)).fetchone():
            return fail("Title not found.",404)
        if form.get("issue_id") is not None:
            if not connection.execute("UPDATE catalog_issue SET resolved_at=now() WHERE issue_id=%s AND title_id=%s AND resolved_at IS NULL RETURNING issue_id",(integer(form["issue_id"]),title_id)).fetchone():
                return fail("This report has already changed.",409)
        if synopsis:
            connection.execute("UPDATE title SET synopsis=%s WHERE title_id=%s",(synopsis,title_id))
        if poster:
            connection.execute("""INSERT INTO poster_override VALUES (%s,%s,%s)
                ON CONFLICT(title_id) DO UPDATE SET poster_url=excluded.poster_url,source_url=excluded.source_url""",(title_id,poster,source))
    return jsonify(ok=True)

@app.patch("/api/admin/catalog-quality/<int:issue_id>")
@admin
def resolve_catalog_issue(issue_id):
    with connect() as connection:
        result=connection.execute("UPDATE catalog_issue SET resolved_at=now() WHERE issue_id=%s AND resolved_at IS NULL",(issue_id,))
        if not result.rowcount:
            return fail("Open report not found.",404)
    return jsonify(ok=True)

@app.get("/api/admin/audit")
@admin
def admin_audit():
    with connect() as connection:
        rows = connection.execute("""
            SELECT a.audit_id,a.occurred_at,a.actor_id,u.username,a.resource,a.record_key,a.action,a.changed_fields
            FROM admin_audit a LEFT JOIN users u ON u.user_id=a.actor_id
            ORDER BY a.audit_id DESC LIMIT 100
        """).fetchall()
    return jsonify(rows)

@app.route("/api/admin/<resource>",methods=["GET","POST"])
@app.route("/api/admin/<resource>/<int(signed=True):record_id>",methods=["PATCH","DELETE"])
@admin
def administration(resource,record_id=None):
    definition=RESOURCES.get(resource)
    if not definition:
        return fail("Resource not found.",404)
    table,key,columns=definition
    from psycopg import sql
    with connect() as connection:
        if request.method=="GET":
            fields=sql.SQL("r.*")
            if resource=="users":
                fields=sql.SQL("user_id,username,email,country,role,joined_at")
            page = max(1, min(request.args.get("page", 1, type=int), 10000))
            query = request.args.get("q", "").strip()[:120]
            conditions, parameters = [], []
            searchable = {"titles":"name","people":"name","genres":"genre_name",
                          "episodes":"name","users":"email","reviews":"comment",
                          "credits":"role_type","box-office":"region"}
            if query:
                conditions.append(sql.SQL("strpos(lower(r.{}), lower(%s)) > 0").format(
                    sql.Identifier(searchable[resource])))
                parameters.append(query)
            if resource=="titles" and request.args.get("format") in ("Movie","Series"):
                conditions.append(sql.SQL("r.format = %s"))
                parameters.append(request.args["format"])
            lookup = request.args.get("lookup") == "1" and resource in ("titles","people")
            if lookup:
                fields = sql.SQL("r.{}, r.name").format(sql.Identifier(key))
            elif resource in ("episodes","credits","box-office","reviews"):
                fields = sql.SQL("r.*, t.name AS title_name")
                if resource=="credits":
                    fields += sql.SQL(", p.name AS person_name")
            source = sql.SQL("{} AS r").format(sql.Identifier(table))
            if not lookup and resource in ("episodes","credits","box-office","reviews"):
                source += sql.SQL(" LEFT JOIN title t ON t.title_id=r.title_id")
                if query:
                    conditions[0] = sql.SQL("({} OR strpos(lower(t.name), lower(%s)) > 0)").format(conditions[0])
                    parameters.append(query)
            if resource=="credits":
                source += sql.SQL(" LEFT JOIN person p ON p.person_id=r.person_id")
                if query:
                    conditions[0] = sql.SQL("({} OR strpos(lower(p.name), lower(%s)) > 0)").format(conditions[0])
                    parameters.append(query)
            where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions) if conditions else sql.SQL("")
            size = 25 if lookup else 50
            rows=connection.execute(sql.SQL("SELECT {} FROM {}{} ORDER BY r.{} DESC LIMIT %s OFFSET %s").format(
                fields,source,where,sql.Identifier(key)),[*parameters,size+1,(page-1)*size]).fetchall()
            if "page" in request.args:
                return jsonify(records=rows[:size],has_more=len(rows)>size)
            rows = rows[:size]
            return jsonify(rows)
        connection.execute("SELECT set_config('screenshelf.admin_id', %s, true)",(str(g.user["user_id"]),))
        if request.method=="DELETE":
            if resource=="users":
                target=connection.execute("SELECT role FROM users WHERE user_id=%s",(record_id,)).fetchone()
                if target and target["role"]=="Admin":
                    return fail("Administrator accounts are managed through the setup command.",409)
            result=connection.execute(sql.SQL("DELETE FROM {} WHERE {}=%s").format(sql.Identifier(table),sql.Identifier(key)),(record_id,))
            if not result.rowcount:
                return fail("Record not found.",404)
            return jsonify(ok=True)
        if resource=="reviews" or (resource=="users" and request.method=="POST"):
            return fail("Use account registration or the title review form.",405)
        form=data()
        values={column:form[column] for column in columns if column in form}
        if not values:
            return fail("Provide at least one editable field.")
        if resource=="genres" and "genre_name" in values:
            name=text_value(values["genre_name"],150,True)
            if name.lower() in ("adult","ecchi","hentai"):
                return fail("That genre is excluded from the catalog.")
            values["genre_name"]=LEGACY_GENRES.get(name.lower(),name)
        if resource=="box-office" and "source" in values:
            parsed=urlparse(str(values["source"]))
            if parsed.scheme not in ("http","https") or not parsed.netloc:
                return fail("Provide the source page’s HTTP or HTTPS URL.")
        if "is_anime" in values and not isinstance(values["is_anime"],bool):
            return fail("Anime must be true or false.")
        identifiers=list(map(sql.Identifier,values))
        if request.method=="POST":
            statement=sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}").format(
                sql.Identifier(table),sql.SQL(",").join(identifiers),
                sql.SQL(",").join(sql.Placeholder() for _ in values),sql.Identifier(key),
            )
            row=connection.execute(statement,list(values.values())).fetchone()
        else:
            statement=sql.SQL("UPDATE {} SET {} WHERE {}=%s RETURNING {}").format(
                sql.Identifier(table),sql.SQL(",").join(sql.SQL("{}=%s").format(column) for column in identifiers),
                sql.Identifier(key),sql.Identifier(key),
            )
            row=connection.execute(statement,[*values.values(),record_id]).fetchone()
            if not row:
                return fail("Record not found.",404)
    return jsonify(row)

@app.get("/api/admin/title-genres/<int(signed=True):title_id>")
@admin
def title_genres(title_id):
    with connect() as connection:
        return jsonify(connection.execute("""
            SELECT g.genre_id,g.genre_name,tg.title_id IS NOT NULL AS assigned
            FROM genre g LEFT JOIN title_genre tg ON tg.genre_id=g.genre_id AND tg.title_id=%s
            ORDER BY g.genre_name
        """,(title_id,)).fetchall())

@app.put("/api/admin/title-genres/<int(signed=True):title_id>")
@admin
def assign_genres(title_id):
    genre_ids=data().get("genre_ids")
    if not isinstance(genre_ids,list):
        return fail("Choose genres.")
    genre_ids=list(set(integer(value) for value in genre_ids))
    with connect() as connection:
        if not connection.execute("SELECT title_id FROM title WHERE title_id=%s FOR UPDATE",(title_id,)).fetchone():
            return fail("Title not found.",404)
        connection.execute("SELECT set_config('screenshelf.admin_id', %s, true)",(str(g.user["user_id"]),))
        connection.execute("DELETE FROM title_genre WHERE title_id=%s AND NOT (genre_id=ANY(%s::bigint[]))",
                           (title_id,genre_ids))
        connection.execute("""INSERT INTO title_genre(title_id,genre_id)
            SELECT %s,genre_id FROM unnest(%s::bigint[]) AS ids(genre_id)
            ON CONFLICT DO NOTHING""",(title_id,genre_ids))
    return jsonify(ok=True)

@app.errorhandler(ValueError)
@app.errorhandler(TypeError)
def validation_error(error):
    return fail(str(error) if isinstance(error,ValueError) else "Check the values you entered.")

@app.errorhandler(psycopg.IntegrityError)
def integrity_error(error):
    messages={
        "23505":"That record already exists. Each user can review or track a title once.",
        "23503":"The selected records do not belong together, or another record still uses this item.",
        "23514":"A value violates a database rule. Check the format, rating, date, or amount.",
        "23502":"Complete all required fields.",
    }
    return fail(messages.get(error.sqlstate,"This change violates a database constraint."),409)

@app.errorhandler(psycopg.DataError)
def data_error(error):
    return fail("Check the numbers, dates, and selections.")

@app.errorhandler(psycopg.OperationalError)
def connection_error(error):
    app.logger.error("PostgreSQL connection failed (%s): %s", type(error).__name__, error)
    return fail("Database unavailable. Check your PostgreSQL connection.",503)

@app.errorhandler(psycopg.DatabaseError)
def database_error(error):
    app.logger.error("Database operation failed (%s): %s", error.sqlstate, error.diag.message_primary)
    return fail("The operation could not be completed. Please retry.", 503)

@app.errorhandler(HTTPException)
def http_error(error):
    if request.path.startswith("/api/"):
        return fail(error.description,error.code)
    return error

if __name__=="__main__":
    if not any(os.getenv(key) for key in ("DATABASE_URL", "PGPASSWORD", "PGPASSFILE")):
        os.environ["PGPASSWORD"]=getpass.getpass("PostgreSQL password: ")
    app.run(host="127.0.0.1",port=int(os.getenv("SCREENSHELF_PORT","5050")))
