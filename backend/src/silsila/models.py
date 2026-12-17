"""The models that are set up, and a record of what an agent did."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

from strands.models import Model


@dataclass(frozen=True)
class Step:
    """One thing the agent did, shown on the live screen."""

    tool: str
    result: str
    ok: bool = True


@dataclass(frozen=True)
class Brain:
    name: str
    make: Callable[[], Model]


def thinkers() -> list[Brain]:
    """The same models in the order for repairs, where weighing things up matters more than chatting."""
    best = os.environ.get("MENDER_MODEL", "openai/gpt-oss-20b,openai/gpt-oss-120b").split(",")
    found = brains()
    if os.environ.get("BEDROCK_MODEL"):
        return found
    return sorted(found, key=lambda b: best.index(b.name) if b.name in best else len(best))


def brains() -> list[Brain]:
    """The models that have been set up, in the order to try them."""
    found = []
    if model := os.environ.get("BEDROCK_MODEL"):
        from strands.models import BedrockModel

        found.append(Brain(model, lambda: BedrockModel(model_id=model, max_tokens=500)))
    if key := os.environ.get("GEMINI_API_KEY"):
        from strands.models.gemini import GeminiModel

        # The lite models answer in about a second, which a chat needs. Timeouts here are in milliseconds.
        args = {"api_key": key, "http_options": {"timeout": 10_000}}
        for name in os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(","):
            found.append(Brain(name, lambda name=name, args=args: GeminiModel(client_args=args, model_id=name)))
    if groq := os.environ.get("GROQ_API_KEY"):
        from strands.models.openai import OpenAIModel

        # Each model has its own free limit, so the next one takes over when one runs out.
        names = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b")
        args = {"api_key": groq, "base_url": "https://api.groq.com/openai/v1", "max_retries": 0, "timeout": 8}
        for each in names.split(","):
            found.append(Brain(each, lambda each=each: OpenAIModel(client_args=args, model_id=each)))
    return found
