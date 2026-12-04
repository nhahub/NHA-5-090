import os
import uvicorn
from . import core, embed
from .app import Settings, create_app
from .llm import from_env

drafter = from_env()
print("drafter:", type(drafter).__name__)

vstore = None
dsn, emb = os.environ.get("GEM_PG_DSN"), embed.from_env()
if dsn and emb:
    from .store import PgStore
    settings = Settings()
    records, _ = core.load_corpus()
    vstore = PgStore(dsn, emb)
    n = vstore.reindex(core.indexable(records, settings.environment, settings.dev_index_drafts))     # same status rule as retrieval
    print(f"vector store: PgStore, model {emb.name}, {n} chunks (re)embedded")
else:
    print("vector store: none (keyword retrieval only). Set GEM_PG_DSN and GEM_EMBEDDINGS=e5 to enable.")
uvicorn.run(create_app(drafter=drafter, vstore=vstore), host="127.0.0.1", port=8000)
