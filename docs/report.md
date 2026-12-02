# ScreenShelf — CS 341 project report draft

Fall 2026 · Database Systems

- Fahad Azfar — ERP 31659
- Emad Yar Khan — ERP 31651

## 1. Business scenario and research

ScreenShelf combines a movie, TV series, and anime catalog with personal viewing progress, ratings, reviews, and regional box office records. Guests browse the catalog. Members manage their accounts and viewing activity. Administrators maintain reference data and moderate reviews.

The Milestone 1 draft reports an Urdu interview with Umar Khitab Khan, a distributor, producer, and critic. His emphasis on traceable box office figures led to records with territory, currency, reporting date when known, retrieval date, and a source link. His comments about multiple genres led to a many-to-many genre relationship. His preference for both scores and optional commentary led to a required 1–10 rating with an optional review. These findings come from the supplied draft. The recording itself must be attached by the team.

### Existing application comparison

| Application | Features and strengths | Implication for ScreenShelf |
| --- | --- | --- |
| IMDb | Catalog discovery, user ratings and reviews, sortable and filterable watchlists, and watched history | ScreenShelf combines these familiar interactions with an explicit last-watched episode and a small, inspectable regional box office dataset |
| MyAnimeList | The supplied interview report describes anime lists, scores, reviews, and progress tracking | ScreenShelf extends the selected tracking workflow to live-action movies and series alongside anime |

IMDb's official documentation confirms watchlist filters and watched history. The team confirmed that it completed the MyAnimeList verification.

Sources: [IMDb watchlists](https://help.imdb.com/article/imdb/track-movies-tv/watchlist-faq/G9PA556494DM8YBA), [IMDb watched history](https://help.imdb.com/article/imdb/new-features-updates/mark-as-watched-faq/GR2SD7Y4LZVNHUVH), supplied Milestone 1 PDF.

## 2. Business rules and use cases

- A title has format Movie or Series. Anime is an independent boolean so both anime films and anime series can be represented.
- Only series can have episodes. Season zero is allowed for specials. An episode number must be positive and unique within its title and season.
- Only movies can have box office records, including anime movies.
- Users have unique case-insensitive usernames and email addresses. Passwords use salted scrypt hashes.
- Each user can have one review and one watchlist entry per title. Reviews require an integer rating from 1 to 10.
- Watch status is Plan to Watch, Watching, Completed, or Dropped.
- Last watched episode is optional and must belong to the tracked title.
- Review insertion, update, and deletion recompute the stored average rating. No reviews means NULL.
- A title can have many genres. A person can have several credited roles or characters on a title.
- A member can edit only their profile, watchlist, progress, and reviews. Admin authorization is checked on the server.
- Administrators can maintain titles, episodes, genres, people, credits, genre assignments, and box office records. They can edit member profile details, remove member accounts, and remove inappropriate reviews.
- Administrators are assigned explicitly using the setup command. Public registration creates members.
- Deleting a title removes its related episodes, reviews, watchlist entries, credits, genres, and box office records. The interface asks for confirmation.
- Deleting an episode clears references to it from progress while keeping the watchlist entry.

A Completed status records the member's choice. Episode counts in the seed are partial for most series, so the app does not infer completion from the final imported episode.

## 3. Data model and entity count

The merged schema has twenty physical tables: ten in schema.sql, nine in application.sql, and one in catalog_integrity.sql. The eight main entities are USERS, TITLE, EPISODE, GENRE, PERSON, REVIEW, WATCHLIST_ENTRY, and BOX_OFFICE. CREDIT, TITLE_GENRE, and versioned TITLE_NEIGHBORS associate existing entities. The seven operational or serving tables are ADMIN_AUDIT, AUTH_THROTTLE, RECOMMENDATION_DISMISSAL, CATALOG_ISSUE, INTERACTION_EVENT, RECOMMENDER_MODEL_STATE, and USER_RECOMMENDATIONS. EXTERNAL_RATING and TITLE_PROVIDER_IDENTITY store external rating snapshots and provider identifiers. ScreenShelf's review average is calculated from its members' reviews.

The course requirement says 6–8 entities. Counting eight main entities satisfies one interpretation, while counting CREDIT as an entity gives nine, matching the original draft. This interpretation requires instructor confirmation. The implementation preserves the documented credits and genre requirements and explicitly records this open issue.

See schema.md for the updated Crow's Foot ERD, full relational schema, attributes, keys, and participation constraints. The supplied PDF remains the historical Milestone 1 submission. The updated model is in the accompanying documentation.

## 4. Database design and implementation

PostgreSQL stores all application records. The base schema is created by database/schema.sql; database/application.sql adds application tables and views; database/catalog_integrity.sql adds the live review-summary view, provider identity table, and integrity procedure. Seed scripts populate the reproducible public catalog.

### Normalization

Each table has atomic values and a primary key. Repeating genres and credits are separate relations. No lists of genre names or people are stored in TITLE. Non-key attributes depend on their relation's key. TITLE_GENRE contains only its composite key. REVIEW and WATCHLIST_ENTRY have additional candidate keys on user_id and title_id. Person attributes belong to PERSON, independent of titles and credits.

TITLE.avg_rating is a deliberate aggregate cache derived from REVIEW. Its value depends on title_id, but storing it duplicates information derivable from reviews and introduces a maintenance obligation. The trigger maintains it. A read-time aggregate would remove this redundancy. It is documented as deliberate denormalization rather than claimed to be independent source data.

The generated required_format columns in EPISODE and BOX_OFFICE are constant enforcement columns. Together with the redundant unique key (title_id, format) in TITLE, they let composite foreign keys enforce subtype eligibility, including subsequent changes to a title's format. They are explicitly documented implementation redundancy outside the conceptual model.

The view's genre array is a presentation result derived from normalized relations. It is not a stored multivalued database attribute.

### Constraints, procedures, triggers, views

- Primary keys use identity columns. Negative seed IDs keep imported starter records separate from generated positive IDs.
- Foreign keys enforce referential integrity. Composite episode/progress keys prevent cross-title progress.
- CHECK constraints restrict ratings, numeric ranges, currencies, and empty required names.
- UNIQUE constraints prevent duplicate personal records, episode numbering, and duplicate credits.
- add_review is called by the review creation API. CHECK and UNIQUE constraints validate its insert.
- advance_watch_progress locks a member's watchlist row and advances only if the last watched episode matches the request.
- title_review_summary calculates the average and count from REVIEW for title details. Catalog-wide ranking keeps the trigger-maintained cache. On the local 30,000-title catalog, median PostgreSQL execution time was 28.8 ms with the cache, 73.1 ms with the view, and 0.071 ms for a single-title view lookup.
- title_provider_identity enforces a unique provider/ID pair and at most one ID per provider on a title. Setup skips ambiguous source IDs. The TMDB import uses these keys to verify ownership before writing a score.
- review_refresh_title_rating runs after every review insertion, update, or deletion and calls refresh_title_rating.
- The review API locks the title row before writes, serializing application review updates for each title. Trigger updates and review changes commit together.
- catalog exposes titles with genres, episode counts, and review counts.
- review_history joins reviews to title names and usernames for the history and review screens.
- Source-supported box office rows with unknown reporting dates use NULL and retain retrieval dates. Release dates are never substituted for reporting dates.

### Transactions and security

Psycopg uses bound values with %s placeholders. The admin resource mapping fixes allowed tables and columns in code. Dynamic identifiers use psycopg.sql.Identifier. Each write uses a connection transaction with automatic rollback on failure. Genre reassignment is one transaction.

Flask signs session cookies. User passwords are salted and hashed using Werkzeug's scrypt implementation. CSRF tokens protect mutations. User IDs come from the authenticated session. Role checks re-read the account before handling API requests. SQL errors are translated into concise feedback. Credentials are provided through environment variables or a hidden terminal prompt.

Registration creates an account and signs the user in immediately. New passwords must be 12–128 characters and are stored as salted hashes. PostgreSQL upserts count authentication attempts across application instances. The random development session signing key changes on restart unless SCREENSHELF_SECRET is supplied.

## 5. Application design and navigation

Flask serves HTML and JSON. Browser JavaScript handles interactions and renders data with textContent. PostgreSQL is accessed through psycopg. Browser storage no longer holds watchlist records.

The desktop layout has a persistent navigation bar, editorial feature, catalog controls, and a portrait poster grid. The mobile layout keeps two poster columns, wraps controls, and allows navigation scrolling. Detail panels contain Overview, Your progress, and Reviews tabs. Account and admin forms use modal dialogs.

Motion uses a shared easing curve and 180–320 ms durations. Card reordering animates the difference between old and new positions. Dialogs complete their closing animation before removal. Stable image aspect ratios reserve space. Reduced-motion settings disable JavaScript animations and CSS transitions. Modal closing restores focus without forcing scroll.

### Wireframes

Desktop catalog

    [ScreenShelf] [Discover] [My watchlist] [My reviews] [Admin] [Account]
    [Feature headline and action              ] [Portrait poster      ]
    [Collection heading                                      count   ]
    [All / Movies / Series / Anime] [Search] [Sort]
    [Poster] [Poster] [Poster] [Poster] [Poster]
    [Title ] [Title ] [Title ] [Title ] [Title ]

Mobile catalog

    [ScreenShelf] [Account]
    [Scrollable navigation]
    [Feature copy] [Poster]
    [Collection]
    [Type filters]
    [Search] [Sort]
    [Poster] [Poster]
    [Title ] [Title ]

Title detail

    [Poster] [Title / type / year / rating] [Close]
             [Synopsis / Add to watchlist]
    [Overview] [Your progress] [Reviews]
    [Selected panel content and forms]

### User journeys

Guest opens Discover, searches or filters, opens a title, and browses episodes, credits, reviews, and sourced box office records. Sign in opens the account form. Create account switches to registration. Authentication returns to the current screen.

A member opens a title, adds it to their watchlist, selects Your progress, chooses a status and episode, and saves. The My watchlist screen reads the database entry. They open Reviews, publish a rating/comment, edit it, and optionally remove it. My reviews provides a history with links back to the editor.

An administrator opens Admin, selects a resource, creates or edits a record, and submits the form. Genre assignment uses a checklist. Remove requires confirmation. The database rejects invalid relationships and conflicting records.

## 6. Screen-by-screen SQL

See queries.md for endpoint mappings, actual SQL patterns, purpose, and CRUD classification. db.py contains the catalog query. app.py contains the parameterized application statements. database/schema.sql contains the procedure and trigger definitions.

## 7. Sample data and validation

The combined seeds contain 30,000 titles (16,114 movies, 8,115 scripted TV series, and 5,771 anime titles), 6,713 episodes, 105,893 credits, and 4,800 box office records across 1,634 films. Box office snapshots cite the publisher and record the retrieval date. The catalog expansions include synopsis excerpts, film directors, lead television cast, and available Japanese voice cast and anime staff. Chernobyl has all five episodes. Selected TV series have up to three sample episodes for progress tracking. [The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset) · [TVmaze](https://www.tvmaze.com/api) · [AniList](https://anilist.co/) · [Box Office Mojo](https://www.boxofficemojo.com/chart/ww_top_lifetime_gross/)

The integration suite uses a separate verification database. It covers registration, password hashing, login, logout, CSRF enforcement, member/admin separation, profile updates, watchlist upserts and deletion, cross-title episode rejection, review creation/edit/deletion, duplicates, rating bounds, ownership, trigger averages, and admin resource CRUD. It cleans up its test accounts and catalog records.

Browser checks exercise login, title details, saving progress, creating/editing a review, admin title creation, catalog filtering, and mobile layout. Test data are removed after verification.

## 8. Team contributions

The team must record actual work and understanding here before submission.

| Member | Work personally completed | Evidence / files | Presentation responsibility |
| --- | --- | --- | --- |
| Fahad Azfar, 31659 | To be completed by the team | To be completed | To be completed |
| Emad Yar Khan, 31651 | To be completed by the team | To be completed | To be completed |

Assisted implementation has been produced in this workspace. Attribute contributions accurately and follow the instructor's rules on assistance.

## 9. Submission checklist

| Deliverable | Status |
| --- | --- |
| PostgreSQL DDL, constraints, procedure, trigger, views | Implemented |
| Runnable local application and setup/seed commands | Implemented |
| Accounts, personal progress, review CRUD, admin functions | Implemented |
| Updated ERD and relational schema | Included in schema.md |
| Normalization and deliberate redundancy explanation | Included |
| Wireframes, navigation, and screen SQL | Included |
| Report narrative | Draft included; team-specific sections remain |
| Original interview recording | Interview complete. Include the recording in the submission. |
| Two-application comparison | Verification complete, as confirmed by the team. |
| Entity-count interpretation | Instructor confirmation required |
| Actual team contribution statement | Team must complete |
| 2–3-minute narrated demonstration video | Team must record using demo.md |
| Final PDF/Word formatting if required by instructor | Team must confirm preferred submission format |
| ZIP of runnable source | Generated in output/screenshelf-source.zip |

The course brief states a final deadline of 10 December 2026.
