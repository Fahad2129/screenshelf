-- Box Office Mojo all-release grosses retrieved 2026-11-28.
-- Reporting cutoffs are not provided; values are USD and worldwide includes domestic and international.
BEGIN;
SET LOCAL search_path = screenshelf, pg_catalog;

INSERT INTO box_office
    (title_id, region, gross_amount, currency, as_of_date, retrieved_on, source)
SELECT title.title_id, seed.region, seed.gross_amount, 'USD', NULL, DATE '2026-11-28', seed.source
FROM (VALUES
    ('Anora', 'Worldwide', 57395612, 'https://www.boxofficemojo.com/title/tt28607951/'),
    ('Anora', 'US and Canada', 20474295, 'https://www.boxofficemojo.com/title/tt28607951/'),
    ('Anora', 'International (outside US and Canada)', 36921317, 'https://www.boxofficemojo.com/title/tt28607951/'),
    ('The Substance', 'Worldwide', 77316812, 'https://www.boxofficemojo.com/title/tt17526714/'),
    ('The Substance', 'US and Canada', 17584795, 'https://www.boxofficemojo.com/title/tt17526714/'),
    ('The Substance', 'International (outside US and Canada)', 59732017, 'https://www.boxofficemojo.com/title/tt17526714/'),
    ('Nosferatu', 'Worldwide', 181979112, 'https://www.boxofficemojo.com/title/tt5040012/'),
    ('Nosferatu', 'US and Canada', 95608235, 'https://www.boxofficemojo.com/title/tt5040012/'),
    ('Nosferatu', 'International (outside US and Canada)', 86370877, 'https://www.boxofficemojo.com/title/tt5040012/'),
    ('Wicked', 'Worldwide', 764205567, 'https://www.boxofficemojo.com/title/tt1262426/'),
    ('Wicked', 'US and Canada', 474983975, 'https://www.boxofficemojo.com/title/tt1262426/'),
    ('Wicked', 'International (outside US and Canada)', 289221592, 'https://www.boxofficemojo.com/title/tt1262426/'),
    ('A Complete Unknown', 'Worldwide', 140508652, 'https://www.boxofficemojo.com/title/tt11563598/'),
    ('A Complete Unknown', 'US and Canada', 75001720, 'https://www.boxofficemojo.com/title/tt11563598/'),
    ('A Complete Unknown', 'International (outside US and Canada)', 65506932, 'https://www.boxofficemojo.com/title/tt11563598/'),
    ('Challengers', 'Worldwide', 96119408, 'https://www.boxofficemojo.com/title/tt16426418/'),
    ('Challengers', 'US and Canada', 50119408, 'https://www.boxofficemojo.com/title/tt16426418/'),
    ('Challengers', 'International (outside US and Canada)', 46000000, 'https://www.boxofficemojo.com/title/tt16426418/'),
    ('Civil War', 'Worldwide', 127268065, 'https://www.boxofficemojo.com/title/tt17279496/'),
    ('Civil War', 'US and Canada', 68756072, 'https://www.boxofficemojo.com/title/tt17279496/'),
    ('Civil War', 'International (outside US and Canada)', 58511993, 'https://www.boxofficemojo.com/title/tt17279496/'),
    ('Godzilla Minus One', 'Worldwide', 113932284, 'https://www.boxofficemojo.com/title/tt23289160/'),
    ('Godzilla Minus One', 'US and Canada', 57144669, 'https://www.boxofficemojo.com/title/tt23289160/'),
    ('Godzilla Minus One', 'International (outside US and Canada)', 56787615, 'https://www.boxofficemojo.com/title/tt23289160/'),
    ('The Fabelmans', 'Worldwide', 45614213, 'https://www.boxofficemojo.com/title/tt14208870/'),
    ('The Fabelmans', 'US and Canada', 17348945, 'https://www.boxofficemojo.com/title/tt14208870/'),
    ('The Fabelmans', 'International (outside US and Canada)', 28265268, 'https://www.boxofficemojo.com/title/tt14208870/'),
    ('Conclave', 'Worldwide', 127901366, 'https://www.boxofficemojo.com/title/tt20215234/'),
    ('Conclave', 'US and Canada', 32580655, 'https://www.boxofficemojo.com/title/tt20215234/'),
    ('Conclave', 'International (outside US and Canada)', 95320711, 'https://www.boxofficemojo.com/title/tt20215234/')
) AS seed(name, region, gross_amount, source)
JOIN title ON lower(btrim(title.name)) = lower(btrim(seed.name))
           AND title.format = 'Movie'::title_format
WHERE (
    SELECT count(*) FROM title candidate
    WHERE lower(btrim(candidate.name)) = lower(btrim(seed.name))
      AND candidate.format = 'Movie'::title_format
) = 1
ON CONFLICT DO NOTHING;

COMMIT;
