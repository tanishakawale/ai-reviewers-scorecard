# Phase 9A — Additional reviewer adapters

Three independent API-backed custom reviewers can now share the verified benchmark:
Gemini, Groq-hosted models, and OpenRouter-hosted models. These are not official
CodeRabbit or Copilot code review services. Actual access and model availability
must be established before claiming results. No additional package is required.

## Choose accessible models

Create keys at https://console.groq.com/keys and https://openrouter.ai/keys.
Do not add billing or credits just to run this phase; verify the provider account's
free allowances before any live review. ChatGPT subscription usage is separate.
Enter secrets only at the hidden local terminal prompt; never paste them into chat
or store them in Git.

From the activated project root:

```powershell
python -m backend.scorecard.reviewers.cli models --provider groq
python -m backend.scorecard.reviewers.cli models --provider openrouter
```

Groq lists account-visible IDs, which may include non-chat or paid models.
A candidate is `openai/gpt-oss-120b` if available and included in your allowance.
OpenRouter lists explicitly named :free models with listed zero prices and
advertised structured outputs. Never use openrouter/free (random routing).
Prefer a distinct model family, e.g. a supported Qwen model. A free catalog entry
does not guarantee capacity or availability. If there are no compatible models,
stop and choose a different accessible model/provider.

## Smoke test (one request each, with explicit consent)

```powershell
$groqModel = "openai/gpt-oss-120b"
python -m backend.scorecard.reviewers.cli review --provider groq --model $groqModel --case SC-001 --condition A --confirm-live
$routerModel = Read-Host "Exact available OpenRouter :free model ID"
python -m backend.scorecard.reviewers.cli review --provider openrouter --model $routerModel --case SC-001 --condition A --confirm-live
```

Do not run a command until the model's account availability and pricing have been
checked. A successful response is not automatically a correct detection.
Use the printed run ID with the existing evaluation CLI.

## Six-case pilot only after successful smoke tests

```powershell
python -m backend.scorecard.orchestration.cli plan --name groq-pilot --provider groq --model $groqModel --cases SC-001,SC-002,SC-005,SC-007,SC-010,SC-017 --conditions A --repeats 1 --max-calls 5
python -m backend.scorecard.orchestration.cli run --name groq-pilot --confirm-live
python -m backend.scorecard.orchestration.cli plan --name router-pilot --provider openrouter --model $routerModel --cases SC-001,SC-002,SC-005,SC-007,SC-010,SC-017 --conditions A --repeats 1 --max-calls 5
python -m backend.scorecard.orchestration.cli run --name router-pilot --confirm-live
```

The successful smoke receipt should be adopted, so five attempts per pilot are
sufficient if there are no failures. Status, recover, retry and extend retain
their existing behavior. Do not raise budgets automatically or retry uncertain
outcomes without acknowledging possible duplicate charges.

## Methodology

Same verified diff, same context conditions, same prompt, same strict evaluator.
Provider-specific structured-output enforcement and decoding defaults differ.
The response-returned model ID is recorded; on OpenRouter the returned route
is included in the observed identity, and fallback is disabled. This is not a
guarantee of underlying weight revision or stable serving infrastructure.
OpenRouter requests require supporting parameters and a zero-price route.
If the API reports a nonzero cost, the result is rejected; this cannot undo a
charge. Groq usage reports tokens, not billed amount; unknown cost stays null.
Do not infer actual fees from token counts. The pilot is not a leaderboard.

API documentation:
- https://console.groq.com/docs/structured-outputs
- https://console.groq.com/docs/models
- https://openrouter.ai/docs/guides/features/structured-outputs
- https://openrouter.ai/docs/guides/routing/provider-selection

Mock-only adapter tests validate schema, exact prompt, identity isolation,
error handling, and backward-compatible Gemini job keys. They produce no
benchmark results. Full live comparison remains a subsequent phase.
