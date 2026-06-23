"""
FireflyProvider — REFERENCE IMPLEMENTATION ONLY.

This provider is NOT executed in this PoC (requires an Adobe enterprise
Firefly Services entitlement). It is included to document the integration
pattern against Firefly Services v3 async API + IMS OAuth.

To productionize: obtain enterprise credentials, set FIREFLY_CLIENT_ID,
FIREFLY_CLIENT_SECRET in .env, and remove the NotImplementedError.
"""
from __future__ import annotations
import os
import time

from PIL import Image
from .base import ImageProvider

_IMS_TOKEN_URL = "https://ims-na1.adobelogin.com/ims/token/v3"
_FIREFLY_BASE = "https://firefly-api.adobe.io"


class FireflyProvider(ImageProvider):
    def generate(self, prompt: str, size: tuple[int, int]) -> Image.Image:
        raise NotImplementedError(
            "FireflyProvider is a reference implementation only. "
            "An Adobe enterprise Firefly Services entitlement is required to execute it. "
            "Use --provider mock or --provider openai instead."
        )

    # ---------- Reference flow (not called in this PoC) ----------

    def _get_ims_token(self) -> str:
        import urllib.request, urllib.parse, json
        data = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": os.environ["FIREFLY_CLIENT_ID"],
            "client_secret": os.environ["FIREFLY_CLIENT_SECRET"],
            "scope": "firefly_api,ff_apis",
        }).encode()
        req = urllib.request.Request(_IMS_TOKEN_URL, data=data, method="POST")
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())["access_token"]

    def _generate_async(self, token: str, prompt: str, size: tuple[int, int]) -> str:
        """POST /v3/images/generate-async; returns status-poll URL."""
        import urllib.request, json
        w, h = size
        payload = json.dumps({
            "prompt": prompt,
            "size": {"width": w, "height": h},
            "promptBiasingLocaleCode": os.environ.get("FIREFLY_LOCALE", "en-US"),
        }).encode()
        req = urllib.request.Request(
            f"{_FIREFLY_BASE}/v3/images/generate-async",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "x-api-key": os.environ["FIREFLY_CLIENT_ID"],
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())["statusUrl"]

    def _poll(self, token: str, status_url: str, timeout: int = 120) -> str:
        """Poll until done; return the image download URL."""
        import urllib.request, json
        deadline = time.time() + timeout
        while time.time() < deadline:
            req = urllib.request.Request(
                status_url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "x-api-key": os.environ["FIREFLY_CLIENT_ID"],
                },
            )
            with urllib.request.urlopen(req) as resp:
                body = json.loads(resp.read())
            if body["status"] == "succeeded":
                return body["outputs"][0]["image"]["url"]
            if body["status"] == "failed":
                raise RuntimeError(f"Firefly generation failed: {body}")
            time.sleep(3)
        raise TimeoutError("Firefly generation timed out")
