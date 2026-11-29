# Building features with LLMs

Use this when the application itself calls a model: chat, RAG, agents, extraction, classification, summarisation, code generation.

## Contents
- Decide if an LLM is the right tool
- Architecture of an LLM feature
- Prompts as code
- Structured output and tools
- Retrieval (RAG)
- Agents
- Evals
- Guardrails and security
- Cost, latency and reliability
- Observability

## Decide if an LLM is the right tool

Use deterministic code when the rules are known: parsing a fixed format, arithmetic, lookups. Use an LLM for fuzzy language tasks, and keep it on a short leash with schemas, evals and fallbacks. Start with the simplest thing that works: a single well-written call with good context usually beats a multi-agent system.

## Architecture of an LLM feature

- Wrap the provider behind a small interface in your own code (`llm/client.py`, `ai/model.ts`). Domain code asks for "classify this ticket", not "call the chat API". That keeps models swappable and the feature testable.
- Keep model ids, temperature and token limits in config, not scattered through the code. Default to the provider's current recommended model, and record the choice in an ADR.
- Make calls asynchronous and streamed for anything user-facing. Use background jobs for batch work, and the provider's batch API when latency does not matter.
- Keep the deterministic parts (input validation, permission checks, post-processing, persistence) outside the model call.

## Prompts as code

- Store prompts in version control as templates (files or constants), with variables filled in by code. Review them in PRs like any other code.
- Structure them clearly: role and goal, context, the task, constraints, the output format, and examples. Separate untrusted input with clear delimiters such as XML-style tags.
- Explain *why* a constraint exists. Models generalise from reasons better than from bare rules in capitals.
- Include a few diverse examples for formats that are hard to describe. Keep the prompt stable so it benefits from prompt caching; put the variable content last.
- Change prompts only with an eval run before and after.

## Structured output and tools

- When code consumes the output, ask for JSON matching a schema, using the provider's structured output or tool calling. Validate it with Pydantic or Zod, and retry once with the validation error on failure.
- Tool definitions are an API for the model: a clear name, a description of when to use it, typed parameters with descriptions, and small, focused tools.
- Tools that change data (send an email, delete a record, make a payment) need a human confirmation step or strict policy checks in code, never just the model's judgement.

## Retrieval (RAG)

- Chunk on document structure (headings, sections), not on fixed character counts alone. Keep metadata (source, date, permissions) with each chunk.
- Use hybrid search (keyword/BM25 plus embeddings) with reranking. It usually beats pure vector search.
- Filter by the user's permissions **before** retrieval. The model will repeat whatever you give it.
- Ask for citations to retrieved sources, and check that cited ids exist.
- Evaluate retrieval separately (recall@k against a labelled set) from generation quality.

## Agents

- Prefer a workflow (fixed steps, with an LLM call at some of them) when the path is known. Use an agent loop only when the steps truly depend on intermediate results.
- Bound every loop: a maximum number of steps, a token and cost budget, a timeout.
- Log every step (the model input, tool calls, results) so failures can be replayed.
- Run tools with the least privilege they need, inside a sandbox for code execution.

## Evals

Evals are the tests of an LLM feature. Without them every prompt change is a guess.

1. Build a dataset of 20–200 real or realistic inputs, including edge cases and known failures. Keep it in the repo (`evals/`).
2. Pick graders per criterion:
   - **Code checks** first: the schema is valid, required fields are present, it matches regexes, exact or set match for classification.
   - **Reference-based**: similarity to a gold answer.
   - **LLM-as-judge** for subjective qualities, with a rubric, a different or stronger model where possible, and spot-checked against human labels.
3. Run evals in CI on prompt, model or retrieval changes, and gate on not dropping below a baseline. Treat it like the benchmark gate in `ci-benchmarks.md`.
4. Add every production failure to the dataset.

Tools such as promptfoo, OpenAI Evals, Braintrust, LangSmith and Inspect help, but a script with a JSONL dataset and assertions is a fine start.

## Guardrails and security

Follow the OWASP Top 10 for LLM Applications:

- **Prompt injection**: treat all model input from users, documents, web pages and tool results as untrusted. Never let model output alone authorise an action. Enforce permissions in code.
- **Sensitive data**: do not send secrets to the model. Redact PII where policy requires it. Check the provider's data retention settings.
- **Output handling**: model output is untrusted input to the rest of your system. Escape it before rendering HTML, never `eval` it, and parameterise it into SQL.
- **Excessive agency**: give tools minimal scope and require confirmation for destructive actions.
- **Denial of wallet**: set per-user rate limits and token caps.

## Cost, latency and reliability

- Use prompt caching for long, stable prefixes (system prompts, documents).
- Route easy tasks to smaller, faster models, and keep the large model for hard ones. Measure with evals before switching.
- Set timeouts, retry rate-limit and overload errors with backoff, and have a fallback (another model, a cached answer, a graceful message).
- Stream tokens to the UI. Show progress for multi-step agents.
- Track tokens and cost per feature and per user.

## Observability

Log, with PII policy applied: the prompt version, model, input and output tokens, latency, cost, tool calls, and user feedback (thumbs up/down). Use OpenTelemetry GenAI semantic conventions or an LLM observability tool. Sample production traces into the eval dataset.
