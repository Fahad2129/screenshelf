"""Offline embedding model construction and PostgreSQL model swaps."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

SYNOPSIS_MODEL = "all-MiniLM-L6-v2"
CONFIG = {
    "genre_weight": 1.0,
    "creative_weight": 0.8,
    "cast_weight": 0.5,
    "format_weight": 0.5,
    "anime_weight": 0.5,
    "era_weight": 0.5,
    "metadata_similarity_weight": 0.6,
    "synopsis_similarity_weight": 0.4,
    "svd_components": 64,
    "svd_random_state": 17,
    "synopsis_batch_size": 64,
    "synopsis_min_length": 20,
}
ACTING_ROLES = {"actor", "actress"}
CREATIVE_ROLES = {"creator", "director", "writer", "screenwriter", "author"}


def _role_key(value):
    return " ".join(str(value).strip().casefold().replace("_", " ").split())


def metadata_tokens(title):
    tokens = []
    if title.get("format"):
        tokens.append("format:" + str(title["format"]).casefold())
    if title.get("is_anime") is not None:
        tokens.append("anime:" + ("1" if title["is_anime"] else "0"))
    year = title.get("release_year")
    if year:
        tokens.append("era:" + str((int(year) // 10) * 10))
    for genre in title.get("genres", ()):
        normalized = " ".join(str(genre).casefold().split())
        if normalized:
            tokens.append("genre:" + normalized)
    for credit in title.get("credits", ()):
        role = _role_key(credit["role_type"])
        person_id = int(credit["person_id"])
        if role in ACTING_ROLES:
            tokens.append("cast:" + str(person_id))
        elif role in CREATIVE_ROLES:
            tokens.append("creative:" + role + ":" + str(person_id))
    return tokens


def _metadata_vectors(titles):
    documents = [metadata_tokens(title) for title in titles]
    counts = {}
    for document in documents:
        for token in set(document):
            counts[token] = counts.get(token, 0) + 1
    filtered = [
        [token for token in document
         if not token.startswith(("cast:", "creative:")) or counts[token] >= 2]
        for document in documents
    ]
    vectorizer = TfidfVectorizer(
        binary=True, tokenizer=str.split, token_pattern=None, lowercase=False,
        norm="l2", dtype=np.float32,
    )
    if not any(filtered):
        return np.zeros((len(titles), 0), dtype=np.float32), vectorizer
    matrix = vectorizer.fit_transform([" ".join(tokens) for tokens in filtered])
    feature_names = vectorizer.get_feature_names_out()
    weights = np.ones(len(feature_names), dtype=np.float32)
    for index, token in enumerate(feature_names):
        if token.startswith("genre:"):
            weights[index] = CONFIG["genre_weight"]
        elif token.startswith("creative:"):
            weights[index] = CONFIG["creative_weight"]
        elif token.startswith("cast:"):
            weights[index] = CONFIG["cast_weight"]
        elif token.startswith("format:"):
            weights[index] = CONFIG["format_weight"]
        elif token.startswith("anime:"):
            weights[index] = CONFIG["anime_weight"]
        elif token.startswith("era:"):
            weights[index] = CONFIG["era_weight"]
    matrix = matrix.multiply(weights).tocsr()
    component_count = min(CONFIG["svd_components"], matrix.shape[1] - 1)
    if component_count > 0 and matrix.shape[0] > 1:
        matrix = TruncatedSVD(
            n_components=component_count, random_state=CONFIG["svd_random_state"]
        ).fit_transform(matrix)
    else:
        matrix = matrix.toarray()
    return normalize(np.asarray(matrix, dtype=np.float32), norm="l2"), vectorizer


def _load_encoder():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise RuntimeError(
            "Training dependencies are missing; install requirements-train.txt."
        ) from error
    return SentenceTransformer(SYNOPSIS_MODEL)


def _synopsis_vectors(titles, encoder, cache_dir):
    vectors = {}
    pending = []
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for title in titles:
        synopsis = (title.get("synopsis") or "").strip()
        if len(synopsis) < CONFIG["synopsis_min_length"]:
            continue
        text = str(title["name"]) + ". " + synopsis
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cache_path = cache_dir / (str(title["title_id"]) + "-" + digest + ".npy")
        if cache_path.exists():
            vectors[int(title["title_id"])] = np.load(cache_path, allow_pickle=False)
        else:
            pending.append((title, text, cache_path))
    if pending:
        active_encoder = encoder or _load_encoder()
        encoded = active_encoder.encode(
            [text for _, text, _ in pending],
            batch_size=CONFIG["synopsis_batch_size"],
            normalize_embeddings=True,
        )
        for (title, _, cache_path), vector in zip(pending, encoded):
            vector = np.asarray(vector, dtype=np.float32)
            norm = np.linalg.norm(vector)
            if norm:
                vector = vector / norm
            np.save(cache_path, vector, allow_pickle=False)
            vectors[int(title["title_id"])] = vector
    return vectors


def build_neighbors(titles, k=50, no_synopsis=False, encoder=None, cache_dir=".recommendation-cache"):
    """Return deterministic neighbor rows and vector coverage statistics."""
    started = time.monotonic()
    if k < 1:
        raise ValueError("k must be at least 1")
    ordered = sorted(titles, key=lambda row: int(row["title_id"]))
    ids = np.asarray([int(row["title_id"]) for row in ordered], dtype=np.int64)
    meta, _ = _metadata_vectors(ordered)
    meta_norms = np.linalg.norm(meta, axis=1)
    synopsis = {} if no_synopsis else _synopsis_vectors(ordered, encoder, cache_dir)
    eligible = np.asarray([
        row.get("status") != "Upcoming" and (
            meta_norms[index] > 0 or int(row["title_id"]) in synopsis
        )
        for index, row in enumerate(ordered)
    ], dtype=bool)
    id_positions = {int(title_id): index for index, title_id in enumerate(ids)}
    synopsis_matrix = np.zeros((len(ids), 0), dtype=np.float32)
    synopsis_present = np.zeros(len(ids), dtype=bool)
    if synopsis:
        width = len(next(iter(synopsis.values())))
        synopsis_matrix = np.zeros((len(ids), width), dtype=np.float32)
        for title_id, vector in synopsis.items():
            index = id_positions[title_id]
            synopsis_matrix[index] = vector
            synopsis_present[index] = True
    candidate_positions = np.flatnonzero(eligible)
    output = []
    for start in range(0, len(ids), 1000):
        stop = min(start + 1000, len(ids))
        meta_scores = meta[start:stop] @ meta[candidate_positions].T
        if synopsis_matrix.shape[1]:
            syn_scores = synopsis_matrix[start:stop] @ synopsis_matrix[candidate_positions].T
        else:
            syn_scores = None
        for local_index, source_index in enumerate(range(start, stop)):
            if meta_norms[source_index] == 0 and not synopsis_present[source_index]:
                continue
            candidate_mask = candidate_positions != source_index
            positions = candidate_positions[candidate_mask]
            scores = meta_scores[local_index, candidate_mask].astype(np.float32, copy=True)
            if syn_scores is not None:
                both_have_synopsis = synopsis_present[source_index] & synopsis_present[positions]
                scores[both_have_synopsis] = (
                    CONFIG["metadata_similarity_weight"] * scores[both_have_synopsis]
                    + CONFIG["synopsis_similarity_weight"]
                    * syn_scores[local_index, candidate_mask][both_have_synopsis]
                )
            scores = np.maximum(scores, 0)
            count = min(k, len(scores))
            if count == 0:
                continue
            selected = np.argpartition(scores, -count)[-count:]
            selected = sorted(selected, key=lambda i: (-float(scores[i]), int(ids[positions[i]])))
            rank = 0
            for selected_index in selected:
                score = float(scores[selected_index])
                if score <= 0:
                    continue
                rank += 1
                output.append({
                    "title_id": int(ids[source_index]),
                    "neighbor_id": int(ids[positions[selected_index]]),
                    "rank": rank,
                    "score": min(score, 1.0),
                })
    output.sort(key=lambda row: (row["title_id"], row["rank"]))
    return output, {
        "title_count": len(ordered),
        "metadata_vector_count": int(np.count_nonzero(meta_norms)),
        "synopsis_vector_count": len(synopsis),
        "neighbor_rows": len(output),
        "elapsed_seconds": time.monotonic() - started,
    }


def replace_model_rows(connection, rows, model_version, params, title_count, trained_at):
    """Install a complete version in one transaction, then remove old versions."""
    progress_interval = 10000
    with connection.transaction():
        if rows:
            with connection.cursor() as cursor:
                with cursor.copy(
                    """COPY screenshelf.title_neighbors
                       (model_version,title_id,neighbor_id,rank,score) FROM STDIN"""
                ) as copy:
                    for index, row in enumerate(rows, start=1):
                        copy.write_row((
                            model_version, row["title_id"], row["neighbor_id"],
                            row["rank"], row["score"],
                        ))
                        if index % progress_interval == 0 or index == len(rows):
                            print(
                                "Neighbor rows written: {}/{}".format(index, len(rows)),
                                flush=True,
                            )
        connection.execute(
            """INSERT INTO recommender_model_state
               (singleton,model_version,trained_at,params,title_count)
               VALUES (true,%s,%s,%s::jsonb,%s)
               ON CONFLICT (singleton) DO UPDATE SET
               model_version=excluded.model_version,trained_at=excluded.trained_at,
               params=excluded.params,title_count=excluded.title_count""",
            (model_version, trained_at, json.dumps(params), title_count),
        )
        connection.execute(
            "DELETE FROM title_neighbors WHERE model_version <> %s", (model_version,)
        )
