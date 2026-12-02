# Contract: ClusterNamer

**Feature**: Problem Clustering  
**Protocol**: Python class (uses existing LLMProvider infrastructure)  
**Purpose**: Generate problem titles and descriptions from representative feedback

```python
from typing import Protocol, List, Optional
from dataclasses import dataclass

@dataclass(frozen=True)
class ClusterNamingResult:
    """Result of cluster naming."""
    problem_title: str           # ≤80 chars
    problem_description: str     # ≤300 chars

class ClusterNamer(Protocol):
    """Contract for generating cluster names from representative feedback."""
    
    def generate(
        self,
        representative_texts: List[str],
        vibe_analytical_focus: List[str],
        vibe_classification_categories: List[str]
    ) -> ClusterNamingResult:
        """
        Generate a problem title and description from representative feedback.
        
        Args:
            representative_texts: 3-5 verbatim feedback texts (representative samples)
            vibe_analytical_focus: Analytical lens from active vibe (e.g., ['workflow_efficiency', 'reliability'])
            vibe_classification_categories: Valid classification categories from vibe
            
        Returns:
            ClusterNamingResult with title and description
            
        Raises:
            NamingError: If LLM fails or output invalid
        """
        ...


class NamingError(Exception):
    """Raised when cluster naming fails."""
    pass
```

### Implementation: `LLMClusterNamer`

**Location**: `src/productsignal/clustering/naming.py`

```python
from typing import List
from productsignal.llm.base import LLMProvider
from productsignal.config import ProductVibe
from .models import ClusterNamingResult, NamingError

# Prompt version for traceability
NAMING_PROMPT_VERSION = "naming-v1"

SYSTEM_PROMPT = """You are a product intelligence analyst. Given representative customer feedback samples,
generate a concise problem title and description that captures the core issue.

RULES:
- Title: ≤80 characters, specific, actionable (e.g., "Dashboard Load Performance" not "Performance Issues")
- Description: ≤300 characters, grounded ONLY in the provided feedback
- Use the analytical focus areas to frame the problem appropriately
- Do NOT invent features, segments, metrics, or causes not mentioned in feedback
- Do NOT use marketing language or solutions — describe the PROBLEM only
- Output JSON only: {{"problem_title": "...", "problem_description": "..."}}"""

USER_PROMPT_TEMPLATE = """ANALYTICAL FOCUS: {analytical_focus}

REPRESENTATIVE FEEDBACK SAMPLES:
{feedback_samples}

Generate a problem title and description for this cluster. Respond with JSON only."""

class LLMClusterNamer:
    def __init__(self, provider: LLMProvider, vibe: ProductVibe):
        self._provider = provider
        self._vibe = vibe
    
    def generate(self, representative_texts: List[str]) -> ClusterNamingResult:
        if not representative_texts:
            raise NamingError("No representative texts provided")
        
        # Limit to 5 samples, truncate each to 500 chars
        samples = representative_texts[:5]
        formatted_samples = "\n\n---\n\n".join(
            f"Sample {i+1}: {text[:500]}" for i, text in enumerate(samples)
        )
        
        analytical_focus = ", ".join(self._vibe.analytical_focus)
        
        user_prompt = USER_PROMPT_TEMPLATE.format(
            analytical_focus=analytical_focus,
            feedback_samples=formatted_samples
        )
        
        response = self._provider.generate(
            user_prompt,
            system_prompt=SYSTEM_PROMPT,
            temperature=0.1,
            timeout_seconds=30.0,
        )
        
        # Parse JSON (reuse strict parsing from classification)
        import json
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError as e:
            raise NamingError(f"Invalid JSON from LLM: {e}") from e
        
        # Validate
        title = data.get("problem_title", "").strip()
        desc = data.get("problem_description", "").strip()
        
        if not title:
            raise NamingError("Missing problem_title in LLM response")
        if not desc:
            raise NamingError("Missing problem_description in LLM response")
        if len(title) > 80:
            title = title[:77] + "..."
        if len(desc) > 300:
            desc = desc[:297] + "..."
        
        return ClusterNamingResult(problem_title=title, problem_description=desc)
```

### Test Contract (Fake Namer)

**Location**: `tests/unit/test_naming.py`

```python
class FakeClusterNamer:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: ClusterNamingResult = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
    
    def generate(self, representative_texts, vibe_analytical_focus, vibe_classification_categories):
        self.recorded_calls.append({
            "n_samples": len(representative_texts),
            "focus": vibe_analytical_focus,
        })
        if self._fixed:
            return self._fixed
        # Default: use first feedback to generate generic title
        first = representative_texts[0] if representative_texts else "Unknown issue"
        # Simple heuristic: extract key nouns
        return ClusterNamingResult(
            problem_title=f"Customer Issue: {first[:50]}",
            problem_description=f"Cluster of {len(representative_texts)} similar feedback records."
        )
```

### Integration Notes

- Reuses existing `LLMProvider` protocol (`productsignal.llm.base`)
- Uses `OllamaProvider` for production, `FakeProvider` for tests
- Prompt version `naming-v1` recorded for traceability
- Temperature 0.1 for consistent output
- Falls back to heuristic if LLM unavailable (handled by service layer)