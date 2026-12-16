"""Bounded, opt-in conversational AI via an installed loopback Ollama model."""
import json
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from .model import ModelError

MODEL = "qwen3:4b"
ENDPOINT = "http://127.0.0.1:11434/api/chat"
MAX_RESPONSE = 262144
_LOCK = threading.Lock()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_messages(messages):
    if not isinstance(messages, list) or not 1 <= len(messages) <= 9 or len(messages) % 2 != 1:
        raise ValueError("Send one question with up to four previous exchanges")
    total = 0
    for index, item in enumerate(messages):
        role = "user" if index % 2 == 0 else "assistant"
        if not isinstance(item, dict) or set(item) != {"role", "content"} or item["role"] != role:
            raise ValueError("Invalid conversation roles")
        text = item["content"]
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise ValueError("Invalid conversation text")
        total += len(text)
    if total > 12000:
        raise ValueError("Conversation context too long")


def local_reply(messages):
    validate_messages(messages)
    if not _LOCK.acquire(blocking=False):
        raise ModelError("GOD is busy with another local conversation")
    try:
        prompt = {"role": "system", "content": (
            "You are GOD, a local conversational assistant. Answer directly in the user's language. "
            "Return a JSON object with answer containing only the final answer, not reasoning. You have no tools, live repository access or ability "
            "to execute actions. Do not claim to have performed them. /no_think")}
        conversation = [dict(item) for item in messages]
        conversation[-1]["content"] += "\n/no_think"
        body = json.dumps({"model": MODEL, "messages": [prompt, *conversation],
                           "stream": False, "think": False,
                           "format": {"type": "object", "properties": {"answer": {"type": "string"}},
                                      "required": ["answer"], "additionalProperties": False},
                           "options": {"num_predict": 512, "num_ctx": 4096}}).encode("utf-8")
        request = Request(ENDPOINT, data=body, headers={"Content-Type": "application/json"})
        opener = build_opener(ProxyHandler({}), NoRedirect())
        try:
            with opener.open(request, timeout=120) as response:
                raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ValueError("response size")
            data = json.loads(raw)
            if data.get("model") != MODEL or data.get("done") is not True:
                raise ValueError("incomplete response")
            if data.get("done_reason") == "length":
                raise ModelError("Local AI reached its answer limit. Ask a shorter question.")
            parsed = json.loads(data["message"]["content"])
            if not isinstance(parsed, dict) or set(parsed) != {"answer"}:
                raise ValueError("invalid answer format")
            answer = parsed["answer"]
            if not isinstance(answer, str) or not answer.strip() or "<think>" in answer or "</think>" in answer:
                raise ValueError("no final answer")
            if len(answer.strip()) > 4000:
                raise ModelError("Local AI answer exceeds the display limit. Ask for a shorter answer.")
            return answer.strip()
        except (OSError, URLError, HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise ModelError("Local AI did not return an answer. Check Ollama and try again.") from None
    finally:
        _LOCK.release()
