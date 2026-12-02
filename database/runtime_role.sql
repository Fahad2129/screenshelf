-- Run as the schema owner with CREATEROLE after setup.
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        CREATE ROLE screenshelf_runtime NOLOGIN;
    END IF;
END;
$$;

GRANT USAGE ON SCHEMA screenshelf TO screenshelf_runtime;
GRANT SELECT ON screenshelf.catalog, screenshelf.review_history TO screenshelf_runtime;
GRANT SELECT ON screenshelf.title_review_summary, screenshelf.title_provider_identity TO screenshelf_runtime;
GRANT SELECT ON screenshelf.admin_audit TO screenshelf_runtime;
GRANT SELECT ON screenshelf.external_rating TO screenshelf_runtime;
GRANT SELECT, INSERT, DELETE ON screenshelf.recommendation_dismissal TO screenshelf_runtime;
GRANT SELECT, INSERT, UPDATE ON screenshelf.catalog_issue TO screenshelf_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON screenshelf.auth_throttle TO screenshelf_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    screenshelf.title, screenshelf.episode, screenshelf.genre, screenshelf.title_genre,
    screenshelf.person, screenshelf.credit, screenshelf.box_office,
    screenshelf.review, screenshelf.watchlist_entry TO screenshelf_runtime;
GRANT SELECT, DELETE ON screenshelf.users TO screenshelf_runtime;
GRANT INSERT (username,email,password_hash), UPDATE (username,email,country) ON
    screenshelf.users TO screenshelf_runtime;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA screenshelf TO screenshelf_runtime;
GRANT EXECUTE ON PROCEDURE screenshelf.add_review(bigint,bigint,integer,text) TO screenshelf_runtime;
GRANT EXECUTE ON PROCEDURE screenshelf.advance_watch_progress(bigint,bigint,bigint) TO screenshelf_runtime;
COMMIT;
