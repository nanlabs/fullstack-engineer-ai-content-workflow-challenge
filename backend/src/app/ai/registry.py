"""Which providers this deployment can use, based on the keys it was given."""

from dataclasses import dataclass

from app.ai.anthropic_provider import AnthropicProvider
from app.ai.fake_provider import FakeProvider
from app.ai.openai_provider import OpenAIProvider
from app.ai.openrouter_provider import OpenRouterProvider
from app.ai.provider import Provider
from app.config import Settings
from app.errors import AppError, ErrorCode

# Long enough for a person to see the "generating" state in the UI.
FAKE_DELAY_SECONDS = 1.5


@dataclass(frozen=True)
class ProviderRegistry:
    providers: dict[str, Provider]
    default: str

    def get(self, name: str | None = None) -> Provider:
        provider = self.providers.get(name or self.default)
        if provider is None:
            raise AppError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                f"The provider '{name or self.default}' is not configured.",
            )
        return provider


def build_registry(settings: Settings) -> ProviderRegistry:
    providers: dict[str, Provider] = {}
    if settings.ai_provider != "fake":
        if settings.anthropic_api_key:
            providers["anthropic"] = AnthropicProvider(
                settings.anthropic_api_key.get_secret_value(), settings.anthropic_model
            )
        if settings.openai_api_key:
            providers["openai"] = OpenAIProvider(
                settings.openai_api_key.get_secret_value(), settings.openai_model
            )
        if settings.openrouter_api_key:
            providers["openrouter"] = OpenRouterProvider(
                settings.openrouter_api_key.get_secret_value(),
                settings.openrouter_model,
            )
    # The fake never sits next to a real provider: nobody should publish its
    # placeholder text by picking it by mistake.
    if settings.ai_provider == "fake" or (
        settings.ai_provider == "auto" and not providers
    ):
        providers = {"fake": FakeProvider(delay=FAKE_DELAY_SECONDS)}
    default = (
        next(iter(providers))
        if settings.ai_provider == "auto"
        else settings.ai_provider
    )
    return ProviderRegistry(providers, default)
