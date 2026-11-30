"""LLM client abstraction with a Google Gemini implementation (google-genai SDK).

The API key lives only on the backend. Calls have a hard timeout; any error is raised as ``LLMError`` so
the agent can fall back to the deterministic planner instead of failing the user's request.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from app.core.config import get_settings


class LLMError(RuntimeError):
    pass


@dataclass
class ToolDeclaration:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class LLMMessage:
    role: str  # user | model | tool
    text: str | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)  # model function calls [{"name", "args"}]
    tool_name: str | None = None
    tool_response: dict[str, Any] | None = None


@dataclass
class LLMTurn:
    text: str | None
    calls: list[dict[str, Any]]
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


class LLMClient(Protocol):
    model: str

    def chat(self, system: str, messages: list[LLMMessage], tools: list[ToolDeclaration]) -> LLMTurn: ...


def pydantic_to_parameters(model: type[BaseModel]) -> dict[str, Any]:
    """Convert a Pydantic model into a compact JSON schema accepted by function-calling APIs."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def clean(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return clean(defs[node["$ref"].split("/")[-1]])
            if "anyOf" in node:
                options = [o for o in node["anyOf"] if o.get("type") != "null"]
                merged = clean(options[0]) if len(options) == 1 else {"anyOf": [clean(o) for o in options]}
                if "description" in node:
                    merged["description"] = node["description"]
                return merged
            return {k: clean(v) for k, v in node.items() if k not in ("title", "default")}
        if isinstance(node, list):
            return [clean(v) for v in node]
        return node

    cleaned = clean(schema)
    cleaned.setdefault("type", "object")
    cleaned.setdefault("properties", {})
    return cleaned


class GeminiClient:
    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
        self.model = model

    def _contents(self, messages: list[LLMMessage]) -> list[Any]:
        t = self._types
        contents = []
        for m in messages:
            if m.role == "user":
                contents.append(t.Content(role="user", parts=[t.Part(text=m.text or "")]))
            elif m.role == "model":
                parts = [t.Part(text=m.text)] if m.text else []
                parts += [t.Part(function_call=t.FunctionCall(name=c["name"], args=c.get("args", {})))
                          for c in m.calls]
                contents.append(t.Content(role="model", parts=parts))
            elif m.role == "tool":
                contents.append(t.Content(role="user", parts=[t.Part.from_function_response(
                    name=m.tool_name or "tool", response=m.tool_response or {})]))
        return contents

    def chat(self, system: str, messages: list[LLMMessage], tools: list[ToolDeclaration]) -> LLMTurn:
        t = self._types
        config = t.GenerateContentConfig(
            system_instruction=system, temperature=0.3, max_output_tokens=900,
            tools=[t.Tool(function_declarations=[t.FunctionDeclaration(name=d.name, description=d.description,
                                                                        parameters_json_schema=d.parameters)
                                                 for d in tools])],
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
        )
        start = time.perf_counter()
        try:
            response = self._client.models.generate_content(model=self.model, contents=self._contents(messages),
                                                            config=config)
        except Exception as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        latency = int((time.perf_counter() - start) * 1000)
        calls = [{"name": fc.name, "args": dict(fc.args or {})} for fc in (response.function_calls or [])]
        text = None
        if not calls:
            try:
                text = response.text
            except (ValueError, AttributeError):
                text = None
        usage = response.usage_metadata
        return LLMTurn(text=text, calls=calls,
                       input_tokens=int(getattr(usage, "prompt_token_count", 0) or 0) if usage else 0,
                       output_tokens=int(getattr(usage, "candidates_token_count", 0) or 0) if usage else 0,
                       latency_ms=latency)


def get_llm_client() -> LLMClient | None:
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    return GeminiClient(settings.gemini_api_key, settings.gemini_model, settings.llm_timeout_seconds)
