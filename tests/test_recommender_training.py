import contextlib
import copy
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
    import scipy
    import sklearn
except ImportError as import_error:
    np = None
    TRAINING_IMPORT_ERROR = str(import_error)
else:
    TRAINING_IMPORT_ERROR = None

if np is not None:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import recommender_training as training


class StubEncoder:
    def encode(self, sentences, batch_size, normalize_embeddings):
        vectors = []
        for text in sentences:
            seed = sum(text.encode("utf-8"))
            vector = np.asarray([seed % 11 + 1, seed % 7 + 1, seed % 5 + 1], dtype=np.float32)
            vector /= np.linalg.norm(vector)
            vectors.append(vector)
        return np.asarray(vectors)


@unittest.skipIf(TRAINING_IMPORT_ERROR is not None, "training dependencies are not installed")
class EmbeddingTraining(unittest.TestCase):
    def setUp(self):
        self.titles = []
        genres = ["Drama", "Comedy", "Fantasy"]
        for index in range(1, 9):
            self.titles.append({
                "title_id": index,
                "name": "Film {}".format(index),
                "format": "Movie" if index % 2 else "Series",
                "is_anime": index % 3 == 0,
                "release_year": 1990 + index * 3,
                "synopsis": ("A synthetic synopsis for title {} with a unique story.".format(index)
                             if index < 7 else ""),
                "status": "Released",
                "genres": [genres[index % len(genres)]],
                "credits": [
                    {"person_id": index, "role_type": "Actor"},
                    {"person_id": 500, "role_type": "Director"},
                ],
            })
        self.titles.append({
            "title_id": 99, "name": "Upcoming Film", "format": "Movie", "is_anime": False,
            "release_year": 2027, "synopsis": "Upcoming synthetic synopsis with enough words.",
            "status": "Upcoming", "genres": ["Drama"], "credits": [],
        })
        self.titles.append({
            "title_id": 100, "name": "Empty", "format": None, "is_anime": None,
            "release_year": None, "synopsis": "", "status": "Released",
            "genres": [], "credits": [],
        })

    def test_neighbors_are_deterministic_ranked_and_exclude_self_upcoming_and_zero_vectors(self):
        with tempfile.TemporaryDirectory() as cache_one, tempfile.TemporaryDirectory() as cache_two:
            first, stats = training.build_neighbors(
                self.titles, k=3, encoder=StubEncoder(), cache_dir=cache_one
            )
            second, _ = training.build_neighbors(
                self.titles, k=3, encoder=StubEncoder(), cache_dir=cache_two
            )
        self.assertEqual(first, second)
        self.assertTrue(first)
        self.assertTrue(all(row["title_id"] != row["neighbor_id"] for row in first))
        self.assertTrue(all(row["neighbor_id"] != 99 for row in first))
        self.assertTrue(all(row["title_id"] != 100 and row["neighbor_id"] != 100 for row in first))
        for title_id in {row["title_id"] for row in first}:
            rows = [row for row in first if row["title_id"] == title_id]
            self.assertLessEqual(len(rows), 3)
            self.assertEqual([row["rank"] for row in rows], list(range(1, len(rows) + 1)))
            self.assertEqual([row["score"] for row in rows],
                             sorted((row["score"] for row in rows), reverse=True))
        self.assertEqual(stats["synopsis_vector_count"], 7)

    def test_empty_metadata_gets_no_neighbors(self):
        titles = [
            {"title_id": 1, "name": "Empty A", "format": None, "is_anime": None,
             "status": "Released", "genres": [], "credits": [], "synopsis": ""},
            {"title_id": 2, "name": "Empty B", "format": None, "is_anime": None,
             "status": "Released", "genres": [], "credits": [], "synopsis": ""},
        ]
        with tempfile.TemporaryDirectory() as cache:
            rows, stats = training.build_neighbors(titles, k=3, no_synopsis=True, cache_dir=cache)
        self.assertEqual(rows, [])
        self.assertEqual(stats["metadata_vector_count"], 0)

    def test_atomic_swap_keeps_only_the_current_version(self):
        connection = FakeConnection()
        stamp = "timestamp"
        training.replace_model_rows(connection, [
            {"title_id": 1, "neighbor_id": 2, "rank": 1, "score": .8},
        ], "v1", {"k": 1}, 2, stamp)
        training.replace_model_rows(connection, [
            {"title_id": 1, "neighbor_id": 3, "rank": 1, "score": .7},
        ], "v2", {"k": 1}, 3, stamp)
        self.assertEqual(connection.state["model_version"], "v2")
        self.assertEqual({row[0] for row in connection.state["neighbors"]}, {"v2"})
        self.assertEqual(connection.state["neighbors"][0][2], 3)


class FakeConnection:
    def __init__(self):
        self.state = {"neighbors": [], "model_version": None}

    @contextlib.contextmanager
    def transaction(self):
        previous = copy.deepcopy(self.state)
        try:
            yield
        except Exception:
            self.state = previous
            raise

    def cursor(self):
        return FakeCursor(self)

    def execute(self, query, params):
        if query.startswith("INSERT INTO recommender_model_state"):
            self.state["model_version"] = params[0]
        elif query.startswith("DELETE FROM title_neighbors"):
            self.state["neighbors"] = [
                row for row in self.state["neighbors"] if row[0] == params[0]
            ]
        return self


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def copy(self, query):
        expected = (
            "COPY screenshelf.title_neighbors "
            "(model_version,title_id,neighbor_id,rank,score) FROM STDIN"
        )
        if " ".join(query.split()) != expected:
            raise AssertionError("Unexpected COPY statement: {}".format(query))
        return FakeCopy(self.connection)


class FakeCopy:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def write_row(self, row):
        self.connection.state["neighbors"].append(row)


if __name__ == "__main__":
    unittest.main()
