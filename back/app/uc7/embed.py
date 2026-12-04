"""Embedding port for UC-7 retrieval. The model is swappable; the store needs `.name`, `.dim`, `embed_passages()` and `embed_query()`.

OnnxE5Embedder : multilingual-e5-small (int8 ONNX, 384 dims, Arabic + English), run with onnxruntime. Weights are fetched once by
                 scripts/fetch_uc7_model.py (npm / GitHub, SHA-256 checked); they are not committed (118 MB).
HashEmbedder   : deterministic character n-gram hashing. NO semantic or cross-language knowledge. Tests and offline dev only.
"""
import hashlib, math, os, pathlib
from typing import Protocol

from . import arabic

MODEL_DIR = pathlib.Path(os.environ.get("GEM_E5_DIR", pathlib.Path(__file__).resolve().parents[2] / ".models" / "multilingual-e5-small"))


class Embedder(Protocol):
    name: str
    dim: int
    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def _unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class HashEmbedder:
    def __init__(self, dim=256):
        self.dim, self.name = dim, f"hash-ngram-{dim}"

    def embed_passages(self, texts):
        out = []
        for t in texts:
            v = [0.0] * self.dim
            s = " " + arabic.normalize(t.lower()) + " "
            for n in (3, 4):
                for i in range(len(s) - n + 1):
                    h = int.from_bytes(hashlib.blake2b(s[i:i + n].encode(), digest_size=8).digest(), "big")
                    v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            out.append(_unit(v))
        return out

    def embed_query(self, text):
        return self.embed_passages([text])[0]


class OnnxE5Embedder:
    """intfloat/multilingual-e5-small, int8 ONNX. e5 needs the 'query: ' / 'passage: ' prefixes, mean pooling over tokens, L2 norm."""
    name, dim, MAX_TOKENS = "multilingual-e5-small-int8", 384, 512

    def __init__(self, model_dir=None, threads=4):
        import numpy as np, onnxruntime as ort
        from tokenizers import Tokenizer
        d = pathlib.Path(model_dir or MODEL_DIR)
        if not (d / "model_quantized.onnx").exists():
            raise FileNotFoundError(f"{d}/model_quantized.onnx not found. Run: python scripts/fetch_uc7_model.py")
        self._np = np
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self.tok.enable_truncation(self.MAX_TOKENS)
        self.tok.enable_padding(pad_id=self.tok.token_to_id("<pad>"), pad_token="<pad>")
        so = ort.SessionOptions()
        so.intra_op_num_threads, so.inter_op_num_threads = threads, 1
        self.sess = ort.InferenceSession(str(d / "model_quantized.onnx"), so, providers=["CPUExecutionProvider"])

    def _embed(self, texts, prefix, batch=16):
        np, out = self._np, []
        for i in range(0, len(texts), batch):
            enc = self.tok.encode_batch([prefix + t for t in texts[i:i + batch]])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            h = self.sess.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})[0]
            m = mask[..., None].astype(np.float32)
            v = (h * m).sum(1) / m.sum(1)
            v /= np.linalg.norm(v, axis=1, keepdims=True)
            out += [row.tolist() for row in v]
        return out

    def embed_passages(self, texts):
        return self._embed(texts, "passage: ")

    def embed_query(self, text):
        return self._embed([text], "query: ")[0]


def from_env():
    """GEM_EMBEDDINGS=e5 -> the real model; anything else -> None (keyword retrieval only)."""
    return OnnxE5Embedder() if os.environ.get("GEM_EMBEDDINGS") == "e5" else None
