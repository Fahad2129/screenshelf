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
      AND t.release_year = seed.release_year AND t.is_anime = seed.is_anime
)
ON CONFLICT (title_id) DO NOTHING;

INSERT INTO title_genre (title_id, genre_id)
SELECT title.title_id, genre.genre_id
FROM (VALUES
    (-20201, 'Action'),
    (-20201, 'Comedy'),
    (-20201, 'Supernatural'),
    (-20202, 'Romance'),
    (-20202, 'Sports'),
    (-20203, 'Action'),
    (-20203, 'Comedy'),
    (-20204, 'Mystery'),
    (-20204, 'Science Fiction'),
    (-20205, 'Adventure'),
    (-20205, 'Mystery'),
    (-20205, 'Science Fiction'),
    (-20206, 'Action'),
    (-20206, 'Science Fiction'),
    (-20207, 'Action'),
    (-20207, 'Comedy'),
    (-20208, 'Mystery'),
    (-20208, 'Drama'),
    (-20209, 'Action'),
    (-20209, 'Drama'),
    (-20209, 'Science Fiction'),
    (-20210, 'Action'),
    (-20210, 'Science Fiction'),
    (-20211, 'Comedy'),
    (-20211, 'Romance'),
    (-20211, 'Slice of Life'),
    (-20212, 'Comedy'),
    (-20212, 'Crime'),
    (-20213, 'Fantasy'),
    (-20213, 'Psychological'),
    (-20214, 'Comedy'),
    (-20214, 'Fantasy'),
    (-20215, 'Action'),
    (-20215, 'Comedy'),
    (-20216, 'Sports'),
    (-20216, 'Drama'),
    (-20216, 'Romance'),
    (-20217, 'Action'),
    (-20217, 'Horror'),
    (-20217, 'Supernatural')
) AS mapping(title_id, genre_name)
JOIN title USING (title_id)
JOIN genre ON genre.genre_name = mapping.genre_name
ON CONFLICT DO NOTHING;

INSERT INTO episode (episode_id, title_id, season_no, episode_no, name)
SELECT episode_seed.episode_id, title.title_id, episode_seed.season_no, episode_seed.episode_no, episode_seed.episode_name
FROM (VALUES
    (-23101, -20201, 1, 1, 'Pilot'),
    (-23102, -20202, 1, 1, 'Pilot'),
    (-23103, -20203, 1, 1, 'Pilot'),
    (-23104, -20204, 1, 1, 'Pilot'),
    (-23105, -20205, 1, 1, 'Pilot'),
    (-23106, -20206, 1, 1, 'Pilot'),
    (-23107, -20207, 1, 1, 'Pilot'),
    (-23108, -20208, 1, 1, 'Pilot'),
    (-23109, -20209, 1, 1, 'Pilot'),
    (-23110, -20210, 1, 1, 'Pilot'),
    (-23111, -20211, 1, 1, 'Pilot'),
    (-23112, -20212, 1, 1, 'Pilot'),
    (-23113, -20213, 1, 1, 'Pilot'),
    (-23114, -20214, 1, 1, 'Pilot'),
    (-23115, -20215, 1, 1, 'Pilot'),
    (-23116, -20216, 1, 1, 'Pilot'),
    (-23117, -20217, 1, 1, 'Pilot')
) AS episode_seed(episode_id, title_id, season_no, episode_no, episode_name)
JOIN title USING (title_id)
ON CONFLICT (title_id, season_no, episode_no) DO NOTHING;

COMMIT;
