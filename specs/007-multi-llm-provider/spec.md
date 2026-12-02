# Feature Specification: Multi-LLM Provider Factory

**Feature Branch**: `007-multi-llm-provider`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "Implement multi-LLM provider factory with Gemini, Anthropic, OpenAI support
Add multi-LLM provider configuration to .env.example and .env
Update saas.yaml for multi-LLM provider configuration
Update classification service to use multi-LLM provider factory
Remove Groq provider implementation
Add tests for multi-LLM provider factory and switching
Update documentation and .env.example for multi-LLM providers"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Select LLM Provider via Configuration (Priority: P1)

As a ProductSignal user, I want to select which LLM provider (Gemini, Anthropic, or OpenAI) powers the AI classification by setting an environment variable, so that I can choose the best provider for my cost, quality, and latency requirements.

**Why this priority**: This is the core feature - enabling provider choice is the primary value proposition.

**Independent Test**: Can be fully tested by setting LLM_PROVIDER to each supported value and verifying the correct provider is instantiated and used for classification.

**Acceptance Scenarios**:

1. **Given** LLM_PROVIDER=gemini and valid GEMINI_API_KEY, **When** the application starts, **Then** the Gemini provider is used for classification
2. **Given** LLM_PROVIDER=anthropic and valid ANTHROPIC_API_KEY, **When** the application starts, **Then** the Anthropic provider is used for classification
3. **Given** LLM_PROVIDER=openai and valid OPENAI_API_KEY, **When** the application starts, **Then** the OpenAI provider is used for classification
4. **Given** LLM_PROVIDER is not set but GEMINI_API_KEY is present, **When** the application starts, **Then** Gemini is used as default (priority 1)
5. **Given** LLM_PROVIDER is not set but ANTHROPIC_API_KEY is present (no GEMINI_API_KEY), **When** the application starts, **Then** Anthropic is used as default (priority 2)
6. **Given** no LLM_PROVIDER and no API keys set, **When** the application starts, **Then** a clear error message indicates missing provider configuration

---

### User Story 2 - Select Specific Model per Provider (Priority: P1)

As a ProductSignal user, I want to specify which model to use for each provider (e.g., gemini-1.5-pro vs gemini-1.5-flash), so that I can optimize for cost, quality, or latency based on my needs.

**Why this priority**: Model selection within a provider is essential for cost/quality optimization.

**Independent Test**: Can be fully tested by setting LLM_MODEL to different valid models for each provider and verifying the correct model is used.

**Acceptance Scenarios**:

1. **Given** LLM_PROVIDER=gemini and LLM_MODEL=gemini-1.5-pro, **When** classification runs, **Then** gemini-1.5-pro model is used
2. **Given** LLM_PROVIDER=gemini and LLM_MODEL=gemini-1.5-flash, **When** classification runs, **Then** gemini-1.5-flash model is used
3. **Given** LLM_PROVIDER=anthropic and LLM_MODEL=claude-3-5-sonnet-20241022, **When** classification runs, **Then** that model is used
3. **Given** LLM_PROVIDER=openai and LLM_MODEL=gpt-4o, **When** classification runs, **Then** gpt-4o model is used
4. **Given** an invalid model name for the selected provider, **When** the application starts, **Then** a clear validation error is shown

---

### User Story 3 - Configure Provider via saas.yaml (Priority: P1)

As a developer, I want to configure the LLM provider and model in saas.yaml with environment variable interpolation, so that the vibe configuration drives the provider setup.

**Why this priority**: Configuration over code is a core principle; saas.yaml is the single source of truth for vibe configuration.

**Independent Test**: Can be fully tested by setting provider/model in saas.yaml with environment variable references and verifying they are resolved correctly.

**Acceptance Scenarios**:

1. **Given** saas.yaml has `llm.provider: ${LLM_PROVIDER}` and `llm.model: ${LLM_MODEL}`, **When** the vibe loads, **Then** the values are resolved from environment variables
2. **Given** saas.yaml has explicit provider/model without env vars, **When** the vibe loads, **Then** those explicit values are used
3. **Given** saas.yaml is missing llm section, **When** the vibe loads, **Then** a clear error indicates missing provider configuration

---

### User Story 4 - Classification Service Uses Multi-Provider Factory (Priority: P1)

As a ProductSignal user, I want the AI Classification page to use the multi-provider factory so that whichever provider is configured is used seamlessly for classification.

**Why this priority**: The classification service is the primary consumer of the LLM provider; it must work seamlessly with any provider.

**Independent Test**: Can be fully tested by configuring each provider and running classification, verifying successful classifications with correct provider attribution.

**Acceptance Scenarios**:

1. **Given** Gemini provider configured, **When** classification runs on feedback, **Then** classifications are created with provider="gemini"
2. **Given** Anthropic provider configured, **When** classification runs on feedback, **Then** classifications are created with provider="anthropic"
3. **Given** OpenAI provider configured, **When** classification runs on feedback, **Then** classifications are created with provider="openai"
4. **Given** batched classification with any provider, **When** batch runs, **Then** all items are classified correctly with provider attribution

---

### User Story 5 - Remove Groq Provider Implementation (Priority: P1)

As a maintainer, I want the Groq provider implementation removed from the codebase, so that the codebase only contains the supported multi-provider implementations.

**Why this priority**: Groq is no longer a supported provider; removing it reduces complexity and confusion.

**Independent Test**: Can be fully tested by verifying groq.py is deleted, no imports of GroqProvider exist, and no references to Groq in configuration.

**Acceptance Scenarios**:

1. **Given** the codebase, **When** searching for Groq references, **Then** no GroqProvider class or groq.py file exists
2. **Given** the codebase, **When** running tests, **Then** no tests reference Groq provider
3. **Given** saas.yaml, **When** checking provider config, **Then** no Groq-specific configuration remains

---

### User Story 6 - Configure Provider via .env and .env.example (Priority: P1)

As a ProductSignal user, I want to configure the LLM provider in .env with clear examples in .env.example, so that setup is straightforward.

**Why this priority**: Environment-based configuration is the primary way users configure the application.

**Independent Test**: Can be fully tested by copying .env.example to .env, filling in values, and verifying the application reads them correctly.

**Acceptance Scenarios**:

1. **Given** .env.example exists with LLM_PROVIDER, LLM_MODEL, LLM_BASE_URL, LLM_API_KEY, LLM_TIMEOUT_SECONDS, LLM_TEMPERATURE comments and examples, **When** a user copies it to .env, **Then** they can fill in their values
2. **Given** .env has LLM_PROVIDER=gemini and GEMINI_API_KEY=..., **When** the application starts, **Then** the provider is correctly initialized
3. **Given** .env has LLM_PROVIDER=openai and OPENAI_API_KEY=..., **When** the application starts, **Then** the OpenAI provider is used

---

### User Story 7 - Tests for Multi-Provider Factory and Switching (Priority: P2)

As a developer, I want comprehensive tests for the multi-provider factory, provider switching, and provider-specific behaviors, so that regressions are caught.

**Why this priority**: Tests ensure the multi-provider architecture works correctly and prevents regressions.

**Independent Test**: Can be fully tested by running the test suite and verifying all provider-related tests pass.

**Acceptance Scenarios**:

1. **Given** the test suite, **When** running tests, **Then** tests exist for each provider (Gemini, Anthropic, OpenAI)
2. **Given** the test suite, **When** running tests, **Then** tests verify provider selection logic (explicit, priority-based default, error on missing)
4. **Given** the test suite, **When** running tests, **Then** tests verify model validation per provider
5. **Given** the test suite, **When** running tests, **Then** tests verify provider switching works correctly
6. **Given** the test suite, **When** running tests, **Then** all existing classification tests still pass with new providers

---

### Edge Cases

- What happens when an invalid provider name is configured? → Clear validation error
- What happens when API key is invalid/expired? → Clear authentication error with provider name
- What happens when model is not available for the provider? → Clear validation error with valid model list
- What happens when network fails during classification? → Proper error propagation with retry logic
- What happens when provider returns rate limit (429)? → Retry with exponential backoff
- What happens when switching providers mid-session? → New provider used for subsequent classifications
- What happens if LLM_PROVIDER is set but corresponding API key is missing? → Clear error indicating missing key for that provider

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a provider factory that creates LLM provider instances based on configuration
- **FR-002**: System MUST support Gemini provider with models: gemini-1.5-pro, gemini-1.5-flash, gemini-2.0-flash
- **FR-003**: System MUST support Anthropic provider with models: claude-3-5-sonnet-20241022, claude-3-5-haiku-20241022, claude-3-opus-20240229
- **FR-004**: System MUST support OpenAI provider with models: gpt-4o, gpt-4o-mini, gpt-4-turbo
- **FR-005**: System MUST read provider configuration from environment variables (LLM_PROVIDER, LLM_MODEL, LLM_BASE_URL, LLM_API_KEY, LLM_TIMEOUT_SECONDS, LLM_TEMPERATURE)
- **FR-006**: System MUST support provider configuration in saas.yaml with environment variable interpolation
- **FR-007**: System MUST default to Gemini if LLM_PROVIDER not set but GEMINI_API_KEY present
- **FR-008**: System MUST default to Anthropic if LLM_PROVIDER not set, no GEMINI_API_KEY, but ANTHROPIC_API_KEY present
- **FR-009**: System MUST default to OpenAI if LLM_PROVIDER not set, no GEMINI/ANTHROPIC keys, but OPENAI_API_KEY present
- **FR-010**: System MUST fail fast with clear error if no provider can be determined
- **FR-011**: System MUST validate model name against provider-specific allowed models
- **FR-012**: System MUST support model-specific base URLs (provider defaults with override via LLM_BASE_URL)
- **FR-013**: System MUST read API key from provider-specific environment variable (GEMINI_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY)
- **FR-014**: Classification service MUST use multi-provider factory for all LLM calls
- **FR-015**: Batched classification MUST work with all supported providers
- **FR-016**: Provider name MUST be recorded in classification results (provider field)
- **FR-017**: Groq provider implementation MUST be completely removed
- **FR-018**: All Groq references MUST be removed from codebase and configuration
- **FR-019**: .env.example MUST include all LLM configuration variables with examples
- **FR-020**: .env MUST be loadable with python-dotenv at application startup
- **FR-021**: saas.yaml MUST support llm.provider, llm.model, llm.base_url, llm.timeout_seconds, llm.temperature, llm.api_key_env with env var interpolation
- **FR-022**: Tests MUST cover all three providers (Gemini, Anthropic, OpenAI)
- **FR-023**: Tests MUST verify provider selection logic (explicit, priority default, error on missing)
- **FR-024**: Tests MUST verify model validation per provider
- **FR-025**: Tests MUST verify provider switching works correctly
- **FR-026**: Tests MUST verify all existing classification tests pass with new providers
- **FR-027**: Documentation MUST be updated for multi-provider setup

### Key Entities

- **LLMProvider**: Abstract interface defining generate(), health_check(), provider_name, model_name, base_url
- **GeminiProvider**: Implements LLMProvider for Google Gemini API
- **AnthropicProvider**: Implements LLMProvider for Anthropic API
- **OpenAIProvider**: Implements LLMProvider for OpenAI API
- **ProviderConfig**: Configuration model with provider, model, base_url, timeout_seconds, temperature, api_key_env
- **ProviderFactory**: Factory that creates provider instances based on ProviderConfig
- **ProviderConfig (saas.yaml)**: Configuration section in vibe YAML with env var interpolation

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All three providers (Gemini, Anthropic, OpenAI) can be selected and used for classification
- **SC-002**: Provider selection via LLM_PROVIDER env var works correctly (explicit selection)
- **SC-003**: Provider default priority works (Gemini > Anthropic > OpenAI) when LLM_PROVIDER not set
- **SC-004**: Clear error when no provider configured (no LLM_PROVIDER, no API keys)
- **SC-005**: Model validation works per provider (invalid models rejected with clear error)
- **SC-006**: Classification results include provider name in results
- **SC-007**: Batched classification works with all three providers
- **SC-008**: All existing classification tests pass with new providers (no regressions)
- **SC-009**: Groq provider completely removed (no files, no imports, no config references)
- **SC-010**: .env.example contains all LLM configuration variables with examples
- **SC-011**: saas.yaml loads provider config with env var interpolation
- **SC-012**: Test suite covers all three providers with selection, validation, and switching tests
- **SC-013**: All existing tests pass (no regressions in classification, ingestion, etc.)
- **SC-014**: New provider tests added and passing (minimum 15 new tests)
- **SC-015**: Application starts successfully with each provider configuration

---

## Assumptions

- Users have API keys for at least one provider (Gemini, Anthropic, or OpenAI)
- Google Gemini API is compatible with OpenAI-compatible interface or has dedicated SDK
- Anthropic API uses their native messages format (not OpenAI-compatible)
- OpenAI API uses standard chat completions endpoint
- python-dotenv is available for .env loading
- Existing classification pipeline (prompting, validation, persistence) works unchanged with new providers
- Existing batched classification logic works with new providers
- Provider APIs support the required features (chat completions, temperature, timeout)
- Rate limit handling (429) with retry logic works for all providers
- Health check endpoint (/models or equivalent) exists for all providers

---

## Key Entities

- **ProviderConfig**: Configuration model with fields: name (Literal["gemini", "anthropic", "openai", "fake"]), model (str), base_url (str), timeout_seconds (float), temperature (float), api_key_env (str)
- **GeminiProvider**: LLMProvider implementation for Google Gemini API
- **AnthropicProvider**: LLMProvider implementation for Anthropic API
- **OpenAIProvider**: LLMProvider implementation for OpenAI API
- **ProviderFactory**: Factory function create_provider(config: ProviderConfig) -> LLMProvider
- **ProviderConfig (vibe)**: llm section in saas.yaml with env var interpolation support