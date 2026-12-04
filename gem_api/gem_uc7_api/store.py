"""PostgreSQL + pgvector store for UC-7 evidence chunks.

Rule kept from Section 7: only statuses the caller allows are searchable. The filter is in the SQL, not after it.
Needs: pip install "psycopg[binary]" pgvector ; Postgres with `CREATE EXTENSION vector` (pgvector >= 0.5 for HNSW).
"""
import numpy as np
import psycopg
from pgvector.psycopg import register_vector

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS gem_embedding_meta (id int PRIMARY KEY DEFAULT 1 CHECK (id = 1), model text NOT NULL, dim int NOT NULL);
CREATE TABLE IF NOT EXISTS gem_chunks (
  chunk_id text PRIMARY KEY, content_id text NOT NULL, character_id text NOT NULL, locale text NOT NULL,
  topic text NOT NULL, status text NOT NULL, text_hash text NOT NULL, embedding vector({dim}) NOT NULL);
CREATE INDEX IF NOT EXISTS gem_chunks_filter ON gem_chunks (character_id, status);
CREATE INDEX IF NOT EXISTS gem_chunks_hnsw ON gem_chunks USING hnsw (embedding vector_cosine_ops);
"""


def embed_text(r):
    return f'{r["topic"]}. {r["text"]} {" ".join(r.get("keywords", []))}'.strip()


class PgStore:
    """Stores ids, metadata and vectors only. Text stays in the corpus (single source of truth); search returns chunk_ids."""

    def __init__(self, dsn, embedder):
        self.dsn, self.emb = dsn, embedder
        with self._conn(register=False) as c:
            c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self._init()

    @staticmethod
    def reset(dsn):
        """Drop the tables (use when switching embedding model, and in tests)."""
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("DROP TABLE IF EXISTS gem_chunks; DROP TABLE IF EXISTS gem_embedding_meta")

    def _conn(self, register=True):
        c = psycopg.connect(self.dsn, autocommit=True)
        if register:
            register_vector(c)
        return c

    def _init(self):
        with self._conn(register=False) as c:
            row = c.execute("SELECT to_regclass('gem_embedding_meta')").fetchone()[0]
            if row:
                model, dim = c.execute("SELECT model, dim FROM gem_embedding_meta").fetchone()
                if (model, dim) != (self.emb.name, self.emb.dim):
                    raise RuntimeError(f"index was built with {model} ({dim}); got {self.emb.name} ({self.emb.dim}). Run reindex(force=True).")
            else:
                c.execute(SCHEMA.format(dim=self.emb.dim))
                c.execute("INSERT INTO gem_embedding_meta (model, dim) VALUES (%s, %s)", (self.emb.name, self.emb.dim))

    def reindex(self, records, force=False):
        """Idempotent upsert; re-embeds only rows whose text changed. force=True drops and rebuilds (needed when the model changes)."""
        import hashlib
        if force:
            with self._conn(register=False) as c:
                c.execute("DROP TABLE IF EXISTS gem_chunks; DROP TABLE IF EXISTS gem_embedding_meta")
            self._init()
        with self._conn() as c:
            have = dict(c.execute("SELECT chunk_id, text_hash FROM gem_chunks").fetchall())
            todo = []
            for r in records:
                h = hashlib.sha256(embed_text(r).encode()).hexdigest()
                if have.get(r["chunk_id"]) != h:
                    todo.append((r, h))
            vecs = self.emb.embed_passages([embed_text(r) for r, _ in todo]) if todo else []
            for (r, h), v in zip(todo, vecs):
                c.execute("""INSERT INTO gem_chunks (chunk_id, content_id, character_id, locale, topic, status, text_hash, embedding)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                             ON CONFLICT (chunk_id) DO UPDATE SET content_id=EXCLUDED.content_id, character_id=EXCLUDED.character_id,
                               locale=EXCLUDED.locale, topic=EXCLUDED.topic, status=EXCLUDED.status, text_hash=EXCLUDED.text_hash,
                               embedding=EXCLUDED.embedding""",
                          (r["chunk_id"], r["content_id"], r["character_id"], r["locale"], r["topic"], r["status"], h, np.asarray(v, dtype=np.float32)))
            # status changes without text changes (e.g. Draft -> Demo Approved) must still land
            for r in records:
                c.execute("UPDATE gem_chunks SET status=%s WHERE chunk_id=%s AND status<>%s", (r["status"], r["chunk_id"], r["status"]))
            keep = [r["chunk_id"] for r in records]
            c.execute("DELETE FROM gem_chunks WHERE NOT (chunk_id = ANY(%s))", (keep,))
        return len(todo)

    def search(self, question, character_id, statuses, top_k=5, locale=None):
        """[(chunk_id, content_id, locale, cosine_similarity)], best first. locale=None searches every language of the character."""
        q = np.asarray(self.emb.embed_query(question), dtype=np.float32)
        sql = ("SELECT chunk_id, content_id, locale, 1 - (embedding <=> %s) AS sim FROM gem_chunks "
               "WHERE character_id = %s AND status = ANY(%s)" + (" AND locale = %s" if locale else "") +
               " ORDER BY embedding <=> %s LIMIT %s")
        args = [q, character_id, list(statuses)] + ([locale] if locale else []) + [q, top_k]
        with self._conn() as c:
            return c.execute(sql, args).fetchall()
