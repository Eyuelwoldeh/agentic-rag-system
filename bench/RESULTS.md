# Model server benchmarks

All rows come from `bench/load_test.py` with the same prompts: each request is one question from
`backend/evals/evalset.json` with about 3k tokens of Ridgeline Coffee documents as context, temperature 0,
at most 256 output tokens, 16 requests per concurrency level, streamed. Raw output: `bench/results-*.json`.

Production runs **llama.cpp on CPU** (see DEPLOY.md). vLLM was benchmarked on a GPU for comparison only;
it is not used in production.

Columns: throughput = output tokens per second across all requests; latency = request start to last token;
TTFT = time to first token; decode = output tokens per second within one request, after its first token.

## llama.cpp, Apple M2 MacBook (development machine), Qwen2.5-3B-Instruct Q4_K_M

Measured 2026-12-11 19:43 UTC. llama.cpp b12977 (Homebrew build), default settings, 4 parallel slots, 32k context.
This is a laptop, not the production VM; the VM row goes below once it is deployed.

| Concurrency | Throughput (tok/s) | Requests/min | Latency p50 (s) | Latency p95 (s) | TTFT p50 (s) | Decode per request p50 (tok/s) |
|---|---|---|---|---|---|---|
| 1 | 14.1 | 12.57 | 3.54 | 15.2 | 0.3 | 13.3 |
| 4 | 14.5 | 12.77 | 10.7 | 43.53 | 0.48 | 7.4 |
| 8 | 27.5 | 24.3 | 16.22 | 32.96 | 6.37 | 7.4 |

## llama.cpp, Oracle Ampere A1 VM (production), Qwen2.5-3B-Instruct Q4_K_M

Not measured yet. After deploying, run on the VM:

```bash
docker run --rm --network agentic-rag-system_default -v "$PWD:/w" -w /w python:3.13-slim sh -c \
  "pip -q install openai && python bench/load_test.py --url http://llm:8080/v1 --model qwen2.5-3b-instruct \
   --label 'llama.cpp, Oracle A1 2 OCPU' --concurrency 1,4,8 --requests 16"
```

## vLLM, Tesla T4 (Kaggle), Qwen2.5-3B-Instruct fp16

Not measured yet. Run `bench/vllm_kaggle.ipynb` on Kaggle (GPU T4, internet on) and paste the printed table here
with the date, GPU line from `nvidia-smi` and vLLM version the notebook prints.
