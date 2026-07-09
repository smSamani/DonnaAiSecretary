# TASK 067 — Real LLM Provider Validation

## Objective

Integrate the real LangChain LLM nodes and routing logic into `JobHunterAgent` or its dispatcher, validating actual provider inference.

## Depends On

- Real `langchain` / provider SDK dependencies (e.g., `langchain-openai`).

## Requirements

1. Replace the mock dispatcher (`msg.startswith(...)`) in `JobHunterAgent` with the real LLM-based tool router if applicable, or build a simple standalone smoke test for the LLM.
2. Verify LLM configuration loads cleanly.
3. Note: If we are not implementing the actual LLM node yet per rules ("do not add new product features"), we must document exactly what is simulated versus real. If the user expects the LLM router to be real now, implement the basic chain. Use official docs.
4. **Important Gemini Requirement**: The Gemini model client must support multiple API keys with safe fallback/rotation:
   - never log API keys
   - try available keys in order
   - if one key is rate-limited or fails transiently, try the next key
   - if all fail, return a sanitized safe error
   - document key-rotation behavior in `docs/RUNTIME_CONFIGURATION.md`

## Handoff Update Required

Set next task to:
`TASK_068_REAL_TELEGRAM_SANDBOX_TEST.md`
