BEGIN;
CREATE INDEX IF NOT EXISTS catalog_title_name_idx ON screenshelf.title (name, title_id);
CREATE INDEX IF NOT EXISTS credit_person_title_idx ON screenshelf.credit (person_id, title_id);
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
