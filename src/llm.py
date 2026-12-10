"""One place that talks to the AI.

Every part of LedgerMind that needs the AI calls ask_llm(), or ask_llm_tool() to offer it tools.
If we ever switch to a different AI company (or a model running on this computer), only this file changes.

Run it:  python -m src.llm
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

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

    request = {
        "model": PROVIDERS[PROVIDER]["model"],
        "messages": messages,
        "temperature": temperature,
    }
    if json_reply:
        request["response_format"] = {"type": "json_object"}

    response = get_client().chat.completions.create(**request)
    if usage_log is not None:
        usage_log.append({"in": response.usage.prompt_tokens, "out": response.usage.completion_tokens})
    return response.choices[0].message.content


def ask_llm_tool(prompt, tools, system=None, temperature=0, usage_log=None):
    """Offer the AI some tools (forms it may fill in) and return what it chose.

    Returns {"calls": [(tool name, its fields as JSON text), ...], "text": any words it wrote}.
    Choosing a tool does NOT run anything: the caller reads the filled-in form and decides.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    response = get_client().chat.completions.create(
        model=PROVIDERS[PROVIDER]["model"], messages=messages, tools=tools, tool_choice="auto", temperature=temperature)
    if usage_log is not None:
        usage_log.append({"in": response.usage.prompt_tokens, "out": response.usage.completion_tokens})
    message = response.choices[0].message
    calls = [(call.function.name, call.function.arguments) for call in (message.tool_calls or [])]
    return {"calls": calls, "text": message.content or ""}


if __name__ == "__main__":
    usage = []
    print(ask_llm("Say hello to LedgerMind Demo Bank in one short sentence.", usage_log=usage))
    print(ask_llm('Reply in JSON with one key "colour": the colour of a clear daytime sky.', json_reply=True, usage_log=usage))
    print("Tokens used:", usage)