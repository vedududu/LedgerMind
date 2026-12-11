"""One place that talks to the AI.

Every part of LedgerMind that needs the AI calls ask_llm(), or ask_llm_tool() to offer it tools.
A token_meter() counts every token the AI uses while the meter is on.
If we ever switch to a different AI company (or a model running on this computer), only this file changes.

Run it:  python -m src.llm
"""

import os
from contextlib import contextmanager
from contextvars import ContextVar

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, InternalServerError, OpenAI, RateLimitError
load_dotenv()  # copies the lines of .env (our secret Groq key) into os.environ

PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "key_name": "GROQ_API_KEY",
        "model": "openai/gpt-oss-120b",
    },
}
PROVIDER = "groq"  # the one we use now
MAX_RETRIES = 6  # if the free tier says "too many tokens this minute", wait and try again (up to 6 times)

_client = None  # the connection, made the first time we need it
_meter = ContextVar("meter", default=None)  # the meter that is on now; two people asking at once each have their own


def get_client():
    """Connect to the AI provider once, then reuse the same connection."""
    global _client
    if _client is None:
        settings = PROVIDERS[PROVIDER]
        key = os.getenv(settings["key_name"])
        if not key:
            raise RuntimeError(f"No {settings['key_name']} found. Put it in the .env file in the project root.")
        _client = OpenAI(api_key=key, base_url=settings["base_url"], max_retries=MAX_RETRIES)
    return _client


@contextmanager
def token_meter():
    """Count the AI's work:  with token_meter() as used: ...  -> used = {"calls": 2, "in": 900, "out": 80}"""
    used = {"calls": 0, "in": 0, "out": 0}
    before = _meter.set(used)
    try:
        yield used
    finally:
        _meter.reset(before)  # switch it off, even after a crash


BUSY = "The AI is busy right now (its free limit may be used up). Please try again in a few minutes."


class AIBusy(RuntimeError):
    """The AI cannot answer right now. Its message is safe to show to anyone."""


def send(request, usage_log):
    """The one line to the AI: send a request, count its tokens, return the AI's message."""
    try:
        response = get_client().chat.completions.create(model=PROVIDERS[PROVIDER]["model"], **request)
    except (RateLimitError, APIConnectionError, InternalServerError) as error:  # over the limit, no internet, Groq is down
        raise AIBusy(BUSY) from error  # our own words: Groq's words would name our account
    except APIStatusError as error:  # anything else, for example a wrong key
        raise RuntimeError(f"The AI refused the request (error {error.status_code}).") from error
    tokens = {"in": response.usage.prompt_tokens, "out": response.usage.completion_tokens}
    if usage_log is not None:
        usage_log.append(tokens)
    meter = _meter.get()
    if meter is not None:
        meter["calls"] += 1
        meter["in"] += tokens["in"]
        meter["out"] += tokens["out"]
    return response.choices[0].message


def ask_llm(prompt, system=None, json_reply=False, temperature=0, usage_log=None):
    """Send a prompt to the AI and return its reply as text.

    system      - standing instructions (rules) the AI should follow
    json_reply  - True forces the reply to be valid JSON
    usage_log   - a list; if given, the tokens used are added to it
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    request = {"messages": messages, "temperature": temperature}
    if json_reply:
        request["response_format"] = {"type": "json_object"}

    return send(request, usage_log).content


def ask_llm_tool(prompt, tools, system=None, temperature=0, usage_log=None):
    """Offer the AI some tools (forms it may fill in) and return what it chose.

    Returns {"calls": [(tool name, its fields as JSON text), ...], "text": any words it wrote}.
    Choosing a tool does NOT run anything: the caller reads the filled-in form and decides.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    request = {"messages": messages, "tools": tools, "tool_choice": "auto", "temperature": temperature}
    message = send(request, usage_log)
    calls = [(call.function.name, call.function.arguments) for call in (message.tool_calls or [])]
    return {"calls": calls, "text": message.content or ""}


if __name__ == "__main__":
    with token_meter() as used:
        print(ask_llm("Say hello to LedgerMind Demo Bank in one short sentence."))
        print(ask_llm('Reply in JSON with one key "colour": the colour of a clear daytime sky.', json_reply=True))
    print("The meter says:", used)