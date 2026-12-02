# Contract: VectorIndex

**Feature**: Problem Clustering  
**Protocol**: Python typing.Protocol  
**Purpose**: Abstract vector similarity search for testability and backend swapping

```python
from typing import Protocol, List, Tuple, Optional
import numpy as np
from numpy.typing import NDArray

class VectorIndex(Protocol):
    """Contract for vector similarity search index."""
    
    def add(self, vectors: NDArray[np.float32], ids: NDArray[np.int64]) -> None:
        """
        Add vectors to the index.
        
        Args:
            vectors: 2D array of shape (n, dimension), L2-normalized float32
            ids: 1D array of shape (n,) with corresponding integer IDs
            
        Raises:
            VectorIndexError: If add fails (dimension mismatch, duplicate IDs, etc.)
        """
        ...
    
    def search(
        self, 
        query: NDArray[np.float32], 
        k: int
    ) -> Tuple[NDArray[np.float32], NDArray[np.int64]]:
        """
        Search for k nearest neighbors.
        
        Args:
            query: 2D array of shape (m, dimension), L2-normalized float32
            k: Number of neighbors to return per query
            
        Returns:
            Tuple of (distances, indices):
            - distances: 2D array (m, k) with cosine similarities (inner products)
            - indices: 2D array (m, k) with corresponding IDs
            
        Raises:
            VectorIndexError: If search fails (empty index, dimension mismatch, etc.)
        """
        ...
    
    def save(self, path: str) -> None:
        """Persist index to disk (optional for MVP)."""
        ...
    
    @classmethod
    def load(cls, path: str) -> "VectorIndex":
        """Load index from disk (optional for MVP)."""
        ...
    
    @property
    def size(self) -> int:
        """Number of vectors in index."""
        ...
    
    @property
    def dimension(self) -> int:
        """Vector dimension."""
        ...


class VectorIndexError(Exception):
    """Raised when vector index operations fail."""
    pass
```

### Implementation: `FaissVectorIndex`

**Location**: `src/productsignal/clustering/similarity.py`

```python
import faiss
import numpy as np
from numpy.typing import NDArray

class FaissVectorIndex:
    """FAISS IndexFlatIP (inner product) for cosine similarity."""
    
    def __init__(self, dimension: int):
        if dimension <= 0:
            raise VectorIndexError("Dimension must be positive")
        self._dimension = dimension
        # IndexFlatIP: inner product search (cosine for normalized vectors)
        self._index = faiss.IndexFlatIP(dimension)
        self._id_map: List[int] = []  # FAISS uses sequential indices; map to external IDs
    
    @property
    def dimension(self) -> int:
        return self._dimension
    
    @property
    def size(self) -> int:
        return self._index.ntotal
    
    def add(self, vectors: NDArray[np.float32], ids: NDArray[np.int64]) -> None:
        if vectors.shape[1] != self._dimension:
            raise VectorIndexError(f"Vector dimension {vectors.shape[1]} != index dimension {self._dimension}")
        if len(vectors) != len(ids):
            raise VectorIndexError(f"Vector count {len(vectors)} != ID count {len(ids)}")
        
        # Check for duplicate IDs
        if len(set(ids)) != len(ids):
            raise VectorIndexError("Duplicate IDs provided")
        
        self._index.add(vectors)
        self._id_map.extend(ids.tolist())
    
    def search(self, query: NDArray[np.float32], k: int) -> Tuple[NDArray[np.float32], NDArray[np.int64]]:
        if self.size == 0:
            raise VectorIndexError("Cannot search empty index")
        if query.shape[1] != self._dimension:
            raise VectorIndexError(f"Query dimension {query.shape[1]} != index dimension {self._dimension}")
        if k <= 0:
            raise VectorIndexError("k must be positive")
        
        k = min(k, self.size)
        distances, faiss_indices = self._index.search(query, k)
        
        # Map FAISS internal indices to external IDs
        external_indices = np.array([
            [self._id_map[idx] if idx != -1 else -1 for idx in row]
            for row in faiss_indices
        ], dtype=np.int64)
        
        return distances.astype(np.float32), external_indices
    
    def save(self, path: str) -> None:
        faiss.write_index(self._index, path)
        # Save ID map separately
        np.save(f"{path}.idmap.npy", np.array(self._id_map, dtype=np.int64))
    
    @classmethod
    def load(cls, path: str) -> "FaissVectorIndex":
        index = faiss.read_index(path)
        instance = cls.__new__(cls)
        instance._index = index
        instance._dimension = index.d
        instance._id_map = np.load(f"{path}.idmap.npy").tolist()
        return instance
```

### Test Contract (Fake Index)

**Location**: `tests/unit/test_similarity.py`

```python
class FakeVectorIndex:
    """Brute-force fake index for unit tests."""
    
    def __init__(self, dimension: int):
        self._dimension = dimension
        self._vectors: List[NDArray[np.float32]] = []
        self._ids: List[int] = []
    
    @property
    def dimension(self) -> int:
        return self._dimension
    
    @property
    def size(self) -> int:
        return len(self._vectors)
    
    def add(self, vectors: NDArray[np.float32], ids: NDArray[np.int64]) -> None:
        if vectors.shape[1] != self._dimension:
            raise VectorIndexError("Dimension mismatch")
        self._vectors.extend(vectors)
        self._ids.extend(ids.tolist())
    
    def search(self, query: NDArray[np.float32], k: int) -> Tuple[NDArray[np.float32], NDArray[np.int64]]:
        if self.size == 0:
            raise VectorIndexError("Empty index")
        k = min(k, self.size)
        
        # Brute-force cosine similarity (vectors already normalized)
        db = np.vstack(self._vectors)  # (n, d)
        sims = query @ db.T  # (m, n)
        
        # Top-k per query
        top_indices = np.argpartition(-sims, k, axis=1)[:, :k]
        # Sort top-k by similarity descending
        row_indices = np.arange(query.shape[0])[:, None]
        top_sims = sims[row_indices, top_indices]
        sort_order = np.argsort(-top_sims, axis=1)
        sorted_indices = top_indices[row_indices, sort_order]
        sorted_sims = top_sims[row_indices, sort_order]
        
        # Map to external IDs
        external = np.array(self._ids, dtype=np.int64)[sorted_indices]
        return sorted_sims.astype(np.float32), external.astype(np.int64)
    
    def save(self, path: str) -> None:
        pass  # No-op for fake
    
    @classmethod
    def load(cls, path: str) -> "FakeVectorIndex":
        raise NotImplementedError("Fake index doesn't support load")