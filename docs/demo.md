# 2–3-minute demonstration script

Prepare a registered member and an administrator using the README. Keep pgAdmin open beside the browser. Use temporary review text and remove it after recording if desired.

| Time | Demonstration |
| --- | --- |
| 0:00–0:20 | Introduce ScreenShelf and the interview's request for traceable regional box office figures. Search for Spirited Away, open its details, and show territory amounts and source links. |
| 0:20–0:45 | Sign in. Find Chernobyl, add it to My watchlist, select Watching, and choose episode two. Save and revisit the watchlist to show persisted status. |
| 0:45–1:20 | Publish a rating and review. Show the average change, edit the rating, and explain one review per user/title. Open My reviews and return to the editor. |
| 1:20–1:55 | Sign in as admin. Add or edit a title or sourced box office row. Show genre assignment and explain the foreign-key restrictions on series/movie data. |
| 1:55–2:25 | In pgAdmin, show the watchlist/review rows and catalog view. Explain the stored procedure, trigger, parameterized queries, and transaction boundaries. |
| 2:25–2:50 | Briefly show the ERD and discuss why many-to-many relationships use associative tables. Credit the actual team work and data sources. |

Useful verification queries:

```sql
SELECT username,t.name,w.status,w.last_episode_id
FROM screenshelf.watchlist_entry w
JOIN screenshelf.users USING(user_id)
JOIN screenshelf.title t USING(title_id);

SELECT title_name,username,rating,comment
FROM screenshelf.review_history;

SELECT name,avg_rating,review_count FROM screenshelf.catalog
WHERE review_count>0;
```

Attach the original interview recording separately. Confirm the instructor's entity-count interpretation and fill the team's contribution table before submission.
