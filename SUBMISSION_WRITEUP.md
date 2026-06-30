# Submission Write-Up — mental-wellness-bot

---

## Problem Statement

Mental health challenges affect hundreds of millions of people worldwide, yet access to professional support remains limited by cost, stigma, and availability. Many individuals need a low-friction, always-available companion to help them track their emotional state, decompress through guided exercises, and receive non-judgmental mindfulness support in their daily lives.

The `mental-wellness-bot` addresses this gap by providing a conversational AI companion for:
- Daily mood check-ins and logging
- Guided breathing and meditation exercises
- Mindfulness tips and emotional reframing
- Safe handling of crisis disclosures with emergency resource escalation

---

## Solution Architecture

```
START → security_checkpoint → orchestrator (+ mood_analyst / mindfulness_coach sub-agents)
     → route_after_orchestrator → consent_check (✋ HITL) OR final_response
     → final_response
     ↳ SECURITY_EVENT → security_alert → final_response
```

MCP Server (stdio) exposes 4 tools wired into mood_analyst and mindfulness_coach.

See the full architecture diagram at: `assets/architecture_diagram.png`

---

## Concepts Used

| Concept | Implementation | File |
|---------|---------------|------|
| **ADK Workflow** | `Workflow` graph with 6 nodes and 8 directed edges | `app/agent.py` |
| **LlmAgent** | `orchestrator`, `mood_analyst`, `mindfulness_coach` | `app/agent.py` |
| **AgentTool** | Orchestrator delegates to sub-agents via `AgentTool` | `app/agent.py` |
| **ctx.state** | Shared state for `orchestrator_response` and `exercise_name` | `app/agent.py` |
| **MCP Server** | `FastMCP` stdio server exposing 4 domain tools | `app/mcp_server.py` |
| **McpToolset** | Wired into `mood_analyst` and `mindfulness_coach` | `app/agent.py` |
| **Security Checkpoint** | `security_checkpoint()` function node | `app/agent.py` |
| **Agents CLI** | Project scaffolded with `agents-cli scaffold`, `GEMINI.md` present | root |

---

## Security Design

| Control | Mechanism | Why It Matters |
|---------|-----------|----------------|
| **PII Scrubbing** | Regex detection of emails, phone numbers, SSNs | Prevents sensitive user data from being sent to LLM or logged |
| **Prompt Injection Detection** | Keyword list: `"ignore instructions"`, `"reveal system prompt"`, etc. | Blocks attempts to override safety behavior |
| **Structured Audit Log** | JSON log on every decision with severity: INFO / WARNING / CRITICAL | Provides traceability and compliance evidence |
| **Crisis Detection** | Keyword list for self-harm terms, routes to emergency resources | Domain-specific safety rule critical for mental health applications |

---

## MCP Server Design

| Tool | Purpose | Used By |
|------|---------|---------|
| `log_mood` | Records a mood score (1–10) and description to JSON file | `mood_analyst` |
| `get_mood_history` | Retrieves last 5 mood log entries | `mood_analyst` |
| `get_mindfulness_tip` | Returns a random evidence-based mindfulness tip | `mindfulness_coach` |
| `get_breathing_exercise` | Returns step-by-step instructions for box breathing, 4-7-8, or deep breathing | `mindfulness_coach` |

---

## HITL Flow

The `consent_check` node introduces a Human-in-the-Loop pause before starting any guided exercise. When the user requests a breathing or meditation session:

1. `orchestrator` sets `route_to_consent=True` in its output schema
2. `route_after_orchestrator` routes the flow to `consent_check`
3. `consent_check` yields a `RequestInput` asking the user to confirm they are in a safe, comfortable environment
4. If the user replies "yes", the exercise begins; otherwise it is safely cancelled

This pattern protects users who may attempt guided breathing in unsafe situations (e.g. while driving).

---

## Demo Walkthrough

Refer to the three sample test cases in `README.md`:
1. **Mood Logging** — tests normal conversation + MCP tool call
2. **Guided Breathing (HITL)** — tests RequestInput pause + consent flow
3. **Security Event** — tests prompt injection detection + SECURITY_EVENT routing

---

## Impact / Value Statement

The `mental-wellness-bot` demonstrates how conversational AI agents can deliver accessible, low-cost mental wellness support to anyone with an internet connection. By combining structured mood tracking, guided mindfulness exercises, and domain-specific safety guardrails (crisis detection, PII protection), the agent serves as a safe first point of contact for users who may not have access to professional therapy. The Human-in-the-Loop consent check ensures exercises are only performed in appropriate environments — a small but important safeguard for real-world deployment.
