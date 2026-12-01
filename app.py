"""ScreenShelf local application. Run python app.py or python manage.py --help."""
import getpass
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
MEDIA_GENRES = {
    "movies": (
        "Action", "Adventure", "Animation", "Biography", "Comedy", "Crime", "Documentary",
        "Drama", "Family", "Fantasy", "Food", "History", "Horror", "Legal", "Martial Arts",
        "Medical", "Music", "Musical", "Mystery", "Noir", "Psychological", "Romance",
        "Science Fiction", "Slice of Life", "Sport", "Supernatural", "Thriller", "Travel",
        "War", "Western",
    ),
    "series": (
        "Action", "Adventure", "Animation", "Biography", "Comedy", "Crime", "Documentary",
        "Drama", "Family", "Fantasy", "Food", "History", "Horror", "Legal", "Martial Arts",
        "Medical", "Music", "Musical", "Mystery", "Noir", "Psychological", "Romance",
        "Science Fiction", "Slice of Life", "Soap Opera", "Sport", "Supernatural", "Thriller",
        "Travel", "War", "Western",
    ),
    "anime": (
        "Action", "Adventure", "Comedy", "Drama", "Fantasy", "Horror",
        "Mahou Shoujo", "Martial Arts", "Mecha", "Music", "Mystery", "Psychological",
        "Romance", "Science Fiction", "Slice of Life", "Sport", "Supernatural", "Thriller",
    ),
}
ALL_GENRES = tuple(dict.fromkeys(name for category_genres in MEDIA_GENRES.values() for name in category_genres))
GENRE_ALIASES = {
    "Science Fiction": ("Science Fiction", "Sci-Fi", "Science-Fiction"),
    "Sport": ("Sport", "Sports"),
}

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
        asset = index.get(str(row["title_id"])) or index.get(row["name"])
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
                   c.synopsis,c.genres
            FROM picks JOIN title t USING (title_id)
            LEFT JOIN catalog c ON c.title_id=t.title_id AND picks.shelf='featured'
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
    categories = {"all": "TRUE", "movies": "t.format='Movie' AND NOT t.is_anime",
                  "series": "t.format='Series' AND NOT t.is_anime", "anime": "t.is_anime"}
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
    available_genres = MEDIA_GENRES.get(category, ALL_GENRES)
    if genre and genre not in available_genres:
        return fail("That genre is not available for the selected media type.")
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
    with connect() as connection:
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
                    WHERE ({categories.get(category, "TRUE")})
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
                    lower(t.name)=lower(%(exact)s) AS exact_title,
                    w.added_at AS watch_added, COALESCE(w.updated_at,w.added_at) AS watch_updated
                FROM title t
                LEFT JOIN watchlist_entry w ON w.title_id=t.title_id AND w.user_id=%(user)s
                WHERE ({categories.get(category, "TRUE")})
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
                      SELECT FROM title_genre tg JOIN genre g USING (genre_id)
                      WHERE tg.title_id=t.title_id AND g.genre_name=ANY(%(genre_names)s::text[])))
                  AND (%(empty)s OR t.name ILIKE %(pattern)s ESCAPE '!'
                    OR EXISTS (
                        SELECT FROM title_genre tg JOIN genre g USING (genre_id)
                        WHERE tg.title_id=t.title_id AND g.genre_name ILIKE %(pattern)s ESCAPE '!')
                    OR EXISTS (
                        SELECT FROM credit JOIN person USING (person_id)
                        WHERE credit.title_id=t.title_id AND person.name ILIKE %(pattern)s ESCAPE '!'))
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
              "genre_names": list(GENRE_ALIASES.get(genre, (genre,))) if genre else [],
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
    if category == "all":
        names = ALL_GENRES
    elif category in MEDIA_GENRES:
        names = MEDIA_GENRES[category]
    else:
        return fail("Choose movies, series, anime, or all.")
    return jsonify([{"genre_name": name} for name in names])

@app.get("/api/box-office")
def box_office_explorer():
    market = request.args.get("market", "Worldwide")
    scope = request.args.get("scope", "lifetime")
    genre = request.args.get("genre") or None
    if genre and genre not in MEDIA_GENRES["movies"]:
        return fail("That genre is not available for movies.")
    sources = {"lifetime":"https://www.boxofficemojo.com/title/%",
               "release":"https://www.boxofficemojo.com/releasegroup/%"}
    if scope not in sources:
        return fail("Choose lifetime or release-group grosses.")
    with connect() as connection:
        rows = connection.execute("""
            WITH latest AS (
                SELECT DISTINCT ON (b.title_id) b.title_id, t.name, t.release_year,
                       b.gross_amount, b.region, b.currency, b.source, b.retrieved_on
                FROM box_office b JOIN title t USING (title_id)
                WHERE b.region=%(market)s AND b.currency='USD' AND b.source LIKE %(source)s
                  AND (%(year)s::int IS NULL OR t.release_year=%(year)s)
                  AND (%(genre)s::text IS NULL OR EXISTS (
                      SELECT FROM title_genre tg JOIN genre g USING (genre_id)
                      WHERE tg.title_id=t.title_id AND g.genre_name=ANY(%(genre_names)s::text[])))
                ORDER BY b.title_id,b.retrieved_on DESC,b.as_of_date DESC NULLS LAST,b.box_office_id DESC
            )
            SELECT *, rank() OVER (ORDER BY gross_amount DESC) AS rank
            FROM latest ORDER BY gross_amount DESC,name,title_id LIMIT 25
        """, {"market":market, "source":sources[scope], "year":request.args.get("year", type=int),
              "genre":genre,
              "genre_names":list(GENRE_ALIASES.get(genre, (genre,))) if genre else []}).fetchall()
    return jsonify(rows)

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
def recommendations():
    category = request.args.get("category", "all")
    categories = {"all": "TRUE", "movies": "t.format='Movie' AND NOT t.is_anime",
                  "series": "t.format='Series' AND NOT t.is_anime", "anime": "t.is_anime"}
    if category not in categories:
        return fail("Choose movies, TV series, anime, or all.")
    genre = request.args.get("genre") or None
    if genre and genre not in MEDIA_GENRES.get(category, ALL_GENRES):
        return fail("That genre is not available for this media type.")
    weights = {"balanced":(.60,.30,.10),"ratings":(.85,.10,.05),"genres":(.30,.65,.05),"box_office":(.25,.10,.65)}
    priority = request.args.get("priority","balanced")
    if priority not in weights:
        return fail("Choose a recommendation priority.")
    similar = request.args.get("similar",type=int)
    audience_weight, genre_weight, gross_weight = weights[priority]
    user_id = g.user["user_id"] if g.user else None
    with connect() as connection:
        rows = connection.execute(f"""
            WITH liked AS (
                SELECT title_id FROM review WHERE user_id=%(user)s AND rating >= 7
                UNION
                SELECT w.title_id FROM watchlist_entry w
                WHERE w.user_id=%(user)s AND w.status='Completed'
                  AND NOT EXISTS (SELECT FROM review r WHERE r.user_id=w.user_id
                                  AND r.title_id=w.title_id AND r.rating < 7)
            ), preferred AS (
                SELECT tg.genre_id, count(*) AS liked_titles
                FROM title_genre tg JOIN liked USING (title_id) GROUP BY tg.genre_id
            ), genre_matches AS (
                SELECT tg.title_id, max(p.liked_titles) AS affinity,
                       array_agg(g.genre_name ORDER BY p.liked_titles DESC, g.genre_name) AS liked_genres
                FROM title_genre tg JOIN preferred p USING (genre_id) JOIN genre g USING (genre_id)
                GROUP BY tg.title_id
            ), similar_genres AS (
                SELECT tg.title_id, array_agg(g.genre_name ORDER BY g.genre_name) AS shared
                FROM title_genre origin JOIN title_genre tg USING (genre_id) JOIN genre g USING (genre_id)
                WHERE origin.title_id=%(similar)s AND tg.title_id<>origin.title_id GROUP BY tg.title_id
            ), outside_scores AS (
                SELECT title_id, avg(score) AS score,
                       json_agg(json_build_object('provider',provider,'score',score,'source_url',source_url)
                                ORDER BY provider) AS sources
                FROM external_rating GROUP BY title_id
            ), grosses AS (
                SELECT DISTINCT ON (title_id) title_id, gross_amount, source, retrieved_on
                FROM box_office
                WHERE region='Worldwide' AND currency='USD' AND gross_amount>0
                  AND source LIKE 'https://www.boxofficemojo.com/title/%%'
                ORDER BY title_id, retrieved_on DESC, as_of_date DESC NULLS LAST, box_office_id DESC
            ), ranked AS (
                SELECT t.title_id, t.name, t.avg_rating, m.liked_genres, sg.shared,
                       COALESCE(s.sources,'[]') AS external_ratings,
                       b.gross_amount, b.source AS gross_source, b.retrieved_on AS gross_retrieved_on,
                       %(audience)s * COALESCE((t.avg_rating+s.score)/2, t.avg_rating, s.score, 5) / 10
                       + %(genre_weight)s * LEAST(COALESCE(cardinality(sg.shared),m.affinity,0),3) / 3.0
                       + %(gross_weight)s * LEAST(ln(1+COALESCE(b.gross_amount,0))/ln(10000000001.0),1) AS score
                FROM title t
                LEFT JOIN genre_matches m USING (title_id)
                LEFT JOIN similar_genres sg USING (title_id)
                LEFT JOIN outside_scores s USING (title_id)
                LEFT JOIN grosses b USING (title_id)
                WHERE ({categories[category]})
                  AND t.status <> 'Upcoming'
                  AND (%(similar)s::bigint IS NULL OR sg.shared IS NOT NULL)
                  AND (t.avg_rating IS NOT NULL OR s.score IS NOT NULL OR b.gross_amount IS NOT NULL
                       OR m.affinity IS NOT NULL OR sg.shared IS NOT NULL OR %(genre)s::text IS NOT NULL)
                  AND (%(genre)s::text IS NULL OR EXISTS (
                      SELECT FROM title_genre tg JOIN genre g USING (genre_id)
                      WHERE tg.title_id=t.title_id AND g.genre_name=ANY(%(genres)s::text[])))
                  AND NOT EXISTS (SELECT FROM watchlist_entry w WHERE w.user_id=%(user)s AND w.title_id=t.title_id)
                  AND NOT EXISTS (SELECT FROM review r WHERE r.user_id=%(user)s AND r.title_id=t.title_id)
                  AND NOT EXISTS (SELECT FROM recommendation_dismissal d WHERE d.user_id=%(user)s AND d.title_id=t.title_id)
                ORDER BY score DESC, t.name, t.title_id LIMIT 24
            )
            SELECT c.*, ranked.liked_genres, ranked.shared AS shared_genres, ranked.external_ratings, ranked.gross_amount,
                   ranked.gross_source, ranked.gross_retrieved_on
            FROM ranked JOIN catalog c USING (title_id)
            ORDER BY ranked.score DESC, ranked.name, ranked.title_id
        """, {"user":user_id,"genre":genre,"similar":similar,"audience":audience_weight,
              "genre_weight":genre_weight,"gross_weight":gross_weight,
              "genres":list(GENRE_ALIASES.get(genre, (genre,))) if genre else []}).fetchall()
    return jsonify(items=add_artwork(rows))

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
        title = connection.execute("""SELECT c.*,w.status AS watch_status,w.last_episode_id
            FROM catalog c LEFT JOIN watchlist_entry w ON w.title_id=c.title_id AND w.user_id=%s
            WHERE c.title_id=%s""",(g.user["user_id"] if g.user else None,title_id)).fetchone()
        if not title:
            return fail("Title not found.",404)
        episodes = connection.execute("SELECT * FROM episode WHERE title_id=%s ORDER BY season_no,episode_no",(title_id,)).fetchall()
        credits = connection.execute(
            "SELECT c.*,p.name FROM credit c JOIN person p USING(person_id) WHERE c.title_id=%s ORDER BY role_type,name",
            (title_id,),
        ).fetchall()
        box = connection.execute("SELECT * FROM box_office WHERE title_id=%s ORDER BY region,as_of_date DESC",(title_id,)).fetchall()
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
        episode=connection.execute("""
            UPDATE watchlist_entry w SET last_episode_id=(
                SELECT e.episode_id FROM episode e
                LEFT JOIN episode last ON last.episode_id=w.last_episode_id
                WHERE e.title_id=w.title_id AND (last.episode_id IS NULL OR
                    (e.season_no,e.episode_no)>(last.season_no,last.episode_no))
                ORDER BY e.season_no,e.episode_no LIMIT 1
            )
            WHERE w.title_id=%s AND w.user_id=%s AND w.status='Watching'
              AND w.last_episode_id IS NOT DISTINCT FROM %s
              AND EXISTS (SELECT FROM episode e LEFT JOIN episode last ON last.episode_id=w.last_episode_id
                          WHERE e.title_id=w.title_id AND (last.episode_id IS NULL OR
                              (e.season_no,e.episode_no)>(last.season_no,last.episode_no)))
            RETURNING last_episode_id
        """,(title_id,g.user["user_id"],integer(previous_id) if previous_id is not None else None)).fetchone()
        if not episode:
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
                "SELECT title_id,name,release_year FROM title ORDER BY name,title_id"
            ) if str(row["title_id"]) not in index and row["name"] not in index][:100]
        else:
            rows=connection.execute(queries[check]).fetchall()
    return jsonify(rows)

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
            fields=sql.SQL("*")
            if resource=="users":
                fields=sql.SQL("user_id,username,email,country,role,joined_at")
            rows=connection.execute(sql.SQL("SELECT {} FROM {} ORDER BY {}").format(fields,sql.Identifier(table),sql.Identifier(key))).fetchall()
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
    app.logger.error("PostgreSQL connection failed (%s)",type(error).__name__)
    return fail("Database unavailable. Check your PostgreSQL connection.",503)

@app.errorhandler(psycopg.DatabaseError)
def database_error(error):
    app.logger.error("Database operation failed (%s)", error.sqlstate)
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
