# ScreenShelf database files

Follow the root README.md for reproducible setup, PostgreSQL configuration, and administrator assignment.

- schema.sql creates tables, constraints, the review procedure, and the average-rating trigger.
- application.sql creates the catalog and review-history views used by the application.
- seed.sql inserts the starter catalog without replacing existing records.
- rename_schema.sql migrates the original matterdaddy schema to screenshelf.

The original data sources are preserved in seed.sql and the source links on title pages. Episode metadata for the added series comes from TVmaze under CC BY-SA. The Numbers supplies the regional box office totals for Spirited Away and Princess Mononoke. Reporting cutoffs are unknown for these rows, so as_of_date remains NULL and retrieved_on records the lookup date.
