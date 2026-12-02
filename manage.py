"""Reproducible database setup and explicit administrator assignment."""
import argparse
import getpass
import os
from pathlib import Path
from db import connect, psycopg
from psycopg import sql
from provider_identity import load_provider_identities

parser=argparse.ArgumentParser()
parser.add_argument("action",choices=["setup","upgrade","admin"])
parser.add_argument("--email",help="Existing registered account to promote")
args=parser.parse_args()
if not any(os.getenv(key) for key in ("DATABASE_URL", "PGPASSWORD", "PGPASSFILE")):
    os.environ["PGPASSWORD"]=getpass.getpass("PostgreSQL password: ")
root=Path(__file__).parent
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
