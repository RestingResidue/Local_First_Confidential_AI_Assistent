import json
import httpx
from typing import Iterator
from ..interfaces.contracts import LLM
from ..config import settings

class OllamaLLM(LLM):
    """Local LLM runner connecting to Ollama REST API over localhost."""

    def __init__(
        self,
        base_url: str = settings.OLLAMA_BASE_URL,
        model_name: str = settings.OLLAMA_MODEL,
        timeout: float = 60.0
    ):
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout = timeout

    def generate(self, prompt: str, **opts) -> Iterator[str]:
        payload = {
            "model": opts.get("model", self.model_name),
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": opts.get("temperature", 0.1),
                "num_ctx": opts.get("num_ctx", 4096),
            }
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                with client.stream(
                    "POST",
                    f"{self.base_url}/api/generate",
                    json=payload
                ) as response:
                    if response.status_code != 200:
                        raise RuntimeError(
                            f"Ollama server returned status {response.status_code}: {response.read().decode('utf-8')}"
                        )

                    for line in response.iter_lines():
                        if not line:
                            continue
                        data = json.loads(line)
                        token = data.get("response", "")
                        if token:
                            yield token
                        if data.get("done", False):
                            break
        except httpx.ConnectError as e:
            raise ConnectionError(
                f"Could not connect to Ollama at {self.base_url}. Ensure the Ollama service is running locally."
            ) from e
