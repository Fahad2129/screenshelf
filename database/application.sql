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
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
CREATE INDEX IF NOT EXISTS title_search_trgm ON screenshelf.title USING gin (lower(name) public.gin_trgm_ops);
CREATE INDEX IF NOT EXISTS title_home_new ON screenshelf.title(release_year DESC NULLS LAST,name,title_id);
CREATE INDEX IF NOT EXISTS title_home_top ON screenshelf.title(avg_rating DESC NULLS LAST,name,title_id);
CREATE INDEX IF NOT EXISTS title_home_anime ON screenshelf.title(avg_rating DESC NULLS LAST,name,title_id) WHERE is_anime;
CREATE TABLE IF NOT EXISTS screenshelf.title_alias (
    title_id bigint REFERENCES screenshelf.title ON DELETE CASCADE,
    alias text NOT NULL, PRIMARY KEY(title_id,alias)
);
CREATE TABLE IF NOT EXISTS screenshelf.poster_override (
    title_id bigint PRIMARY KEY REFERENCES screenshelf.title ON DELETE CASCADE,
    poster_url text NOT NULL, source_url text NOT NULL
);
CREATE OR REPLACE TRIGGER admin_change AFTER INSERT OR UPDATE OR DELETE ON screenshelf.poster_override
FOR EACH ROW EXECUTE FUNCTION screenshelf.record_admin_change('title_id');
-- Older databases may have an extra title.poster_url column, which changes
-- the expanded t.* projection. Recreate this derived view to avoid positional
-- column-renaming failures during upgrades.
DROP VIEW IF EXISTS screenshelf.catalog;
DO $$
DECLARE
    poster_expression text;
BEGIN
    poster_expression := CASE
        WHEN EXISTS (
            SELECT FROM information_schema.columns
            WHERE table_schema='screenshelf' AND table_name='title' AND column_name='poster_url'
        ) THEN 'COALESCE(p.poster_url, t.poster_url)'
        ELSE 'p.poster_url'
    END;
    EXECUTE format($view$
        CREATE VIEW screenshelf.catalog AS
        SELECT t.title_id, t.name, t.format, t.is_anime, t.release_year, t.synopsis,
            t.runtime_min, t.age_rating, t.status, t.avg_rating,
            ARRAY(SELECT g.genre_name FROM screenshelf.genre g
                  JOIN screenshelf.title_genre tg USING (genre_id)
                  WHERE tg.title_id=t.title_id ORDER BY g.genre_name) AS genres,
            (SELECT count(*) FROM screenshelf.episode e WHERE e.title_id=t.title_id) AS episode_count,
            (SELECT count(*) FROM screenshelf.review r WHERE r.title_id=t.title_id) AS review_count,
            %s AS poster_url, p.source_url AS poster_source
        FROM screenshelf.title t
        LEFT JOIN screenshelf.poster_override p USING(title_id)
    $view$, poster_expression);
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        GRANT SELECT ON screenshelf.catalog TO screenshelf_runtime;
    END IF;
END;
$$;
CREATE OR REPLACE VIEW screenshelf.review_history AS
SELECT r.*, t.name AS title_name, u.username
FROM screenshelf.review r
JOIN screenshelf.title t USING (title_id)
JOIN screenshelf.users u USING (user_id);

CREATE TABLE IF NOT EXISTS screenshelf.interaction_event (
    id bigserial PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES screenshelf.users ON DELETE CASCADE,
    title_id bigint NOT NULL REFERENCES screenshelf.title ON DELETE CASCADE,
    event_type text NOT NULL CHECK (event_type IN
        ('watchlist_change', 'review_change', 'title_open', 'impression')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS interaction_event_user_id_idx
    ON screenshelf.interaction_event (user_id, id);
CREATE INDEX IF NOT EXISTS interaction_event_user_title_type_idx
    ON screenshelf.interaction_event (user_id, title_id, event_type);

CREATE OR REPLACE FUNCTION screenshelf.record_watchlist_interaction() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        INSERT INTO screenshelf.interaction_event (user_id, title_id, event_type)
        SELECT OLD.user_id, OLD.title_id, 'watchlist_change'
        WHERE EXISTS (SELECT FROM screenshelf.users WHERE user_id=OLD.user_id)
          AND EXISTS (SELECT FROM screenshelf.title WHERE title_id=OLD.title_id);
    ELSE
        INSERT INTO screenshelf.interaction_event (user_id, title_id, event_type)
        VALUES (NEW.user_id, NEW.title_id, 'watchlist_change');
    END IF;
    RETURN NULL;
END;
$$;
CREATE OR REPLACE FUNCTION screenshelf.record_review_interaction() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        INSERT INTO screenshelf.interaction_event (user_id, title_id, event_type)
        SELECT OLD.user_id, OLD.title_id, 'review_change'
        WHERE EXISTS (SELECT FROM screenshelf.users WHERE user_id=OLD.user_id)
          AND EXISTS (SELECT FROM screenshelf.title WHERE title_id=OLD.title_id);
    ELSE
        INSERT INTO screenshelf.interaction_event (user_id, title_id, event_type)
        VALUES (NEW.user_id, NEW.title_id, 'review_change');
    END IF;
    RETURN NULL;
END;
$$;
DROP TRIGGER IF EXISTS watchlist_interaction_event ON screenshelf.watchlist_entry;
CREATE TRIGGER watchlist_interaction_event
AFTER INSERT OR UPDATE OR DELETE ON screenshelf.watchlist_entry
FOR EACH ROW EXECUTE FUNCTION screenshelf.record_watchlist_interaction();
DROP TRIGGER IF EXISTS review_interaction_event ON screenshelf.review;
CREATE TRIGGER review_interaction_event
AFTER INSERT OR UPDATE OR DELETE ON screenshelf.review
FOR EACH ROW EXECUTE FUNCTION screenshelf.record_review_interaction();

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM screenshelf.interaction_event) THEN
        INSERT INTO screenshelf.interaction_event (user_id, title_id, event_type)
        SELECT user_id, title_id, 'watchlist_change' FROM screenshelf.watchlist_entry
        UNION ALL
        SELECT user_id, title_id, 'review_change' FROM screenshelf.review;
    END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS screenshelf.recommender_model_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    model_version text NOT NULL,
    trained_at timestamptz NOT NULL,
    params jsonb NOT NULL,
    title_count integer NOT NULL CHECK (title_count >= 0)
);
CREATE TABLE IF NOT EXISTS screenshelf.title_neighbors (
    model_version text NOT NULL,
    title_id bigint NOT NULL REFERENCES screenshelf.title ON DELETE CASCADE,
    neighbor_id bigint NOT NULL REFERENCES screenshelf.title ON DELETE CASCADE,
    rank smallint NOT NULL CHECK (rank > 0),
    score real NOT NULL CHECK (score BETWEEN 0 AND 1),
    PRIMARY KEY (model_version, title_id, neighbor_id),
    CHECK (title_id <> neighbor_id)
);
CREATE INDEX IF NOT EXISTS title_neighbors_model_title_rank_idx
    ON screenshelf.title_neighbors (model_version, title_id, rank);
CREATE TABLE IF NOT EXISTS screenshelf.user_recommendations (
    user_id bigint PRIMARY KEY REFERENCES screenshelf.users ON DELETE CASCADE,
    payload jsonb NOT NULL,
    based_on_event_id bigint NOT NULL DEFAULT 0,
    model_version text NOT NULL,
    computed_at timestamptz NOT NULL
);

DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        GRANT SELECT, INSERT ON screenshelf.interaction_event TO screenshelf_runtime;
        GRANT USAGE ON SEQUENCE screenshelf.interaction_event_id_seq TO screenshelf_runtime;
        GRANT EXECUTE ON FUNCTION screenshelf.record_watchlist_interaction()
            TO screenshelf_runtime;
        GRANT EXECUTE ON FUNCTION screenshelf.record_review_interaction()
            TO screenshelf_runtime;
        GRANT SELECT ON screenshelf.recommender_model_state, screenshelf.title_neighbors
            TO screenshelf_runtime;
        GRANT SELECT, INSERT, UPDATE ON screenshelf.user_recommendations TO screenshelf_runtime;
        REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER
            ON screenshelf.recommender_model_state, screenshelf.title_neighbors
            FROM screenshelf_runtime;
    END IF;
END;
$$;
COMMIT;
