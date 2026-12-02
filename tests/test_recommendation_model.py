import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recommendation_model import (
    MIN_ROW_ITEMS,
    CATALOG_FOR_IDS_SQL,
    KNOWN_SQL,
    NEIGHBORS_SQL,
    _similar_recommendations,
    assemble_recommendations,
    cache_is_fresh,
    cache_payload,
    hydrate_cached_payload,
)


class CacheFreshness(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.cache = {"model_version": "v1", "computed_at": self.now}

    def test_model_version_and_ttl(self):
        self.assertFalse(cache_is_fresh(self.cache, "v2", self.now, []))
        expired = dict(self.cache, computed_at=self.now - timedelta(hours=25))
        self.assertFalse(cache_is_fresh(expired, "v1", self.now, []))
        self.assertTrue(cache_is_fresh(self.cache, "v1", self.now, []))

    def test_new_events_and_impressions(self):
        self.assertFalse(cache_is_fresh(
            self.cache, "v1", self.now, [{"event_type": "watchlist_change"}]
        ))
        self.assertTrue(cache_is_fresh(
            self.cache, "v1", self.now,
            [{"event_type": "title_open"}, {"event_type": "title_open"}],
        ))
        self.assertFalse(cache_is_fresh(
            self.cache, "v1", self.now,
            [{"event_type": "title_open"}] * 3,
        ))
        self.assertTrue(cache_is_fresh(
            self.cache, "v1", self.now,
            [{"event_type": "impression"}] * 5,
        ))


def title(title_id, name=None, status="Released", rating=None, review_count=0):
    return {
        "title_id": title_id,
        "name": name or "Title {}".format(title_id),
        "status": status,
        "avg_rating": rating,
        "review_count": review_count,
    }


class RowAssembly(unittest.TestCase):
    def setUp(self):
        self.seeds = [
            {"title_id": 1, "strength": 3.0, "reason": "watched"},
            {"title_id": 2, "strength": 2.0, "reason": "liked"},
            {"title_id": 3, "strength": 1.0, "reason": "watchlist"},
        ]
        self.titles = {seed["title_id"]: title(seed["title_id"]) for seed in self.seeds}
        self.neighbors = []
        for rank in range(1, 41):
            candidate_id = 100 + rank
            self.titles[candidate_id] = title(candidate_id, rating=9 - rank / 10, review_count=rank)
            self.neighbors.append({
                "title_id": 1, "neighbor_id": candidate_id, "rank": rank,
                "score": 1 - rank / 100,
            })
        self.neighbors.append({
            "title_id": 2, "neighbor_id": 101, "rank": 1, "score": 0.8,
        })
        self.neighbors.append({
            "title_id": 2, "neighbor_id": 103, "rank": 2, "score": 0.8,
        })
        for rank in range(1, 41):
            candidate_id = 200 + rank
            self.titles[candidate_id] = title(candidate_id)
            self.neighbors.append({
                "title_id": 2, "neighbor_id": candidate_id, "rank": rank,
                "score": 0.5 - rank / 1000,
            })
        for rank in range(1, 41):
            candidate_id = 300 + rank
            self.titles[candidate_id] = title(candidate_id)
            self.neighbors.append({
                "title_id": 3, "neighbor_id": candidate_id, "rank": rank, "score": .9,
            })
        self.popular = [title(600 + rank) for rank in range(1, 10)]
        self.titles.update({row["title_id"]: row for row in self.popular})

    def test_scoring_rows_reasons_known_filter_and_dedup(self):
        known = {101}
        self.titles[102]["status"] = "Upcoming"
        response = assemble_recommendations(
            self.seeds, self.neighbors, self.titles, known, self.popular, "v1"
        )
        self.assertEqual(response["rows"][0]["id"], "top-picks")
        self.assertEqual(response["rows"][0]["title"], "Top picks for you")
        top = {item["title_id"]: item for item in response["rows"][0]["items"]}
        self.assertNotIn(101, top)
        self.assertNotIn(102, top)
        self.assertNotIn(1, top)
        self.assertEqual(top[103]["match_score"], 100)
        self.assertEqual(top[104]["match_score"], 64)
        because = [row for row in response["rows"] if row["kind"] == "because"]
        self.assertEqual([row["reason"] for row in because], ["watched", "liked", "watchlist"])
        self.assertEqual(because[0]["title"], "Because you watched Title 1")
        self.assertEqual(because[2]["title"], "Because Title 3 is on your watchlist")
        shown = [item["title_id"] for row in response["rows"] for item in row["items"]]
        self.assertEqual(len(shown), len(set(shown)))
        self.assertEqual(because[0]["items"][0]["match_score"], 100)
        self.assertTrue(all(item.get("match_score") is None
                            for item in response["rows"][-1]["items"]))

    def test_opened_reason_and_short_row_drop(self):
        seed = {"title_id": 9, "strength": .35, "reason": "opened"}
        titles = {9: title(9)}
        neighbors = []
        for rank in range(1, MIN_ROW_ITEMS):
            titles[400 + rank] = title(400 + rank)
            neighbors.append({
                "title_id": 9, "neighbor_id": 400 + rank, "rank": rank, "score": .9,
            })
        response = assemble_recommendations([seed], neighbors, titles, set(), [], "v1")
        self.assertFalse(any(row["kind"] == "because" for row in response["rows"]))

        for rank in range(MIN_ROW_ITEMS, 31):
            titles[400 + rank] = title(400 + rank)
            neighbors.append({
                "title_id": 9, "neighbor_id": 400 + rank, "rank": rank, "score": .8,
            })
        response = assemble_recommendations([seed], neighbors, titles, set(), [], "v1")
        because = next(row for row in response["rows"] if row["kind"] == "because")
        self.assertEqual(because["reason"], "opened")
        self.assertEqual(because["title"], "Because you looked at Title 9")

    def test_cached_hydration_drops_short_rows_and_known_titles(self):
        response = assemble_recommendations(
            self.seeds, self.neighbors, self.titles, set(), self.popular, "v1"
        )
        payload = cache_payload(response)
        top = next(row for row in payload["rows"] if row["kind"] == "top_picks")
        top["items"] = top["items"][:13]
        for because in (row for row in payload["rows"] if row["kind"] == "because"):
            because["items"] = because["items"][:3]
        stored_ids = {
            entry["title_id"] for row in payload["rows"] for entry in row["items"]
        }
        stored_ids.update(row["seed_id"] for row in payload["rows"] if row.get("seed_id"))
        hydrated = hydrate_cached_payload(
            payload, {key: self.titles[key] for key in stored_ids}, {top["items"][0]["title_id"]}, "v1"
        )
        self.assertIsNotNone(hydrated)
        self.assertFalse(any(row["kind"] == "because" for row in hydrated["rows"]))
        self.assertEqual(len(hydrated["rows"][0]["items"]), 12)

    def test_dismissed_title_is_excluded_during_cached_hydration(self):
        response = assemble_recommendations(
            self.seeds, self.neighbors, self.titles, set(), self.popular, "v1"
        )
        payload = cache_payload(response)
        top = next(row for row in payload["rows"] if row["kind"] == "top_picks")
        dismissed_id = top["items"][0]["title_id"]
        stored_ids = {
            entry["title_id"] for row in payload["rows"] for entry in row["items"]
        }
        stored_ids.update(row["seed_id"] for row in payload["rows"] if row.get("seed_id"))
        hydrated = hydrate_cached_payload(
            payload, {key: self.titles[key] for key in stored_ids}, {dismissed_id}, "v1"
        )
        self.assertIsNotNone(hydrated)
        self.assertNotIn(
            dismissed_id,
            [item["title_id"] for row in hydrated["rows"] for item in row["items"]],
        )


class SimilarRecommendations(unittest.TestCase):
    def test_uses_current_neighbors_and_filters_member_known_titles(self):
        class Result:
            def __init__(self, rows):
                self.rows = rows

            def fetchall(self):
                return self.rows

            def fetchone(self):
                return self.rows[0]

        class Connection:
            def __init__(self):
                self.neighbor_params = None

            def execute(self, query, params):
                if query == KNOWN_SQL:
                    return Result([{"title_id": 2}, {"title_id": 4}])
                if query == CATALOG_FOR_IDS_SQL:
                    titles = {
                        1: title(1, name="Seed"),
                        2: title(2, name="Known"),
                        3: title(3, name="Candidate"),
                        4: title(4, name="Dismissed"),
                    }
                    return Result([titles[key] for key in params[0] if key in titles])
                if query.startswith("SELECT EXISTS(SELECT FROM title_neighbors"):
                    return Result([{"present": True}])
                if query == NEIGHBORS_SQL:
                    self.neighbor_params = params
                    return Result([
                        {"title_id": 1, "neighbor_id": 2, "rank": 1, "score": .9},
                        {"title_id": 1, "neighbor_id": 3, "rank": 2, "score": .8},
                        {"title_id": 1, "neighbor_id": 4, "rank": 3, "score": .7},
                    ])
                raise AssertionError("Unexpected query: {}".format(query))

        connection = Connection()
        response = _similar_recommendations(connection, 10, 1, "v2", 0)
        self.assertEqual(connection.neighbor_params[:2], ("v2", [1]))
        self.assertEqual(set(connection.neighbor_params[2]), {2, 4})
        self.assertEqual(len(response["rows"]), 1)
        self.assertEqual(response["rows"][0]["kind"], "similar")
        self.assertEqual([item["title_id"] for item in response["items"]], [3])
        self.assertIn("t.status <> 'Upcoming'", NEIGHBORS_SQL)
        self.assertIn("lower(btrim(g.genre_name)) IN ('adult','hentai','ecchi')", NEIGHBORS_SQL)

    def test_returns_one_empty_row_when_model_is_unavailable(self):
        class Result:
            def __init__(self, rows):
                self.rows = rows

            def fetchall(self):
                return self.rows

            def fetchone(self):
                return self.rows[0]

        class Connection:
            def execute(self, query, params):
                if query == KNOWN_SQL:
                    return Result([])
                if query == CATALOG_FOR_IDS_SQL:
                    return Result([title(1, name="Seed")])
                if query.startswith("SELECT EXISTS(SELECT FROM title_neighbors"):
                    return Result([{"present": False}])
                raise AssertionError("Unexpected query: {}".format(query))

        response = _similar_recommendations(Connection(), 10, 1, "v2", 0)
        self.assertEqual(len(response["rows"]), 1)
        self.assertEqual(response["rows"][0]["title"], "Similar to Seed")
        self.assertEqual(response["rows"][0]["items"], [])
        self.assertEqual(response["items"], [])


class ServingImport(unittest.TestCase):
    def test_serving_import_does_not_load_training_dependencies(self):
        script = (
            "import sys; import recommendation_model; "
            "assert not any(name == 'sklearn' or name.startswith('sklearn.') "
            "or name == 'torch' or name.startswith('torch.') "
            "or name == 'sentence_transformers' or name.startswith('sentence_transformers.') "
            "or name == 'lightfm' or name.startswith('lightfm.') for name in sys.modules)"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
