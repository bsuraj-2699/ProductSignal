# Quickstart: Experiment Hypothesis Generator

## Prerequisites

1. **Environment Setup**
   ```bash
   # Ensure .env has LLM provider configured
   # At minimum one of:
   # LLM_PROVIDER=gemini && GEMINI_API_KEY=...
   # LLM_PROVIDER=anthropic && ANTHROPIC_API_KEY=...
   # LLM_PROVIDER=openai && OPENAI_API_KEY=...
   
   # Default model configs in .env.example
   cp .env.example .env
   # Edit .env with your API keys
   ```

2. **Database Ready**
   - SQLite database at `data/productsignal.db`
   - Run migrations: `python -c "from productsignal.db.connection import initialize_database; initialize_database()"`
   - Ensure `experiments` table exists with `version_history` and `opportunity_brief_id` columns

3. **Test Data**
   - Have at least one scored opportunity with approved opportunity brief and cluster evidence
   - Run classification, clustering, scoring, and brief generation pipelines first if needed

---

## Quick Validation Scenarios

### Scenario 1: Generate Hypothesis from Approved Opportunity

**Setup**: Approved opportunity brief exists with cluster evidence

**Steps**:
1. Start Streamlit app:
   ```bash
   streamlit run src/productsignal/app/Home.py
   ```

2. Navigate to **Experiment Hypothesis** page (page 5)

3. Select a scored opportunity with approved brief from dropdown

4. Click **"Generate Hypothesis"**

5. Observe progress bar (should complete < 30 seconds)

**Expected Result**:
- Hypothesis generated with all 7 components populated
- Evidence references visible in each component (clickable citations)
- Status shows "draft"
- Validation passes (green checkmark)

**Verify**:
- [ ] All 7 components present: Problem Statement, Hypothesis Statement, Target Segment, Primary Metric, Secondary Metrics, Test Approach, Guardrails
- [ ] Each factual claim has `[FEEDBACK_ID: "verbatim quote"]` citation
- [ ] Clicking citation opens evidence panel with original feedback
- [ ] Status badge shows "Draft"
- [ ] Validation passes (green checkmark)

---

### Scenario 2: Review and Approve Hypothesis Workflow

**Setup**: Draft hypothesis exists from Scenario 1

**Steps**:
1. On hypothesis detail view, click **"Review"** button
2. Edit "Hypothesis Statement" section if needed:
   - Click pencil icon on section
   - Modify text
   - Click "Save"
3. Click **"Approve"** button
4. Verify status changes to "Approved" with timestamp
5. Click **"Archive"**
6. Verify status changes to "Archived" and hypothesis hidden from active list

**Expected Result**:
- Status transitions: `draft` → `reviewed` → `approved` → `archived`
- Version history records each transition with timestamp/user
- Approved hypothesis shows green "Approved" badge
- Archived hypothesis hidden from active list (show with "Show Archived" toggle)

**Verify**:
- [ ] Status transitions work in correct order
- [ ] Version history shows all changes with timestamps
- [ ] Approved hypothesis cannot be edited (read-only)
- [ ] Archived hypothesis excluded from active list

---

### Scenario 3: Evidence Traceability Verification

**Setup**: Approved hypothesis from Scenario 2

**Steps**:
1. In "Hypothesis Statement" section, find a citation like `[123: "system crashes during export"]`
2. Click the citation
3. Evidence panel opens showing:
   - Original feedback text
   - Source (e.g., "support_ticket")
   - Date
   - Customer segment
   - Similarity score
3. Verify quote matches verbatim in source feedback
4. Check "Guardrails" section - all references listed with relevance scores

**Expected Result**:
- Every citation links to valid feedback record
- Quote matches verbatim in source
- Source metadata displayed correctly
- All references listed with relevance scores

**Verify**:
- [ ] All citations clickable and functional
- [ ] Quotes match verbatim (no paraphrasing)
- [ ] Source, date, segment, similarity displayed
- [ ] All references comprehensive

---

### Scenario 4: Edge Case - Missing Cluster Evidence

**Setup**: Scored opportunity with NO classified feedback in cluster

**Steps**:
1. Select such opportunity
2. Click "Generate Hypothesis"

**Expected Result**:
- Clear error message: "No classified feedback in cluster. Cannot generate hypothesis."
- No empty hypothesis created
- User can retry after classifying feedback

**Verify**:
- [ ] Clear error message (not generic)
- [ ] No partial hypothesis created
- [ ] User guided to classify feedback first

---

### Scenario 5: Edge Case - Conflicting Feedback

**Setup**: Cluster with mixed positive/negative feedback

**Steps**:
1. Generate hypothesis for mixed-sentiment cluster
2. Review "Hypothesis Statement" and "Problem Statement" sections

**Expected Result**:
- Hypothesis reflects mixed sentiment (not forced positive/negative)
- Both perspectives cited with evidence
- "Guardrails" section notes conflicting feedback

**Verify**:
- [ ] Mixed sentiment accurately reflected
- [ ] Both positive and negative feedback cited
- [ ] Guardrails section acknowledges conflict

---

### Scenario 6: Edge Case - LLM Unavailable

**Setup**: Temporarily disable API key or network

**Steps**:
1. Set invalid API key in `.env`
2. Attempt hypothesis generation

**Expected Result**:
- Clear error: "LLM provider unavailable. Please check API key and connection."
- Draft state preserved (can retry after fixing)
- No partial hypothesis saved

**Verify**:
- [ ] Clear error message
- [ ] Retry button available
- [ ] No partial data saved

---

## Running Tests

### Unit Tests (Experiments Package)
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/unit/experiments/ -v
```

### Integration Tests (Streamlit Page)
```bash
python -m pytest tests/test_experiments_page.py -v
```

### All Tests
```bash
python -m pytest tests/ -x -q
```

---

## Expected Test Coverage

| Module | Test File | Key Tests |
|--------|-----------|-----------|
| Engine | `test_engine.py` | Generation, validation, error handling |
| Repository | `test_repository.py` | CRUD, status transitions, version history |
| Validation | `test_validation.py` | Guardrails, evidence coverage, fact/assumption |
| Prompting | `test_prompting.py` | Prompt construction, citation formatting |
| Export | `test_export.py` | Markdown, PDF, HTML export |
| Page | `test_experiments_page.py` | UI flow, status transitions, evidence panel |

---

## Troubleshooting

| Issue | Cause | Fix |
|-------|-------|-----|
| "LLM provider not configured" | Missing API key | Set `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` in `.env` |
| "No classified feedback" | Cluster not classified | Run classification pipeline first |
| "Validation failed: unsupported claims" | LLM generated claims without evidence | Check prompt includes citation instructions; lower temperature |
| "Evidence quote mismatch" | Quote not verbatim | Check citation extraction regex in validation |
| Brief not appearing in list | Status = archived | Enable "Show Archived" filter |
| Export fails | Missing dependencies | Install `reportlab` (PDF) or `weasyprint` (HTML→PDF) |

---

## Development Workflow

1. **Make Changes** → Edit source in `src/productsignal/experiments/`
2. **Run Unit Tests** → `pytest tests/unit/experiments/ -v`
3. **Run Integration** → `pytest tests/test_experiments_page.py -v`
4. **Manual Test** → `streamlit run src/productsignal/app/Home.py`
5. **Verify** → Run through Scenarios 1-6 above
6. **Commit** → All tests pass, scenarios verified