"""ScreenShelf local application. Run python app.py or python manage.py --help."""
import getpass
import os
import secrets
from datetime import timedelta
from functools import wraps
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request, session, g
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import HTTPException
from db import connect, catalog, psycopg

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SCREENSHELF_SECRET") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SCREENSHELF_SECURE_COOKIES") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8), MAX_CONTENT_LENGTH=65536,
    TEMPLATES_AUTO_RELOAD=True,
)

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
    session.setdefault("csrf", secrets.token_hex(24))
    g.user = None
    if session.get("user_id"):
        with connect() as connection:
            g.user = connection.execute(
                "SELECT user_id,username,email,country,role FROM users WHERE user_id=%s",
                (session["user_id"],),
            ).fetchone()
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
    return jsonify(user=g.user, csrf=session["csrf"])

@app.post("/api/register")
def register():
    form = data()
    username = text_value(form.get("username"), 40, True)
    email = text_value(form.get("email"), 254, True).lower()
    password = form.get("password", "")
    if "@" not in email or not isinstance(password, str) or not 8 <= len(password) <= 128:
        return fail("Use a valid email and a password of 8–128 characters.")
    with connect() as connection:
        user = connection.execute(
            "INSERT INTO users(username,email,password_hash) VALUES (%s,%s,%s) RETURNING user_id",
            (username, email, generate_password_hash(password)),
        ).fetchone()
    session.clear()
    session.update(user_id=user["user_id"], csrf=secrets.token_hex(24))
    session.permanent = True
    return jsonify(ok=True), 201

@app.post("/api/login")
def login():
    form = data()
    email = text_value(form.get("email"), 254, True)
    password = form.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        return fail("Enter your password.")
    with connect() as connection:
        user = connection.execute("SELECT * FROM users WHERE lower(email)=lower(%s)", (email,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return fail("Email or password is incorrect.", 401)
    session.clear()
    session.update(user_id=user["user_id"], csrf=secrets.token_hex(24))
    session.permanent = True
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

@app.get("/api/catalog")
def browse_catalog():
    user_id = g.user["user_id"] if g.user else None
    watchlist_only = request.args.get("watchlist") == "1"
    if watchlist_only and user_id is None:
        return fail("Sign in to view your watchlist.", 401)
    category = request.args.get("category", "all")
    categories = {"all": "TRUE", "movies": "t.format='Movie' AND NOT t.is_anime",
                  "series": "t.format='Series' AND NOT t.is_anime", "anime": "t.is_anime"}
    orders = {"name": "name, title_id", "new": "release_year DESC NULLS LAST, name, title_id",
              "rating": "avg_rating DESC NULLS LAST, name, title_id"}
    order = orders.get(request.args.get("sort"), orders["name"])
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    person_id = request.args.get("person", type=int)
    genre = request.args.get("genre") or None
    status = request.args.get("status") if watchlist_only else None
    if status not in ("Plan to Watch", "Watching", "Completed", "Dropped"):
        status = None
    term = request.args.get("q", "").strip()[:150].replace("!", "!!").replace("%", "!%").replace("_", "!_")
    pattern = "%" + term + "%"
    with connect() as connection:
        if request.args.get("shelves") == "1" and not watchlist_only and not term and person_id is None and genre is None:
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
                SELECT t.title_id,t.name,t.release_year,t.avg_rating,w.status AS watch_status,w.last_episode_id
                FROM title t
                LEFT JOIN watchlist_entry w ON w.title_id=t.title_id AND w.user_id=%(user)s
                WHERE ({categories.get(category, "TRUE")})
                  AND (NOT %(watchlist)s OR w.user_id IS NOT NULL)
                  AND (%(status)s::text IS NULL OR w.status::text=%(status)s)
                  AND (%(person)s::bigint IS NULL OR EXISTS (
                      SELECT FROM credit WHERE title_id=t.title_id AND person_id=%(person)s))
                  AND (%(genre)s::text IS NULL OR EXISTS (
                      SELECT FROM title_genre tg JOIN genre g USING (genre_id)
                      WHERE tg.title_id=t.title_id AND g.genre_name=%(genre)s))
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
                SELECT catalog.*,p.watch_status,p.last_episode_id
                FROM catalog WHERE catalog.title_id=p.title_id
            ) c
        """, {"user": user_id, "watchlist": watchlist_only, "person": person_id, "status": status, "genre": genre,
              "empty": not term, "pattern": pattern, "offset": (page - 1) * 30}).fetchone()
        dashboard = connection.execute("""
            SELECT status, count(*) AS total FROM watchlist_entry
            WHERE user_id=%s GROUP BY status ORDER BY status
        """, (user_id,)).fetchall() if user_id is not None else []
    return jsonify(**result, shelves=shelves, dashboard=dashboard, page=page, page_size=30)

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
    return jsonify(title=title,episodes=episodes,credits=credits,box_office=box,reviews=reviews)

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
            connection.execute("""
                INSERT INTO watchlist_entry(user_id,title_id,status,last_episode_id) VALUES (%s,%s,%s,%s)
                ON CONFLICT(user_id,title_id) DO UPDATE
                SET status=excluded.status,last_episode_id=excluded.last_episode_id
            """,(g.user["user_id"],title_id,status,episode_id))
    return jsonify(ok=True)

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
        connection.execute("DELETE FROM title_genre WHERE title_id=%s",(title_id,))
        for genre_id in genre_ids:
            connection.execute("INSERT INTO title_genre(title_id,genre_id) VALUES (%s,%s)",(title_id,genre_id))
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
