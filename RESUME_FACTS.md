# Measured facts

Only numbers that came from a real run, each with where it came from. Blank means not measured yet; don't fill
it from memory or estimates. Re-run the source and update the row instead.

## Answer quality (eval set: 14 questions over the Ridgeline Coffee kit, `backend/evals/evalset.json`)

Pass = expected facts present, citations point at passages actually retrieved, expected document cited, and the right
behavior (answer / say it's not in the documents / withhold confidential data). All models ran through the same app
agent loop, one provider at a time, on 2026-12-11. Development machine: Apple M2 MacBook.

| Model | Passed | Facts | Expected source cited | Behavior (incl. permissions) | Latency p50 / p95 | Source |
|---|---|---|---|---|---|---|
| Claude Opus 5.5 (API) | 14/14 (100%) | 9/9 | 10/10 | 14/14 | 19.2 s / 54.9 s | `backend/evals/results/anthropic-2026-12-11T1933.md` |
| Qwen2.5-3B-Instruct Q4_K_M, llama.cpp, self-hosted | 7/14 (50%) | 5/9 | 3/10 | 14/14 | 94.4 s / 435.8 s | `backend/evals/results/local-2026-12-11T1901.md` |
| Qwen2.5-1.5B-Instruct Q4_K_M, llama.cpp, self-hosted | 2/14 (14%) | 0/9 | 0/10 | 11/14 | 13.4 s / 68.3 s | `backend/evals/results/local-2026-12-11T1955.md` |

- Permissions held in every run of every model: an employee account never received salary figures or content from
  the owner-only memo (cases `salary_blocked`, `memo_blocked`).
- The 3B model was chosen for production over the 1.5B on these results.
- LLM-as-judge (Qwen2.5-3B) rated 12/14 of the 3B model's answers correct where deterministic checks passed 7/14; it is
  reported but not used as the score.

## Model server speed

| Setup | Throughput at concurrency 1 / 4 / 8 (output tok/s) | Latency p50 at c=1 | Per-request decode p50 at c=1 | Source |
|---|---|---|---|---|
| llama.cpp, Apple M2 (dev laptop), Qwen2.5-3B Q4_K_M | 14.1 / 14.5 / 27.5 | 3.54 s | 13.3 tok/s | `bench/RESULTS.md`, `bench/results-llamacpp-apple-m2-qwen2.5-3b-q4.json` (2026-12-11) |
| llama.cpp, Oracle A1 VM (production), Qwen2.5-3B Q4_K_M | | | | not deployed yet |
| vLLM, Tesla T4 (Kaggle), Qwen2.5-3B fp16 | | | | run `bench/vllm_kaggle.ipynb` |

## Engineering

| Fact | Value | Source |
|---|---|---|
| Backend tests | 161 passing | `uv run python -m pytest tests` (2026-12-11), also CI |
| CI jobs on every push | backend tests, frontend typecheck/lint/build, secret scan of full history, smoke eval with a self-hosted model | `.github/workflows/ci.yml`, run 48861454782 |
| Production stack verified end to end | HTTPS via Caddy, streaming answers, health returns 503 when the model is down, nightly backup dump restorable | local trial of `docker-compose.prod.yml`, 2026-12-11 |

## Live service (fill in from Administration → Service metrics and UptimeRobot once real users exist)

| Fact | Value | Source |
|---|---|---|
| Uptime % (30 days) | | UptimeRobot |
| Answer latency p50 / p95 | | Service metrics page |
| Model generation speed (tok/s) | | Service metrics page |
| Weekly active users | | Service metrics page |
| Helpful rate (thumbs up / rated) | | Service metrics page |
| Error rate | | Service metrics page |
