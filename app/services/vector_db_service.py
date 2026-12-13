"""Small, persistent cosine index for personal archives. No model downloads."""
import heapq
import json
import math
import sqlite3
from array import array
from contextlib import contextmanager, closing
from pathlib import Path

from ..config import get_settings


def _unit(values):
    values = tuple(float(v) for v in values)
    length = math.hypot(*values)
    if not length or not math.isfinite(length):
        raise ValueError("An embedding must be finite and nonzero")
    return array("f", (v / length for v in values))


class VectorDBService:
    def __init__(self, db=None):
        config = get_settings(db)
        self.name = config.chroma_collection_name
        root = Path(config.data_dir)
        root.mkdir(exist_ok=True, parents=True)
        self.path = root / "embeddings.sqlite3"
        self.legacy = (root / "chroma" / "chroma.sqlite3").exists()
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS embeddings (
                collection TEXT NOT NULL, id TEXT NOT NULL, vector BLOB NOT NULL,
                body TEXT NOT NULL, metadata TEXT NOT NULL,
                PRIMARY KEY (collection, id))""")

    @contextmanager
    def _connect(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as conn, conn:
            yield conn

    def add_document(self, document_id, text, embeddings, metadata):
        vector = _unit(embeddings).tobytes()
        with self._connect() as conn:
            conn.execute("""INSERT INTO embeddings VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(collection,id) DO UPDATE SET vector=excluded.vector,
                body=excluded.body, metadata=excluded.metadata""",
                (self.name, document_id, vector, text, json.dumps(metadata, allow_nan=False)))

    update_document = add_document

    def delete_document(self, document_id):
        with self._connect() as conn:
            conn.execute("DELETE FROM embeddings WHERE collection=? AND id=?", (self.name, document_id))

    def search_similar(self, query_embeddings, limit=10, filters=None):
        query = _unit(query_embeddings)
        def candidates(conn):
            rows = conn.execute("SELECT id, vector, metadata FROM embeddings WHERE collection=?", (self.name,))
            for key, blob, raw in rows:
                if len(blob) != len(query) * query.itemsize:
                    continue
                metadata = json.loads(raw)
                if any(metadata.get(k) != v for k, v in (filters or {}).items() if v is not None):
                    continue
                cosine = sum(a*b for a, b in zip(query, array("f", blob)))
                yield max(-1.0, min(1.0, cosine)), key, metadata
        with self._connect() as conn:
            results = []
            for cosine, key, metadata in heapq.nlargest(limit, candidates(conn)):
                record = conn.execute("SELECT body FROM embeddings WHERE collection=? AND id=?",
                                      (self.name, key)).fetchone()
                if record:
                    results.append(dict(id=key, score=(1+cosine)/2, distance=1-cosine,
                                        text=record[0], metadata=metadata))
            return results

    def get_collection_stats(self):
        with self._connect() as conn:
            count, = conn.execute("SELECT count(*) FROM embeddings WHERE collection=?", (self.name,)).fetchone()
        return dict(document_count=count, collection_name=self.name, backend="SQLite",
                    legacy_index_present=self.legacy)
