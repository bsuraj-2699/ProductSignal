# Feature Specification: AI Feedback Classification

**Feature Branch**: `002-ai-classification`

**Created**: 2026-11-26

**Status**: Draft

**Input**: User description: "Implement AI Classification page to classify imported feedback using SaaS Product Vibe, enabling Problem Clustering."

---

## User Scenarios & Testing

### User Story 1 - Classify All Unclassified Feedback (Priority: P1)

As a Product Manager, I want to run AI classification on all unclassified feedback so that Problem Clustering has structured data to work with.

**Why this priority**: This is the critical missing link — clustering requires classified feedback (primary_category, severity, sentiment, etc.) to group semantically similar feedback. Without classification, the pipeline stops at ingestion.

**Independent Test**: Can be fully tested by importing the Kaggle dataset, running classification, and verifying that all 8,469 feedback records get classifications with valid SaaS categories, sentiment, severity, and confidence scores.

**Acceptance Scenarios**:

1. **Given** a product with 8,469 imported feedback records and 0 classifications, **When** classification is executed, **Then** all records receive classifications with valid SaaS primary_category (one of 12 categories)
2. **Given** a feedback record "Dashboard loads slowly", **When** classified, **Then** it receives primary_category "performance_speed", sentiment "negative", severity "high" or "critical"
3. **Given** classification runs, **When** complete, **Then** each classification has confidence score, needs_review flag, summary, and evidence quotes
4. **Given** some records are already classified, **When** classification runs again, **Then** only unclassified records are processed (idempotent)

---

### User Story 2 - Monitor Classification Progress (Priority: P1)

As a Product Manager, I want to see real-time progress during classification so I know how long it will take and can catch issues early.

**Why this priority**: Classification of 8,000+ records takes time (LLM calls). Users need visibility into progress, current batch, and any errors.

**Independent Test**: Can be fully tested by starting classification on a large dataset and observing progress bar, batch counter, and ETA updates in real-time.

**Acceptance Scenarios**:

1. **Given** classification is running, **When** viewing the page, **Then** a progress bar shows percentage complete, current batch, and records processed
2. **Given** classification encounters an error, **When** viewing the page, **Then** the error is displayed but processing continues for remaining records
3. **Given** classification completes, **When** done, **Then** a summary shows total processed, successful, failed, and flagged for review

---

### User Story 3 - Review Low-Confidence Classifications (Priority: P2)

As a Product Manager, I want to see which classifications were flagged for review so I can manually verify uncertain results.

**Why this priority**: The PRD requires "Uncertain classifications flagged for review" (Feature 3, §393). The `needs_review` flag is set when confidence < threshold (0.7 default).

**Independent Test**: Can be fully tested by running classification, then filtering to show only `needs_review=true` records and verifying they have low confidence scores.

**Acceptance Scenarios**:

1. **Given** classification completed, **When** user clicks "Review Flagged" filter, **Then** only records with `needs_review=true` are shown
2. **Given** a flagged record, **When** viewing details, **Then** the low confidence score and reasoning are visible
3. **Given** a flagged record, **When** user manually corrects it, **Then** the correction is saved and `needs_review` is cleared

---

### User Story 4 - Configure Classification Parameters (Priority: P2)

As a Product Manager, I want to adjust classification batch size and retry settings to optimize for my dataset size and LLM reliability.

**Why this priority**: The PRD requires "Batch processing support" and "Retry handling for malformed outputs" (Feature 3, §395-396). These are configurable in the vibe config.

**Independent Test**: Can be fully tested by changing batch_size in vibe config, re-running classification, and observing different batch behavior.

**Acceptance Scenarios**:

1. **Given** vibe config has `batch_size: 10`, **When** classification runs, **Then** feedback is sent to LLM in batches of 10
2. **Given** vibe config has `max_retries: 3`, **When** LLM returns invalid JSON, **Then** up to 3 retries are attempted before marking as failed
3. **Given** user changes temperature in vibe config, **When** classification runs, **Then** the new temperature is used

---

## Requirements

### Functional Requirements

- **FR-001**: System MUST fetch all feedback records for the active product that lack an active classification
- **FR-002**: System MUST process feedback in batches per vibe config `batch_size` (default 10)
- **FR-003**: System MUST call the LLM classification service for each batch with the active Product Vibe
- **FR-004**: System MUST retry failed classifications up to vibe config `max_retries` (default 3) times
- **FR-005**: System MUST parse and validate LLM output against the classification schema (12 SaaS categories, sentiment, severity, etc.)
- **FR-006**: System MUST store successful classifications in `classifications` table with `classification_status='active'`
- **FR-007**: System MUST store failed attempts in `classification_attempts` table for audit
- **FR-008**: System MUST set `needs_review=true` when confidence < vibe config `confidence_review_threshold` (default 0.7)
- **FR-009**: System MUST display real-time progress: batches completed, records processed, success rate, flagged count
- **FR-010**: System MUST allow re-running classification (only processes unclassified records)
- **FR-011**: System MUST show classification results: category distribution, sentiment distribution, confidence histogram
- **FR-012**: System MUST allow filtering to show only `needs_review` records
- **FR-013**: System MUST allow manual correction of classification fields with audit trail
- **FR-014**: System MUST respect vibe config: `batch_size`, `max_retries`, `timeout_seconds`, `temperature`
- **FR-015**: System MUST use the active product's vibe configuration for taxonomy and analytical lens

### Key Entities

- **Classification**: AI-generated feedback classification. Attributes: primary_category, secondary_category, inferred_product_area, sentiment, severity, customer_intent, summary, confidence, needs_review, evidence_quotes, classification_reasoning, mentioned_feature, is_actionable, classification_status, model_name, prompt_version, classified_at
- **ClassificationAttempt**: Failed classification attempt audit record. Attributes: error_type, error_detail, raw_response, attempt_number

---

## Success Criteria

### Measurable Outcomes

- **SC-001**: Classification processes 8,469 records in under 30 minutes (with local Ollama)
- **SC-002**: At least 90% of records successfully classified (≤10% failure rate)
- **SC-003**: At least 80% of classifications have confidence ≥ 0.7 (not flagged for review)
- **SC-004**: All 12 SaaS categories are represented in results (no dead categories)
- **SC-005**: Failed attempts are logged in `classification_attempts` with error details
- **SC-006**: Progress updates at least every batch (configurable batch_size)

---

## Assumptions

- **Ollama Running**: Local Ollama service is available at `http://localhost:11434` with `qwen2.5:7b` model loaded
- **Active Product**: User has created a product and set it as active
- **Feedback Imported**: Feedback has been imported via the Feedback Ingestion page
- **Vibe Config**: SaaS vibe configuration is loaded and valid
- **Existing Infrastructure**: Classification service (`src/productsignal/classification/service.py`), prompting (`src/productsignal/classification/prompting.py`), and models (`src/productsignal/models/classification.py`) are already implemented and tested
- **Scope**: Only active product's feedback is classified; superseded classifications are ignored

---

## Edge Cases

- What happens when Ollama is not running? → Friendly error message with guidance to start Ollama
- What happens when LLM returns invalid JSON? → Retry up to max_retries, then log to classification_attempts and continue
- What happens when LLM times out? → Retry up to max_retries, then log failure
- What happens when all categories are exhausted? → Should not happen with 12 categories, but "other_unclear" catches edge cases
- What happens when feedback text is very long? → Preprocessing truncates to max_length (configurable)
- What happens if classification is interrupted? → Re-running picks up where it left off (only unclassified records)
- What if a record already has an active classification? → Skipped (idempotent)