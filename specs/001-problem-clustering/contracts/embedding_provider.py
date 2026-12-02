# Contract: EmbeddingProvider

**Feature**: Problem Clustering  
**Protocol**: Python typing.Protocol (structural subtyping)  
**Purpose**: Abstract embedding generation for testability and model swapping

```python
from typing import Protocol, List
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
```

### Implementation: `SentenceTransformersEmbeddingProvider`

**Location**: `src/productsignal/clustering/embeddings.py`

```python
from sentence_transformers import SentenceTransformer
import numpy as np

class SentenceTransformersEmbeddingProvider:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2", device: str = "cpu"):
        self._model_name = model_name
        self._model = SentenceTransformer(model_name, device=device)
    
    @property
    def model_name(self) -> str:
        return self._model_name
    
    @property
    def dimension(self) -> int:
        return self._model.get_sentence_embedding_dimension()
    
    def generate(self, texts: List[str], batch_size: int = 32) -> NDArray[np.float32]:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        
        embeddings = self._model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,  # L2-normalize for cosine via dot product
        )
        return embeddings.astype(np.float32)
```

### Test Contract (Fake Provider)

**Location**: `tests/unit/test_embeddings.py`

```python
class FakeEmbeddingProvider:
    """Deterministic fake for unit tests."""
    
    def __init__(self, dimension: int = 384, fixed_vector: np.ndarray = None):
        self._dimension = dimension
        self._fixed = fixed_vector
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
```