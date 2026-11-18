# ScreenShelf setup

Requires Python 3.11+, PostgreSQL 15+ (tested on 18), and a running local PostgreSQL server.

## Install and run

From the project directory:

    python -m pip install -r requirements.txt
    python manage.py setup
    python app.py

Enter the PostgreSQL password when prompted. The app opens at http://127.0.0.1:5050/.
Existing installations can run python manage.py upgrade to add the application views and missing seed rows.

PGHOST, PGPORT, PGUSER, and PGDATABASE override connection defaults. PGPASSWORD or PGPASSFILE supply credentials without a prompt. SCREENSHELF_PORT overrides port 5050. SCREENSHELF_SECRET can provide a persistent signing secret. Keep credentials outside source files and archives.

## Hosted deployment

ScreenShelf needs a Python web service and PostgreSQL. For Render, connect your private repository to a Python web service and provision PostgreSQL 15 or newer with a dedicated database.

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --bind 0.0.0.0:$PORT app:app`
- Environment: set `DATABASE_URL` to the hosted database connection string, `SCREENSHELF_SECRET` to a random persistent secret, and `SCREENSHELF_SECURE_COOKIES` to `1` for HTTPS.
- Initialize the hosted database once with `python manage.py setup` in a shell configured with the same `DATABASE_URL`. Use `python manage.py upgrade` when applying later catalog or database changes.

Keep credentials in the host's environment settings. The seed loads the public catalog into the hosted database. Local accounts, reviews, and watchlists stay in the local database unless separately migrated.

[Render Flask setup](https://render.com/docs/deploy-flask) · [Connecting a private GitHub repository](https://render.com/docs/git-provider)

## Administrator setup

For separate PostgreSQL credentials, run `database/runtime_role.sql` after setup as
an owner with `CREATEROLE`. Grant `screenshelf_runtime` to a dedicated PostgreSQL
login that owns no application objects. Set the app's `DATABASE_URL` to that login.
Use the schema owner's connection for setup, upgrades, and `manage.py admin`.

Register your personal account through the app. Then run:

    python manage.py admin --email your-registered-email@example.com

Enter your PostgreSQL password. Reload the app and sign in. The Admin navigation item appears.

The command assigns an administrator role to an existing account. New public registrations are always members. There are no bundled passwords or default administrator accounts.

## Screens

Discover provides search, type filters, sort, title details, and source links. My watchlist stores status and episode progress in PostgreSQL. My reviews lists personal reviews. Your account button opens profile editing and sign-out. Admin maintains catalog data, genres, people, credits, episodes, box office records, member details, and review moderation.

Old browser-local Saved titles are not automatically linked to an account. Add the desired titles to your account's watchlist.

## SQL-only setup

Create a database called screenshelf, then run these files in order through pgAdmin's Query Tool:

1. database/schema.sql (once for a new database).
2. database/application.sql (safe to repeat).
3. database/seed.sql (safe to repeat).
4. database/seed_expansion.sql (safe to repeat).
5. database/seed_popular_titles.sql (safe to repeat).
6. database/seed_enrichment.sql (safe to repeat).
7. database/seed_crew.sql (safe to repeat).
8. database/seed_catalog_600.sql (safe to repeat).
9. database/seed_catalog_600_more.sql (safe to repeat).
10. database/seed_catalog_1700.sql (safe to repeat).

For the original matterdaddy installation, database/rename_schema.sql renames its schema and repairs the trigger search path. Rename the database separately in pgAdmin, then run application.sql and seed.sql.

## Integration tests

Use a disposable database, because the integration suite creates and removes its own fixture records:

    $env:PGDATABASE='screenshelf_verification'
    python manage.py setup
    python tests/test_journeys.py

Set PGPASSWORD in your current terminal before running the tests, or use a PostgreSQL password file. Clear PGDATABASE afterwards to return to the normal catalog.

## Documentation

docs/report.md contains the report draft and remaining course requirements.
docs/schema.md contains the updated Crow's Foot ERD and relational schema.
docs/queries.md explains SQL by screen.
docs/demo.md gives the 2–3-minute demonstration script.

Poster files load directly from their online sources and require internet access. Portrait posters keep their original proportions inside a fixed 2:3 frame. A title placeholder appears if a source is unavailable.
