"""Model chạy trong tiến trình (không cần TEI): bge-m3 embedding và bge-reranker-v2-m3.

Cần nhóm phụ thuộc `local-models` (sentence-transformers, torch). Import lười để phần còn lại
của hệ thống không phụ thuộc torch. Embedding được cache trên đĩa theo (model, hash văn bản).
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np

DEFAULT_EMBED_MODEL = "BAAI/bge-m3"
DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


def pick_device(device: str | None = None) -> str:
    if device:
        return device
    try:
        import torch
    except ImportError:  # pragma: no cover
        return "cpu"
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def _hash(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).hexdigest()


class EmbeddingCache:
    """Cache embedding trên đĩa: một file .npy (ma trận) + một file .keys (hash văn bản, mỗi dòng một khóa)."""

    def __init__(self, cache_dir: Path | str, model_name: str, dim: int):
        self.dir = Path(cache_dir)
        tag = _hash(model_name)[:12]
        self.npy = self.dir / f"emb_{tag}.npy"
        self.keys_path = self.dir / f"emb_{tag}.keys"
        self.dim = dim
        self.index: dict[str, int] = {}
        self.matrix = np.zeros((0, dim), dtype=np.float32)
        if self.npy.exists() and self.keys_path.exists():
            keys = self.keys_path.read_text().split()
            mat = np.load(self.npy)
            if len(keys) == mat.shape[0]:
                self.matrix, self.index = mat.astype(np.float32), {k: i for i, k in enumerate(keys)}
        self._dirty = False

    def get(self, key: str) -> np.ndarray | None:
        i = self.index.get(key)
        return None if i is None else self.matrix[i]

    def put_many(self, keys: list[str], vecs: np.ndarray) -> None:
        new = [(k, v) for k, v in zip(keys, vecs) if k not in self.index]
        if not new:
            return
        start = self.matrix.shape[0]
        self.matrix = np.vstack([self.matrix, np.stack([v for _, v in new]).astype(np.float32)])
        for j, (k, _) in enumerate(new):
            self.index[k] = start + j
        self._dirty = True

    def save(self) -> None:
        if not self._dirty:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        np.save(self.npy, self.matrix)
        keys = sorted(self.index, key=self.index.__getitem__)
        self.keys_path.write_text("\n".join(keys))
        self._dirty = False


class SentenceTransformerEmbedder:
    """Embedding dày bằng sentence-transformers (mặc định BAAI/bge-m3, đã chuẩn hóa L2)."""

    def __init__(self, model_name: str = DEFAULT_EMBED_MODEL, *, device: str | None = None, batch_size: int = 16,
                 max_seq_length: int = 512, cache_dir: Path | str | None = "data/cache"):
        self.model_name, self.batch_size, self.max_seq_length = model_name, batch_size, max_seq_length
        self.device = pick_device(device)
        self._model = None
        self.dim = 1024
        self.cache = EmbeddingCache(cache_dir, f"{model_name}|{max_seq_length}", self.dim) if cache_dir else None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device=self.device)
            self._model.max_seq_length = self.max_seq_length
            get_dim = getattr(self._model, "get_embedding_dimension", None) or \
                self._model.get_sentence_embedding_dimension
            self.dim = get_dim() or self.dim
        return self._model

    def _encode(self, texts: list[str]) -> np.ndarray:
        # sắp theo độ dài để giảm padding trong mỗi batch
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        vecs = self.model.encode([texts[i] for i in order], batch_size=self.batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=len(texts) > 256)
        out = np.zeros((len(texts), vecs.shape[1]), dtype=np.float32)
        out[order] = vecs
        return out

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        if self.cache is None:
            return self._encode(texts)
        keys = [_hash(t) for t in texts]
        missing = sorted({k: i for i, k in enumerate(keys) if self.cache.get(k) is None}.values())
        if missing:
            self.cache.put_many([keys[i] for i in missing], self._encode([texts[i] for i in missing]))
            self.cache.save()
        return np.stack([self.cache.get(k) for k in keys])


class CrossEncoderReranker:
    """Cross-encoder (mặc định BAAI/bge-reranker-v2-m3). Điểm sigmoid trong [0, 1], cùng thang với TEIReranker."""

    cross_lingual = True  # bge-reranker-v2-m3 đa ngữ: chấm được câu tiếng Anh với nguồn tiếng Việt

    def __init__(self, model_name: str = DEFAULT_RERANK_MODEL, *, device: str | None = None, batch_size: int = 8,
                 max_length: int = 512, half: bool | None = None):
        self.base_name, self.batch_size, self.max_length = model_name, batch_size, max_length
        self.device = pick_device(device)
        # fp16 trên GPU/MPS: nhanh gấp ~3 lần, điểm lệch < 1e-5 so với fp32 (đo trên bge-reranker-v2-m3).
        self.half = self.device in ("mps", "cuda") if half is None else half
        self.model_name = model_name + ("|fp16" if self.half else "")
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            kw = {}
            if self.half:
                import torch
                kw["model_kwargs"] = {"torch_dtype": torch.float16}
            self._model = CrossEncoder(self.base_name, device=self.device, max_length=self.max_length, **kw)
        return self._model

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        import torch
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # giảm padding trong batch
        raw = self.model.predict([(query, texts[i]) for i in order], batch_size=self.batch_size,
                                 activation_fn=torch.nn.Identity(), convert_to_numpy=True, show_progress_bar=False)
        out = [0.0] * len(texts)
        for i, x in zip(order, np.asarray(raw, dtype=np.float64).reshape(-1)):
            out[i] = 1.0 / (1.0 + math.exp(-float(x)))
        return out


class CachedReranker:
    """Bọc một reranker bằng cache điểm trên đĩa (khóa = model + hash(query, text)). Dùng cho eval chạy lặp."""

    def __init__(self, inner, cache_dir: Path | str, name: str | None = None):
        import json
        self.inner = inner
        name = name or getattr(inner, "model_name", type(inner).__name__)
        self.path = Path(cache_dir) / f"rerank_{_hash(name)[:12]}.json"
        self._json = json
        self.scores: dict[str, float] = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.cross_lingual = getattr(inner, "cross_lingual", True)

    def score_uncached(self, query: str, texts: list[str]) -> list[float]:
        return self.inner.score(query, texts)

    def score(self, query: str, texts: list[str]) -> list[float]:
        keys = [_hash(query + "\x00" + t) for t in texts]
        missing = [i for i, k in enumerate(keys) if k not in self.scores]
        if missing:
            for i, s in zip(missing, self.inner.score(query, [texts[i] for i in missing])):
                self.scores[keys[i]] = s
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(self._json.dumps(self.scores))
        return [self.scores[k] for k in keys]
