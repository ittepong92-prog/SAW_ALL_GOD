import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .agent_profile import AGENT_SYSTEM_PROMPT


MAX_CONTEXT_CHARS = 50_000
MAX_MEMORY_CONTEXT_CHARS = 12_000
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


URL_OPENER = build_opener(NoRedirectHandler())


class ModelError(RuntimeError):
    pass


def ask_model(
    question: str,
    file_path: str,
    file_content: str,
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    memory_context: str = "",
) -> str:
    base_url = (base_url or os.environ.get("SAW_MODEL_BASE_URL", "")).rstrip("/")
    api_key = api_key or os.environ.get("SAW_MODEL_API_KEY")
    model = model or os.environ.get("SAW_MODEL_NAME")
    if not base_url or not api_key or not model:
        raise ModelError("Set SAW_MODEL_BASE_URL, SAW_MODEL_API_KEY, and SAW_MODEL_NAME")
    parsed = urlparse(base_url)
    if (
        parsed.scheme not in {"https", "http"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ModelError("Set SAW_MODEL_BASE_URL to an HTTPS endpoint URL without credentials, query, or fragment")
    if parsed.scheme == "http" and parsed.hostname not in LOCAL_HOSTS:
        raise ModelError("Model endpoint must use HTTPS unless it is on localhost")
    if len(file_content) > MAX_CONTEXT_CHARS:
        raise ModelError(f"Selected file exceeds the {MAX_CONTEXT_CHARS}-character model context limit")
    if not isinstance(memory_context, str) or len(memory_context) > MAX_MEMORY_CONTEXT_CHARS:
        raise ModelError(f"Saved memory exceeds the {MAX_MEMORY_CONTEXT_CHARS}-character limit")

    prompt = json.dumps(
        {
            "question": question,
            "file_path": file_path,
            "file_content": file_content,
            "saved_memory": memory_context,
        },
        ensure_ascii=False,
    )
    request = Request(
        f"{base_url}/chat/completions",
        data=json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": AGENT_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with URL_OPENER.open(request, timeout=90) as response:
            result = json.loads(response.read())
    except HTTPError as exc:
        raise ModelError(f"Model endpoint returned HTTP {exc.code}") from exc
    except TimeoutError as exc:
        raise ModelError("Model endpoint request timed out") from exc
    except URLError as exc:
        raise ModelError(f"Could not reach model endpoint: {exc.reason}") from exc
    try:
        answer = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelError("Model endpoint returned an unexpected chat-completions response") from exc
    if not isinstance(answer, str):
        raise ModelError("Model endpoint returned a non-text response")
    return answer
