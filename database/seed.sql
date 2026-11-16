-- Run after schema.sql. Negative IDs are reserved for this demo catalog.
-- Re-running the seed preserves edits to existing demo rows.
BEGIN;
SET LOCAL search_path = screenshelf, pg_catalog;

INSERT INTO title (title_id, name, format, is_anime, release_year, synopsis) VALUES
    (-1, 'Spirited Away', 'Movie', true, 2001,
        'A girl enters a world of spirits and tries to find her way home.'),
    (-2, 'Breaking Bad', 'Series', false, 2008,
        'A chemistry teacher turns to making methamphetamine with a former student.'),
    (-3, 'Fullmetal Alchemist: Brotherhood', 'Series', true, 2009,
        'Two brothers search for a way to restore what they lost in an alchemy experiment.'),
    (-4, 'Inception', 'Movie', false, 2010,
        'A team enters dreams to plant an idea in a target’s mind.')
ON CONFLICT (title_id) DO NOTHING;

-- Partial episode lists for demonstrating progress tracking.
INSERT INTO episode (episode_id, title_id, season_no, episode_no, name) VALUES
    (-1, -2, 1, 1, 'Pilot'),
    (-2, -2, 1, 2, 'Cat''s in the Bag...'),
    (-3, -3, 1, 1, 'Fullmetal Alchemist'),
    (-4, -3, 1, 2, 'The First Day')
ON CONFLICT DO NOTHING;

INSERT INTO genre (genre_name) VALUES
    ('Adventure'), ('Crime'), ('Drama'), ('Fantasy'), ('Science Fiction')
ON CONFLICT (genre_name) DO NOTHING;

INSERT INTO title_genre (title_id, genre_id)
SELECT mapping.title_id, genre.genre_id
FROM (VALUES
    (-1, 'Adventure'), (-1, 'Fantasy'),
    (-2, 'Crime'), (-2, 'Drama'),
    (-3, 'Adventure'), (-3, 'Fantasy'),
    (-4, 'Science Fiction')
) AS mapping (title_id, genre_name)
JOIN genre USING (genre_name)
ON CONFLICT DO NOTHING;

INSERT INTO person (person_id, name) VALUES
    (-1, 'Hayao Miyazaki'), (-2, 'Bryan Cranston'),
    (-3, 'Christopher Nolan'), (-4, 'Leonardo DiCaprio')
ON CONFLICT (person_id) DO NOTHING;

INSERT INTO credit (credit_id, title_id, person_id, role_type, character_name) VALUES
    (-1, -1, -1, 'Director', NULL),
    (-2, -2, -2, 'Actor', 'Walter White'),
    (-3, -4, -3, 'Director', NULL),
    (-4, -4, -4, 'Actor', 'Cobb')
ON CONFLICT DO NOTHING;

-- Territory totals are in USD. The source lists release dates but no
-- reporting cutoff for these totals, so as_of_date is left NULL.
INSERT INTO box_office
    (box_office_id, title_id, region, gross_amount, currency, as_of_date, retrieved_on, source)
VALUES
    (-1, -1, 'Japan', 304000000, 'USD', NULL, '2026-11-12',
        'https://www.the-numbers.com/movie/Spirited-Away-%282001-Japan%29'),
    (-2, -1, 'China', 70675328, 'USD', NULL, '2026-11-12',
        'https://www.the-numbers.com/movie/Spirited-Away-%282001-Japan%29')
ON CONFLICT DO NOTHING;

-- Additional catalog metadata and episode sources are listed in README.md.
INSERT INTO title (title_id, name, format, is_anime, release_year) VALUES
    (-5, 'Nausicaä of the Valley of the Wind', 'Movie', true, 1984),
    (-6, 'Castle in the Sky', 'Movie', true, 1986),
    (-7, 'My Neighbor Totoro', 'Movie', true, 1988),
    (-8, 'Grave of the Fireflies', 'Movie', true, 1988),
    (-9, 'Kiki''s Delivery Service', 'Movie', true, 1989),
    (-10, 'Princess Mononoke', 'Movie', true, 1997),
    (-11, 'Howl''s Moving Castle', 'Movie', true, 2004),
    (-12, 'Ponyo', 'Movie', true, 2008),
    (-13, 'The Wind Rises', 'Movie', true, 2013),
    (-14, 'Better Call Saul', 'Series', false, 2015),
    (-15, 'Chernobyl', 'Series', false, 2019),
    (-16, 'Severance', 'Series', false, 2022),
    (-17, 'Samurai Champloo', 'Series', true, 2004),
    (-18, 'Cowboy Bebop', 'Series', true, 1998)
ON CONFLICT (title_id) DO NOTHING;

INSERT INTO title_genre (title_id, genre_id)
SELECT mapping.title_id, genre.genre_id
FROM (VALUES
    (-5, 'Adventure'), (-5, 'Fantasy'),
    (-6, 'Adventure'), (-6, 'Fantasy'),
    (-7, 'Fantasy'),
    (-8, 'Drama'),
    (-9, 'Fantasy'),
    (-10, 'Adventure'), (-10, 'Fantasy'),
    (-11, 'Adventure'), (-11, 'Fantasy'),
    (-12, 'Fantasy'),
    (-13, 'Drama'),
    (-14, 'Crime'), (-14, 'Drama'),
    (-15, 'Drama'),
    (-16, 'Drama'), (-16, 'Science Fiction'),
    (-17, 'Adventure'),
    (-18, 'Adventure'), (-18, 'Science Fiction')
) AS mapping (title_id, genre_name)
JOIN genre USING (genre_name)
ON CONFLICT DO NOTHING;

INSERT INTO episode (episode_id, title_id, season_no, episode_no, name, air_date) VALUES
    (-5, -14, 1, 1, 'Uno', '2015-02-08'),
    (-6, -14, 1, 2, 'Mijo', '2015-02-09'),
    (-7, -14, 1, 3, 'Nacho', '2015-02-16'),
    (-8, -14, 1, 4, 'Hero', '2015-02-23'),
    (-9, -15, 1, 1, '1:23:45', '2019-05-06'),
    (-10, -15, 1, 2, 'Please Remain Calm', '2019-05-13'),
    (-11, -15, 1, 3, 'Open Wide, O Earth', '2019-05-20'),
    (-12, -15, 1, 4, 'The Happiness of All Mankind', '2019-05-27'),
    (-13, -15, 1, 5, 'Vichnaya Pamyat', '2019-06-03'),
    (-14, -16, 1, 1, 'Good News About Hell', '2022-02-18'),
    (-15, -16, 1, 2, 'Half Loop', '2022-02-18'),
    (-16, -16, 1, 3, 'In Perpetuity', '2022-02-25'),
    (-17, -16, 1, 4, 'The You You Are', '2022-03-04'),
    (-18, -17, 1, 1, 'Tempestuous Temperaments', '2004-05-20'),
    (-19, -17, 1, 2, 'Redeye Reprisal', '2004-06-03'),
    (-20, -17, 1, 3, 'Hellhounds for Hire (Part 1)', '2004-06-10'),
    (-21, -17, 1, 4, 'Hellhounds for Hire (Part 2)', '2004-06-17'),
    (-22, -18, 1, 1, 'Asteroid Blues', NULL),
    (-23, -18, 1, 2, 'Stray Dog Strut', NULL)
ON CONFLICT DO NOTHING;

INSERT INTO person (person_id, name) VALUES (-5, 'Isao Takahata')
ON CONFLICT (person_id) DO NOTHING;

INSERT INTO credit (credit_id, title_id, person_id, role_type) VALUES
    (-5, -5, -1, 'Director'),
    (-6, -6, -1, 'Director'),
    (-7, -7, -1, 'Director'),
    (-8, -8, -5, 'Director'),
    (-9, -9, -1, 'Director'),
    (-10, -10, -1, 'Director'),
    (-11, -11, -1, 'Director'),
    (-12, -12, -1, 'Director'),
    (-13, -13, -1, 'Director')
ON CONFLICT DO NOTHING;

INSERT INTO box_office
    (box_office_id, title_id, region, gross_amount, currency, as_of_date, retrieved_on, source)
VALUES
    (-3, -10, 'Japan', 194938176, 'USD', NULL, '2026-11-15',
        'https://www.the-numbers.com/movie/Princess-Mononoke-%281997-Japan%29'),
    (-4, -10, 'China', 13869250, 'USD', NULL, '2026-11-15',
        'https://www.the-numbers.com/movie/Princess-Mononoke-%281997-Japan%29')
ON CONFLICT DO NOTHING;

COMMIT;
