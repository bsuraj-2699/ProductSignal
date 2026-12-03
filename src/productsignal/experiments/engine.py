"""
Experiment hypothesis generation engine: one LLM call, strict output parsing.

Evidence validation and persistence belong to ExperimentService.
"""

from typing import Any, Dict, List, Tuple

from productsignal.llm import LLMProvider
from productsignal.llm import LLMProviderError as ProviderFailure
from productsignal.llm.json_output import JSONOutputError, parse_json_object

from .models import COMPONENTS, LLMProviderError, ValidationError
from .prompting import PROMPT_VERSION

GENERATION_TIMEOUT_SECONDS = 120.0


def _metrics_list(value: Any) -> List[str]:
    if isinstance(value, str):
        items = value.replace(";", "\n").splitlines()
    elif isinstance(value, list):
        items = [str(v) for v in value]
    else:
        raise ValidationError("secondary_metrics must be a list of strings")
    return [item.strip(" -•\t") for item in items if item.strip(" -•\t")]


class ExperimentEngine:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def generate(
        self, system_prompt: str, user_prompt: str, temperature: float
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Return (components, generation_metadata)."""
        try:
            response = self.provider.generate(
                user_prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                timeout_seconds=GENERATION_TIMEOUT_SECONDS,
            )
        except ProviderFailure as exc:
            raise LLMProviderError(f"LLM generation failed: {exc}") from exc

        try:
            data = parse_json_object(response.text)
        except JSONOutputError as exc:
            raise ValidationError(f"Unusable model output: {exc}") from exc

        missing = [c for c in COMPONENTS if c not in data or data[c] in (None, "", [])]
        if missing:
            raise ValidationError(f"Model output is missing components: {', '.join(missing)}")

        components: Dict[str, Any] = {}
        for name in COMPONENTS:
            if name == "secondary_metrics":
                components[name] = _metrics_list(data[name])
            elif isinstance(data[name], str):
                components[name] = data[name].strip()
            else:
                raise ValidationError(f"{name} must be a string")

        metadata = {
            "provider": response.provider,
            "model": response.model,
            "prompt_version": PROMPT_VERSION,
            "temperature": temperature,
        }
        return components, metadata
