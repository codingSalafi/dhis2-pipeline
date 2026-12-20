"""One question in, one checked answer out, with any of three model providers.

Each provider runs the same loop: send the question, run every SQL query the model asks
for, send the rows back, and stop when the model answers. The loop is written out by hand
(not hidden in a framework) so every query is logged, capped and timed.

Keys are the user's own. They come from .env or from the chat page, are used for one
request, and are never written to disk or to the logs.
"""
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import db
from .prompt import RUN_SQL_TOOL, SYSTEM_PROMPT

MAX_TOOL_CALLS = 8  # a model that is going in circles stops here
ROOT = Path(__file__).resolve().parent.parent

PROVIDERS = {
    # name: key variable, model variable, default model, base URL for OpenAI-style APIs
    "claude": {"key": "ANTHROPIC_API_KEY", "model": "CLAUDE_MODEL", "default_model": "claude-opus-5-5"},
    "openai": {"key": "OPENAI_API_KEY", "model": "OPENAI_MODEL", "default_model": None,
               "base_url": "https://api.openai.com/v1"},
    "kimi": {"key": "MOONSHOT_API_KEY", "model": "KIMI_MODEL", "default_model": None,
             "base_url": "https://api.moonshot.ai/v1", "base_url_var": "KIMI_BASE_URL"},
}

# US dollars per million tokens, for the cost line. Only Claude's are built in; set
# ASSISTANT_PRICE_IN and ASSISTANT_PRICE_OUT in .env to price other models.
CLAUDE_PRICES = {"claude-opus-5-5": {"in": 4.0, "out": 20.0, "cache_write": 5.0, "cache_read": 0.20}}


def load_env() -> None:
    """Read KEY=value lines from the project's .env without overriding real environment variables."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            if value.strip():
                os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Answer:
    question: str
    provider: str
    model: str
    text: str = ""
    queries: list = field(default_factory=list)   # every query tried, with its outcome
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    seconds: float = 0.0
    stopped: str = ""  # empty when the model finished normally

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def run_tool(name: str, raw_input, answer: Answer) -> tuple[str, bool]:
    """Run one tool call. Returns (text for the model, is_error)."""
    try:
        args = raw_input if isinstance(raw_input, dict) else json.loads(raw_input or "{}")
        sql = args["sql"]
        if name != "run_sql" or not isinstance(sql, str):
            raise ValueError("unknown tool or missing sql")
    except (ValueError, KeyError, TypeError) as exc:
        return f"Error: invalid tool call ({exc}). Call run_sql with one argument, sql.", True
    record = {"sql": sql}
    answer.queries.append(record)
    try:
        result = db.run_sql(sql)
    except db.QueryRejected as exc:
        record["outcome"] = f"rejected: {exc}"
        return f"Error: {exc}", True
    except Exception as exc:  # a database error, such as a wrong column name
        record["outcome"] = f"error: {exc}".strip()
        return f"Database error: {exc}".strip(), True
    record["outcome"] = f"{result['row_count']} row{'' if result['row_count'] == 1 else 's'}" + (" (cut off at 200)" if result["truncated"] else "")
    return json.dumps(result, default=str), False


def _settings(provider: str, api_key: str | None, model: str | None):
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider '{provider}'. Choose one of: {', '.join(PROVIDERS)}.")
    spec = PROVIDERS[provider]
    key = api_key or os.environ.get(spec["key"])
    if not key:
        raise ValueError(f"No API key for {provider}. Put {spec['key']}=... in .env, or paste a key on the chat page.")
    model = model or os.environ.get(spec["model"]) or spec["default_model"]
    if not model:
        raise ValueError(f"No model set for {provider}. Set {spec['model']} in .env. "
                         f"To see the models your key can use: ./assistant.sh models --provider {provider}")
    return spec, key, model


def ask(question: str, provider: str = "claude", api_key: str | None = None, model: str | None = None) -> Answer:
    load_env()
    spec, key, model = _settings(provider, api_key, model)
    answer = Answer(question=question, provider=provider, model=model)
    started = time.monotonic()
    try:
        if provider == "claude":
            _ask_claude(answer, key)
        else:
            base_url = os.environ.get(spec.get("base_url_var", ""), "") or spec["base_url"]
            _ask_openai_style(answer, key, base_url)
    finally:
        answer.seconds = round(time.monotonic() - started, 1)
    return answer


def _ask_claude(answer: Answer, key: str) -> None:
    import anthropic

    client = anthropic.Anthropic(api_key=key)
    tool = {**RUN_SQL_TOOL, "strict": True}
    messages = [{"role": "user", "content": answer.question}]
    usage = {"in": 0, "out": 0, "cache_write": 0, "cache_read": 0}
    calls = 0
    while True:
        response = client.beta.messages.create(
            model=answer.model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=[tool],
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": os.environ.get("CLAUDE_EFFORT", "medium")},
            cache_control={"type": "ephemeral"},  # the prompt and tables are the same every time
            # If a safety check declines the request, the API retries it on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        u = response.usage
        usage["in"] += u.input_tokens
        usage["out"] += u.output_tokens
        usage["cache_write"] += u.cache_creation_input_tokens or 0
        usage["cache_read"] += u.cache_read_input_tokens or 0
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            answer.stopped = "The model declined to answer."
            break
        if response.stop_reason == "max_tokens":
            answer.stopped = "The answer was cut off (too long)."
            break
        if response.stop_reason == "pause_turn":
            continue
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_uses:
            break
        if calls >= MAX_TOOL_CALLS:
            answer.stopped = f"Stopped after {MAX_TOOL_CALLS} queries without an answer."
            break
        results = []
        for block in tool_uses:
            calls += 1
            text, is_error = run_tool(block.name, block.input, answer)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": is_error})
        messages.append({"role": "user", "content": results})

    answer.text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    answer.input_tokens = usage["in"] + usage["cache_write"] + usage["cache_read"]
    answer.output_tokens = usage["out"]
    prices = CLAUDE_PRICES.get(answer.model)
    if prices:
        answer.cost_usd = round(sum(usage[k] * prices[k] for k in usage) / 1e6, 4)


def _ask_openai_style(answer: Answer, key: str, base_url: str) -> None:
    """OpenAI and Kimi (Moonshot) share the same chat-completions API shape."""
    import openai

    client = openai.OpenAI(api_key=key, base_url=base_url)
    tool = {"type": "function", "function": {
        "name": RUN_SQL_TOOL["name"],
        "description": RUN_SQL_TOOL["description"],
        "parameters": RUN_SQL_TOOL["input_schema"],
    }}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": answer.question}]
    tokens_in = tokens_out = calls = 0
    while True:
        response = client.chat.completions.create(model=answer.model, messages=messages, tools=[tool])
        if response.usage:
            tokens_in += response.usage.prompt_tokens or 0
            tokens_out += response.usage.completion_tokens or 0
        choice = response.choices[0]
        message = choice.message
        # Send the reply back exactly as received, including any reasoning fields the provider adds.
        messages.append(message.model_dump(exclude_none=True))
        if choice.finish_reason == "length":
            answer.stopped = "The answer was cut off (too long)."
            break
        if not message.tool_calls:
            break
        if calls >= MAX_TOOL_CALLS:
            answer.stopped = f"Stopped after {MAX_TOOL_CALLS} queries without an answer."
            break
        for call in message.tool_calls:
            calls += 1
            text, _ = run_tool(call.function.name, call.function.arguments, answer)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text})

    answer.text = (message.content or "").strip()
    if getattr(message, "refusal", None):
        answer.stopped = "The model declined to answer."
    answer.input_tokens, answer.output_tokens = tokens_in, tokens_out
    price_in, price_out = os.environ.get("ASSISTANT_PRICE_IN"), os.environ.get("ASSISTANT_PRICE_OUT")
    if price_in and price_out:
        answer.cost_usd = round((tokens_in * float(price_in) + tokens_out * float(price_out)) / 1e6, 4)


def list_models(provider: str, api_key: str | None = None) -> list[str]:
    """The models this key can use, straight from the provider."""
    load_env()
    spec = PROVIDERS[provider]
    key = api_key or os.environ.get(spec["key"])
    if not key:
        raise ValueError(f"No API key for {provider}. Put {spec['key']}=... in .env.")
    if provider == "claude":
        import anthropic
        return sorted(m.id for m in anthropic.Anthropic(api_key=key).models.list())
    import openai
    base_url = os.environ.get(spec.get("base_url_var", ""), "") or spec["base_url"]
    return sorted(m.id for m in openai.OpenAI(api_key=key, base_url=base_url).models.list())
