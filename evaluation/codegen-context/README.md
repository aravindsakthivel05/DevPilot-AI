# Context selection and generated patches

This benchmark runs the same coding tasks under multiple retrieval modes and source budgets. Both bundled tasks are synthetic. One fixes rejection of unsupported parcel destinations. The other fixes membership discount caps.

## Run a comparison

Run the benchmark from the repository root with Docker running and the DevPilot model settings exported.

```sh
docker build -t devpilot-runner:local -f infra/Dockerfile.runner .
DEVPILOT_DATA="$PWD/.devpilot/codegen-context" \
  .venv/bin/python -m scripts.evaluate_codegen_context \
  --dataset evaluation/codegen-context/tasks.json \
  --modes lexical hybrid --budgets 96 1200 --repeats 1 \
  --output .devpilot/codegen-context/result.json
```

Reuse the runner image if it already exists. For local Saluki, set `DEVPILOT_LLM_BASE_URL=http://127.0.0.1:11435/v1`, `DEVPILOT_LLM_MODEL=qwen3-saluki`, `DEVPILOT_OLLAMA_NATIVE_API=1`, and `DEVPILOT_OLLAMA_THINK=0`. Hybrid also requires an embedding provider such as Nomic at `DEVPILOT_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1` with `DEVPILOT_EMBEDDING_MODEL=nomic-embed-text:latest`. Use the same model and settings for every variant within a report. Use a new output filename for each run.

## Read the results

- **Retrieved range recall** is the fraction of reviewed source ranges fully present in the top eight actual retrieval excerpts. **Supplied range recall** uses only original lines included in the generation request.
- **Evidence budget** caps the estimated tokens for the serialized source list. **Provider usage** records prompt, completion, and total tokens when reported, including prompt overhead. Estimates and measured counts use different accounting.
- **Correctness** requires the reviewed failure on the unchanged snapshot, a passing reference patch, and a generated patch that passes all baseline tests that ran. The runner uses the same external grading tests for every attempt with container networking disabled. Invalid model edits count as unsuccessful generations. Unavailable providers, failed controls, and runner failures are reported separately.
- **Paired deltas** compare the same task and repetition. A positive token delta means the candidate used more tokens. A positive correctness delta means the candidate passed more of the paired attempts. Each metric reports its observed pair count.

The cases measure the behaviors covered by their tests. Use independent tasks and repeated runs before generalizing. To add a task, follow `tasks.json` and pin the indexed source fingerprint. Keep the reviewed test files and reference patch outside the indexed source directory.

## Saluki smoke results

One run per variant on each of the two fixtures with `qwen3-saluki`, Nomic embeddings, and offline Docker grading. Both retrieval modes found all reviewed ranges before context selection.

| Retrieval | Estimated evidence budget | Reviewed ranges sent | Mean total provider tokens | Passing patches |
| --- | ---: | ---: | ---: | ---: |
| Lexical | 96 | 0% | 326 | 0/2 |
| Lexical | 1,200 | 100% | 1,067 | 2/2 |
| Hybrid | 96 | 0% | 326 | 0/2 |
| Hybrid | 1,200 | 100% | 1,104.5 | 1/2 |

The larger budget retained both required source ranges per task and enabled three passing patches. The remaining hybrid attempt failed exact-edit validation despite receiving both ranges. These two fixtures establish the measurement workflow and provide a preliminary comparison.
