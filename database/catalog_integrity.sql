BEGIN;
SET LOCAL search_path = screenshelf, pg_catalog;

CREATE INDEX IF NOT EXISTS title_genre_genre_title_idx ON title_genre (genre_id, title_id);

CREATE OR REPLACE PROCEDURE screenshelf.advance_watch_progress(
    IN p_user_id bigint, IN p_title_id bigint, IN p_previous_episode_id bigint,
    OUT last_episode_id bigint
)
LANGUAGE plpgsql
SET search_path = pg_catalog, screenshelf
AS $$
DECLARE
    watched watchlist_entry%ROWTYPE;
BEGIN
    SELECT * INTO watched
    FROM watchlist_entry
    WHERE user_id = p_user_id AND title_id = p_title_id
    FOR UPDATE;

    IF NOT FOUND OR watched.status <> 'Watching' OR
       watched.last_episode_id IS DISTINCT FROM p_previous_episode_id THEN
        RETURN;
    END IF;

    SELECT e.episode_id INTO last_episode_id
    FROM episode e
    LEFT JOIN episode previous ON previous.episode_id = watched.last_episode_id
    WHERE e.title_id = p_title_id
      AND (previous.episode_id IS NULL OR
           (e.season_no, e.episode_no) > (previous.season_no, previous.episode_no))
    ORDER BY e.season_no, e.episode_no
    LIMIT 1;

    IF last_episode_id IS NOT NULL THEN
        UPDATE watchlist_entry SET last_episode_id = advance_watch_progress.last_episode_id
        WHERE entry_id = watched.entry_id;
    END IF;
END;
$$;

CREATE OR REPLACE VIEW screenshelf.title_review_summary AS
SELECT t.title_id, round(avg(r.rating), 2)::numeric(4,2) AS avg_rating,
       count(r.review_id) AS review_count
FROM screenshelf.title t
LEFT JOIN screenshelf.review r USING (title_id)
GROUP BY t.title_id;

CREATE TABLE IF NOT EXISTS screenshelf.title_provider_identity (
    provider text NOT NULL CHECK (provider IN ('IMDb', 'TMDB Movie', 'TMDB TV', 'TVmaze', 'MyAnimeList', 'AniList', 'Kitsu')),
    provider_title_id text NOT NULL CHECK (provider_title_id ~ '^(tt)?[0-9]+$'),
    title_id bigint NOT NULL REFERENCES screenshelf.title ON DELETE CASCADE,
    PRIMARY KEY (provider, provider_title_id),
    UNIQUE (title_id, provider)
);

-- Merge known spelling variants after the snapshot seeds have run.
INSERT INTO genre (genre_name) VALUES ('Science Fiction'), ('Sport') ON CONFLICT DO NOTHING;
WITH aliases(alias, canonical) AS (
    VALUES ('Sci-Fi', 'Science Fiction'), ('Science-Fiction', 'Science Fiction'), ('Sports', 'Sport')
)
INSERT INTO title_genre (title_id, genre_id)
SELECT tg.title_id, canonical.genre_id
FROM title_genre tg JOIN genre old USING (genre_id)
JOIN aliases a ON lower(old.genre_name) = lower(a.alias)
JOIN genre canonical ON canonical.genre_name = a.canonical
ON CONFLICT DO NOTHING;

DELETE FROM genre WHERE lower(genre_name) IN ('sci-fi', 'science-fiction', 'sports');

DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'screenshelf_runtime') THEN
        GRANT EXECUTE ON PROCEDURE screenshelf.advance_watch_progress(bigint,bigint,bigint) TO screenshelf_runtime;
        GRANT SELECT ON screenshelf.title_review_summary, screenshelf.title_provider_identity TO screenshelf_runtime;
    END IF;
END;
$$;
INSERT INTO screenshelf.title_alias(title_id,alias)
SELECT title_id,'Shingeki no Kyojin' FROM screenshelf.title
WHERE lower(name)='attack on titan' AND is_anime AND format='Series'
ON CONFLICT DO NOTHING;

DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname='screenshelf_runtime') THEN
        GRANT SELECT ON screenshelf.title_alias TO screenshelf_runtime;
        GRANT SELECT, INSERT, UPDATE ON screenshelf.poster_override TO screenshelf_runtime;
    END IF;
END;
$$;
COMMIT;
