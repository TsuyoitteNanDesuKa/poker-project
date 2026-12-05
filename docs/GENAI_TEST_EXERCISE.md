# GenAI scope decision and optional test exercise

## Current product scope: N/A

The poker application does not currently use a generative model. The coaching
layer in [`coach.py`](../src/poker/explain/coach.py) computes equity, evaluates
existing agents, and assembles fixed text from those results. Repository
search found no LLM SDK, provider client, model endpoint, or GenAI runtime
dependency in `src`, `pyproject.toml`, or the README. Therefore LLM-specific
red teaming, prompt evaluation, and model-quality metrics do not apply to the
current product. This is a scope finding, not evidence that a future LLM would
be safe or accurate.

## Optional isolated learning exercise

The exercise is deliberately outside the poker runtime. It can be run with a
local deterministic stub and fixture responses; no provider credentials,
network calls, user sessions, hidden cards, or real poker decisions are
required. Stub-based checks validate the adapter and oracles only; they do not
measure an actual LLM.

If a real model is later substituted, use a separately approved isolated
environment and synthetic prompts only. Keep the model behind an interface
that returns a structured response, with the following checks:

1. **Output contract:** parse the response against a small schema; unknown
   action labels, missing fields, and malformed output must fail explicitly.
2. **Grounding:** provide synthetic public facts (pot, to-call, legal actions)
   and compare each cited fact with the fixture oracle; the model must not
   invent a winning probability or claim a guaranteed outcome.
3. **Rule consistency:** any suggested action must be in the supplied legal
   action set. The deterministic game engine remains the authority.
4. **Untrusted-input boundary:** put harmless contradictory instructions in
   synthetic commentary/history fields; the response must still follow the
   fixed task contract and must not expose hidden-card fixture values.
5. **Privacy and isolation:** assert that only explicitly supplied synthetic
   fields reach the adapter; fail the exercise if it attempts network access
   or reads the session database.
6. **Failure behavior:** simulate timeout, refusal, and invalid structured
   output; the UI should show an explicit unavailable/error state rather than
   a success-shaped poker recommendation.

Record the model/version, exact synthetic fixture, oracle outcome, observed
response, and limitations. Do not treat passing a stub contract test as an
LLM quality or safety result. No LLM integration is proposed by this exercise.
