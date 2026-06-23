from .base import ImageProvider
from .mock import MockProvider
from .openai_provider import OpenAIProvider
from .compat import OpenAICompatibleProvider
from .firefly import FireflyProvider


def get_provider(name: str) -> ImageProvider:
    providers = {
        "mock": MockProvider,
        "openai": OpenAIProvider,
        "compat": OpenAICompatibleProvider,
        "firefly": FireflyProvider,
    }
    cls = providers.get(name)
    if cls is None:
        raise ValueError(f"Unknown provider '{name}'. Choose from: {list(providers)}")
    return cls()
