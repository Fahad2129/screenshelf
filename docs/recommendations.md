# Recommendations

ScreenShelf builds title-to-title neighbors offline and serves them using PostgreSQL
and lightweight Python. The web runtime installs only `requirements.txt`; the
separate `requirements-train.txt` contains NumPy, SciPy, scikit-learn, and
sentence-transformers. Sentence embeddings use `all-MiniLM-L6-v2`. The app serves
popular catalog titles until a model has been trained.

## Catalog and signals

Training reads `screenshelf.title` (`title_id`, `name`, `format`, `is_anime`,
`release_year`, `synopsis`, `status`), `screenshelf.title_genre` and
`screenshelf.genre`, and `screenshelf.credit` (`person_id`, `role_type`). Each title
is a possible source; Upcoming titles are excluded from neighbor candidates.
Genres, actor/actress credits, and creator/director/writer/screenwriter/author
credits contribute metadata. Production companies are not represented.

At request time, the member's current `watchlist_entry` and `review` state is
combined with title opens from `interaction_event`. The event table is a change log,
not a store of signal strengths: watchlist and review changes are recorded by
database triggers, while opens and impressions are recorded by the API. Open events
for one member/title are deduplicated for 30 minutes. Impressions have zero signal
and do not make titles known or invalidate cached results.

Signal strengths are:

| Signal | Strength |
| --- | ---: |
| Plan to Watch | 0.25 |
| Watching | 1.5 |
| Completed | 3.0 |
| Episode progress | `min(0.35 + watched_episode_count / 20, 2.0)` |
| Review rating 7–10 | `(rating - 6) * 0.75` |
| Title open | 0.35 per open, capped at 1.5 |

Progress and title opens are added to the current watchlist/review strengths.
Dropped status or a review below 7 suppresses all positive signals for that
member/title. A title in the member's watchlist, reviews, or title-open history is
never recommended. Adult, Hentai, and Ecchi titles and Upcoming titles are excluded.

## Model, rows, and cache

Metadata tokens are weighted by group before dimensionality reduction and L2
normalization. When available, synopsis embeddings supplement metadata similarity.
Training writes a new `model_version` to `title_neighbors` and swaps
`recommender_model_state` in one transaction; old neighbor versions are then
removed. The runtime role has read-only access to model state and neighbors.

Personalized results include Top picks, up to three “Because…” rows, and a Popular
row. The API retains the flattened `items` array for compatibility. `match_score`
is a relative ranking aid within its row, not a probability.

`user_recommendations` stores only title IDs, row metadata, seed IDs, and relative
scores. A cache entry expires after 24 hours, a model-version change, any new
watchlist/review event, or three new title opens. On a hit, item data is rehydrated
from the current catalog and titles that have become known, upcoming, or deleted
are removed. Impressions are written on both hits and misses.

## Commands

Upgrade the database before training:

    python manage.py upgrade
    python manage.py train_embeddings

Training requires the schema-owner account. `python manage.py train_embeddings
--dry-run` computes statistics without writing model rows; `--no-synopsis` omits
sentence embeddings. `python manage.py eval_recommender` evaluates locally against
the disposable `screenshelf_verification` database and performs no model writes.
Popularity includes the latest positive Worldwide USD box-office report from TMDB or Wikidata. When both have the same report dates, TMDB is preferred. This updates the existing popularity fallback and invalidates cached recommendation rows; it does not change the trained embeddings or personalization weights. Run `python manage.py train_embeddings` after importing a new catalog to include new titles in title-neighbor recommendations.
