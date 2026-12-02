# Feature Specification: Grok Cloud Provider Configuration

**Feature Branch**: `004-grok-cloud-provider`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Update saas.yaml provider config to use Grok Cloud API with GPT model (e.g., grok-3 or gpt-4o), including API key from env var"

---

## User Scenarios & Testing

### User Story 1 - Configure Grok Cloud as LLM Provider (Priority: P1)

As a ProductSignal developer, I want to configure the SaaS vibe to use Grok Cloud (xAI) as the LLM provider with a GPT model, so that classification uses state-of-the-art models via cloud API.

**Why this priority**: This is a core infrastructure change required by the updated constitution (v2.0.0) which mandates Grok Cloud as the LLM provider. Without this, classification cannot function.

**Independent Test**: Can be fully tested by updating saas.yaml, setting the GROK_API_KEY environment variable, running classification on sample feedback, and verifying successful API calls to Grok Cloud with expected structured output.

**Acceptance Scenarios**:

1. **Given** saas.yaml has provider configured for Grok Cloud with model "gpt-4o", **When** classification runs, **Then** it calls Grok Cloud API (https://api.x.ai/v1) with the configured model and returns valid classification JSON
2. **Given** GROK_API_KEY environment variable is set, **When** the provider initializes, **Then** it reads the API key from the environment and uses it for authentication
3. **Given** classification is invoked, **When** the provider makes the API call, **Then** it uses the configured model (e.g., "gpt-4o" or "grok-3") and returns structured JSON matching the classification schema

---

### User Story 2 - Environment Variable Configuration (Priority: P1)

As a ProductSignal operator, I want to configure the Grok Cloud API key via environment variable, so that secrets are not stored in configuration files.

**Why this priority**: Security best practice requires API keys to be injected at runtime via environment variables, not committed to configuration files.

**Independent Test**: Can be fully tested by setting GROK_API_KEY in the environment, starting the application, and verifying the provider reads the key from the environment and uses it for API authentication.

**Acceptance Scenarios**:

1. **Given** GROK_API_KEY is set in the environment, **When** the provider initializes, **Then** it reads the key from os.environ["GROK_API_KEY"] and uses it for API calls
2. **Given** GROK_API_KEY is not set, **When** the provider initializes, **Then** it raises a clear configuration error indicating the missing API key
3. **Given** the API key is set, **When** classification runs, **Then** the Authorization header is correctly set to "Bearer {GROK_API_KEY}" for API requests

---

## Requirements

### Functional Requirements

- **FR-001**: System MUST support Grok Cloud (xAI) as an LLM provider in saas.yaml provider configuration
- **FR-002**: System MUST accept model name configuration (e.g., "gpt-4o", "grok-3") in provider configuration
- **FR-003**: System MUST read API key from GROK_API_KEY environment variable
- **FR-004**: System MUST raise a clear error if GROK_API_KEY is not set when provider is Grok Cloud
- **FR-005**: System MUST use the configured base URL for Grok Cloud API (https://api.x.ai/v1)
- **FR-006**: System MUST use the configured model name in API requests
- **FR-007**: System MUST include Authorization header with Bearer token from GROK_API_KEY
- **FR-008**: System MUST maintain OpenAI-compatible API request/response format for Grok Cloud
- **FR-009**: System MUST preserve existing classification schema and output format
- **FR-010**: System MUST preserve existing retry logic, timeout, and temperature configuration

### Key Entities

- **ProviderConfig**: Configuration for LLM provider including name, model, base_url, timeout_seconds, and API key reference
- **GrokCloudProvider**: LLM provider implementation for Grok Cloud (xAI) API with OpenAI-compatible interface

---

## Success Criteria

### Measurable Outcomes

- **SC-001**: Classification succeeds using Grok Cloud API with configured model (gpt-4o or grok-3)
- **SC-002**: API key is read from environment variable, not from config file
- **SC-003**: Clear error message when GROK_API_KEY is missing
- **SC-004**: Classification output format matches existing schema (primary_category, sentiment, severity, etc.)
- **SC-005**: API request uses correct base URL (https://api.x.ai/v1) and Authorization header
- **SC-006**: Existing classification functionality (batch processing, retries, timeouts) works unchanged

---

## Assumptions

- Grok Cloud API is OpenAI-compatible (uses same request/response format as OpenAI API)
- GROK_API_KEY environment variable will be set by the operator/deployment system
- Grok Cloud API base URL is https://api.x.ai/v1
- Available models include "gpt-4o" and "grok-3" (exact model names to be verified)
- Existing classification schema (12 SaaS categories, sentiment, severity, etc.) remains unchanged
- Existing retry logic (max_retries=3), timeout (30s), temperature (0.1) should work with Grok Cloud
- Embeddings remain local (Sentence Transformers) - only LLM inference changes to cloud

---

## Edge Cases

- What happens when GROK_API_KEY is set but invalid? → Provider should raise authentication error with clear message
- What happens when Grok Cloud API returns rate limit? → Existing retry logic should handle it (max_retries=3)
- What happens when model name is not available? → Should fall back to default or raise clear error
- What happens when API timeout occurs? → Existing timeout_seconds configuration should apply
- What happens if Grok Cloud returns non-JSON or malformed response? → Existing parsing/validation logic should handle it