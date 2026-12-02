"""
Embedding generation for Problem Clustering.

Implements the EmbeddingProvider protocol using Sentence Transformers.
"""

from typing import List, Protocol
import numpy as np
from numpy.typing import NDArray


class EmbeddingProvider(Protocol):
    """Contract for generating text embeddings."""

    @property
    def model_name(self) -> str:
        """Identifier of the embedding model (e.g., 'all-MiniLM-L6-v2')."""
        ...

    @property
    def dimension(self) -> int:
        """Embedding vector dimension (e.g., 384)."""
        ...

    def generate(self, texts: List[str], batch_size: int = 32) -> NDArray[np.float32]:
        """
        Generate embeddings for a list of texts.

        Args:
            texts: List of input strings to embed
            batch_size: Number of texts to process per batch

        Returns:
            2D array of shape (len(texts), dimension), L2-normalized,
            dtype=float32. Cosine similarity = inner product.

        Raises:
            EmbeddingError: If generation fails (model load, OOM, etc.)
        """
        ...


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""
    pass


class SentenceTransformersEmbeddingProvider:
    """Embedding provider using sentence-transformers library."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", device: str = "cpu"):
        """
        Initialize the embedding provider.

        Args:
            model_name: Name of the sentence-transformers model to use
            device: Device to run on ('cpu', 'cuda', 'mps')
        """
        if not model_name or not model_name.strip():
            raise EmbeddingError("Model name cannot be empty")

        self._model_name = model_name.strip()
        self._device = device
        self._model = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        if self._model is None:
            self._load_model()
        return self._model.get_sentence_embedding_dimension()

    def _load_model(self) -> None:
        """Lazy load the sentence transformer model."""
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self._model_name, device=self._device)
        except Exception as e:
            raise EmbeddingError(f"Failed to load embedding model '{self._model_name}': {e}") from e

    def generate(self, texts: List[str], batch_size: int = 32) -> NDArray[np.float32]:
        """
        Generate embeddings for a list of texts.

        Args:
            texts: List of input strings to embed
            batch_size: Number of texts to process per batch

        Returns:
            2D array of shape (len(texts), dimension), L2-normalized,
            dtype=float32. Cosine similarity = inner product.
        """
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)

        if batch_size <= 0:
            raise EmbeddingError("Batch size must be positive")

        if self._model is None:
            self._load_model()

        try:
            embeddings = self._model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,  # L2-normalize for cosine via dot product
            )
            return embeddings.astype(np.float32)
        except Exception as e:
            raise EmbeddingError(f"Embedding generation failed: {e}") from e


class FakeEmbeddingProvider:
    """Deterministic fake embedding provider for unit tests."""

    def __init__(self, dimension: int = 384, fixed_vectors: Optional[NDArray[np.float32]] = None):
        """
        Initialize fake provider.

        Args:
            dimension: Embedding dimension
            fixed_vectors: Optional fixed vectors to return (must match input length)
        """
        if dimension <= 0:
            raise ValueError("Dimension must be positive")
        self._dimension = dimension
        self._fixed = fixed_vectors
        self.recorded_calls: List[List[str]] = []

    @property
    def model_name(self) -> str:
        return "fake-embedding-model"

    @property
    def dimension(self) -> int:
        return self._dimension

    def generate(self, texts: List[str], batch_size: int = 32) -> NDArray[np.float32]:
        self.recorded_calls.append(texts)
        n = len(texts)

        if self._fixed is not None and len(self._fixed) == n:
            return self._fixed.copy()

        # Return deterministic pseudo-random vectors based on text hash
        rng = np.random.default_rng(42)
        vecs = rng.normal(size=(n, self._dimension)).astype(np.float32)
        # L2-normalize
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        return vecs / np.maximum(norms, 1e-10)