BEGIN;
CREATE TABLE IF NOT EXISTS screenshelf.recommendation_dismissal (
    user_id bigint REFERENCES screenshelf.users ON DELETE CASCADE,
    title_id bigint REFERENCES screenshelf.title ON DELETE CASCADE,
    PRIMARY KEY (user_id, title_id)
);
CREATE TABLE IF NOT EXISTS screenshelf.catalog_issue (
    issue_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title_id bigint NOT NULL REFERENCES screenshelf.title ON DELETE CASCADE,
    user_id bigint REFERENCES screenshelf.users ON DELETE SET NULL,
    kind text NOT NULL CHECK (kind IN ('Poster', 'Duplicate', 'Rating', 'Episodes', 'Other')),
    description text NOT NULL CHECK (length(btrim(description)) BETWEEN 1 AND 500),
    reported_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz,
    UNIQUE (user_id, title_id, kind)
);
CREATE TABLE IF NOT EXISTS screenshelf.external_rating (
    title_id bigint REFERENCES screenshelf.title ON DELETE CASCADE,
    provider text CHECK (btrim(provider) <> ''),
    score numeric(4,2) NOT NULL CHECK (score BETWEEN 0 AND 10),
    vote_count integer CHECK (vote_count > 0),
    source_url text NOT NULL CHECK (source_url LIKE 'https://%'),
    retrieved_on date NOT NULL,
    PRIMARY KEY (title_id, provider),
    UNIQUE (provider, source_url)
);
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        GRANT SELECT ON screenshelf.external_rating TO screenshelf_runtime;
        GRANT SELECT, INSERT, DELETE ON screenshelf.recommendation_dismissal TO screenshelf_runtime;
        GRANT SELECT, INSERT, UPDATE ON screenshelf.catalog_issue TO screenshelf_runtime;
        GRANT USAGE ON SEQUENCE screenshelf.catalog_issue_issue_id_seq TO screenshelf_runtime;
    END IF;
END;
$$;

-- Remove excluded titles from installations seeded before the catalog cleanup.
DELETE FROM screenshelf.title AS t
USING screenshelf.title_genre AS tg, screenshelf.genre AS g
WHERE t.title_id = tg.title_id
  AND tg.genre_id = g.genre_id
  AND lower(btrim(g.genre_name)) IN ('adult', 'hentai', 'ecchi');
DELETE FROM screenshelf.genre WHERE lower(btrim(genre_name)) IN ('adult', 'hentai', 'ecchi');

CREATE TABLE IF NOT EXISTS screenshelf.auth_throttle (
    bucket text PRIMARY KEY,
    attempts integer NOT NULL CHECK (attempts > 0),
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS auth_throttle_expiry_idx ON screenshelf.auth_throttle (expires_at);
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON screenshelf.auth_throttle TO screenshelf_runtime;
    END IF;
END;
$$;
CREATE INDEX IF NOT EXISTS catalog_title_name_idx ON screenshelf.title (name, title_id);
CREATE INDEX IF NOT EXISTS credit_person_title_idx ON screenshelf.credit (person_id, title_id);
CREATE INDEX IF NOT EXISTS title_release_year_idx ON screenshelf.title (release_year);
CREATE INDEX IF NOT EXISTS title_runtime_idx ON screenshelf.title (runtime_min);
CREATE INDEX IF NOT EXISTS box_office_market_idx ON screenshelf.box_office (region, currency, title_id);
ALTER TABLE screenshelf.watchlist_entry ADD COLUMN IF NOT EXISTS updated_at timestamptz;
ALTER TABLE screenshelf.watchlist_entry ALTER COLUMN updated_at SET DEFAULT now();
CREATE OR REPLACE FUNCTION screenshelf.stamp_watchlist_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;
CREATE OR REPLACE TRIGGER watchlist_stamp_update
BEFORE UPDATE OF status, last_episode_id ON screenshelf.watchlist_entry
FOR EACH ROW EXECUTE FUNCTION screenshelf.stamp_watchlist_update();

CREATE TABLE IF NOT EXISTS screenshelf.admin_audit (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id bigint NOT NULL,
    resource text NOT NULL,
    record_key jsonb NOT NULL,
    action text NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE')),
    changed_fields text[] NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        GRANT SELECT ON screenshelf.admin_audit TO screenshelf_runtime;
    END IF;
END;
$$;
CREATE OR REPLACE FUNCTION screenshelf.record_admin_change() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE
    actor text := nullif(current_setting('screenshelf.admin_id', true), '');
    before_row jsonb := COALESCE(to_jsonb(OLD), '{}'::jsonb);
    after_row jsonb := COALESCE(to_jsonb(NEW), '{}'::jsonb);
    payload jsonb;
    fields text[];
BEGIN
    IF actor IS NULL OR before_row = after_row THEN RETURN NULL; END IF;
    payload := CASE WHEN TG_OP = 'DELETE' THEN before_row ELSE after_row END;
    SELECT ARRAY(
        SELECT key FROM jsonb_object_keys(before_row || after_row) AS keys(key)
        WHERE before_row->key IS DISTINCT FROM after_row->key AND key <> 'password_hash'
        ORDER BY key
    ) INTO fields;
    INSERT INTO screenshelf.admin_audit (actor_id, resource, record_key, action, changed_fields)
    VALUES (actor::bigint, TG_TABLE_NAME,
        CASE WHEN TG_NARGS = 2 THEN jsonb_build_object(TG_ARGV[0], payload->TG_ARGV[0], TG_ARGV[1], payload->TG_ARGV[1])
        ELSE jsonb_build_object(TG_ARGV[0], payload->TG_ARGV[0]) END,
        TG_OP, fields);
    RETURN NULL;
END;
$$;
DO $$
DECLARE
    target record;
BEGIN
    FOR target IN SELECT * FROM (VALUES
        ('title', 'title_id'), ('episode', 'episode_id'), ('genre', 'genre_id'),
        ('person', 'person_id'), ('credit', 'credit_id'), ('box_office', 'box_office_id'),
        ('users', 'user_id'), ('review', 'review_id')
    ) AS targets(table_name, key_name)
    LOOP
        EXECUTE format('CREATE OR REPLACE TRIGGER admin_change AFTER INSERT OR UPDATE OR DELETE ON screenshelf.%I
            FOR EACH ROW EXECUTE FUNCTION screenshelf.record_admin_change(%L)', target.table_name, target.key_name);
    END LOOP;
END;
$$;
CREATE OR REPLACE TRIGGER admin_change AFTER INSERT OR DELETE ON screenshelf.title_genre
FOR EACH ROW EXECUTE FUNCTION screenshelf.record_admin_change('title_id', 'genre_id');
CREATE OR REPLACE VIEW screenshelf.catalog AS
SELECT t.*,
    ARRAY(SELECT g.genre_name FROM screenshelf.genre g
          JOIN screenshelf.title_genre tg USING (genre_id)
          WHERE tg.title_id=t.title_id ORDER BY g.genre_name) AS genres,
    (SELECT count(*) FROM screenshelf.episode e WHERE e.title_id=t.title_id) AS episode_count,
    (SELECT count(*) FROM screenshelf.review r WHERE r.title_id=t.title_id) AS review_count
FROM screenshelf.title t;
CREATE OR REPLACE VIEW screenshelf.review_history AS
SELECT r.*, t.name AS title_name, u.username
FROM screenshelf.review r
JOIN screenshelf.title t USING (title_id)
JOIN screenshelf.users u USING (user_id);
COMMIT;
