# ScreenShelf database files

The database directory contains schema and application DDL, not catalog data.
Generate the catalog in the external catalog project, initialize an empty
database with `python manage.py setup` (or `python manage.py schema_only`), then
load that project's `sql_out/load_all.sql` with `psql`.

- `schema.sql` creates the core tables, constraints, review procedure, and rating trigger.
- `application.sql` creates application tables, views, and change-log triggers.
- `catalog_integrity.sql` creates provider identity and live review-summary objects and normalizes genre names.
- `catalog_artwork.json` provides a legacy title-ID/name fallback for non-anime titles. Anime artwork must come from `poster_override`.
- `rename_schema.sql` migrates the original matterdaddy schema to screenshelf.
- `runtime_role.sql` creates and grants the optional restricted application role.

The generated catalog includes poster links in `poster_override`, matching the
catalog view defined by `application.sql`. The app reads anime posters from
that database table and does not fall back to `catalog_artwork.json` for anime.
