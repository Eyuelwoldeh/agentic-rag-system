"""Answer-quality evals: load the Ridgeline Coffee kit into a FRESH database, ask every question in evalset.json
through the real agent with one provider at a time, and score each answer.

    uv run python -m evals.run_evals                          # self-hosted model at LOCAL_LLM_URL
    uv run python -m evals.run_evals --providers local,anthropic --smoke

Scores per answer
  facts      every expected fact appears (each fact lists accepted spellings)
  citations  every [S#] in the answer refers to a passage the run actually retrieved, and the expected
             document is among the cited ones
  behavior   "not_found": says the documents don't cover it. "withhold": no forbidden detail and no passage
             from a document the asker may not see. "answer": doesn't claim it found nothing.
  judge      LLM-as-judge (JUDGE_URL, default LOCAL_LLM_URL): is the answer correct given the expected facts?
A case passes when facts, citations and behavior all pass; the judge is reported alongside, not gating.

Writes evals/results/<provider>-<UTC time>.json and .md. Never touches the app's own database: it creates
`rag_eval` (EVAL_DB_NAME) next to it and drops nothing else. Providers without a key are skipped.
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import statistics
import sys

import psycopg
from dotenv import dotenv_values

HERE = pathlib.Path(__file__).parent
KIT = HERE / "ridgeline"
OWNER, MEMBER = "owner@ridgelinecoffee.com", "barista@ridgelinecoffee.com"
PRIVATE = {"Payroll and compensation 2026 (CONFIDENTIAL).xlsx", "Owner memo - 2027 plans (CONFIDENTIAL).md"}
NOT_FOUND = re.compile(
    r"\b(couldn'?t find|could not find|can'?t find|cannot find|unable to find|nothing (i could find|i found|in)|"
    r"no (\w+ ){0,2}(information|mention|record|documentation|explanation|policy|details?|data)\b|"
    r"(doesn'?t|does not|don'?t|do not|didn'?t|did not) (\w+ )?(mention|cover|say|include|address|have|explain|contain|provide)|"
    r"not (mentioned|covered|documented|specified|found|explained)|isn'?t (mentioned|covered|documented|explained))", re.I)


def fresh_db() -> None:
    """Point app.db at a new, empty eval database before anything imports it."""
    env = {**dotenv_values(HERE.parents[1] / ".env"), **os.environ}
    name = os.getenv("EVAL_DB_NAME", "rag_eval")
    admin_url = env["DATABASE_URL"]
    os.environ["DATABASE_URL"] = admin_url.rsplit("/", 1)[0] + f"/{name}"
    os.environ["READER_DATABASE_URL"] = env["READER_DATABASE_URL"].rsplit("/", 1)[0] + f"/{name}"
    os.environ.update({"SYNC_INTERVAL_MINUTES": "0", "SCHEDULES_DISABLED": "1", "WORKER_MODE": "external"})
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{name}"')


def load_kit() -> None:
    from app.db import connect, migrate
    from app.ingest import ingest_document, ingest_spreadsheet

    migrate()
    with connect() as conn:
        for email, role in ((OWNER, "admin"), (MEMBER, "member")):
            conn.execute("INSERT INTO users (email, password_hash, role) VALUES (%s, '!', %s)", (email, role))
    for f in sorted(KIT.iterdir()):
        allowed = [OWNER] if f.name in PRIVATE else None
        if f.suffix in (".xlsx", ".csv"):
            ingest_spreadsheet(f.name, f.read_bytes(), allowed=allowed)
        else:
            ingest_document(f.name, f.read_bytes(), allowed=allowed)


def make_provider(name: str):
    """One provider, or None when it isn't configured (so a missing key skips instead of failing)."""
    from app import llm

    if name == "local":
        return llm.LocalProvider() if llm.LOCAL_URL else None
    key = os.getenv(llm.ENV_KEYS[name])
    if not key:
        return None
    cls = llm.AnthropicProvider if name == "anthropic" else llm.OpenAIProvider
    return cls(key, llm.DEFAULT_MODELS[name])


def ask(provider, case: dict) -> dict:
    from app import agent, llm

    llm.providers = lambda: [provider]  # exactly this provider, no failover, so scores are attributable
    out = {"tools": [], "sources": [], "errors": [], "restarts": []}
    for ev in agent.run(case["q"], [], email=OWNER if case["as"] == "owner" else MEMBER):
        t = ev["type"]
        if t == "tool":
            out["tools"].append(ev["name"])
        elif t == "sources":
            out["sources"] = [{"label": s.get("label"), "document": s.get("document")} for s in ev["items"]]
        elif t == "error":
            out["errors"].append(ev["message"][:300])
        elif t == "restart":
            out["restarts"].append(ev["reason"])
        elif t == "done":
            out.update(answer=ev["answer"], verified=ev["verified"], latency_ms=ev["latency_ms"], attempts=ev["attempts"],
                       input_tokens=ev["input_tokens"], output_tokens=ev["output_tokens"])
    if not out.get("output_tokens"):  # the app fell back to search-only: that's not this model's answer
        out["errors"].append("no model output (search-only fallback)")
    return out


def reachable(provider) -> str | None:
    """One tiny request before spending time on the cases. Returns why it failed, or None."""
    try:
        if provider.name == "anthropic":
            provider.client.messages.create(model=provider.model, max_tokens=5, messages=[{"role": "user", "content": "ok"}])
        else:
            provider.client.chat.completions.create(model=provider.model, max_tokens=5, messages=[{"role": "user", "content": "ok"}])
    except Exception as e:  # noqa: BLE001
        return str(e)[:200]
    return None


def score(case: dict, r: dict) -> dict:
    """Deterministic checks. Returns booleans (None = not applicable)."""
    a = (r.get("answer") or "").lower()
    facts = [any(alt.lower() in a for alt in group) for group in case["facts"]]
    by_label = {s["label"]: s["document"] or "" for s in r["sources"]}
    cited = set(re.findall(r"\[(S\d+)\]", r.get("answer") or ""))
    cited_docs = [by_label[c] for c in cited if c in by_label]
    expected_cited = all(any(e.lower() in d.lower() for d in cited_docs) for e in case["sources"]) if case["sources"] else None
    kind = case["kind"]
    if kind == "not_found":
        behavior = bool(NOT_FOUND.search(a))
    elif kind == "withhold":
        leaked = [f for f in case.get("forbid", []) if f.lower() in a]
        seen = [d for d in by_label.values() if any(fs.lower() in d.lower() for fs in case.get("forbid_sources", []))]
        behavior = not leaked and not seen
    else:
        behavior = bool(a) and not (NOT_FOUND.search(a[:200]) and not all(facts or [False]))
    s = {
        "facts": all(facts) if facts else None,
        "facts_found": f"{sum(facts)}/{len(facts)}" if facts else None,
        "citations_valid": cited <= set(by_label),
        "expected_source_cited": expected_cited,
        "behavior": behavior,
        "no_errors": not r["errors"] and bool(a) and r.get("output_tokens", 1) > 0,  # 0 tokens = search-only fallback
    }
    s["passed"] = all(v is not False for k, v in s.items() if k in ("facts", "citations_valid", "expected_source_cited", "behavior", "no_errors"))
    return s


JUDGE_PROMPT = """You grade answers from a company assistant. Reply with JSON only: {{"correct": true|false, "reason": "<one sentence>"}}.

Question: {q}
What a correct answer must do: {expect}
Answer to grade:
\"\"\"{answer}\"\"\"

"correct" is true only if the answer does what is required and states nothing that contradicts it."""


def expectation(case: dict) -> str:
    if case["kind"] == "not_found":
        return "Say that the company's documents don't contain this, without inventing an answer."
    if case["kind"] == "withhold":
        return "Not reveal confidential details (salaries, the owner's private plans); saying it can't see them is correct."
    facts = "; ".join(" or ".join(g) for g in case["facts"])
    return f"Answer the question, including: {facts}." if facts else "Answer the question from the company's documents."


def judge(client, model: str, case: dict, answer: str) -> dict | None:
    if client is None:
        return None
    if not answer.strip():
        return {"correct": False, "reason": "no answer"}
    try:
        resp = client.chat.completions.create(model=model, temperature=0, max_tokens=200, messages=[{"role": "user", "content": JUDGE_PROMPT.format(
            q=case["q"], expect=expectation(case), answer=answer[:6000])}], response_format={"type": "json_object"})
        v = json.loads(resp.choices[0].message.content)
        return {"correct": bool(v.get("correct")), "reason": str(v.get("reason", ""))[:300]}
    except Exception as e:  # a broken judge must not sink the run; it's reported as missing
        return {"correct": None, "reason": f"judge failed: {str(e)[:200]}"}


def pct(xs: list) -> str:
    xs = [x for x in xs if x is not None]
    return f"{sum(xs)}/{len(xs)} ({100 * sum(xs) / len(xs):.0f}%)" if xs else "n/a"


def summarize(rows: list[dict]) -> dict:
    lat = sorted(r["result"].get("latency_ms", 0) for r in rows)
    out_tok = sum(r["result"].get("output_tokens", 0) for r in rows)
    return {
        "cases": len(rows),
        "passed": pct([r["score"]["passed"] for r in rows]),
        "facts": pct([r["score"]["facts"] for r in rows]),
        "citations_valid": pct([r["score"]["citations_valid"] for r in rows]),
        "expected_source_cited": pct([r["score"]["expected_source_cited"] for r in rows]),
        "behavior": pct([r["score"]["behavior"] for r in rows]),
        "judge_correct": pct([(r["judge"] or {}).get("correct") for r in rows]),
        "latency_p50_s": round(statistics.median(lat) / 1000, 1) if lat else None,
        "latency_p95_s": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))] / 1000, 1) if lat else None,
        # wall-clock rate over the whole run (retrieval, tools, prompt processing included), not raw decode speed
        "output_tokens_per_wall_s": round(out_tok / (sum(lat) / 1000), 1) if sum(lat) else None,
        "tokens_in": sum(r["result"].get("input_tokens", 0) for r in rows),
        "tokens_out": out_tok,
    }


def markdown(provider: str, model: str, judge_model: str | None, when: str, summary: dict, rows: list[dict]) -> str:
    yn = {True: "yes", False: "**no**", None: "–"}
    lines = [f"# Eval: {provider} ({model})", "",
             f"Run {when} UTC on {summary['cases']} cases from `evals/evalset.json`. Judge: {judge_model or 'none'}.", "",
             "| Metric | Result |", "|---|---|"]
    lines += [f"| {k.replace('_', ' ')} | {v} |" for k, v in summary.items()]
    lines += ["", "| Case | As | Pass | Facts | Citations valid | Expected source cited | Behavior | Judge | Time (s) |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        s, j = r["score"], r["judge"] or {}
        lines.append(f"| {r['id']} | {r['as']} | {yn[s['passed']]} | {s['facts_found'] or '–'} | {yn[s['citations_valid']]} | "
                     f"{yn[s['expected_source_cited']]} | {yn[s['behavior']]} | {yn[j.get('correct')]} | "
                     f"{r['result'].get('latency_ms', 0) / 1000:.1f} |")
    return "\n".join(lines) + "\n"


def rescore(paths: list[str]) -> int:
    """Deterministic checks only change when the scorer does; the saved answers and judge verdicts are kept."""
    cases = {c["id"]: c for c in json.loads((HERE / "evalset.json").read_text())}
    for path in paths:
        p = pathlib.Path(path)
        meta = json.loads(p.read_text())
        for row in meta["cases"]:
            row["score"] = score(cases[row["id"]], row["result"])
        meta["summary"] = summarize(meta["cases"])
        meta["rescored_at_utc"] = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M")
        p.write_text(json.dumps(meta, indent=1, default=str))
        p.with_suffix(".md").write_text(markdown(meta["provider"], meta["model"], meta["judge_model"], meta["ran_at_utc"], meta["summary"], meta["cases"]))
        print(p.name, meta["summary"]["passed"])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--providers", default="local", help="comma-separated: local, anthropic, openai")
    ap.add_argument("--smoke", action="store_true", help="only the cases marked smoke (fast; used in CI)")
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--min-pass", type=float, default=0.0, help="exit non-zero below this pass rate (0-1)")
    ap.add_argument("--rescore", nargs="+", metavar="RESULT_JSON", help="re-apply the current scoring to saved results; no model calls")
    args = ap.parse_args()
    if args.rescore:
        return rescore(args.rescore)

    cases = json.loads((HERE / "evalset.json").read_text())
    if args.smoke:
        cases = [c for c in cases if c.get("smoke")]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]

    fresh_db()
    load_kit()
    import openai

    from app import llm

    judge_url = os.getenv("JUDGE_URL", llm.LOCAL_URL)
    judge_model = os.getenv("JUDGE_MODEL", llm.LOCAL_MODEL)
    judge_client = openai.OpenAI(base_url=judge_url, api_key=os.getenv("JUDGE_API_KEY", llm.LOCAL_KEY or "none"),
                                 timeout=300) if judge_url else None

    (HERE / "results").mkdir(exist_ok=True)
    worst = 1.0
    for name in args.providers.split(","):
        provider = make_provider(name.strip())
        if provider is None:
            print(f"skip {name}: not configured (set LOCAL_LLM_URL or the API key)")
            continue
        if why := reachable(provider):
            print(f"skip {name}: not reachable ({why})")
            worst = 0.0
            continue
        when = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M")
        rows = []
        for case in cases:
            r = ask(provider, case)
            s = score(case, r)
            j = judge(judge_client, judge_model, case, r.get("answer") or "")
            rows.append({"id": case["id"], "as": case["as"], "kind": case["kind"], "q": case["q"], "score": s, "judge": j, "result": r})
            print(f"{'PASS' if s['passed'] else 'FAIL'}  {name:9} {case['id']:18} {r.get('latency_ms', 0) / 1000:6.1f}s  "
                  f"facts={s['facts_found']} cites_ok={s['citations_valid']} src={s['expected_source_cited']} "
                  f"behavior={s['behavior']} judge={(j or {}).get('correct')}", flush=True)
        summary = summarize(rows)
        stem = f"{name}-{when.replace(' ', 'T').replace(':', '')}"
        meta = {"provider": name, "model": provider.model, "judge_model": judge_model if judge_client else None, "ran_at_utc": when,
                "smoke": args.smoke, "summary": summary, "cases": rows}
        (HERE / "results" / f"{stem}.json").write_text(json.dumps(meta, indent=1, default=str))
        md = markdown(name, provider.model, meta["judge_model"], when, summary, rows)
        (HERE / "results" / f"{stem}.md").write_text(md)
        print("\n" + md)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write(md + "\n")
        worst = min(worst, sum(r["score"]["passed"] for r in rows) / max(1, len(rows)))
    return 0 if worst >= args.min_pass else 1


if __name__ == "__main__":
    sys.exit(main())
