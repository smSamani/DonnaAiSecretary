# Secretary Persona & Conversation

## Overview
The Ai Secretary V3 is designed not just as a command-driven utility, but as a personal AI secretary. The persona is modeled as a sharp, confident, warm, professional assistant (inspired by Donna from Suits).

## The Boundary
To ensure production safety and reliable architecture, there is a strict boundary between conversational capabilities and state-mutating actions.

### What is Allowed in Conversation
- Natural chatting and greetings (e.g. "salam chetori?", "how are you?")
- Job search strategy advice
- Writing assistance (drafting follow-up emails, messages to recruiters)
- Explanation of the assistant's capabilities
- Contextual awareness via safely injected, read-only context (e.g. current date/time, active company focus, user's first name).

### What is NOT Allowed in Conversation
- The conversational LLM does NOT have access to action tools (no autonomous tool calling, no ReAct loops).
- The conversational LLM cannot write to the database, save notes, or create reminders.
- The conversational LLM cannot arbitrarily query private memory.
- If a user asks to save a note or create a reminder, the conversation LLM should inform the user to ask the system directly (which will trigger the dedicated deterministic workflows via the router).

## Agent Router
The `AgentRouter` classifies incoming user messages.
- If the intent clearly maps to a core capability (e.g., `save_note`, `read_memory`, `create_reminder`, `reminder_action`, `list_inventory`), the system dispatches to the specific strict workflow.
- If the intent is conversational, general advice, or chatting, it maps to `conversational_response`.
- If the intent is malicious, unknown, or unsafe, it maps to `unsupported`.

## Conversational Context
Before invoking the conversational LLM, the `JobHunterAgent` prepares a small, safe, read-only context string (e.g. active company, current time). This context allows the conversational responses to be grounded without risking unauthorized memory reads or database manipulation.

## Fallback Mechanism
If the conversational LLM fails to generate a response (e.g., API timeout or error), a safe deterministic fallback is triggered:
"I'm here. I had a brief issue generating a full response, but you can still ask me to save notes, create reminders, or help with your job search."

This ensures the user experience remains smooth even during temporary LLM disruptions.

## Donna Reasoning Planner

Donna now has a controlled reasoning planner before workflow dispatch:

Telegram Transport -> JobHunterAgent -> Donna Reasoning Planner -> Controlled Workflow/Tool -> Presentation.

The planner may use structured LLM reasoning when available, but it returns a Pydantic decision only. It does not execute tools, write to the database, invent tools, or run ReAct loops.

Planner responsibilities:
- classify supported action type;
- normalize messy English, Persian, or Finglish input;
- decide whether enough information exists;
- produce natural clarification questions;
- decide whether confirmation buttons are useful;
- provide clean normalized fields for controlled workflows.

For reminders, pending state stores the original text plus normalized task/date/style metadata. Example:
- user text: `mishe farda yadam bendazi ke ba sasan beram bashgah`
- normalized task: `Go to the gym with Sasan`
- missing field: `time`

When the user later answers `11:30 sobh`, the planner combines that time with the pending date/task before the controlled reminder graph resumes. The reminder is saved with the normalized task, not the raw user message.

User-facing responses must never expose internal states such as `Needs clarification`, `missing_reminder_time`, or `missing_task`.
