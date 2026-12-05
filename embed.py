"""Эмбеддинги. По умолчанию — локальная мультиязычная модель BGE-M3 (бесплатно, на CPU)."""
import hashlib
import math
import re

import config


class HashEmbedder:
    """Грубый «мешок слов» через хеширование. ТОЛЬКО для автотестов без скачивания модели."""

    DIM = 512

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.DIM
            for word in re.findall(r"\w+", text.lower()):
                stem = word[:6]
                h = int(hashlib.sha1(stem.encode("utf-8")).hexdigest(), 16)
                vec[h % self.DIM] += 1.0 if (h >> 100) & 1 else -1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class LocalEmbedder:
    def __init__(self, name: str, device: str):
        from sentence_transformers import SentenceTransformer  # тяжёлый импорт — лениво

        self.model = SentenceTransformer(name, device=device)
        self.model.max_seq_length = 512

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(
            texts, normalize_embeddings=True, batch_size=8, show_progress_bar=False
        )
        return vectors.tolist()


_embedder = None


def get_embedder():
    global _embedder
    if _embedder is None:
        if config.EMBED_BACKEND == "hash":
            _embedder = HashEmbedder()
        else:
            _embedder = LocalEmbedder(config.EMBED_MODEL, config.EMBED_DEVICE)
    return _embedder
