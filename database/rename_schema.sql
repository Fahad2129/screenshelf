-- Run once in a database initialized with the original schema.
BEGIN;

ALTER SCHEMA matterdaddy RENAME TO screenshelf;
ALTER FUNCTION screenshelf.refresh_title_rating()
    SET search_path = pg_catalog, screenshelf;

COMMIT;
