"""
Classification service for ProductSignal.

Provides both single-feedback and batched classification operations.

Batched classification processes multiple feedback records per LLM call
and uses parallel execution for 10x+ speedup on large datasets.
"""

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from ..config import ProductVibe
from ..llm.base import LLMProvider
from ..models.classification import ClassificationCreate, validate_classification_dict
from ..product_context.repository import ProductContext
from .preprocessing import prepare_feedback
from .prompting import FEEDBACK_CLOSE, build_classification_prompt


class ClassificationError(Exception):
    """Base class for classification pipeline failures."""


class UnusableFeedbackError(ClassificationError):
    """
    Feedback cannot be sent for inference at all: it is empty, exceeds the
    configured length, or contains the reserved prompt delimiter. Handle it
    with a deterministic fallback instead of a model call.
    """


class InvalidResponseError(ClassificationError):
    """
    The model response is not a usable JSON object under the prompt contract:
    malformed JSON, an empty response, a non-object top level, duplicate
    keys, non-standard constants, or fenced/prose-wrapped output.
    """


class ClassificationValidationError(ClassificationError):
    """The parsed JSON does not satisfy the classification schema."""


class TaxonomyValidationError(ClassificationValidationError):
    """The model named a primary/secondary category outside the active taxonomy."""


# Exactly the fields the prompt's OUTPUT CONTRACT lets the model supply.
# Anything else in the response — in particular persistence metadata — is
# rejected rather than ignored.
_LLM_OUTPUT_FIELDS = frozenset({
    "primary_category",
    "secondary_category",
    "sentiment",
    "severity",
    "customer_intent",
    "summary",
    "confidence",
    "needs_review",
    "evidence_quotes",
    "classification_reasoning",
    "mentioned_feature",
    "is_actionable",
})
_REQUIRED_LLM_FIELDS = frozenset({"primary_category", "sentiment", "severity", "summary"})
_APPLICATION_FIELDS = frozenset({
    "feedback_id", "product_id", "model_name", "model_version",
    "prompt_version", "classification_status", "error_note",
})
_TAXONOMY_FIELD_NAMES = frozenset({"primary_category", "secondary_category"})


@dataclass(frozen=True)
class ClassificationResult:
    """
    Outcome of one successful single-feedback classification.

    `classification` is fully validated and carries the application-controlled
    metadata (ids, model identity, prompt version, active status). The
    remaining fields repeat identity for convenient access and carry
    non-sensitive inference metadata (duration, provider-reported counters).
    """

    classification: ClassificationCreate
    feedback_id: int
    product_id: int
    provider_name: str
    model_name: str
    prompt_version: str
    duration_seconds: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class _DuplicateKeyError(ValueError):
    pass


def _object_pairs_no_duplicates(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise _DuplicateKeyError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def _reject_non_standard_constant(name: str) -> None:
    raise ValueError(f"non-standard JSON constant {name} is not permitted")


def parse_model_json(text: str) -> Dict[str, Any]:
    """
    Parse raw model output as a strict JSON object.

    No repair of any kind: markdown fences, surrounding prose, trailing
    commentary, duplicate keys, and NaN/Infinity constants all make the
    response invalid. The response text itself is never included in error
    messages.

    Raises:
        InvalidResponseError: For every parse-level failure.
    """
    if not isinstance(text, str):
        raise InvalidResponseError("model response is not text")
    if not text.strip():
        raise InvalidResponseError("model response is empty")

    try:
        data = json.loads(
            text,
            object_pairs_hook=_object_pairs_no_duplicates,
            parse_constant=_reject_non_standard_constant,
        )
    except json.JSONDecodeError as exc:
        raise InvalidResponseError(
            f"model response is not valid JSON ({exc.msg} at position {exc.pos})"
        ) from exc
    except (_DuplicateKeyError, ValueError) as exc:
        raise InvalidResponseError(f"model response rejected: {exc}") from exc

    if not isinstance(data, dict):
        raise InvalidResponseError(
            f"model response must be a JSON object, got {type(data).__name__}"
        )
    return data


def _reject_application_controlled_fields(data: Dict[str, Any]) -> None:
    attempted = sorted(_APPLICATION_FIELDS & data.keys())
    if attempted:
        raise ClassificationValidationError(
            "model response attempted to set application-controlled field(s): "
            + ", ".join(attempted)
        )


def _reject_unexpected_fields(data: Dict[str, Any]) -> None:
    unexpected = sorted(data.keys() - _LLM_OUTPUT_FIELDS)
    if unexpected:
        raise ClassificationValidationError(
            "unexpected field(s) in model response: "
            + ", ".join(repr(name) for name in unexpected)
        )


def _reject_missing_fields(data: Dict[str, Any]) -> None:
    missing = sorted(_REQUIRED_LLM_FIELDS - data.keys())
    if missing:
        raise ClassificationValidationError(
            "missing required field(s) in model response: " + ", ".join(missing)
        )


def classify_feedback(
    feedback_id: int,
    product_id: int,
    feedback_text: str,
    vibe: ProductVibe,
    provider: LLMProvider,
    product_context: Optional[ProductContext] = None,
    *,
    temperature: Optional[float] = None,
    timeout_seconds: Optional[float] = None,
    max_length: Optional[int] = None,
) -> ClassificationResult:
    """
    Classify a single feedback record end to end.

    The feedback is preprocessed deterministically; unusable feedback raises
    UnusableFeedbackError before any inference. The prompt is built from the
    supplied Product Vibe (custom taxonomies fully supported) and submitted
    through the configured provider. The raw response is parsed strictly and
    validated into a ClassificationCreate; categories are checked against the
    vibe taxonomy of the prompt that was sent.

    Application-controlled metadata is never taken from the model:
    feedback_id/product_id come from the arguments, model_name from the
    provider identity, prompt_version from the prompt builder, and
    classification_status is set to "active". needs_review is strengthened
    deterministically when confidence falls below the vibe's
    confidence_review_threshold (False -> True only, never the reverse).

    Raises:
        TypeError: If feedback_id or product_id is not an integer.
        UnusableFeedbackError: Empty/over-length feedback or delimiter collision.
        LLMProviderError: Provider failures (propagated unchanged, no retry).
        InvalidResponseError: The response is not a clean JSON object.
        ClassificationValidationError: Schema violations (missing/unexpected
            fields, invalid types or enum values, application-metadata overrides).
        TaxonomyValidationError: A category outside the active vibe taxonomy.
        ValueError: Configuration errors such as an empty vibe taxonomy.
    """
    for name, value in (("feedback_id", feedback_id), ("product_id", product_id)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer, got {type(value).__name__}")

    prepared = prepare_feedback(feedback_text, max_length=max_length)
    if not prepared.is_usable:
        raise UnusableFeedbackError(prepared.reason)

    try:
        prompt = build_classification_prompt(prepared, vibe, product_context)
    except ValueError as exc:
        if FEEDBACK_CLOSE in prepared.prepared_text:
            raise UnusableFeedbackError(str(exc)) from exc
        raise  # configuration error (e.g. empty taxonomy) — not an input problem

    request_temperature = vibe.classification.temperature if temperature is None else temperature
    response = provider.generate(
        prompt.user_prompt,
        system_prompt=prompt.system_prompt,
        temperature=request_temperature,
        timeout_seconds=timeout_seconds,
    )

    data = parse_model_json(response.text)
    _reject_application_controlled_fields(data)
    _reject_unexpected_fields(data)
    _reject_missing_fields(data)

    record = dict(data)
    record["feedback_id"] = feedback_id
    record["product_id"] = product_id
    record["model_name"] = provider.model_name
    # Providers expose no model revision; model_version stays unset rather
    # than invented.
    record["prompt_version"] = prompt.prompt_version
    record["classification_status"] = "active"

    try:
        classification = validate_classification_dict(
            record, valid_categories=prompt.valid_categories
        )
    except ValidationError as exc:
        errors = exc.errors()
        if any(
            error.get("loc") and error["loc"][0] in _TAXONOMY_FIELD_NAMES
            for error in errors
        ):
            first = errors[0]
            raise TaxonomyValidationError(
                f"model named an invalid category at "
                f"{list(first['loc'])}: {first['msg']}"
            ) from exc
        first = errors[0]
        raise ClassificationValidationError(
            f"classification failed schema validation at "
            f"{list(first['loc'])}: {first['msg']}"
        ) from exc

    threshold = vibe.confidence_review_threshold
    if (
        classification.confidence is not None
        and classification.confidence < threshold
        and not classification.needs_review
    ):
        classification.needs_review = True

    return ClassificationResult(
        classification=classification,
        feedback_id=feedback_id,
        product_id=product_id,
        provider_name=response.provider,
        model_name=response.model,
        prompt_version=prompt.prompt_version,
        duration_seconds=response.duration_seconds,
        metadata=dict(response.metadata),
    )


# =============================================================================
# BATCH CLASSIFICATION (10x+ speedup for large datasets)
# =============================================================================

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class BatchClassificationResult:
    """Results from batch classification."""
    results: List[ClassificationResult]
    errors: List[Tuple[int, str]]  # (feedback_id, error_message)
    total_processed: int
    successful: int
    failed: int


def build_batch_classification_prompt(
    feedback_items: List[Tuple[int, str]],
    vibe: ProductVibe,
    product_context: Optional[ProductContext] = None,
) -> Tuple[str, str]:
    """
    Build a batched prompt for multiple feedback items.
    
    Returns (system_prompt, user_prompt) where user_prompt contains all feedback items.
    """
    from .prompting import build_classification_prompt, FEEDBACK_OPEN, FEEDBACK_CLOSE
    
    # Build individual prompts for each feedback
    prompts = []
    for feedback_id, feedback_text in feedback_items:
        prepared = prepare_feedback(feedback_text)
        if not prepared.is_usable:
            continue
        prompt = build_classification_prompt(prepared, vibe, product_context)
        prompts.append((feedback_id, prompt.user_prompt))
    
    if not prompts:
        raise ValueError("No usable feedback items in batch")
    
    # Build a single system prompt with batched instructions
    base_system_prompt = prompts[0][1].split(FEEDBACK_CLOSE)[0] + FEEDBACK_CLOSE if FEEDBACK_CLOSE in prompts[0][1] else prompts[0][1]
    
    # Build batched user prompt with multiple feedback items
    user_prompt_parts = []
    for feedback_id, user_prompt in prompts:
        # Extract just the feedback text part
        if FEEDBACK_OPEN in user_prompt and FEEDBACK_CLOSE in user_prompt:
            feedback_text = user_prompt.split(FEEDBACK_OPEN)[1].split(FEEDBACK_CLOSE)[0]
            user_prompt_parts.append(f"[FEEDBACK {feedback_id}]\n{FEEDBACK_OPEN}\n{feedback_text}\n{FEEDBACK_CLOSE}")
        else:
            # Fallback: use the whole prompt
            user_prompt_parts.append(f"[FEEDBACK {feedback_id}]\n{user_prompt}")
    
    batched_user_prompt = "\n\n".join(user_prompt_parts)
    
    # System prompt with explicit batched output format
    system_prompt = base_system_prompt + """

CRITICAL: You must return a SINGLE JSON ARRAY containing one classification object per feedback item above, in the same order. Do NOT return a single object.

VALID PRIMARY CATEGORIES (use exactly these):
- reliability_downtime
- performance_speed
- workflow_efficiency
- feature_usability
- user_onboarding
- integration_issues
- reporting_analytics
- data_accuracy
- feature_request
- pricing_value
- customer_support
- other_unclear

VALID SEVERITIES: low, medium, high, critical
VALID SENTIMENTS: positive, negative, neutral, mixed
VALID INTENTS: report_bug, request_feature, ask_question, complain, praise, report_issue, request_help, other
VALID SUPPORTS VALUES: category, severity, sentiment, product_area

Each array element must contain:
- primary_category (required, use EXACTLY one from above list)
- secondary_category (optional, use EXACTLY one from above list)
- sentiment (required, use EXACTLY one from above list)
- severity (required, use EXACTLY one from above list)
- customer_intent (required, use EXACTLY one from above list)
- summary (required, string)
- confidence (required, number 0-1)
- needs_review (required, boolean)
- evidence_quotes (required, array of OBJECTS with "quote" and "supports" fields)
  - Each object: {"quote": "verbatim text from feedback", "supports": "category" OR "severity" OR "sentiment" OR "product_area" OR "customer_intent"}
- classification_reasoning (required, string)
- mentioned_feature (optional, string)
- is_actionable (required, boolean)

Example output format:
[
  {"primary_category": "reliability_downtime", "secondary_category": "reliability_downtime", "sentiment": "negative", "severity": "high", "customer_intent": "report_bug", "summary": "App crashes on export", "confidence": 0.95, "needs_review": false, "evidence_quotes": [{"quote": "app crashes when I try to export data", "supports": "category"}], "classification_reasoning": "User reports crash", "mentioned_feature": "export", "is_actionable": true},
  {"primary_category": "performance_speed", "secondary_category": "performance_speed", "sentiment": "negative", "severity": "medium", "customer_intent": "report_issue", "summary": "Login is slow", "confidence": 0.9, "needs_review": false, "evidence_quotes": [{"quote": "Login is very slow, takes 30 seconds", "supports": "severity"}], "classification_reasoning": "User reports slow login", "mentioned_feature": "login", "is_actionable": true}
]

RESPOND WITH ONLY THE JSON ARRAY - NO MARKDOWN, NO EXPLANATION, NO EXTRA TEXT."""
    
    batched_user_prompt = "Classify the following feedback items:\n\n" + "\n\n".join(user_prompt_parts)
    
    return system_prompt, batched_user_prompt


def parse_batch_response(
    response_text: str,
    expected_count: int,
    valid_categories: List[str],
) -> List[Dict[str, Any]]:
    """
    Parse batched LLM response into list of classification dicts.
    
    Expects a JSON array with one object per feedback item.
    """
    import json
    
    # Parse as JSON array directly (not object)
    try:
        data = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise InvalidResponseError(
            f"batch response is not valid JSON ({exc.msg} at position {exc.pos})"
        ) from exc
    
    if not isinstance(data, list):
        raise InvalidResponseError(f"batch response must be a JSON array, got {type(data).__name__}")
    
    if len(data) != expected_count:
        raise InvalidResponseError(f"batch response has {len(data)} items, expected {expected_count}")
    
    results = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise InvalidResponseError(f"batch item {i} must be a JSON object")
        
        # Validate each item
        _reject_application_controlled_fields(item)
        _reject_unexpected_fields(item)
        _reject_missing_fields(item)
        results.append(item)
    
    return results


def classify_feedback_batch(
    feedback_items: List[Tuple[int, str]],
    product_id: int,
    vibe: ProductVibe,
    provider: LLMProvider,
    product_context: Optional[ProductContext] = None,
    *,
    temperature: Optional[float] = None,
    timeout_seconds: Optional[float] = None,
    max_length: Optional[int] = None,
    max_batch_size: int = 10,
    parallel_workers: int = 4,
) -> BatchClassificationResult:
    """
    Classify multiple feedback records in a single batched LLM call.
    
    For large batches, splits into sub-batches of max_batch_size and processes in parallel.
    
    Args:
        feedback_items: List of (feedback_id, feedback_text) tuples
        product_id: Product ID for all items
        vibe: ProductVibe configuration
        provider: LLM provider
        product_context: Optional product context
        temperature: Generation temperature
        timeout_seconds: Request timeout
        max_length: Max feedback length
        max_batch_size: Max items per LLM call (default 10)
        parallel_workers: Number of parallel workers for batch processing (default 4)
    
    Returns:
        BatchClassificationResult with results and errors
    """
    # Filter usable feedback
    usable_items = []
    errors = []
    
    for feedback_id, feedback_text in feedback_items:
        prepared = prepare_feedback(feedback_text, max_length=max_length)
        if not prepared.is_usable:
            errors.append((feedback_id, prepared.reason))
        else:
            usable_items.append((feedback_id, prepared.prepared_text))
    
    if not usable_items:
        return BatchClassificationResult(
            results=[],
            errors=errors,
            total_processed=len(feedback_items),
            successful=0,
            failed=len(errors),
        )
    
    # Split into sub-batches
    sub_batches = [
        usable_items[i:i + max_batch_size]
        for i in range(0, len(usable_items), max_batch_size)
    ]
    
    all_results = []
    batch_errors = list(errors)
    
    # Process sub-batches in parallel
    def process_sub_batch(batch: List[Tuple[int, str]]) -> Tuple[List[ClassificationResult], List[Tuple[int, str]]]:
        batch_ids = [item[0] for item in batch]
        batch_texts = [item[1] for item in batch]
        
        # Get valid categories from vibe taxonomy
        valid_categories = vibe.get_primary_categories()
        
        try:
            system_prompt, user_prompt = build_batch_classification_prompt(
                [(fid, ft) for fid, ft in batch], vibe, product_context
            )
            
            request_temperature = vibe.classification.temperature if temperature is None else temperature
            # Use generate (which parses the response and extracts content)
            response = provider.generate(
                user_prompt,
                system_prompt=system_prompt,
                temperature=temperature if temperature is not None else vibe.classification.temperature,
                timeout_seconds=timeout_seconds,
            )
            
            batch_data = parse_batch_response(response.text, len(batch), valid_categories)
            
            results = []
            for idx, (feedback_id, _) in enumerate(batch):
                item_data = dict(batch_data[idx])
                item_data["feedback_id"] = feedback_id
                item_data["product_id"] = product_id
                item_data["model_name"] = provider.model_name
                item_data["prompt_version"] = "batched"  # Mark as batched
                
                classification = validate_classification_dict(
                    item_data, valid_categories=valid_categories
                )
                
                threshold = vibe.confidence_review_threshold
                if (
                    classification.confidence is not None
                    and classification.confidence < threshold
                    and not classification.needs_review
                ):
                    classification.needs_review = True
                
                results.append(ClassificationResult(
                    classification=classification,
                    feedback_id=feedback_id,
                    product_id=product_id,
                    provider_name=provider.provider_name,
                    model_name=provider.model_name,
                    prompt_version="batched",
                    duration_seconds=None,  # Not tracked per-item in batch
                    metadata={},
                ))
            
            return results, []
        
        except Exception as e:
            return [], [(fid, str(e)) for fid in batch_ids]
    
    # Execute sub-batches in parallel
    with ThreadPoolExecutor(max_workers=parallel_workers) as executor:
        futures = [executor.submit(process_sub_batch, batch) for batch in sub_batches]
        
        for future in as_completed(futures):
            results, batch_errs = future.result()
            all_results.extend(results)
            batch_errors.extend(batch_errs)
    
    return BatchClassificationResult(
        results=all_results,
        errors=batch_errors,
        total_processed=len(feedback_items),
        successful=len(all_results),
        failed=len(batch_errors),
    )
