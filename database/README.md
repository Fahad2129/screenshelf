# ScreenShelf database files

Follow the root README.md for reproducible setup, PostgreSQL configuration, and administrator assignment.

- schema.sql creates tables, constraints, the review procedure, and the average-rating trigger.
- application.sql creates the catalog and review-history views used by the application.
- seed.sql inserts the starter catalog without replacing existing records.
- seed_expansion.sql adds 20 movies and 20 series.
- seed_popular_titles.sql adds 30 movies, 30 live-action series, and 30 anime titles, with sample episodes for selected series.
- seed_enrichment.sql fills missing synopses and adds selected cast and voice credits.
- seed_crew.sql adds selected directors, creators, writers, composers, and other production credits.
- seed_catalog_600.sql adds 200 movies, 200 scripted TV series, and 200 anime titles with synopsis excerpts, runtimes, genres, and selected credits. TV series include up to three sample episodes. Sources include [The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset), [TVmaze](https://www.tvmaze.com/api), and [AniList](https://anilist.co/).
- seed_catalog_600_more.sql adds another 200 movies, 200 scripted TV series, and 200 anime titles with genres, synopses, selected credits, and sample TV episodes from the same sources.
- seed_catalog_1700.sql adds 567 movies, 567 scripted TV series, and 566 anime titles, with genres, synopsis excerpts, available runtimes and credits, and sample TV episodes.
- seed_catalog_3000.sql adds 1,000 movies, 995 scripted TV series, and 1,000 anime titles with the same catalog metadata and sample TV episodes. The five series tagged Adult are excluded. The application upgrade removes those titles and the genre from existing databases.
- seed_additional_movies.sql adds 35 movies not already represented in the prior seeds.
- seed_additional_series.sql adds 39 live-action series not already represented in the prior seeds, with a pilot episode for each.
- seed_additional_anime.sql adds 17 anime series not already represented in the prior seeds, with a pilot episode for each.
- seed_additional_credits.sql adds selected director, creator, cast, and Japanese voice-actor credits for the additional titles.
- seed_additional_box_office.sql adds sourced worldwide, US and Canada, and international grosses for ten additional films where Box Office Mojo reports totals.
- seed_box_office_mojo.sql adds sourced theatrical grosses for matching films from the [all-time worldwide chart](https://www.boxofficemojo.com/chart/ww_top_lifetime_gross/) and annual worldwide release charts. Worldwide, US and Canada, and international figures are in USD. Worldwide includes the other two markets. The reporting cutoff is unknown, and each row retains its retrieval date and source.
- rename_schema.sql migrates the original matterdaddy schema to screenshelf.

The original data sources are preserved in seed.sql and the source links on title pages. Episode metadata for the added series comes from TVmaze under CC BY-SA. The Numbers supplies the regional box office totals for Spirited Away and Princess Mononoke. Reporting cutoffs are unknown for these rows, so as_of_date remains NULL and retrieved_on records the lookup date.
