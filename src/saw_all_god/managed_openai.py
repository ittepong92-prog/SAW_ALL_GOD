"""Owner-enabled OpenAI conversation using a server-held key and the shared ledger."""
import hashlib
import json
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler
from .model import NoRedirectHandler
from .local_ai import validate_messages
from .coding import MODEL, RESERVE, MAX_INPUT
from .mission import Mission, MissionBlocked, Step, REPOSITORY, run_mission

SYSTEM = (
    "You are GOD, a helpful conversational assistant. Answer in the user's language. "
    "Use the conversation context, be precise and clear. You have no external tools, "
    "repository access or execution capability in this chat. Never claim actions you "
    "have not performed or reveal credentials. Offer practical suggestions, not executed actions."
)
OPENER = build_opener(ProxyHandler({}), NoRedirectHandler())

def build_body(messages):
    validate_messages(messages)
    body = json.dumps({
        "model": MODEL, "messages": [{"role": "system", "content": SYSTEM}, *messages],
        "max_completion_tokens": 1024, "reasoning_effort": "none",
        "service_tier": "default", "store": False,
    }, ensure_ascii=False).encode("utf-8")
    if len(body) > MAX_INPUT:
        raise ValueError("Conversation exceeds model context limit")
    return body

def request_openai(body, key):
    req = Request("https://api.openai.com/v1/chat/completions", data=body,
                  method="POST", headers={"Authorization": "Bearer " + key,
                  "Content-Type": "application/json"})
    try:
        with OPENER.open(req, timeout=60) as response:
            raw = response.read(256001)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        if status in (401, 403, 429):
            raise MissionBlocked("Provider authorization or quota limit") from None
        raise
    if len(raw) > 256000:
        raise ValueError("Provider response too large")
    choice = json.loads(raw)["choices"][0]
    answer = choice["message"]["content"]
    if choice.get("finish_reason") != "stop" or not isinstance(answer, str) or not answer.strip():
        raise ValueError("Incomplete provider response")
    if len(answer.strip()) > 4000:
        raise ValueError("Provider answer exceeds conversation limit")
    return answer.strip()

def managed_reply(store, request_id, messages, key):
    if not isinstance(key, str) or not key.strip() or len(key) > 10000:
        raise ValueError("OpenAI is not configured on this server")
    body = build_body(messages)
    digest = hashlib.sha256(body).hexdigest()[:32]
    mission = Mission("cloud-" + request_id + "-" + digest, REPOSITORY,
                      (Step("model", "model.call", "openai", RESERVE),),
                      budget_microusd=RESERVE)
    answers = []
    def call(step):
        answers.append(request_openai(body, key))
    result = run_mission(store, mission, {"model.call": call})
    result["answer"] = answers[0] if answers else "No new OpenAI answer; request stopped, failed, or already attempted."
    result["model_calls"] = int(bool(answers))
    result["model"] = MODEL
    if store.is_stopped():
        result.update(state="blocked", reason="owner_stop", answer="Owner stopped missions")
    return result
