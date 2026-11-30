import pytest

from app.agents import intent
from app.agents.graph import compose_offline_answer, validate_grounding
from app.agents.llm import pydantic_to_parameters
from app.agents.tools import TOOLS, RecommendArgs, ToolResult

pytestmark = pytest.mark.no_db


@pytest.mark.parametrize("message,tool,args", [
    ("Suggest five outfits for my college week", "plan_outfits", {"occasion": "college", "days": 5}),
    ("I have ₹3,000. What should I buy to improve my wardrobe?", "optimize_budget", {"budget": 3000}),
    ("How should I spend my rs 2.5k budget", "optimize_budget", {"budget": 2500}),
    ("What is missing from my wardrobe?", "analyze_wardrobe_gaps", {}),
    ("I need an outfit for a formal dinner", "recommend_outfits", {"occasion": "formal_meeting"}),
    ("What can I wear with my black trousers?", "outfits_with_item", {"query": "black trousers"}),
    ("Suggest outfits using my least-worn clothes", "least_worn_outfits", {}),
    ("Suggest minimalist outfits", "recommend_outfits", {"minimal": True}),
    ("Suggest an outfit suitable for hot weather", "recommend_outfits", {"temperature_c": 35.0}),
    ("Outfit for my cousin's sangeet", "recommend_outfits", {"occasion": "wedding"}),
    ("show my saved outfits", "get_saved_outfits", {}),
])
def test_intent_planner(message: str, tool: str, args: dict[str, object]) -> None:
    calls = intent.plan(message)
    assert calls[0].name == tool
    for key, value in args.items():
        assert calls[0].args.get(key) == value


def test_alternatives_need_a_previous_outfit() -> None:
    assert intent.plan("find alternatives to this outfit")[0].name == "recommend_outfits"
    assert intent.plan("find alternatives to this outfit", {"last_outfit_ids": ["x"]})[0].name == "find_alternatives"


def test_planned_calls_validate_against_tool_schemas() -> None:
    for message in ("five outfits for college", "₹4000 budget", "what goes with my navy chinos for office"):
        for call in intent.plan(message):
            TOOLS[call.name].args.model_validate(call.args)


def test_tool_schema_conversion_is_flat_json_schema() -> None:
    schema = pydantic_to_parameters(RecommendArgs)
    assert schema["type"] == "object"
    assert "enum" in schema["properties"]["occasion"]
    assert "$defs" not in str(schema) and "anyOf" not in str(schema["properties"]["color"])


def test_grounding_validator_flags_invented_ids_and_prices() -> None:
    results = [ToolResult("optimize_budget", True, "Buy loafers for ₹1,299", {"price_inr": 1299,
                                                                             "id": "11111111-1111-1111-1111-111111111111"})]
    assert validate_grounding("Buy the loafers for ₹1,299.", results, "I have ₹3000") == []
    assert validate_grounding("Your budget of ₹3000 works.", results, "I have ₹3000") == []
    assert validate_grounding("Also grab a blazer for ₹4,999", results, "I have ₹3000")
    assert validate_grounding("See item 22222222-2222-2222-2222-222222222222", results, "hi")


def test_offline_answer_composes_tool_summaries() -> None:
    assert "outfits" in compose_offline_answer([])
    text = compose_offline_answer([ToolResult("a", True, "First."), ToolResult("b", True, "Second.")])
    assert text == "First. Second."
