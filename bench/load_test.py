"""Throughput and latency of an OpenAI-compatible server (vLLM, llama.cpp) on RAG-shaped prompts.

Each request is one eval question (backend/evals/evalset.json) with the Ridgeline Coffee documents as context,
so prompt sizes look like the app's. Streams every response to time the first token.

    python bench/load_test.py --url http://localhost:8000/v1 --model Qwen/Qwen2.5-3B-Instruct --label "vLLM, T4"

Prints a markdown table and writes bench/results-<label>.json. Needs only `openai` (pip install openai).
"""
import argparse
import asyncio
import json
import pathlib
import platform
import re
import statistics
import time

from openai import AsyncOpenAI

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT / "backend/evals/ridgeline"


def prompts(n: int, context_chars: int) -> list[list[dict]]:
    docs = "\n\n".join(f"### {p.name}\n{p.read_text()}" for p in sorted(KIT.glob("*.md")) if "CONFIDENTIAL" not in p.name)[:context_chars]
    qs = [c["q"] for c in json.loads((ROOT / "backend/evals/evalset.json").read_text())]
    system = "Answer from the documents below. Cite the document name. If they don't say, say so.\n\n" + docs
    return [[{"role": "system", "content": system}, {"role": "user", "content": qs[i % len(qs)]}] for i in range(n)]


async def one(client, model, messages, max_tokens) -> dict:
    t0 = time.perf_counter()
    first, n_out = None, 0
    stream = await client.chat.completions.create(model=model, messages=messages, max_tokens=max_tokens, temperature=0,
                                                  stream=True, stream_options={"include_usage": True})
    async for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content and first is None:
            first = time.perf_counter()
        if chunk.usage:
            n_out = chunk.usage.completion_tokens
    end = time.perf_counter()
    return {"latency": end - t0, "ttft": (first or end) - t0, "out": n_out,
            "decode_tps": n_out / (end - first) if first and end > first and n_out > 1 else None}


async def level(client, model, concurrency, requests, max_tokens) -> dict:
    sem = asyncio.Semaphore(concurrency)

    async def run(m):
        async with sem:
            return await one(client, model, m, max_tokens)

    t0 = time.perf_counter()
    rs = await asyncio.gather(*(run(m) for m in requests))
    wall = time.perf_counter() - t0
    lat = sorted(r["latency"] for r in rs)
    p = lambda xs, q: xs[min(len(xs) - 1, int(q * len(xs)))]  # noqa: E731
    tps = [r["decode_tps"] for r in rs if r["decode_tps"]]
    return {"concurrency": concurrency, "requests": len(rs), "output_tokens": sum(r["out"] for r in rs),
            "throughput_tok_s": round(sum(r["out"] for r in rs) / wall, 1), "requests_per_min": round(60 * len(rs) / wall, 2),
            "latency_p50_s": round(statistics.median(lat), 2), "latency_p95_s": round(p(lat, 0.95), 2),
            "ttft_p50_s": round(statistics.median(r["ttft"] for r in rs), 2),
            "per_request_decode_tok_s_p50": round(statistics.median(tps), 1) if tps else None}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--label", required=True, help='hardware/server, e.g. "vLLM 0.x, Tesla T4"')
    ap.add_argument("--concurrency", default="1,4,8")
    ap.add_argument("--requests", type=int, default=16, help="requests per concurrency level")
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--context-chars", type=int, default=12000, help="document context per prompt (~3k tokens)")
    a = ap.parse_args()
    client = AsyncOpenAI(base_url=a.url, api_key="none", timeout=1800)
    await one(client, a.model, prompts(1, a.context_chars)[0], 8)  # warm-up, not counted
    rows = [await level(client, a.model, c, prompts(a.requests, a.context_chars), a.max_tokens) for c in map(int, a.concurrency.split(","))]
    meta = {"label": a.label, "model": a.model, "ran_at_utc": time.strftime("%Y-%m-%d %H:%M", time.gmtime()),
            "max_tokens": a.max_tokens, "context_chars": a.context_chars, "client_host": platform.platform(), "levels": rows}
    out = ROOT / "bench" / f"results-{re.sub(r'[^a-z0-9]+', '-', a.label.lower()).strip('-')}.json"
    out.write_text(json.dumps(meta, indent=1))
    cols = ["concurrency", "throughput_tok_s", "requests_per_min", "latency_p50_s", "latency_p95_s", "ttft_p50_s", "per_request_decode_tok_s_p50"]
    print(f"\n{a.label} | {a.model} | {meta['ran_at_utc']} UTC | {a.requests} requests per level, max {a.max_tokens} output tokens\n")
    print("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
    for r in rows:
        print("| " + " | ".join(str(r[c]) for c in cols) + " |")
    print(f"\nwrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
