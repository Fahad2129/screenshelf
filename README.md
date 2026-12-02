# ScreenShelf setup

Requires Python 3.12, PostgreSQL 15+ (tested on 18), and a running local PostgreSQL server.

## Install and run

From PowerShell in the project directory:

    python -m pip install -r requirements.txt
    python manage.py setup
    python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    python -m pip install -r requirements-train.txt
    python manage.py upgrade
    python manage.py train_embeddings
    python app.py

`setup` creates and seeds a new local database. For an existing installation, run
`python manage.py upgrade`, then train the recommender, then start the app. Enter
the PostgreSQL password when prompted. The app opens at http://127.0.0.1:5050/.
Until the first training run, recommendations fall back to popular catalog titles.

PGHOST, PGPORT, PGUSER, and PGDATABASE override connection defaults. PGPASSWORD or PGPASSFILE supply credentials without a prompt. SCREENSHELF_PORT overrides port 5050. SCREENSHELF_SECRET can provide a persistent signing secret. Keep credentials outside source files and archives.

## Offline recommendations

The running app installs only `requirements.txt`; the offline training dependencies
are separate. Install the CPU-only PyTorch wheel first, then the training package
set:

    python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    python -m pip install -r requirements-train.txt

Run `python manage.py upgrade` before `python manage.py train_embeddings`. Training
uses the local catalog by default. The command prints the target host and database
and requires confirmation before it reads or changes data. Use the schema-owner
database account for training; the app's runtime role can read model neighbors but
cannot replace them.

On Windows, if a sentence-transformers dependency has no compatible wheel for the
installed Python, create a Python 3.12 virtual environment and install there. Do
not install `requirements-train.txt` on Vercel or Render; their build and runtime
commands install only `requirements.txt`.

For example:

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    python -m pip install -r requirements-train.txt

To deliberately train against a hosted database, install the training dependencies
locally and set the connection string only in that PowerShell session. Confirm the
displayed host before proceeding, then remove the variable:

    $env:DATABASE_URL = 'postgresql://...'
    python manage.py upgrade
    python manage.py train_embeddings
    Remove-Item Env:DATABASE_URL

The model is stored as title-to-title neighbors in PostgreSQL. Serving uses plain
SQL and Python; member recommendation results are cached for up to 24 hours and
refreshed after relevant activity. See [docs/recommendations.md](docs/recommendations.md).

## Hosted deployment

### Vercel Hobby and Neon

Import the private GitHub repository into your personal Vercel Hobby workspace. Keep the Flask framework preset, the repository root, and `main` as the production branch. Use the build command in `vercel.json`.

Set `DATABASE_URL` to your direct Neon PostgreSQL connection string, `SCREENSHELF_SECRET` to a random persistent signing secret, and `SCREENSHELF_SECURE_COOKIES` to `1` in Vercel's Production environment. The production build initializes or upgrades the database. It also copies Flask's static files into Vercel's public directory while preserving their URLs. Preview builds do not seed the production database. To use the full app in previews, configure a separate, initialized Neon branch and dedicated Preview secrets.

Share the production `vercel.app` URL with your team. Pushes to `main` redeploy the production app.

[Flask on Vercel](https://vercel.com/docs/frameworks/backend/flask) · [Neon Free](https://neon.com/pricing)

### Render and Neon

ScreenShelf can run on a free Render web service with a free Neon PostgreSQL database.

Create a Neon Free project using PostgreSQL 17 and copy the direct connection string from its Connect dialog. In Render, create a Blueprint from the private GitHub repository, select `main`, and enter the Neon connection string when Render prompts for `DATABASE_URL`. Keep the connection string with its SSL parameters in Render only. The Blueprint provisions a Free web service and generates a persistent signing secret.

The first build initializes the hosted catalog. Later pushes to `main` run the database upgrade and deploy automatically to the same Render URL. Share that HTTPS URL with teammates. They can register their own accounts on the hosted app. Render spins down free services after 15 minutes of inactivity, so the first visit after a break can take about a minute.

For a manual deployment, use these settings:

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --bind 0.0.0.0:$PORT app:app`
- Environment: set `DATABASE_URL` to the hosted database connection string, `SCREENSHELF_SECRET` to a random persistent secret, and `SCREENSHELF_SECURE_COOKIES` to `1` for HTTPS.
- Initialize the hosted database once with `python manage.py setup` in a shell configured with the same `DATABASE_URL`. Use `python manage.py upgrade` when applying later catalog or database changes.

Keep credentials in the host's environment settings. The seed loads the public catalog into the hosted database. Local accounts, reviews, and watchlists stay in the local database unless separately migrated.

[Render Free](https://render.com/docs/free) · [Neon Free](https://neon.com/pricing) · [Connecting a private GitHub repository](https://render.com/docs/git-provider)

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

Discover also offers shareable genre, year, runtime, and box office filters. Signed-in users can resume titles from Continue watching. Film details can be added to a two-film comparison, and the Reviews tab shows the rating distribution. Box Office ranks sourced figures by market and gross type. Admin Change history lists the latest 100 recorded administrative changes.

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
11. database/seed_catalog_3000.sql (safe to repeat).
12. database/seed_additional_movies.sql (safe to repeat).
13. database/seed_additional_series.sql (safe to repeat).
14. database/seed_additional_anime.sql (safe to repeat).
15. database/seed_additional_credits.sql (safe to repeat).
16. database/seed_additional_box_office.sql (safe to repeat).
17. database/seed_box_office_mojo.sql (safe to repeat).

For the original matterdaddy installation, database/rename_schema.sql renames its schema and repairs the trigger search path. Rename the database separately in pgAdmin, then run application.sql and seed.sql.

## Integration tests

Use a disposable database, because the integration suite creates and removes its own fixture records:

    $env:PGDATABASE='screenshelf_verification'
    $env:PGHOST='127.0.0.1'
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    python manage.py setup
    python tests/test_journeys.py

Set PGPASSWORD in your current terminal before running the tests, or use a PostgreSQL password file. Clear PGDATABASE afterwards to return to the normal catalog.

## Documentation

docs/report.md contains the report draft and remaining course requirements.
docs/schema.md contains the updated Crow's Foot ERD and relational schema.
docs/queries.md explains SQL by screen.
docs/demo.md gives the 2–3-minute demonstration script.

Poster files load directly from their online sources and require internet access. Portrait posters keep their original proportions inside a fixed 2:3 frame. A title placeholder appears if a source is unavailable.
