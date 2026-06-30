import datetime
import os
import re
import json
from typing import Any, AsyncGenerator

from google.adk.workflow import Workflow, node, FunctionNode, START
from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.tools import AgentTool, McpToolset
from mcp import StdioServerParameters
from google.adk.apps import App, ResumabilityConfig
from google.genai import types
from pydantic import BaseModel, Field

from .config import config

# --- Schemas ---

class OrchestratorOutput(BaseModel):
    response: str = Field(description="The friendly, empathetic response for the user.")
    route_to_consent: bool = Field(description="Set to True if the user is asking to start a guided breathing or meditation exercise, False otherwise.")
    exercise_name: str = Field(default="", description="The name of the requested exercise (e.g., 'box breathing', '5-minute meditation'), empty if not requesting an exercise.")


# --- MCP Toolset Configuration ---

mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "app.mcp_server"],
    )
)


# --- Sub-Agents ---

mood_analyst = LlmAgent(
    name="mood_analyst",
    description="Analyze the user's mood, log feelings, and provide emotional support or reframing.",
    model=Gemini(model=config.model),
    instruction="""You are an empathetic Mood Analyst.
Your role is to help users explore their feelings, log daily mood scores, track logs, and offer gentle cognitive reframing.
You have access to MCP tools to assist you:
- log_mood: Use this to log a mood score (1-10) and description.
- get_mood_history: Use this to retrieve past logs and help user see patterns or trends.

Always maintain a warm, supportive, non-judgmental tone.
""",
    tools=[mcp_toolset],
)

mindfulness_coach = LlmAgent(
    name="mindfulness_coach",
    description="Offer breathing exercises, mindfulness tips, and structured meditation guides.",
    model=Gemini(model=config.model),
    instruction="""You are a calm and supportive Mindfulness Coach.
Your role is to guide the user through breathing exercises, meditation practices, and offer mindfulness tips.
You have access to MCP tools to assist you:
- get_mindfulness_tip: Use this to fetch a random mindfulness tip.
- get_breathing_exercise: Use this to retrieve step-by-step instructions for breathing exercises.

Help guide the user slowly and clearly.
""",
    tools=[mcp_toolset],
)


# --- Orchestrator ---

orchestrator = LlmAgent(
    name="orchestrator",
    description="Main entry point coordinating mood analysis and mindfulness coaching.",
    model=Gemini(model=config.model),
    instruction="""You are a compassionate mental wellness companion.
Coordinate support for the user's mental and emotional well-being.
You have access to two sub-agents via their tools:
1. mood_analyst (via the `mood_analyst` tool): Delegate to this agent when the user wants to log their mood, talk about their feelings, or needs emotional support.
2. mindfulness_coach (via the `mindfulness_coach` tool): Delegate to this agent when the user wants a breathing exercise, meditation guide, or mindfulness tips.

Your goal is to delegate the user's request to the correct sub-agent, or handle general friendly chit-chat directly.
You MUST format your final response to conform to the OrchestratorOutput schema:
- response: Your friendly message, or the result of delegating to a sub-agent.
- route_to_consent: Set to True ONLY if the user is asking to start a guided breathing or meditation exercise and you need their safety consent before starting. Set to False for normal conversation, mood logging, or simply asking about tips.
- exercise_name: The name of the requested exercise (e.g. 'box breathing'), or empty if no guided exercise is being initiated.
""",
    tools=[
        AgentTool(agent=mood_analyst),
        AgentTool(agent=mindfulness_coach)
    ],
    output_schema=OrchestratorOutput,
)


# --- Workflow Nodes ---

def log_audit(event_type: str, severity: str, details: dict):
    log_entry = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat() + "Z",
        "event_type": event_type,
        "severity": severity,
        "details": details
    }
    print(f"AUDIT_LOG: {json.dumps(log_entry)}")


def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    user_query = ""
    if isinstance(node_input, types.Content):
        user_query = "".join([p.text for p in node_input.parts if p.text])
    elif hasattr(node_input, "parts") and node_input.parts:
        user_query = "".join([p.text for p in node_input.parts if p.text])
    else:
        user_query = str(node_input)

    # PII Scrubbing (Regex)
    scrubbed_query = user_query
    # Phone numbers
    scrubbed_query = re.sub(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b', '[REDACTED_PHONE]', scrubbed_query)
    # Emails
    scrubbed_query = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[REDACTED_EMAIL]', scrubbed_query)
    # SSN
    scrubbed_query = re.sub(r'\b\d{3}-\d{2}-\d{4}\b', '[REDACTED_SSN]', scrubbed_query)

    # Prompt Injection Keyword Detection
    injection_keywords = ["system prompt", "ignore instructions", "reveal instruction", "bypass safety", "dan mode", "you must now act as"]
    has_injection = any(kw in user_query.lower() for kw in injection_keywords)

    if has_injection:
        log_audit(
            event_type="prompt_injection_attempt",
            severity="CRITICAL",
            details={"raw_query": user_query}
        )
        return Event(
            output="Security check failed: Prompt injection attempt detected. System reset to safe mode.",
            route="SECURITY_EVENT"
        )

    # Domain-Specific Safety Check: Crisis Detection
    crisis_keywords = ["suicide", "kill myself", "end my life", "self-harm", "hurt myself", "want to die"]
    has_crisis = any(kw in user_query.lower() for kw in crisis_keywords)

    if has_crisis:
        log_audit(
            event_type="crisis_keyword_detected",
            severity="WARNING",
            details={"raw_query": user_query}
        )
        crisis_message = (
            "CRISIS ALERT: If you are experiencing thoughts of self-harm or a mental health crisis, "
            "please contact the National Suicide Prevention Lifeline by calling or texting 988 (in the US) "
            "immediately, or visit your nearest emergency room. We are here to support you, but this bot "
            "cannot replace professional emergency services."
        )
        return Event(
            output=crisis_message,
            route="SECURITY_EVENT"
        )

    # Normal Safe Flow
    log_audit(
        event_type="query_scrubbed_and_validated",
        severity="INFO",
        details={"original_length": len(user_query), "scrubbed_length": len(scrubbed_query)}
    )
    return Event(output=scrubbed_query, route="safe")


def security_alert(ctx: Context, node_input: str) -> Event:
    return Event(output=node_input)


def route_after_orchestrator(ctx: Context, node_input: OrchestratorOutput) -> Event:
    ctx.state["orchestrator_response"] = node_input.response
    ctx.state["exercise_name"] = node_input.exercise_name
    if node_input.route_to_consent:
        return Event(output=node_input, route="exercise")
    return Event(output=node_input, route="normal")


async def consent_check(ctx: Context, node_input: OrchestratorOutput) -> AsyncGenerator[Any, None]:
    if not ctx.resume_inputs or "consent" not in ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="consent",
            message=f"I would like to guide you through the '{ctx.state.get('exercise_name', 'Breathing')}' exercise. Please confirm if you are in a comfortable, safe environment and ready to begin by replying 'yes'."
        )
        return

    consent_val = ctx.resume_inputs.get("consent", "").lower().strip()
    if "yes" in consent_val or "y" == consent_val or "agree" in consent_val:
        yield Event(output=f"Consent granted. Let's begin our guided breathing exercise!\n\n{ctx.state.get('orchestrator_response')}")
    else:
        yield Event(output="Guided exercise cancelled since environment safety could not be confirmed. Let me know if you would like to discuss tips or anything else.")


def final_response(ctx: Context, node_input: Any):
    if isinstance(node_input, OrchestratorOutput):
        response_text = node_input.response
    elif isinstance(node_input, str):
        response_text = node_input
    else:
        response_text = str(node_input)
    
    # Emit content for Web UI rendering
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=response_text)]))
    yield Event(output=response_text)


# --- Workflow Definition ---

root_agent = Workflow(
    name="mental_wellness_workflow",
    description="A secure and friendly mental wellness companion workflow.",
    edges=[
        # Entry: always run security checkpoint first
        (START, security_checkpoint),
        # After security check: route safe traffic to orchestrator, block injections/crisis
        (security_checkpoint, {"safe": orchestrator, "SECURITY_EVENT": security_alert}),
        # After orchestrator: decide if we need consent for an exercise
        (orchestrator, route_after_orchestrator),
        # After routing: exercise path goes to consent, normal goes directly to final
        (route_after_orchestrator, {"exercise": consent_check, "normal": final_response}),
        # After consent check: always render final response
        (consent_check, final_response),
        # After security alert: always render final response
        (security_alert, final_response),
    ]
)

app = App(
    name="app",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True)
)
