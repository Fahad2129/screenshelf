"""Reproducible database setup and explicit administrator assignment."""
import argparse
import hashlib
import getpass
import json
import os
from pathlib import Path
import random
import sys
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlparse
from db import connect, psycopg
from psycopg import sql
from provider_identity import load_provider_identities

parser=argparse.ArgumentParser()
parser.add_argument("action",choices=["setup","upgrade","admin","train_embeddings","eval_recommender"])
parser.add_argument("--email",help="Existing registered account to promote")
parser.add_argument("--k",type=int,default=50)
parser.add_argument("--no-synopsis",action="store_true")
parser.add_argument("--dry-run",action="store_true")
parser.add_argument("--yes",action="store_true")
args=parser.parse_args()
root=Path(__file__).parent

def target_database():
    database_url=os.getenv("DATABASE_URL")
    if database_url:
        parsed=urlparse(database_url)
        return parsed.hostname or "unknown", parsed.path.lstrip("/") or "unknown"
    return os.getenv("PGHOST","127.0.0.1"),os.getenv("PGDATABASE","screenshelf")

def load_training_catalog(connection):
    titles=connection.execute("""
        SELECT t.title_id,t.name,t.format::text AS format,t.is_anime,t.release_year,t.synopsis,
               t.status::text AS status,t.avg_rating,
               (SELECT count(*) FROM review r WHERE r.title_id=t.title_id) AS review_count
        FROM title t ORDER BY t.title_id
    """).fetchall()
    genres=connection.execute("""
        SELECT tg.title_id,g.genre_name FROM title_genre tg JOIN genre g USING (genre_id)
        ORDER BY tg.title_id,g.genre_name
    """).fetchall()
    credits=connection.execute("""
        SELECT title_id,person_id,role_type FROM credit ORDER BY title_id,credit_id
    """).fetchall()
    by_id={int(row["title_id"]):dict(row,genres=[],credits=[]) for row in titles}
    for row in genres:
        by_id[int(row["title_id"])]["genres"].append(row["genre_name"])
    for row in credits:
        by_id[int(row["title_id"])]["credits"].append(row)
    return list(by_id.values())

def require_model_tables(connection):
    required=("screenshelf.interaction_event","screenshelf.recommender_model_state",
              "screenshelf.title_neighbors","screenshelf.user_recommendations")
    missing=[name for name in required
             if not connection.execute("SELECT to_regclass(%s) AS relation",(name,)).fetchone()["relation"]]
    if missing:
        raise SystemExit("run python manage.py upgrade against this database")

def load_training_module():
    try:
        import recommender_training
        return recommender_training
    except ImportError as error:
        raise SystemExit(
            "Training dependencies are missing; install requirements-train.txt."
        ) from error

def run_training():
    if args.k < 1:
        raise SystemExit("--k must be at least 1")
    host,database=target_database()
    print("Training target: host={} database={}".format(host,database))
    if not args.yes and input("Continue training this database? [y/N] ").strip().lower() not in ("y","yes"):
        raise SystemExit("Training cancelled.")
    if not any(os.getenv(key) for key in ("DATABASE_URL","PGPASSWORD","PGPASSFILE")):
        os.environ["PGPASSWORD"]=getpass.getpass("PostgreSQL password: ")
    with connect() as connection:
        require_model_tables(connection)
        titles=load_training_catalog(connection)
        training=load_training_module()
        encoder=None
        if args.dry_run:
            with tempfile.TemporaryDirectory() as cache_dir:
                rows,stats=training.build_neighbors(
                    titles,k=args.k,no_synopsis=args.no_synopsis,encoder=encoder,
                    cache_dir=cache_dir,
                )
        else:
            rows,stats=training.build_neighbors(
                titles,k=args.k,no_synopsis=args.no_synopsis,encoder=encoder,
                cache_dir=root/".recommendation-cache",
            )
        params=dict(training.CONFIG,k=args.k,no_synopsis=args.no_synopsis)
        if not args.no_synopsis:
            params["synopsis_model"]=training.SYNOPSIS_MODEL
        if args.dry_run:
            print("Dry run; no database rows written.")
        else:
            stamp=datetime.now(timezone.utc)
            version="emb-{}-{}".format(
                stamp.strftime("%Y%m%dT%H%M%S%fZ"),
                hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()[:8],
            )
            training.replace_model_rows(
                connection,rows,version,params,len(titles),stamp,
            )
            stats["model_version"]=version
        print("title_count={title_count} metadata_vectors={metadata_vector_count} "
              "synopsis_vectors={synopsis_vector_count} neighbor_rows={neighbor_rows} "
              "elapsed_seconds={elapsed_seconds:.2f}".format(**stats))
        if not args.dry_run:
            print("model_version={}".format(stats["model_version"]))

def run_evaluation():
    if os.getenv("DATABASE_URL"):
        raise SystemExit("eval_recommender is local-only; unset DATABASE_URL first.")
    if os.getenv("PGDATABASE","screenshelf") != "screenshelf_verification":
        raise SystemExit("Set PGDATABASE=screenshelf_verification for local evaluation.")
    local_hosts={"127.0.0.1","localhost","::1"}
    if (os.getenv("PGHOST") or "127.0.0.1") not in local_hosts or (
        os.getenv("PGHOSTADDR") and os.getenv("PGHOSTADDR") not in local_hosts
    ):
        raise SystemExit("eval_recommender only connects to a local PostgreSQL server.")
    if not any(os.getenv(key) for key in ("PGPASSWORD","PGPASSFILE")):
        os.environ["PGPASSWORD"]=getpass.getpass("PostgreSQL password: ")
    training=load_training_module()
    from recommendation_model import SIGNALS_SQL
    with connect() as connection:
        require_model_tables(connection)
        titles=load_training_catalog(connection)
        meta_rows,_=training.build_neighbors(titles,k=50,no_synopsis=True,
                                             cache_dir=root/".recommendation-cache")
        full_rows,_=training.build_neighbors(titles,k=50,
                                             cache_dir=root/".recommendation-cache")
        neighbors_by_model=[]
        for rows in (meta_rows,full_rows):
            mapping={}
            for row in rows:
                mapping.setdefault(row["title_id"],[]).append(row)
            neighbors_by_model.append(mapping)
        signal_by_user={}
        user_ids=connection.execute("SELECT user_id FROM users WHERE role='Member'").fetchall()
        for user in user_ids:
            rows=connection.execute(
                SIGNALS_SQL,(user["user_id"],)*7
            ).fetchall()
            positives=[row for row in rows if float(row["strength"])>0]
            if len(positives)>=5:
                known={int(row["title_id"]) for row in rows if row["known"]}
                signal_by_user[int(user["user_id"])]=(positives,known)
        title_by_id={int(title["title_id"]):title for title in titles}
        excluded_genres={"adult","hentai","ecchi"}
        popularity=sorted(
            (title for title in titles if title["status"]!="Upcoming" and not
             excluded_genres.intersection(genre.casefold() for genre in title["genres"])),
            key=lambda title:(-(float(title.get("avg_rating") or 0)),
                              -int(title.get("review_count") or 0),int(title["title_id"])),
        )
        cases=[]
        if len(signal_by_user)>=20:
            for positives,known in signal_by_user.values():
                for hidden in positives:
                    seeds=[row for row in positives if int(row["title_id"])!=int(hidden["title_id"])]
                    hidden_id=int(hidden["title_id"])
                    cases.append((seeds,hidden_id,known-{hidden_id}))
        else:
            rng=random.Random(17)
            by_genre={}
            for title in titles:
                if title["status"]!="Upcoming":
                    for genre in title["genres"]:
                        by_genre.setdefault(genre,[]).append(int(title["title_id"]))
            genres=[genre for genre,ids in by_genre.items() if len(ids)>=5]
            if not genres:
                raise SystemExit("Evaluation requires a catalog genre shared by at least five titles.")
            for _ in range(200):
                genre=rng.choice(genres)
                chosen=rng.sample(by_genre[genre],5)
                hidden=chosen.pop(rng.randrange(5))
                cases.append(([{"title_id":title_id,"strength":1.0} for title_id in chosen],
                              hidden,set(chosen)))
        hits={"Popularity":0,"Metadata":0,"Metadata + synopsis":0}
        for seeds,hidden,excluded in cases:
            excluded=set(excluded)
            base=[int(title["title_id"]) for title in popularity
                  if int(title["title_id"]) not in excluded][:24]
            if hidden in base:
                hits["Popularity"]+=1
            for index,(mapping,label) in enumerate(zip(neighbors_by_model,
                                                       ("Metadata","Metadata + synopsis"))):
                scores={}
                for seed in seeds:
                    for neighbor in mapping.get(int(seed["title_id"]),()):
                        candidate=int(neighbor["neighbor_id"])
                        if candidate not in excluded and candidate in title_by_id:
                            scores[candidate]=scores.get(candidate,0)+float(seed.get("strength",1))*neighbor["score"]
                ranked=sorted(scores,key=lambda title_id:(
                    -scores[title_id],
                    -(float(title_by_id[title_id].get("avg_rating") or 0)),
                    -int(title_by_id[title_id].get("review_count") or 0),
                    title_id,
                ))[:24]
                if hidden in ranked:
                    hits[label]+=1
        print("Evaluation cases: {}".format(len(cases)))
        print("{:<24}{}".format("Model","Hit-rate@24"))
        for label,count in hits.items():
            rate=count/len(cases) if cases else 0
            print("{:<24}{:.3f}".format(label,rate))

if args.action=="train_embeddings":
    run_training()
    raise SystemExit(0)
if args.action=="eval_recommender":
    run_evaluation()
    raise SystemExit(0)
if not any(os.getenv(key) for key in ("DATABASE_URL", "PGPASSWORD", "PGPASSFILE")):
    os.environ["PGPASSWORD"]=getpass.getpass("PostgreSQL password: ")
if args.action=="setup" and not os.getenv("DATABASE_URL"):
    database=os.getenv("PGDATABASE","screenshelf")
    with psycopg.connect(host=os.getenv("PGHOST","127.0.0.1"),port=os.getenv("PGPORT","5432"),
                        user=os.getenv("PGUSER","postgres"),password=os.getenv("PGPASSWORD"),
                        dbname="postgres",autocommit=True) as connection:
        if not connection.execute("SELECT 1 FROM pg_database WHERE datname=%s",(database,)).fetchone():
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
with connect() as connection:
    if args.action=="admin":
        if not args.email:
            parser.error("--email is required")
        result=connection.execute("UPDATE users SET role='Admin' WHERE lower(email)=lower(%s)",(args.email,))
        if result.rowcount!=1:
            raise SystemExit("Register this account in the app first.")
        print("Administrator role assigned. Sign in to use the admin workspace.")
    else:
        exists=connection.execute("SELECT to_regclass('screenshelf.title') AS relation").fetchone()["relation"]
        if not exists:
            connection.execute((root/"database/schema.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/application.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_expansion.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_popular_titles.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_enrichment.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_crew.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_600.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_600_more.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_1700.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_3000.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_additional_movies.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_additional_series.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_additional_anime.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_additional_credits.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_additional_box_office.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_box_office_mojo.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_10000.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_20000.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_external_ratings.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_progress_episodes.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/seed_catalog_30000.sql").read_text(encoding="utf-8-sig"))
        connection.execute((root/"database/catalog_integrity.sql").read_text(encoding="utf-8-sig"))
        loaded, ambiguous = load_provider_identities(connection)
        print(f"Added {loaded} provider IDs. Skipped {ambiguous} ambiguous source IDs.")
        print("Schema, application views, and seed are ready.")
