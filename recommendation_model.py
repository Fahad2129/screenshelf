"""Lightweight SQL-backed recommendation serving and cache assembly."""
from datetime import datetime, timedelta, timezone
import json
import logging
import time

LOGGER = logging.getLogger(__name__)

SEED_LIMIT = 10
BECAUSE_ROWS = 3
BECAUSE_ROW_SIZE = 12
MIN_ROW_ITEMS = 4
TOP_PICKS_SIZE = 24
POPULAR_SIZE = 12
CACHE_TTL_HOURS = 24
OPEN_EVENTS_TO_INVALIDATE = 3
MIN_CACHED_ITEMS_AFTER_FILTER = 12
POPULAR_RANKING_VERSION = "harvest-box-office-v2"


def cache_is_fresh(cache, model_version, now, new_events):
    """Return whether an entry passes version, TTL, and non-impression checks."""
    if not cache or cache.get("model_version") != model_version:
        return False
    computed_at = cache.get("computed_at")
    if computed_at is None:
        return False
    if computed_at.tzinfo is None:
        computed_at = computed_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if now - computed_at > timedelta(hours=CACHE_TTL_HOURS):
        return False
    opens = 0
    for event in new_events:
        event_type = event["event_type"]
        if event_type == "impression":
            continue
        if event_type != "title_open":
            return False
        opens += 1
    return opens < OPEN_EVENTS_TO_INVALIDATE


def _available(title, known_ids):
    return (
        title is not None
        and int(title["title_id"]) not in known_ids
        and title.get("status") != "Upcoming"
    )


def _relative_items(items, score_key):
    maximum = max((float(item[score_key]) for item in items), default=0)
    result = []
    for item in items:
        row = dict(item)
        row["match_score"] = round(100 * float(item[score_key]) / maximum) if maximum else 0
        result.append(row)
    return result


def assemble_recommendations(seeds, neighbors, titles_by_id, known_ids, popular_titles,
                             model_version):
    """Build Top picks, reason rows, and a deduplicated Popular row."""
    known_ids = {int(value) for value in known_ids}
    shown = set(known_ids)
    seed_strength = {int(seed["title_id"]): float(seed["strength"]) for seed in seeds}
    aggregate = {}
    by_seed = {}
    for neighbor in neighbors:
        seed_id = int(neighbor["title_id"])
        candidate_id = int(neighbor["neighbor_id"])
        score = float(neighbor["score"])
        title = titles_by_id.get(candidate_id)
        if seed_id not in seed_strength or not _available(title, known_ids) or score <= 0:
            continue
        by_seed.setdefault(seed_id, []).append(neighbor)
        aggregate[candidate_id] = aggregate.get(candidate_id, 0.0) + seed_strength[seed_id] * score

    ranked = sorted(
        aggregate.items(),
        key=lambda pair: (
            -pair[1],
            -(float(titles_by_id[pair[0]].get("avg_rating") or 0)),
            -(int(titles_by_id[pair[0]].get("review_count") or 0)),
            str(titles_by_id[pair[0]]["name"]).casefold(),
            pair[0],
        ),
    )[:TOP_PICKS_SIZE]
    rows = []
    top_items = []
    for title_id, score in ranked:
        item = dict(titles_by_id[title_id])
        item["_ranking_score"] = score
        top_items.append(item)
        shown.add(title_id)
    if top_items:
        top_items = _relative_items(top_items, "_ranking_score")
        for item in top_items:
            item.pop("_ranking_score", None)
        rows.append({
            "id": "top-picks",
            "kind": "top_picks",
            "title": "Top picks for you",
            "items": top_items,
        })

    reason_priority = {"watched": 0, "liked": 0, "watchlist": 1, "opened": 2}
    ordered_seeds = sorted(
        seeds,
        key=lambda seed: (
            reason_priority.get(seed["reason"], 3),
            -float(seed["strength"]),
            int(seed["title_id"]),
        ),
    )
    for seed in ordered_seeds:
        if sum(row["kind"] == "because" for row in rows) >= BECAUSE_ROWS:
            break
        seed_id = int(seed["title_id"])
        seed_title = titles_by_id.get(seed_id)
        if seed_title is None:
            continue
        related = sorted(by_seed.get(seed_id, ()), key=lambda row: (int(row["rank"]), int(row["neighbor_id"])))
        selected = []
        for neighbor in related:
            candidate_id = int(neighbor["neighbor_id"])
            if candidate_id in shown or not _available(titles_by_id.get(candidate_id), known_ids):
                continue
            if any(int(item["title_id"]) == candidate_id for item in selected):
                continue
            item = dict(titles_by_id[candidate_id])
            item["_ranking_score"] = float(neighbor["score"])
            selected.append(item)
            if len(selected) == BECAUSE_ROW_SIZE:
                break
        if len(selected) < MIN_ROW_ITEMS:
            continue
        shown.update(int(item["title_id"]) for item in selected)
        selected = _relative_items(selected, "_ranking_score")
        for item in selected:
            item.pop("_ranking_score", None)
        reason = seed["reason"]
        verb = {
            "watched": "Because you watched ",
            "liked": "Because you liked ",
            "watchlist": "Because ",
            "opened": "Because you looked at ",
        }[reason]
        heading = (
            verb + str(seed_title["name"]) + " is on your watchlist"
            if reason == "watchlist" else verb + str(seed_title["name"])
        )
        rows.append({
            "id": "because-" + str(seed_id),
            "kind": "because",
            "title": heading,
            "reason": reason,
            "seed": {"id": seed_id, "title": seed_title["name"]},
            "items": selected,
        })

    personalized = bool(top_items or any(row["kind"] == "because" for row in rows))
    popular_limit = POPULAR_SIZE if personalized else TOP_PICKS_SIZE
    popular = []
    for title in popular_titles:
        title_id = int(title["title_id"])
        if title_id in shown or not _available(title, known_ids):
            continue
        item = dict(title)
        item["match_score"] = None
        popular.append(item)
        shown.add(title_id)
        if len(popular) == popular_limit:
            break
    if popular:
        rows.append({
            "id": "popular",
            "kind": "popular",
            "title": "Popular right now",
            "items": popular,
        })
    items = []
    emitted = set()
    for row in rows:
        for item in row["items"]:
            title_id = int(item["title_id"])
            if title_id not in emitted:
                items.append(item)
                emitted.add(title_id)
    return {
        "personalized": personalized,
        "model": "embedding-neighbors" if top_items else "catalog-popularity",
        "model_version": model_version,
        "rows": rows,
        "items": items,
    }


def cache_payload(response):
    """Keep only ids, relative scores, and row metadata in persistent cache."""
    return {
        "rows": [
            {
                "id": row["id"],
                "kind": row["kind"],
                **({"reason": row["reason"], "seed_id": row["seed"]["id"]}
                   if row["kind"] == "because" else {}),
                "items": [
                    {"title_id": int(item["title_id"]), "match_score": item.get("match_score")}
                    for item in row["items"]
                ],
            }
            for row in response["rows"]
        ]
    }


def hydrate_cached_payload(payload, titles_by_id, known_ids, model_version):
    """Restore cached title ids, applying current catalog and eligibility filters."""
    known_ids = {int(value) for value in known_ids}
    rows = []
    shown = set(known_ids)
    for stored in payload.get("rows", ()):
        items = []
        for entry in stored.get("items", ()):
            title_id = int(entry["title_id"])
            title = titles_by_id.get(title_id)
            if title_id in shown or not _available(title, known_ids):
                continue
            item = dict(title)
            item["match_score"] = entry.get("match_score")
            items.append(item)
            shown.add(title_id)
        if len(items) < MIN_ROW_ITEMS:
            continue
        row = {
            "id": stored["id"],
            "kind": stored["kind"],
            "title": (
                "Top picks for you" if stored["kind"] == "top_picks"
                else "Popular right now" if stored["kind"] == "popular"
                else ""
            ),
            "items": items,
        }
        if stored["kind"] == "because":
            seed_id = int(stored["seed_id"])
            seed_title = titles_by_id.get(seed_id)
            if seed_title is None or seed_title.get("status") == "Upcoming":
                continue
            reason = stored["reason"]
            verb = {
                "watched": "Because you watched ",
                "liked": "Because you liked ",
                "watchlist": "Because ",
                "opened": "Because you looked at ",
            }[reason]
            row["title"] = (
                verb + str(seed_title["name"]) + " is on your watchlist"
                if reason == "watchlist" else verb + str(seed_title["name"])
            )
            row["reason"] = reason
            row["seed"] = {"id": seed_id, "title": seed_title["name"]}
        rows.append(row)
    if not rows or rows[0]["kind"] != "top_picks" or len(rows[0]["items"]) < MIN_CACHED_ITEMS_AFTER_FILTER:
        return None
    flattened = []
    ids = set()
    for row in rows:
        for item in row["items"]:
            title_id = int(item["title_id"])
            if title_id not in ids:
                flattened.append(item)
                ids.add(title_id)
    return {
        "personalized": True,
        "model": "embedding-neighbors",
        "model_version": model_version,
        "rows": rows,
        "items": flattened,
    }


SIGNALS_SQL = """
WITH progress AS (
    SELECT w.user_id, w.title_id,
           count(e.episode_id) FILTER (
               WHERE (e.season_no,e.episode_no) <= (last.season_no,last.episode_no)
           )::integer AS watched_episode_count
    FROM watchlist_entry w
    JOIN episode last ON last.title_id=w.title_id AND last.episode_id=w.last_episode_id
    JOIN episode e ON e.title_id=w.title_id
    WHERE w.user_id=%s
    GROUP BY w.user_id,w.title_id,last.season_no,last.episode_no
), opened AS (
    SELECT title_id,count(*)::integer AS open_count
    FROM interaction_event
    WHERE user_id=%s AND event_type='title_open'
    GROUP BY title_id
), signal_titles AS (
    SELECT title_id FROM watchlist_entry WHERE user_id=%s
    UNION SELECT title_id FROM review WHERE user_id=%s
    UNION SELECT title_id FROM opened
)
SELECT t.title_id,t.name AS title_name,
       w.status::text AS status,r.rating,
       COALESCE(p.watched_episode_count,0) AS watched_episode_count,
       COALESCE(o.open_count,0) AS open_count,
       true AS known,
       CASE
         WHEN w.status='Dropped' OR r.rating < 7 THEN 0.0
         ELSE
           CASE w.status
             WHEN 'Plan to Watch' THEN 0.25
             WHEN 'Watching' THEN 1.5
             WHEN 'Completed' THEN 3.0
             ELSE 0.0
           END
           + CASE WHEN r.rating >= 7 THEN (r.rating-6)*0.75 ELSE 0.0 END
           + CASE WHEN COALESCE(p.watched_episode_count,0)>0
                  THEN LEAST(0.35 + p.watched_episode_count/20.0,2.0) ELSE 0.0 END
           + LEAST(COALESCE(o.open_count,0)*0.35,1.5)
       END AS strength
FROM signal_titles s
JOIN title t USING (title_id)
LEFT JOIN watchlist_entry w ON w.user_id=%s AND w.title_id=s.title_id
LEFT JOIN review r ON r.user_id=%s AND r.title_id=s.title_id
LEFT JOIN progress p ON p.user_id=%s AND p.title_id=s.title_id
LEFT JOIN opened o ON o.title_id=s.title_id
"""

KNOWN_SQL = """
SELECT title_id FROM watchlist_entry WHERE user_id=%s
UNION SELECT title_id FROM review WHERE user_id=%s
UNION SELECT title_id FROM interaction_event
      WHERE user_id=%s AND event_type='title_open'
UNION SELECT title_id FROM recommendation_dismissal WHERE user_id=%s
"""

CATALOG_FOR_IDS_SQL = """
SELECT c.* FROM catalog c WHERE c.title_id=ANY(%s::bigint[])
"""

POPULAR_SQL = """
WITH liked AS (
    SELECT title_id FROM review WHERE user_id=%s AND rating >= 7
    UNION
    SELECT w.title_id FROM watchlist_entry w
    WHERE w.user_id=%s AND w.status='Completed'
      AND NOT EXISTS (
          SELECT FROM review r
          WHERE r.user_id=w.user_id AND r.title_id=w.title_id AND r.rating < 7
      )
), preferred AS (
    SELECT tg.genre_id,count(*) AS liked_titles
    FROM title_genre tg JOIN liked USING (title_id)
    GROUP BY tg.genre_id
), genre_matches AS (
    SELECT tg.title_id,max(p.liked_titles) AS affinity
    FROM title_genre tg JOIN preferred p USING (genre_id)
    GROUP BY tg.title_id
), outside_scores AS (
    SELECT title_id,avg(score) AS score
    FROM external_rating
    GROUP BY title_id
), grosses AS (
    SELECT DISTINCT ON (title_id) title_id,gross_amount
    FROM box_office
    WHERE region='Worldwide' AND currency='USD' AND gross_amount>0
      AND source IN ('TMDB','Wikidata')
    ORDER BY title_id,retrieved_on DESC,as_of_date DESC NULLS LAST,
             CASE source WHEN 'TMDB' THEN 0 ELSE 1 END,box_office_id DESC
), ranked AS (
    SELECT t.title_id,
           0.60 * COALESCE(
               (COALESCE(summary.avg_rating,t.avg_rating)+external_ratings.score)/2,
               summary.avg_rating,t.avg_rating,external_ratings.score,5
           ) / 10
           + 0.30 * LEAST(COALESCE(matches.affinity,0),3) / 3.0
           + 0.10 * LEAST(
               ln(1+COALESCE(gross.gross_amount,0))/ln(10000000001.0),1
           ) AS score
    FROM title t
    LEFT JOIN title_review_summary summary USING (title_id)
    LEFT JOIN outside_scores external_ratings USING (title_id)
    LEFT JOIN genre_matches matches USING (title_id)
    LEFT JOIN grosses gross USING (title_id)
    WHERE t.status <> 'Upcoming'
      AND NOT (t.title_id=ANY(%s::bigint[]))
      AND NOT EXISTS (
          SELECT FROM title_genre tg JOIN genre g USING (genre_id)
          WHERE tg.title_id=t.title_id
            AND lower(btrim(g.genre_name)) IN ('adult','hentai','ecchi')
      )
      AND NOT EXISTS (
          SELECT FROM recommendation_dismissal d
          WHERE d.title_id=t.title_id AND d.user_id=%s
      )
      AND (
          summary.avg_rating IS NOT NULL OR t.avg_rating IS NOT NULL
          OR external_ratings.score IS NOT NULL OR gross.gross_amount IS NOT NULL
          OR matches.affinity IS NOT NULL
      )
)
SELECT c.*
FROM ranked JOIN catalog c USING (title_id)
ORDER BY ranked.score DESC,c.name,c.title_id
LIMIT %s
"""

NEIGHBORS_SQL = """
SELECT n.title_id,n.neighbor_id,n.rank,n.score
FROM title_neighbors n
JOIN title t ON t.title_id=n.neighbor_id
WHERE n.model_version=%s AND n.title_id=ANY(%s::bigint[])
  AND t.status <> 'Upcoming'
  AND NOT EXISTS (
      SELECT FROM title_genre tg JOIN genre g USING (genre_id)
      WHERE tg.title_id=t.title_id
        AND lower(btrim(g.genre_name)) IN ('adult','hentai','ecchi')
  )
  AND NOT (n.neighbor_id=ANY(%s::bigint[]))
ORDER BY n.title_id,n.rank
"""


def _known_ids(connection, user_id):
    rows = connection.execute(KNOWN_SQL, (user_id, user_id, user_id, user_id)).fetchall()
    return {int(row["title_id"]) for row in rows}


def _hydrate(connection, title_ids, known_ids):
    rows = connection.execute(CATALOG_FOR_IDS_SQL, (list(title_ids),)).fetchall() if title_ids else []
    return {int(row["title_id"]): row for row in rows}


def _popular(connection, user_id, known_ids, size):
    return connection.execute(
        POPULAR_SQL, (user_id, user_id, list(known_ids), user_id, size)
    ).fetchall()


def _record_cache(connection, user_id, response, model_version, based_on_event_id):
    connection.execute(
        """INSERT INTO user_recommendations
           (user_id,payload,based_on_event_id,model_version,computed_at)
           VALUES (%s,%s::jsonb,%s,%s,now())
           ON CONFLICT (user_id) DO UPDATE SET
           payload=excluded.payload,based_on_event_id=excluded.based_on_event_id,
           model_version=excluded.model_version,computed_at=excluded.computed_at""",
        (user_id, json.dumps(cache_payload(response)), based_on_event_id, model_version),
    )


def _similar_recommendations(connection, user_id, title_id, model_version, started):
    known_ids = _known_ids(connection, user_id)
    seed_title = _hydrate(connection, [title_id], known_ids).get(int(title_id))
    trained = bool(model_version and connection.execute(
        "SELECT EXISTS(SELECT FROM title_neighbors WHERE model_version=%s) AS present",
        (model_version,),
    ).fetchone()["present"])
    neighbors = connection.execute(
        NEIGHBORS_SQL, (model_version, [title_id], list(known_ids))
    ).fetchall() if trained else []
    titles_by_id = _hydrate(connection, [int(row["neighbor_id"]) for row in neighbors], known_ids)
    selected = []
    seen = set()
    for neighbor in neighbors:
        neighbor_id = int(neighbor["neighbor_id"])
        title = titles_by_id.get(neighbor_id)
        if neighbor_id in seen or not _available(title, known_ids):
            continue
        seen.add(neighbor_id)
        item = dict(title)
        item["_ranking_score"] = float(neighbor["score"])
        selected.append(item)
        if len(selected) == BECAUSE_ROW_SIZE:
            break
    items = _relative_items(selected, "_ranking_score")
    for item in items:
        item.pop("_ranking_score", None)
    seed_name = str(seed_title["name"]) if seed_title else "this title"
    row = {
        "id": "similar-" + str(title_id),
        "kind": "similar",
        "title": "Similar to " + seed_name,
        "items": items,
    }
    if seed_title:
        row["seed"] = {"id": int(title_id), "title": seed_title["name"]}
    response = {
        "personalized": bool(items),
        "model": "embedding-neighbors",
        "model_version": model_version,
        "rows": [row],
        "items": items,
    }
    _log_request(started, False)
    return response


def recommendations_for_member(connection, user_id, similar_title_id=None):
    started = time.monotonic()
    state = connection.execute(
        "SELECT model_version FROM recommender_model_state WHERE singleton=true"
    ).fetchone()
    model_version = state["model_version"] if state else None
    cache_version = "{}:{}".format(model_version or "catalog", POPULAR_RANKING_VERSION)
    if similar_title_id is not None:
        return _similar_recommendations(
            connection, user_id, similar_title_id, model_version, started
        )
    trained = bool(model_version and connection.execute(
        "SELECT EXISTS(SELECT FROM title_neighbors WHERE model_version=%s) AS present",
        (model_version,),
    ).fetchone()["present"])
    if not trained:
        LOGGER.warning("Recommendation model unavailable; serving catalog popularity")
        known_ids = _known_ids(connection, user_id)
        titles = _popular(connection, user_id, known_ids, TOP_PICKS_SIZE)
        response = assemble_recommendations([], [], {}, known_ids, titles, model_version)
        response["personalized"] = False
        response["model"] = "catalog-popularity"
        _log_request(started, False)
        return response

    cache = connection.execute(
        """SELECT payload,based_on_event_id,model_version,computed_at
           FROM user_recommendations WHERE user_id=%s""",
        (user_id,),
    ).fetchone()
    cache_hit = False
    if cache:
        new_events = connection.execute(
            """SELECT event_type FROM interaction_event
               WHERE user_id=%s AND id>%s AND event_type<>'impression' ORDER BY id""",
            (user_id, cache["based_on_event_id"]),
        ).fetchall()
        freshness = {
            "model_version": cache["model_version"],
            "computed_at": cache["computed_at"],
        }
        now = datetime.now(timezone.utc)
        if cache_is_fresh(freshness, cache_version, now, new_events):
            known_ids = _known_ids(connection, user_id)
            stored_ids = {
                int(item["title_id"])
                for row in cache["payload"].get("rows", ())
                for item in row.get("items", ())
            }
            seed_ids = {
                int(row["seed_id"]) for row in cache["payload"].get("rows", ())
                if row.get("seed_id") is not None
            }
            titles = _hydrate(connection, stored_ids | seed_ids, known_ids)
            response = hydrate_cached_payload(
                cache["payload"], titles, known_ids, model_version
            )
            if response is not None:
                cache_hit = True
                _log_request(started, cache_hit)
                return response

    signal_rows = connection.execute(
        SIGNALS_SQL, (user_id, user_id, user_id, user_id, user_id, user_id, user_id)
    ).fetchall()
    known_ids = _known_ids(connection, user_id)
    seeds = []
    for row in signal_rows:
        strength = float(row["strength"])
        if strength <= 0:
            continue
        status = row["status"]
        progress = int(row["watched_episode_count"])
        rating = row["rating"]
        if status in ("Completed", "Watching") or progress > 0:
            reason = "watched"
        elif rating is not None and rating >= 7:
            reason = "liked"
        elif status == "Plan to Watch":
            reason = "watchlist"
        else:
            reason = "opened"
        seeds.append({
            "title_id": int(row["title_id"]),
            "strength": strength,
            "reason": reason,
        })
    seeds.sort(key=lambda seed: (-seed["strength"], seed["title_id"]))
    seeds = seeds[:SEED_LIMIT]
    if not seeds:
        titles = _popular(connection, user_id, known_ids, TOP_PICKS_SIZE)
        response = assemble_recommendations([], [], {}, known_ids, titles, model_version)
        response["personalized"] = False
        response["model"] = "catalog-popularity"
        _log_request(started, False)
        return response

    neighbors = connection.execute(
        NEIGHBORS_SQL,
        (model_version, [seed["title_id"] for seed in seeds], list(known_ids)),
    ).fetchall()
    needed_ids = set(known_ids)
    needed_ids.update(seed["title_id"] for seed in seeds)
    needed_ids.update(int(row["neighbor_id"]) for row in neighbors)
    titles_by_id = _hydrate(connection, needed_ids, known_ids)
    for row in signal_rows:
        if int(row["title_id"]) in {seed["title_id"] for seed in seeds}:
            titles_by_id[int(row["title_id"])] = {
                "title_id": int(row["title_id"]),
                "name": row["title_name"],
                "status": None,
            }
    popular_titles = _popular(connection, user_id, known_ids, 128)
    response = assemble_recommendations(
        seeds, neighbors, titles_by_id, known_ids, popular_titles, model_version
    )
    if response["personalized"]:
        latest_event = connection.execute(
            """SELECT COALESCE(max(id),0) AS id FROM interaction_event
               WHERE user_id=%s AND event_type<>'impression'""",
            (user_id,),
        ).fetchone()["id"]
        _record_cache(connection, user_id, response, cache_version, latest_event)
    _log_request(started, False)
    return response


def _log_request(started, cache_hit):
    LOGGER.info(
        "Recommendation request cache_%s duration_ms=%d",
        "hit" if cache_hit else "miss",
        round((time.monotonic() - started) * 1000),
    )
