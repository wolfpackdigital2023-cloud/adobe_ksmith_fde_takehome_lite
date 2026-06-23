# Skill: provider-interface

**Loaded by:** `stages/generate`

Defines the swappable GenAI backend. Provider is a **config concern, not a code concern.**

## Contract
```python
class ImageProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, size: tuple[int, int]) -> "PIL.Image.Image": ...
```

## Providers
- `OpenAIProvider` — working default, `gpt-image-1`. Map ratios to native sizes (1024×1024, 1024×1536, 1536×1024).
- `OpenAICompatibleProvider` — same call shape, reads `OPENAI_BASE_URL`. Point at a local server or another vendor by changing URL + key. **No code change** for OpenAI-compatible endpoints.
- `FireflyProvider` — REFERENCE ONLY. IMS OAuth (`ims-na1.adobelogin.com/ims/token/v3`, scope `firefly_api,ff_apis`) → `POST /v3/images/generate-async` → poll status URL → download result. Label clearly as not executed (no enterprise entitlement). Note Firefly's native `promptBiasingLocaleCode` for localization.
- `MockProvider` — keyless solid-color placeholder stamped with product name. Lets reviewers run with zero credentials.

## Selection
`--provider {openai|compat|firefly|mock}` or `PROVIDER=` in `.env`. A factory returns the right instance.

## Honest boundary (put in README)
Swap-by-key holds fully for OpenAI-compatible backends. A truly novel API shape (e.g. a raw SD server) needs its own ~20-line provider class implementing this same interface — trivial, but not literally zero code.
