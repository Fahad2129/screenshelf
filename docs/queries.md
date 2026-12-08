# SQL by application screen

All values shown as %s are bound through psycopg. Browser input is never concatenated into SQL. Each mutation commits or rolls back as a unit through the connection context manager.

## Discover and My watchlist — Read

Genre menus query `GENRE` and use `EXISTS` over `TITLE_GENRE JOIN TITLE` to find assignments for the selected media type. The catalog and box office resolve a submitted genre name or ID to allowed genre IDs and filter by `TITLE_GENRE.genre_id`. The external SQL export maps source genre names before loading them.

The browser uses `GET /api/catalog` for server-side search and 30-title pages. Search ranks exact title matches first, then title, alias, genre, and credited-person similarity; the selected sort breaks relevance ties. The query uses `EXISTS` subqueries for genre and credit matching, so multiple matching credits do not repeat a title. An exact person ID powers the filmography links. The watchlist dashboard groups the signed-in user's entries by status, and selecting a status filters the page. The legacy all-title endpoint serves the admin title selector.

The catalog view builds genres and counts from related tables. db.py joins it to only the signed-in user's watchlist:

```sql
SELECT c.*, w.status AS watch_status, w.last_episode_id
FROM catalog c
LEFT JOIN watchlist_entry w
  ON w.title_id=c.title_id AND w.user_id=%s
ORDER BY c.name;
```

The paginated endpoint applies sorting, category filters, and watchlist status in PostgreSQL. Discover uses a separate shelf query within the endpoint. It chooses up to three genres per category with at least six eligible titles and ranks six titles per genre using a window function. Search and the full catalog use a single grid, which keeps all titles accessible.

Featured picks are selected by exact title name from catalog search results. Discover links preserve the category, genre, person, search term, sort order, and page so the browser can restore the query when someone revisits a link.

## Title overview — Read

```sql
SELECT * FROM catalog WHERE title_id=%s;
SELECT * FROM episode WHERE title_id=%s ORDER BY season_no,episode_no;
SELECT c.*,p.name FROM credit c JOIN person p USING(person_id)
WHERE c.title_id=%s ORDER BY role_type,name;
SELECT * FROM box_office WHERE title_id=%s ORDER BY region,as_of_date DESC;
SELECT * FROM review_history WHERE title_id=%s ORDER BY created_at DESC;
```

The joins demonstrate resolving a title's credits and the user/title identities attached to a review. The Overview, Your progress, and Reviews tabs share the selected title.

The share action copies a URL containing the title's primary key. The application resolves it through the same title endpoint when the link is opened. “More in [genre]” uses the catalog's exact genre and category filters, then excludes the open title from the recommendations.

## Discovery and comparison

- The catalog binds genre, release-year range, runtime range, and box-office availability filters. Under the default sort, a case-insensitive exact title match precedes other matches. Watchlist sorting uses added_at or updated_at, falling back to added_at for older rows.
- Box Office selects the latest observation per film for one USD market and Box Office Mojo gross type. A window function ranks the selected figures by gross. Lifetime and release-group figures have separate rankings.
- A two-film comparison reads each film's detail endpoint. The UI aligns box-office figures only when market, currency, gross type, and recorded dates match.
- Continue watching reads the signed-in user's Watching entries. A lateral query finds the next available episode by season and episode number. Catalog episode counts describe available metadata.
- The Reviews tab groups review rows by rating in PostgreSQL and displays the distribution alongside the existing title average.
- Title details fetch sourced audience scores with `SELECT provider, score, vote_count, source_url, retrieved_on FROM external_rating WHERE title_id=%s ORDER BY provider`. The review trigger calculates the ScreenShelf average from local review rows. External scores never enter that average.
- The public homepage endpoint selects featured titles and six rows per shelf in one database query. Browser and CDN caches can reuse this response because it contains catalog fields only. Session, watchlist, and personalized recommendation data use separate requests.
- The active personalized recommender aggregates current `watchlist_entry` and `review` state with title-open events, then combines positive seeds with the active model version in `title_neighbors`. Signal aggregation reads the base review rows directly; it does not depend on `title_review_summary` or provider identity mappings. Upcoming, excluded-content, known, and dismissed titles are filtered in fresh results, cache hydration, and similar-title results. Impressions are neutral, and cache invalidation uses non-impression interaction-event IDs.
- The Popular row and no-history/model-unavailable fallback retain the existing audience-rating and box-office ranking: the balanced 60% audience, 30% liked/completed genre-affinity, and 10% latest comparable worldwide USD gross score. Audience scores combine the ScreenShelf review summary (falling back to the catalog rating) with available external ratings. Similar-title requests instead read neighbors for the current model version; the neighbor ranking does not use member signals, though member-known and dismissed titles are excluded.
- Box Office still ranks the latest observation per film for the selected market and gross type. Catalog sorting still uses external ratings. Members can dismiss picks using `recommendation_dismissal`; issue reports are upserted by user, title, and issue type, and the catalog quality screen lets administrators resolve them. Its other views show poster links missing from the index, possible duplicate titles, missing external scores, and titles with up to three listed episodes.
- Change history reads the latest 100 rows of admin_audit. Admin mutations identify their actor with a transaction-local setting. Triggers insert the resource, record key, operation, and changed field names in the same transaction. Field values stay out of the audit log.

## Account — Create, Read, Update

Registration signs the user in after the account insert succeeds. Registration and login use atomic counters in AUTH_THROTTLE to limit repeated attempts.

```sql
INSERT INTO users(username,email,password_hash) VALUES (%s,%s,%s) RETURNING user_id;
SELECT * FROM users WHERE lower(email)=lower(%s);
SELECT user_id,username,email,country,role FROM users WHERE user_id=%s;
UPDATE users SET username=%s,country=%s WHERE user_id=%s;
```

Registration hashes passwords before insertion. Login verifies the stored hash in Python. Session data stores the user's ID. The profile query deliberately omits password_hash. A public registration cannot choose a role. Logout clears the signed session.

## Watchlist and progress — Create, Update, Delete

`CALL advance_watch_progress(user_id, title_id, previous_episode_id, NULL)` locks the watchlist row with `FOR UPDATE`, checks the caller’s prior episode, finds the next listed episode, and advances progress. A conflicting request returns no new episode, which the API reports as HTTP 409.

```sql
INSERT INTO watchlist_entry(user_id,title_id,status,last_episode_id)
VALUES (%s,%s,%s,%s)
ON CONFLICT(user_id,title_id) DO UPDATE
SET status=excluded.status,last_episode_id=excluded.last_episode_id;

DELETE FROM watchlist_entry WHERE user_id=%s AND title_id=%s;
```

The upsert handles repeated saves without duplicate entries. The server supplies user_id. The composite episode foreign key rejects an episode from another title.

Continue Watching uses a lateral join to find the first catalog episode after the saved season and episode. It counts the catalog entries up to the saved episode to display progress. The quick **Mark watched** action updates the signed-in user's Watching entry only if its last episode still matches the value shown on the card. If another tab has already updated the entry, the app reloads progress and shows a conflict message.

## Review editor — Create, Update, Delete

```sql
SELECT title_id FROM title WHERE title_id=%s FOR NO KEY UPDATE;
CALL add_review(%s::bigint,%s::bigint,%s::integer,%s::text);
UPDATE review SET rating=%s,comment=%s WHERE user_id=%s AND title_id=%s;
DELETE FROM review WHERE user_id=%s AND title_id=%s;
```

The title lock serializes the application's writes before the trigger recomputes the average. The stored procedure inserts the review. The database enforces one review per user/title and a 1–10 rating. Every mutation fires the rating trigger. Member mutations always include the authenticated user's ID.

## My reviews — Read

```sql
SELECT * FROM review_history WHERE user_id=%s ORDER BY created_at DESC;
```

review_history joins REVIEW, TITLE, and USERS. Each history item opens its title's review editor.

## Admin — Create, Read, Update, Delete

app.py's RESOURCES mapping is the complete allowlist of resource tables and editable columns. The UI's resource selector controls which form is shown. The server separately checks the administrator role.

```sql
SELECT <allowed columns> FROM <allowed table> ORDER BY <primary key>;
INSERT INTO <allowed table> (<allowed fields>) VALUES (%s, ...) RETURNING <primary key>;
UPDATE <allowed table> SET <allowed field>=%s, ... WHERE <primary key>=%s RETURNING <primary key>;
DELETE FROM <allowed table> WHERE <primary key>=%s;
```

Identifiers are composed with psycopg.sql.Identifier from the fixed mapping. These are templates explaining the code's generated SQL, not literal statements to paste into PostgreSQL.

| Resource | Primary key | Editable columns |
| --- | --- | --- |
| Titles | title_id | name, format, is_anime, release_year, synopsis, runtime_min, age_rating, status |
| Episodes | episode_id | title_id, season_no, episode_no, name, duration_min, air_date |
| Genres | genre_id | genre_name |
| People | person_id | name, birth_date, nationality |
| Credits | credit_id | title_id, person_id, role_type, character_name |
| Box office | box_office_id | title_id, region, gross_amount, currency, as_of_date, source |
| Users | user_id | username, email, country; account creation uses registration |
| Reviews | review_id | Moderation supports reading and removing reviews |

User listings select user_id, username, email, country, role, joined_at. They never return the password hash. Admin accounts are protected from the member removal flow.

### Genre assignment

```sql
SELECT title_id FROM title WHERE title_id=%s FOR UPDATE;
DELETE FROM title_genre WHERE title_id=%s AND NOT (genre_id=ANY(%s::bigint[]));
INSERT INTO title_genre(title_id,genre_id)
SELECT %s,genre_id FROM unnest(%s::bigint[]) AS ids(genre_id)
ON CONFLICT DO NOTHING;
```

The title lock serializes concurrent assignment. Delete and reinsert happen in a single transaction, so an invalid genre causes the entire reassignment to roll back.

## Setup and administration commands

manage.py checks pg_database for the configured database and creates it if absent. The database name is composed as an identifier. Setup and upgrade check to_regclass('screenshelf.title'), then apply schema.sql when needed, application.sql, and catalog_integrity.sql. Catalog rows are loaded separately from the generated external SQL export.

The explicit admin command runs:

```sql
UPDATE users SET role='Admin' WHERE lower(email)=lower(%s);
```

Full DDL, trigger bodies, and procedure bodies are provided in the database directory. Catalog rows come from the external SQL export.
