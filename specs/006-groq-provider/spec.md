# Feature Specification: Groq Provider Implementation

**Feature Branch**: `006-groq-provider`

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Implement Groq Provider with gpt-oss-120b model for LLM inference. Replace Grok with Groq and update saas.yaml and LLM Provider with same. Also make changes in base url when changes implemented replacement of Grok with Groq."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - LLM Inference via Groq API (Priority: P1)

As a ProductSignal user, I want the system to use Groq's gpt-oss-120b model for AI feedback classification so that I get high-quality classifications with cost-effective inference.

**Why this priority**: Core MVP feature - AI classification (P0 Feature 5) depends on a working LLM provider. Without it, the classification pipeline cannot function.

**Independent Test**: Can be fully tested by running the classification page with a valid Groq API key and verifying feedback records receive structured classifications with all required fields (category, sentiment, severity, intent, summary, confidence, evidence quotes).

**Acceptance Scenarios**:

1. **Given** a valid Groq API key is configured, **When** the classification pipeline runs on unclassified feedback, **Then** each record receives a valid classification with all required fields populated
2. **Given** an invalid or missing API key, **When** the classification pipeline attempts to connect, **Then** a clear error message indicates the authentication issue
3. **Given** network connectivity issues, **When** the provider times out, **Then** the error is surfaced with retry guidance

### User Story 2 - Configuration via saas.yaml (Priority: P1)

As a developer, I want the Groq provider configuration (model, base URL, API key) to be defined in saas.yaml so that the provider can be changed without code modifications.

**Why this priority**: Constitution Principle IV (PRD as Source of Truth) and Principle I (Fixed Technology Stack) require configuration-driven provider selection.

**Independent Test**: Can be fully tested by modifying saas.yaml to use "groq" provider with gpt-oss-120b and verifying the system reads and uses this configuration.

**Acceptance Scenarios**:

1. **Given** saas.yaml specifies provider name "groq", model "gpt-oss-120b", base_url "https://api.groq.com/openai/v1", **When** the application loads the vibe config, **Then** the ProviderConfig object reflects these values
2. **Given** the provider config is changed in saas.yaml, **When** the application restarts, **Then** the new provider is used without code changes

### User Story 3 - API Key Management via Environment Variable (Priority: P1)

As a user, I want to provide my Groq API key via environment variable so that credentials are not hardcoded in configuration files.

**Why this priority**: Security best practice - API keys must not be committed to version control.

**Independent Test**: Can be fully tested by setting GROQ_API_KEY in .env file and verifying the provider reads it correctly.

**Acceptance Scenarios**:

1. **Given** GROQ_API_KEY is set in .env, **When** the provider initializes, **Then** it reads the key from the environment
2. **Given** GROQ_API_KEY is not set, **When** the provider initializes, **Then** a clear error indicates the missing environment variable

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a Groq LLM provider implementation that conforms to the LLMProvider protocol
- **FR-002**: System MUST use gpt-oss-120b as the default model for Groq provider
- **FR-003**: System MUST use https://api.groq.com/openai/v1 as the base URL for Groq API
- **FR-004**: System MUST read API key from GROQ_API_KEY environment variable
- **FR-005**: System MUST support configurable timeout (default 30 seconds) and temperature (default 0.1)
- **FR-006**: System MUST support optional system prompt and per-request timeout/temperature overrides
- **FR-007**: saas.yaml MUST be updated to use provider name "groq" with model "gpt-oss-120b" and base_url "https://api.groq.com/openai/v1"
- **FR-008**: ProviderConfig validation MUST accept "groq" as a valid provider name
- **FR-009**: System MUST return structured LLMResponse with text, provider name, model, duration, and metadata
- **FR-010**: System MUST handle HTTP errors (401, 429, 500) with appropriate LLMResponseError
- **FR-011**: System MUST handle connection failures with LLMConnectionError
- **FR-012**: System MUST handle request timeouts with LLMTimeoutError
- **FR-013**: System MUST handle malformed JSON responses with LLMResponseError
- **FR-014**: Error messages MUST NOT leak sensitive data (API keys, prompts, response bodies)
- **FR-015**: Existing classification pipeline MUST work unchanged with the new Groq provider

### Key Entities

- **ProviderConfig**: Configuration for LLM provider (name, model, base_url, timeout_seconds, api_key_env)
- **GroqCloudProvider** (to be renamed/replaced): LLM provider implementation for Groq API
- **LLMResponse**: Standard response object containing generated text, provider identity, model, duration, and metadata

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Classification pipeline successfully processes feedback using Groq gpt-oss-120b model
- **SC-002**: All existing classification tests pass with Groq provider (476+ tests)
- **SC-003**: Provider initialization fails gracefully with clear error when GROQ_API_KEY is missing
- **SC-004**: Configuration changes in saas.yaml take effect without code modifications
- **SC-005**: API key is never logged or exposed in error messages
- **SC-006**: Request latency is reasonable (under 30 seconds for typical classification requests)

---

## Assumptions

- Groq API is OpenAI-compatible (uses /v1/chat/completions endpoint with same request/response format)
- gpt-oss-120b model is available on Groq API
- User has a valid Groq API key from console.groq.com
- Existing fake provider continues to work for testing
- Constitution v3.0.0 requirements are met (Fixed Technology Stack with Groq)
- No changes needed to classification prompting or taxonomy - only the provider backend changes

---

## Edge Cases

- What happens when Groq API returns rate limit (429)? System should surface retry-after guidance
- What happens when model is unavailable? System should return clear error with model name
- What happens when request exceeds token limits? System should handle gracefully with appropriate error
- How does system handle streaming vs non-streaming? Non-streaming is used for simplicity
- What happens with very long prompts? Groq API limits apply; system should validate/truncate