-- Additional anime series not already represented in the existing ScreenShelf seeds.
BEGIN;
SET LOCAL search_path = screenshelf, pg_catalog;

INSERT INTO title (title_id, name, format, is_anime, release_year, synopsis, runtime_min, status)
SELECT seed.title_id, seed.name, seed.format::title_format, seed.is_anime, seed.release_year, seed.synopsis, seed.runtime_min, seed.status::title_status
FROM (VALUES
    (-20201, 'Dandadan', 'Series', true, 2024, 'Two teens confront ghosts and aliens while discovering their feelings.', 24, 'Released'::text),
    (-20202, 'Blue Box', 'Series', true, 2024, 'A badminton player navigates school life and a first crush.', 24, 'Released'::text),
    (-20203, 'Sakamoto Days', 'Series', true, 2025, 'A retired assassin protects his family while running a convenience store.', 24, 'Released'::text),
    (-20204, 'Pluto', 'Series', true, 2023, 'An investigator hunts a killer targeting the world''s greatest robots.', 24, 'Released'::text),
    (-20205, 'Heavenly Delusion', 'Series', true, 2023, 'Two children cross a dangerous wasteland seeking heaven.', 24, 'Released'::text),
    (-20206, 'Cyberpunk: Edgerunners', 'Series', true, 2022, 'A street kid becomes an outlaw mercenary in a corrupt future.', 24, 'Released'::text),
    (-20207, 'Spy x Family', 'Series', true, 2022, 'A spy, assassin, and telepath unknowingly form a fake family.', 24, 'Released'::text),
    (-20208, 'Odd Taxi', 'Series', true, 2021, 'A walrus taxi driver becomes entangled in a disappearance.', 24, 'Released'::text),
    (-20209, '86', 'Series', true, 2021, 'Soldiers from a disenfranchised district fight a remote war.', 24, 'Released'::text),
    (-20210, 'Vivy: Fluorite Eye''s Song', 'Series', true, 2021, 'An AI singer journeys to prevent a future war.', 24, 'Released'::text),
    (-20211, 'Komi Can''t Communicate', 'Series', true, 2021, 'A shy student tries to make one hundred friends.', 24, 'Released'::text),
    (-20212, 'Great Pretender', 'Series', true, 2020, 'A young con artist joins an international group of swindlers.', 24, 'Released'::text),
    (-20213, 'Re:Zero', 'Series', true, 2016, 'A stranded man repeatedly resets time after dying.', 24, 'Released'::text),
    (-20214, 'KonoSuba', 'Series', true, 2016, 'A shut-in adventurer builds a dysfunctional party in another world.', 24, 'Released'::text),
    (-20215, 'One Punch Man', 'Series', true, 2015, 'A hero defeats every enemy with a single punch.', 24, 'Released'::text),
    (-20216, 'Yuri on Ice', 'Series', true, 2016, 'A skater prepares for a comeback with a legendary coach.', 24, 'Released'::text),
    (-20217, 'Devilman Crybaby', 'Series', true, 2018, 'A timid boy becomes a demon hybrid to fight a hidden invasion.', 24, 'Released'::text)
) AS seed(title_id, name, format, is_anime, release_year, synopsis, runtime_min, status)
WHERE NOT EXISTS (
    SELECT 1 FROM title t
    WHERE lower(btrim(t.name)) = lower(btrim(seed.name)) AND t.format = 'Series'::title_format
)
ON CONFLICT (title_id) DO NOTHING;

INSERT INTO title_genre (title_id, genre_id)
SELECT title.title_id, genre.genre_id
FROM (VALUES
    ('Dandadan', 'Action'),
    ('Dandadan', 'Comedy'),
    ('Dandadan', 'Supernatural'),
    ('Blue Box', 'Romance'),
    ('Blue Box', 'Sports'),
    ('Sakamoto Days', 'Action'),
    ('Sakamoto Days', 'Comedy'),
    ('Pluto', 'Mystery'),
    ('Pluto', 'Science Fiction'),
    ('Heavenly Delusion', 'Adventure'),
    ('Heavenly Delusion', 'Mystery'),
    ('Heavenly Delusion', 'Science Fiction'),
    ('Cyberpunk: Edgerunners', 'Action'),
    ('Cyberpunk: Edgerunners', 'Science Fiction'),
    ('Spy x Family', 'Action'),
    ('Spy x Family', 'Comedy'),
    ('Odd Taxi', 'Mystery'),
    ('Odd Taxi', 'Drama'),
    ('86', 'Action'),
    ('86', 'Drama'),
    ('86', 'Science Fiction'),
    ('Vivy: Fluorite Eye''s Song', 'Action'),
    ('Vivy: Fluorite Eye''s Song', 'Science Fiction'),
    ('Komi Can''t Communicate', 'Comedy'),
    ('Komi Can''t Communicate', 'Romance'),
    ('Komi Can''t Communicate', 'Slice of Life'),
    ('Great Pretender', 'Comedy'),
    ('Great Pretender', 'Crime'),
    ('Re:Zero', 'Fantasy'),
    ('Re:Zero', 'Psychological'),
    ('KonoSuba', 'Comedy'),
    ('KonoSuba', 'Fantasy'),
    ('One Punch Man', 'Action'),
    ('One Punch Man', 'Comedy'),
    ('Yuri on Ice', 'Sports'),
    ('Yuri on Ice', 'Drama'),
    ('Yuri on Ice', 'Romance'),
    ('Devilman Crybaby', 'Action'),
    ('Devilman Crybaby', 'Horror'),
    ('Devilman Crybaby', 'Supernatural')
) AS mapping(name, genre_name)
JOIN title ON lower(btrim(title.name)) = lower(btrim(mapping.name)) AND title.format = 'Series'::title_format
JOIN genre ON genre.genre_name = mapping.genre_name
ON CONFLICT DO NOTHING;

INSERT INTO episode (episode_id, title_id, season_no, episode_no, name)
SELECT episode_seed.episode_id, title.title_id, episode_seed.season_no, episode_seed.episode_no, episode_seed.episode_name
FROM (VALUES
    (-23101, 'Dandadan', 1, 1, 'Pilot'),
    (-23102, 'Blue Box', 1, 1, 'Pilot'),
    (-23103, 'Sakamoto Days', 1, 1, 'Pilot'),
    (-23104, 'Pluto', 1, 1, 'Pilot'),
    (-23105, 'Heavenly Delusion', 1, 1, 'Pilot'),
    (-23106, 'Cyberpunk: Edgerunners', 1, 1, 'Pilot'),
    (-23107, 'Spy x Family', 1, 1, 'Pilot'),
    (-23108, 'Odd Taxi', 1, 1, 'Pilot'),
    (-23109, '86', 1, 1, 'Pilot'),
    (-23110, 'Vivy: Fluorite Eye''s Song', 1, 1, 'Pilot'),
    (-23111, 'Komi Can''t Communicate', 1, 1, 'Pilot'),
    (-23112, 'Great Pretender', 1, 1, 'Pilot'),
    (-23113, 'Re:Zero', 1, 1, 'Pilot'),
    (-23114, 'KonoSuba', 1, 1, 'Pilot'),
    (-23115, 'One Punch Man', 1, 1, 'Pilot'),
    (-23116, 'Yuri on Ice', 1, 1, 'Pilot'),
    (-23117, 'Devilman Crybaby', 1, 1, 'Pilot')
) AS episode_seed(episode_id, title_name, season_no, episode_no, episode_name)
JOIN title ON lower(btrim(title.name)) = lower(btrim(episode_seed.title_name)) AND title.format = 'Series'::title_format
ON CONFLICT (title_id, season_no, episode_no) DO NOTHING;

COMMIT;
