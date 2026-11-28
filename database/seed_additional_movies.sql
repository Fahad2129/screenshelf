-- Additional movies not already represented in the existing ScreenShelf seeds.
BEGIN;
SET LOCAL search_path = screenshelf, pg_catalog;

INSERT INTO title (title_id, name, format, is_anime, release_year, synopsis, runtime_min, status)
SELECT seed.title_id, seed.name, seed.format::title_format, seed.is_anime, seed.release_year, seed.synopsis, seed.runtime_min, seed.status::title_status
FROM (VALUES
    (-20001, 'Anora', 'Movie', false, 2024, 'A sex worker falls in love with the son of a Russian oligarch.', 139, 'Released'),
    (-20002, 'The Substance', 'Movie', false, 2024, 'A fading celebrity uses a mysterious drug that creates a younger version of herself.', 141, 'Released'),
    (-20003, 'Conclave', 'Movie', false, 2024, 'A cardinal oversees the secretive election of a new pope.', 120, 'Released'),
    (-20004, 'Nickel Boys', 'Movie', false, 2024, 'Two Black teenagers confront the abuses of a reform school in Jim Crow Florida.', 140, 'Released'),
    (-20005, 'The Brutalist', 'Movie', false, 2024, 'A Hungarian architect rebuilds his life and career in postwar America.', 215, 'Released'),
    (-20006, 'Nosferatu', 'Movie', false, 2024, 'A gothic tale of obsession and an ancient vampire.', 132, 'Released'),
    (-20007, 'Wicked', 'Movie', false, 2024, 'The unlikely friendship of Elphaba and Glinda reshapes Oz.', 160, 'Released'),
    (-20008, 'A Complete Unknown', 'Movie', false, 2024, 'Bob Dylan arrives in New York and changes American music.', 141, 'Released'),
    (-20009, 'Challengers', 'Movie', false, 2024, 'Three tennis players become entangled in ambition and rivalry.', 131, 'Released'),
    (-20010, 'Civil War', 'Movie', false, 2024, 'War journalists race toward Washington during a fractured nation''s civil conflict.', 109, 'Released'),
    (-20011, 'Godzilla Minus One', 'Movie', false, 2023, 'A traumatized pilot faces a giant monster in postwar Japan.', 125, 'Released'),
    (-20012, 'Perfect Days', 'Movie', false, 2023, 'A Tokyo toilet cleaner finds beauty and connection in his daily routine.', 124, 'Released'),
    (-20013, 'The Holdovers', 'Movie', false, 2023, 'A curmudgeonly teacher supervises students stranded at a boarding school.', 133, 'Released'),
    (-20014, 'Past Lives', 'Movie', false, 2023, 'Two childhood friends reconnect across decades and continents.', 106, 'Released'),
    (-20015, 'The Zone of Interest', 'Movie', false, 2023, 'The commandant of Auschwitz builds a comfortable life beside the concentration camp.', 105, 'Released'),
    (-20016, 'Killers of the Flower Moon', 'Movie', false, 2023, 'A string of murders targets members of the Osage Nation.', 206, 'Released'),
    (-20017, 'Anatomy of a Fall', 'Movie', false, 2023, 'A writer is suspected after her husband dies in a suspicious fall.', 152, 'Released'),
    (-20018, 'The Banshees of Inisherin', 'Movie', false, 2022, 'Two longtime friends sever their relationship on an isolated Irish island.', 114, 'Released'),
    (-20019, 'Aftersun', 'Movie', false, 2022, 'A father and daughter share a reflective vacation in Turkey.', 102, 'Released'),
    (-20020, 'Decision to Leave', 'Movie', false, 2022, 'A detective becomes drawn to a woman tied to a suspicious death.', 139, 'Released'),
    (-20021, 'The Worst Person in the World', 'Movie', false, 2021, 'A young woman searches for love, purpose, and identity.', 128, 'Released'),
    (-20022, 'Drive My Car', 'Movie', false, 2021, 'A widowed actor and director forms a bond with his young chauffeur.', 179, 'Released'),
    (-20023, 'The Power of the Dog', 'Movie', false, 2021, 'A domineering rancher terrorizes his brother''s new family.', 126, 'Released'),
    (-20024, 'CODA', 'Movie', false, 2021, 'A hearing teenager in a deaf family pursues a singing career.', 111, 'Released'),
    (-20025, 'Minari', 'Movie', false, 2020, 'A Korean American family starts a farm in 1980s Arkansas.', 115, 'Released'),
    (-20026, 'Promising Young Woman', 'Movie', false, 2020, 'A young woman seeks revenge for a friend''s tragic past.', 113, 'Released'),
    (-20027, 'Portrait of a Lady on Fire', 'Movie', false, 2019, 'A painter secretly studies a bride-to-be on a remote island.', 122, 'Released'),
    (-20028, 'Jojo Rabbit', 'Movie', false, 2019, 'A boy in Nazi Germany questions his beliefs after meeting a Jewish girl.', 108, 'Released'),
    (-20029, 'The Farewell', 'Movie', false, 2019, 'A Chinese American family hides a terminal diagnosis from their grandmother.', 100, 'Released'),
    (-20030, 'Once Upon a Time in Hollywood', 'Movie', false, 2019, 'An actor and his stunt double navigate 1969 Los Angeles.', 161, 'Released'),
    (-20031, 'Marriage Story', 'Movie', false, 2019, 'A couple struggles through a complex coast-to-coast divorce.', 137, 'Released'),
    (-20032, 'A Quiet Place', 'Movie', false, 2018, 'A family survives in silence to avoid creatures that hunt by sound.', 90, 'Released'),
    (-20033, 'Hereditary', 'Movie', false, 2018, 'A family''s grief exposes a disturbing inheritance.', 127, 'Released'),
    (-20034, 'Lady Bird', 'Movie', false, 2017, 'A strong-willed teenager prepares to leave home and attend college.', 94, 'Released'),
    (-20035, 'Amour', 'Movie', false, 2012, 'An elderly couple face the effects of a debilitating stroke.', 127, 'Released')
) AS seed(title_id, name, format, is_anime, release_year, synopsis, runtime_min, status)
WHERE NOT EXISTS (
    SELECT 1 FROM title t
    WHERE lower(btrim(t.name)) = lower(btrim(seed.name)) AND t.format = 'Movie'::title_format
)
ON CONFLICT (title_id) DO NOTHING;

INSERT INTO genre (genre_name) VALUES ('Musical')
ON CONFLICT (genre_name) DO NOTHING;

INSERT INTO title_genre (title_id, genre_id)
SELECT title.title_id, genre.genre_id
FROM (VALUES
    ('Anora', 'Drama'),
    ('Anora', 'Comedy'),
    ('The Substance', 'Horror'),
    ('The Substance', 'Science Fiction'),
    ('Conclave', 'Drama'),
    ('Conclave', 'Thriller'),
    ('Nickel Boys', 'Drama'),
    ('Nickel Boys', 'History'),
    ('The Brutalist', 'Drama'),
    ('Nosferatu', 'Horror'),
    ('Nosferatu', 'Fantasy'),
    ('Wicked', 'Fantasy'),
    ('Wicked', 'Musical'),
    ('A Complete Unknown', 'Drama'),
    ('A Complete Unknown', 'Music'),
    ('Challengers', 'Drama'),
    ('Challengers', 'Romance'),
    ('Civil War', 'Drama'),
    ('Civil War', 'Thriller'),
    ('Godzilla Minus One', 'Action'),
    ('Godzilla Minus One', 'Drama'),
    ('Godzilla Minus One', 'Science Fiction'),
    ('Perfect Days', 'Drama'),
    ('The Holdovers', 'Comedy'),
    ('The Holdovers', 'Drama'),
    ('Past Lives', 'Drama'),
    ('Past Lives', 'Romance'),
    ('The Zone of Interest', 'Drama'),
    ('The Zone of Interest', 'History'),
    ('Killers of the Flower Moon', 'Crime'),
    ('Killers of the Flower Moon', 'Drama'),
    ('Killers of the Flower Moon', 'History'),
    ('Anatomy of a Fall', 'Mystery'),
    ('Anatomy of a Fall', 'Drama'),
    ('The Banshees of Inisherin', 'Comedy'),
    ('The Banshees of Inisherin', 'Drama'),
    ('Aftersun', 'Drama'),
    ('Decision to Leave', 'Crime'),
    ('Decision to Leave', 'Mystery'),
    ('Decision to Leave', 'Romance'),
    ('The Worst Person in the World', 'Comedy'),
    ('The Worst Person in the World', 'Drama'),
    ('The Worst Person in the World', 'Romance'),
    ('Drive My Car', 'Drama'),
    ('The Power of the Dog', 'Drama'),
    ('The Power of the Dog', 'Western'),
    ('CODA', 'Comedy'),
    ('CODA', 'Drama'),
    ('CODA', 'Music'),
    ('Minari', 'Drama'),
    ('Promising Young Woman', 'Crime'),
    ('Promising Young Woman', 'Drama'),
    ('Promising Young Woman', 'Thriller'),
    ('Portrait of a Lady on Fire', 'Drama'),
    ('Portrait of a Lady on Fire', 'Romance'),
    ('Jojo Rabbit', 'Comedy'),
    ('Jojo Rabbit', 'Drama'),
    ('Jojo Rabbit', 'War'),
    ('The Farewell', 'Comedy'),
    ('The Farewell', 'Drama'),
    ('Once Upon a Time in Hollywood', 'Comedy'),
    ('Once Upon a Time in Hollywood', 'Drama'),
    ('Marriage Story', 'Drama'),
    ('Marriage Story', 'Romance'),
    ('A Quiet Place', 'Horror'),
    ('A Quiet Place', 'Science Fiction'),
    ('Hereditary', 'Horror'),
    ('Hereditary', 'Drama'),
    ('Lady Bird', 'Comedy'),
    ('Lady Bird', 'Drama'),
    ('Amour', 'Drama'),
    ('Amour', 'Romance')
) AS mapping(name, genre_name)
JOIN title ON lower(btrim(title.name)) = lower(btrim(mapping.name)) AND title.format = 'Movie'::title_format
JOIN genre ON genre.genre_name = mapping.genre_name
ON CONFLICT DO NOTHING;

COMMIT;
