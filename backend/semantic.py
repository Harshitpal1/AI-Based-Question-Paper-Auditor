from __future__ import annotations

import os
import re
from typing import Sequence


DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_sentence_model = None


class SemanticModelUnavailable(RuntimeError):
    """Raised when Sentence Transformers is requested but unavailable."""


def _load_sentence_model():
    global _sentence_model
    if _sentence_model is None:
        try:
            from sentence_transformers import SentenceTransformer

            model_name = os.getenv("SENTENCE_TRANSFORMER_MODEL", DEFAULT_EMBEDDING_MODEL)
            _sentence_model = SentenceTransformer(model_name)
        except Exception as error:
            raise SemanticModelUnavailable(
                "Sentence Transformers is unavailable. Install requirements-ml.txt and ensure model weights are accessible."
            ) from error
    return _sentence_model


def _sentence_util():
    try:
        from sentence_transformers import util
    except (ImportError, OSError, RuntimeError) as error:
        raise SemanticModelUnavailable(
            "Sentence Transformers is unavailable. Install requirements-ml.txt and ensure model weights are accessible."
        ) from error
    return util


def similarity_matrix(texts: Sequence[str]) -> tuple[list[list[float]], str]:
    """Compute one reusable pairwise cosine matrix for a collection of texts."""
    try:
        util = _sentence_util()
        model = _load_sentence_model()
        vectors = model.encode(list(texts), convert_to_tensor=True, normalize_embeddings=True)
        matrix = util.cos_sim(vectors, vectors).cpu().tolist()
        return [[float(value) for value in row] for row in matrix], (
            f"{os.getenv('SENTENCE_TRANSFORMER_MODEL', DEFAULT_EMBEDDING_MODEL)} "
            "(pretrained embeddings; not fine-tuned for this project)"
        )
    except SemanticModelUnavailable:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        try:
            vectors = vectorizer.fit_transform(list(texts))
            matrix = cosine_similarity(vectors).tolist()
        except ValueError:
            matrix = [[0.0 for _ in texts] for _ in texts]
        return [[float(value) for value in row] for row in matrix], (
            "scikit-learn TF-IDF cosine baseline (lexical; not a semantic model)"
        )


def semantic_similarities(text: str, candidates: Sequence[str]) -> tuple[list[float], str]:
    """Return cosine similarities using a pretrained embedding model or TF-IDF fallback."""
    if not candidates:
        return [], "no candidates"
    try:
        util = _sentence_util()
        model = _load_sentence_model()
        vectors = model.encode([text, *candidates], convert_to_tensor=True, normalize_embeddings=True)
        values = util.cos_sim(vectors[0], vectors[1:])[0].cpu().tolist()
        return [max(-1.0, min(1.0, float(value))) for value in values], (
            f"{os.getenv('SENTENCE_TRANSFORMER_MODEL', DEFAULT_EMBEDDING_MODEL)} "
            "(pretrained embeddings; not fine-tuned for this project)"
        )
    except SemanticModelUnavailable:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        try:
            matrix = vectorizer.fit_transform([text, *candidates])
            values = cosine_similarity(matrix[0:1], matrix[1:]).ravel().tolist()
        except ValueError:
            values = [0.0] * len(candidates)
        return [float(value) for value in values], "scikit-learn TF-IDF cosine baseline (lexical; not a semantic model)"


def exact_normalize(text: str) -> str:
    return re.sub(r"\W+", " ", text.casefold(), flags=re.UNICODE).strip()
