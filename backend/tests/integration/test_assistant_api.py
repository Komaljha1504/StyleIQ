"""Assistant tests. Offline mode exercises the real LangGraph workflow + tools. The LLM path is tested with a
scripted fake client (the only stubbed component is the external Gemini API itself)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agents.llm import LLMError, LLMMessage, LLMTurn, ToolDeclaration
from app.core.config import get_settings
from tests.integration.conftest import build_wardrobe

API = "/api/v1"
pytestmark = pytest.mark.usefixtures("fallback_cv")


def _session(client: TestClient, auth: dict[str, str]) -> str:
    return client.post(f"{API}/assistant/sessions", headers=auth).json()["id"]


def _ask(client: TestClient, auth: dict[str, str], sid: str, text: str) -> dict[str, Any]:
    r = client.post(f"{API}/assistant/sessions/{sid}/messages", headers=auth, json={"content": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_offline_assistant_uses_real_tools(client: TestClient, auth: dict[str, str]) -> None:
    assert client.get(f"{API}/assistant/status").json()["mode"] == "offline"
    w = build_wardrobe(client, auth)
    sid = _session(client, auth)
    formal = _ask(client, auth, sid, "I need an outfit for a formal dinner")
    assert formal["mode"] == "offline" and formal["tool_calls"][0]["name"] == "recommend_outfits"
    outfit_cards = [c for c in formal["cards"] if c["type"] == "outfit"]
    assert outfit_cards and {i["id"] for i in outfit_cards[0]["outfit"]["items"]} <= set(w.values())
    week = _ask(client, auth, sid, "Suggest five outfits for my college week")
    assert week["tool_calls"][0]["name"] == "plan_outfits" and week["cards"][0]["type"] == "plan"
    with_item = _ask(client, auth, sid, "What can I wear with my beige chinos?")
    assert with_item["tool_calls"][0]["name"] == "outfits_with_item"
    gaps = _ask(client, auth, sid, "What is missing from my wardrobe?")
    assert gaps["cards"][0]["type"] == "gaps" and "utility" in gaps["cards"][0]["report"]
    budget = _ask(client, auth, sid, "How should I spend my ₹3,000 budget?")
    result = budget["cards"][0]["result"]
    assert result["budget"] == 3000 and result["total_cost"] <= 3000
    alt = _ask(client, auth, sid, "find alternatives to this outfit")
    assert alt["tool_calls"][0]["name"] == "find_alternatives"
    msgs = client.get(f"{API}/assistant/sessions/{sid}/messages", headers=auth).json()
    assert len(msgs) == 12 and msgs[0]["role"] == "user"


def test_assistant_reports_missing_data_instead_of_inventing(client: TestClient, auth: dict[str, str]) -> None:
    sid = _session(client, auth)
    reply = _ask(client, auth, sid, "What can I wear with my black trousers?")
    assert "couldn't find" in reply["content"] and reply["cards"] == []


class ScriptedLLM:
    model = "fake-gemini"

    def __init__(self, turns: list[LLMTurn]) -> None:
        self.turns = turns
        self.calls: list[list[LLMMessage]] = []

    def chat(self, system: str, messages: list[LLMMessage], tools: list[ToolDeclaration]) -> LLMTurn:
        assert "Never invent" in system and {t.name for t in tools} >= {"recommend_outfits", "optimize_budget"}
        self.calls.append(list(messages))
        return self.turns.pop(0)


def test_llm_tool_calling_loop_and_grounding(client: TestClient, auth: dict[str, str],
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    build_wardrobe(client, auth)
    llm = ScriptedLLM([LLMTurn(None, [{"name": "recommend_outfits", "args": {"occasion": "office", "count": 2}}], 120, 20),
                       LLMTurn("Here are two office looks built from your wardrobe.", [], 300, 40)])
    monkeypatch.setattr("app.services.assistant_service.get_llm_client", lambda: llm)
    reply = _ask(client, auth, _session(client, auth), "office outfits please")
    assert reply["mode"] == "llm" and reply["content"] == "Here are two office looks built from your wardrobe."
    assert reply["tool_calls"][0]["name"] == "recommend_outfits" and reply["cards"]
    tool_messages = [m for m in llm.calls[1] if m.role == "tool"]
    assert tool_messages and tool_messages[0].tool_response["data"]["outfits"]  # type: ignore[index]

    hallucinating = ScriptedLLM([
        LLMTurn(None, [{"name": "analyze_wardrobe_gaps", "args": {}}]),
        LLMTurn("Buy the Gucci loafers for ₹48,999, they are perfect.", [])])
    monkeypatch.setattr("app.services.assistant_service.get_llm_client", lambda: hallucinating)
    reply = _ask(client, auth, _session(client, auth), "what am I missing")
    assert "48,999" not in reply["content"]  # validator replaced the ungrounded text
    assert any(t["name"] == "grounding_validator" for t in reply["tool_calls"])


def test_llm_failure_falls_back_to_offline(client: TestClient, auth: dict[str, str],
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    build_wardrobe(client, auth)

    class Broken:
        model = "broken"

        def chat(self, *args: Any) -> LLMTurn:
            raise LLMError("timeout")

    monkeypatch.setattr("app.services.assistant_service.get_llm_client", lambda: Broken())
    reply = _ask(client, auth, _session(client, auth), "Suggest an outfit for college")
    assert reply["mode"] == "offline" and "unavailable" in reply["content"] and reply["cards"]


def test_tools_reject_invalid_arguments_and_unknown_tools(client: TestClient, auth: dict[str, str],
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    llm = ScriptedLLM([LLMTurn(None, [{"name": "optimize_budget", "args": {"budget": -5}},
                                      {"name": "delete_everything", "args": {}}]),
                       LLMTurn("I could not run that.", [])])
    monkeypatch.setattr("app.services.assistant_service.get_llm_client", lambda: llm)
    reply = _ask(client, auth, _session(client, auth), "spend minus five rupees")
    assert [t["ok"] for t in reply["tool_calls"]] == [False, False]


def test_sessions_are_private_and_rate_limited(client: TestClient, auth: dict[str, str],
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import register

    sid = _session(client, auth)
    other = register(client)
    client.cookies.clear()
    assert client.get(f"{API}/assistant/sessions/{sid}/messages", headers=other).status_code == 404
    assert client.post(f"{API}/assistant/sessions/{sid}/messages", headers=other,
                       json={"content": "hi"}).status_code == 404
    monkeypatch.setattr(get_settings(), "rate_limit_assistant_per_hour", 2)
    codes = [client.post(f"{API}/assistant/sessions/{sid}/messages", headers=auth, json={"content": "hi"}).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]
