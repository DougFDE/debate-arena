"""Thin agent wrapper over the Anthropic Messages API with the server-side
web-search tool. Each debater is a persistent Agent (keeps its own message
history across phases); judges are one-shot."""

import os
import anthropic

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")

WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search", "max_uses": 6}

_client = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


def _text(resp):
    return "\n".join(
        b.text for b in resp.content if getattr(b, "type", None) == "text"
    ).strip()


class Agent:
    """A single debater or judge. `send` appends a user turn, calls the API
    (with web search when enabled), stores the assistant's written text, and
    returns it. Raw server tool blocks are not retained in history — only the
    agent's own prose — which keeps context clean and cheap across phases."""

    def __init__(self, system, use_search=True, max_tokens=4000):
        self.system = system
        self.use_search = use_search
        self.max_tokens = max_tokens
        self.messages = []

    def send(self, text):
        self.messages.append({"role": "user", "content": text})
        kwargs = dict(
            model=MODEL,
            system=self.system,
            max_tokens=self.max_tokens,
            messages=self.messages,
        )
        if self.use_search:
            kwargs["tools"] = [WEB_SEARCH_TOOL]
        resp = client().messages.create(**kwargs)
        out = _text(resp)
        self.messages.append({"role": "assistant", "content": out})
        return out


def one_shot(system, text, use_search=False, max_tokens=4000):
    return Agent(system, use_search=use_search, max_tokens=max_tokens).send(text)
