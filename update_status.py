with open('STATUS.md', 'r') as f:
    content = f.read()

# Pattern 1: Add experiment hypothesis page
old1 = """│       ├── 3_AI_Classification.py       # Batched classification with recommendations
│       └── 3_Problem_Clustering.py      # Clustering UI with merge/split/move
├── classification/"""

new1 = """│       ├── 3_AI_Classification.py       # Batched classification with recommendations
│       ├── 3_Problem_Clustering.py      # Clustering UI with merge/split/move
│       └── 5_Experiment_Hypothesis.py   # Experiment hypothesis generation/review
├── classification/"""

if old1 in content:
    content = content.replace(old1, new1)
    print("Replaced page list")
else:
    print("Pattern 1 not found")

# Pattern 2: Add experiments package after clustering
old2 = """├── clustering/
│   ├── embeddings.py                    # Sentence Transformers + fake
│   ├── similarity.py                    # FAISS vector index + fake
│   ├── algorithm.py                     # Threshold graph clustering + fake
│   ├── repository.py                    # SQLite cluster repo + fake
│   ├── naming.py                        # LLM cluster namer + fake
│   ├── service.py                       # Clustering orchestration + fake
│   └── models.py                        # Pydantic request/response models
├── db/"""

new2 = """├── clustering/
│   ├── embeddings.py                    # Sentence Transformers + fake
│   ├── similarity.py                    # FAISS vector index + fake
│   ├── algorithm.py                     # Threshold graph clustering + fake
│   ├── repository.py                    # SQLite cluster repo + fake
│   ├── naming.py                        # LLM cluster namer + fake
│   ├── service.py                       # Clustering orchestration + fake
│   └── models.py                        # Pydantic request/response models
├── experiments/                       # NEW: Experiment Hypothesis Generation
│   ├── __init__.py
│   ├── models.py                        # Pydantic models (Experiment, EvidenceReference, etc.)
│   ├── engine.py                        # Generation engine with structured LLM output
│   ├── validation.py                    # Validation pipeline with evidence traceability
│   ├── repository.py                    # SQLite repo with CRUD, version history
│   ├── service.py                       # Orchestration service
│   ├── prompting.py                     # Structured prompt construction
│   └── export.py                        # Export to Markdown/PDF/HTML (P1)
├── db/"""

if old2 in content:
    content = content.replace(old2, new2)
    print("Replaced clustering section")
else:
    print("Pattern 2 not found")
    # Find what's actually there
    idx = content.find('clustering/')
    if idx >= 0:
        print('Found clustering at:', content[idx:idx+500])

with open('STATUS.md', 'w') as f:
    f.write(content)

print("Done writing")