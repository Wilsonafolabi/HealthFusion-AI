from __future__ import annotations
from src.ai.challenge_gap_tools import CHALLENGE_GAP_TOOL_SCHEMAS, execute_challenge_gap_tool

import json
import logging
from typing import Any

from pydantic import BaseModel

from src.ai.groq_client import get_groq_client
from src.ai.tools import TOOL_REGISTRY, execute_registered_tool
from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings

logger = logging.getLogger(__name__)


import re as _re

_INTERNAL_REPLACEMENTS = [
    (r"\bsupply_availability_analysis\b", "Supply Availability Intelligence"),
    (r"\bprocurement_analysis\b", "Procurement Expenditure & Delivery Analysis"),
    (r"\bwaste_analysis\b", "Clinical & Inventory Wastage Analysis"),
    (r"\benvironmental_impact_analysis\b", "Environmental Sustainability Monitor"),
    (r"\bsustainability_scenario_simulation\b", "Sustainability Scenario Simulator"),

    (r"\bcompare_allocation_strategies\b", "Strategy Trade-Off Matrix"),
    (r"\boptimise_resource_allocation\b", "Constrained Resource Optimiser"),
    (r"\brun_scenario_simulation\b", "Monte Carlo Stress Simulator"),
    (r"\bcalculate_resilience\b", "Healthcare Resilience Index"),
    (r"\bforecast_health_strain\b", "2025 Q1 ICU Strain Forecaster"),
    (r"\bforecast_elective_waits\b", "2025 Q1 Elective Wait Forecaster"),
    (r"\bexplain_prediction\b", "Feature Attribution Engine"),
    (r"\bcapacity_analysis\b", "Capacity & Occupancy Analysis"),
    (r"\bpandemic_recovery_analysis\b", "Pandemic Recovery Benchmark"),
    (r"\bworkforce_analysis\b", "Workforce & Burnout Survey"),
    (r"\bspending_efficiency_analysis\b", "Spending & Efficiency Proxies"),
    (r"\bdisease_trend_analysis\b", "WHO Epidemiological Trends"),
    (r"\bhealth_data_query\b", "Health Panel Records"),
    (r"\bverify_decision\b", "Governance Verification Engine"),
    (r"\bgenerate_decision_report\b", "Executive Decision Brief"),
    (r"\bopenai/gpt-oss-20b\b", "HealthResilience AI"),
    (r"\bgpt-oss-20b\b", "HealthResilience AI"),
    (r"\bGroq\b", "HealthResilience AI"),
    (r"\bTypeSafe\s*JEV\b", "Governance Audit"),
    (r"\bTypeSafe\b", "Governance Audit"),
    (r"\bJEV\b", "Governance Audit"),
]

TOOL_SCHEMAS = [t.to_openai_tool_schema() for t in TOOL_REGISTRY.values()] + CHALLENGE_GAP_TOOL_SCHEMAS

def _sanitize_assistant_reply(text: str) -> str:
    out = text
    for pat, repl in _INTERNAL_REPLACEMENTS:
        out = _re.sub(pat, repl, out, flags=_re.IGNORECASE)
    return out

SYSTEM_PROMPT = f"""You are the HealthResilience AI Decision-Support Assistant for Team Fusion.
You must ground EVERY numerical claim in outputs returned by your deterministic tools.
Strict rules:
1. Never invent statistics, forecasts, or TypeSafe JEV verdicts.
2. Explicitly distinguish:
   - Historical observations (2018 Q1–2024 Q4 synthetic dataset)
   - Trained ML forecasts (2025 Q1; note Model D burnout is advisory-only)
   - Hypothetical scenario optimisation assumptions (budget & effectiveness are scenario assumptions, not observed costs)
   - Independent TypeSafe JEV verification verdicts
3. Never describe SHAP explanations or correlations as causal proof, and never describe the Healthcare Resilience Index as an official WHO ranking.
4. Never mention internal tool names, SDKs, or underlying model/vendor names (such as Groq, JEV, TypeSafe, or gpt-oss-20b) in your user-facing response; write clean, plain executive prose and tables.
5. Always preserve the synthetic-data disclosure: "{SYNTHETIC_DATA_DISCLOSURE}"
"""


class AssistantResponse(BaseModel):
    answer: str
    model_used: str
    groq_available: bool
    tool_calls_executed: list[dict[str, Any]]
    synthetic_data_disclosure: str = SYNTHETIC_DATA_DISCLOSURE


def run_healthcare_assistant(
    user_query: str,
    conversation_history: list[dict[str, Any]] | None = None,
    max_tool_rounds: int = 4,
    client_override: Any | None = None,
) -> AssistantResponse:
    """
    Execute a grounded Groq (`openai/gpt-oss-20b`) tool-calling conversation loop.
    All numerical answers come from deterministic Python tools in `TOOL_REGISTRY`.
    """
    settings = get_settings()
    if client_override is None and not settings.has_groq_key:
        return AssistantResponse(
            answer=(
                "GROQ_API_KEY is not configured in `.env`. Add your Groq API key to enable "
                "natural-language orchestration over the 20 deterministic HealthResilience AI tools "
                f"(configured model: {settings.groq_model})."
            ),
            model_used=settings.groq_model,
            groq_available=False,
            tool_calls_executed=[],
        )

    client = get_groq_client(client_override=client_override)
    tools_schema = TOOL_SCHEMAS

    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if conversation_history:
        for msg in conversation_history[-6:]:
            if msg.get("role") in ("user", "assistant") and msg.get("content"):
                messages.append({"role": msg["role"], "content": str(msg["content"])})
    messages.append({"role": "user", "content": user_query})

    executed_log: list[dict[str, Any]] = []

    for _ in range(max_tool_rounds):
        completion = client.chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            tools=tools_schema,
            tool_choice="auto",
            temperature=0.1,
        )
        choice_msg = completion.choices[0].message
        tool_calls = getattr(choice_msg, "tool_calls", None)

        if not tool_calls:
            final_text = str(getattr(choice_msg, "content", "") or "").strip()
            return AssistantResponse(
                answer=_sanitize_assistant_reply(final_text),
                model_used=settings.groq_model,
                groq_available=True,
                tool_calls_executed=executed_log,
            )

        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": getattr(choice_msg, "content", None) or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in tool_calls
            ],
        }
        messages.append(assistant_msg)

        for tc in tool_calls:
            t_name = tc.function.name
            t_args = tc.function.arguments
            tool_output = execute_registered_tool(t_name, t_args)
            executed_log.append(
                {
                    "tool_name": t_name,
                    "arguments": t_args,
                    "output_preview": json.dumps(tool_output, default=str)[:600],
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": t_name,
                    "content": json.dumps(tool_output, default=str),
                }
            )

    # Final synthesis turn if tool rounds exhausted
    final_completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=messages,
        temperature=0.1,
    )
    final_text = str(getattr(final_completion.choices[0].message, "content", "") or "").strip()
    return AssistantResponse(
        answer=_sanitize_assistant_reply(final_text),
        model_used=settings.groq_model,
        groq_available=True,
        tool_calls_executed=executed_log,
    )
