# ScreenShelf database files

Follow the root README.md for reproducible setup, PostgreSQL configuration, and administrator assignment.

- schema.sql creates tables, constraints, the review procedure, and the average-rating trigger.
- application.sql creates the catalog and review-history views, interaction event
  table and change-log triggers, backfills existing watchlist/review state once,
  and creates the embedding model and per-member cache tables.
- seed.sql inserts the starter catalog without replacing existing records.
- seed_expansion.sql adds 20 movies and 20 series.
- seed_popular_titles.sql adds 30 movies, 30 live-action series, and 30 anime titles, with sample episodes for selected series.
- seed_enrichment.sql fills missing synopses and adds selected cast and voice credits.
- seed_crew.sql adds selected directors, creators, writers, composers, and other production credits.
- The earlier seed_catalog scripts add films, scripted TV series, and anime with synopses, genres, available credits, and sample episodes. Sources include [The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset), [TVmaze](https://www.tvmaze.com/api), and [AniList](https://anilist.co/).
- The catalog excludes titles tagged Adult, Hentai, or Ecchi. The application upgrade removes those titles and genre records from existing databases.
- seed_catalog_10000.sql adds 2,061 movies and 2,060 scripted TV series. It includes 33 films from the [Box Office Mojo 2026 worldwide chart](https://www.boxofficemojo.com/year/world/2026/) and sample episodes for selected TV series. This seed and the additional-title seeds use separate title ID ranges.
- seed_catalog_20000.sql adds 6,000 movies, 2,000 scripted TV series, and 2,000 anime. Movie candidates use box-office rankings and vote counts. Anime candidates are ranked by popularity and restricted to G, PG, or PG-13. The import excludes explicit-content flags, genres, keywords, and synopsis terms when the source provides them. Movie and TV sources have incomplete content ratings. [Box Office Mojo](https://www.boxofficemojo.com/) · [The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset) · [TVmaze](https://www.tvmaze.com/api) · [MyAnimeList snapshot](https://www.kaggle.com/datasets/dbdmobile/myanimelist-dataset)
- seed_catalog_30000.sql adds another 6,000 movies, 2,000 scripted TV series, and 2,000 anime. All new titles have a synopsis, genres, release year, runtime, and a sourced artwork link. This batch includes 24 recent films with published age classifications and selected credits, plus 108 sample episodes and 36 TVmaze audience scores. The anime selection uses G, PG, and PG-13 classifications. Older movie and TV selections use the available adult flags, tags, keywords, and synopses because age classifications are often unavailable. [Box Office Mojo](https://www.boxofficemojo.com/) · [TVmaze](https://www.tvmaze.com/api) · [Anime artwork ID cross-reference](https://github.com/manami-project/anime-offline-database)
- seed_additional_movies.sql adds 35 movies not already represented in the prior seeds.
- seed_additional_series.sql adds 39 live-action series not already represented in the prior seeds, with a pilot episode for each.
- seed_additional_anime.sql adds 17 anime series not already represented in the prior seeds, with a pilot episode for each.
- seed_additional_credits.sql adds selected director, creator, cast, and Japanese voice-actor credits for the additional titles.
- seed_additional_box_office.sql adds sourced worldwide, US and Canada, and international grosses for ten additional films where Box Office Mojo reports totals.
- seed_box_office_mojo.sql adds sourced theatrical grosses for matching films from the [all-time worldwide chart](https://www.boxofficemojo.com/chart/ww_top_lifetime_gross/) and annual worldwide release charts. Worldwide, US and Canada, and international figures are in USD. Worldwide includes the other two markets. The reporting cutoff is unknown, and each row retains its retrieval date and source.
- rename_schema.sql migrates the original matterdaddy schema to screenshelf.
- seed_external_ratings.sql adds dated TVmaze audience scores for unambiguous TV series matches. The source does not supply vote counts. Each score links to its show page. [TVmaze API and licensing](https://www.tvmaze.com/api#licensing)
- seed_progress_episodes.sql adds aired episodes for nine matched series and fills missing dates and runtimes on existing episode rows. [TVmaze API and licensing](https://www.tvmaze.com/api#licensing)
- With a TMDB API Read Access Token configured as `TMDB_READ_TOKEN`, run `python import_tmdb_ratings.py --limit 100` to import voted movie scores. The command prints a title ID to resume with `--after-title-id`. It checks release year against stable provider IDs and leaves unmatched titles blank. Add [TMDB attribution](https://developer.themoviedb.org/docs/faq) before publishing TMDB data.
- catalog_artwork.json maps title IDs and legacy names to poster URLs and available credits. The API attaches the matching entry to returned cards so visitors download only the artwork metadata they need.

The original data sources are preserved in seed.sql and the source links on title pages. Episode metadata for the added series comes from TVmaze under CC BY-SA. The Numbers supplies the regional box office totals for Spirited Away and Princess Mononoke. Reporting cutoffs are unknown for these rows, so as_of_date remains NULL and retrieved_on records the lookup date.
