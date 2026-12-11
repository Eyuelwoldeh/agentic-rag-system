"""Anonymous usage events and the service metrics built from them (GET /api/admin/metrics).

Events carry timings, token counts, outcome and a keyed hash of the user id. Never question or answer text.
"""
import hashlib
import hmac
import logging
import os

from fastapi import APIRouter, Depends

from .db import connect
from .security import User, require_admin

router = APIRouter()
log = logging.getLogger("usage")
_KEY = (os.getenv("SECRETS_KEY") or "dev").encode()


def actor(user_id: int | None) -> str | None:
    return hmac.new(_KEY, str(user_id).encode(), hashlib.sha256).hexdigest()[:16] if user_id else None


def record(kind: str, user_id: int | None = None, **fields) -> None:
    """Best effort: analytics must never break the request that produced them."""
    cols = {"kind": kind, "actor": actor(user_id), **fields}
    try:
        with connect() as conn:
            conn.execute(f"INSERT INTO usage_events ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                         list(cols.values()))
    except Exception as e:  # noqa: BLE001
        log.warning("usage event not recorded: %s", e)


@router.get("/api/admin/metrics")
def metrics(days: int = 30, _: User = Depends(require_admin)):
    days = max(1, min(days, 365))
    with connect() as conn:
        q = conn.execute(
            "SELECT count(*), count(*) FILTER (WHERE NOT ok), "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms), percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms), "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY decode_tokens_per_s) "
            "FROM usage_events WHERE kind = 'question' AND at > now() - make_interval(days => %s)", (days,)).fetchone()
        per_day = conn.execute(
            "SELECT at::date, count(*), count(*) FILTER (WHERE NOT ok), count(DISTINCT actor) FROM usage_events "
            "WHERE kind = 'question' AND at > now() - make_interval(days => %s) GROUP BY 1 ORDER BY 1", (days,)).fetchall()
        weekly = conn.execute(
            "SELECT date_trunc('week', at)::date, count(DISTINCT actor) FROM usage_events "
            "WHERE at > now() - make_interval(days => %s) AND actor IS NOT NULL GROUP BY 1 ORDER BY 1", (days,)).fetchall()
        by_model = conn.execute(
            "SELECT coalesce(model, 'none'), count(*), percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms), "
            "percentile_cont(0.5) WITHIN GROUP (ORDER BY decode_tokens_per_s) FROM usage_events "
            "WHERE kind = 'question' AND at > now() - make_interval(days => %s) GROUP BY 1 ORDER BY 2 DESC", (days,)).fetchall()
        fb = conn.execute(
            "SELECT count(*) FILTER (WHERE value = 1), count(*) FILTER (WHERE value = -1) FROM usage_events "
            "WHERE kind = 'feedback' AND at > now() - make_interval(days => %s)", (days,)).fetchone()
    n, errors, p50, p95, tps = q
    r1 = lambda v: round(v, 1) if v is not None else None  # noqa: E731
    return {
        "days": days, "questions": n, "error_rate": errors / n if n else None,
        "latency_p50_ms": int(p50) if p50 is not None else None, "latency_p95_ms": int(p95) if p95 is not None else None,
        "decode_tokens_per_s_p50": r1(tps),
        "per_day": [{"day": str(d), "questions": c, "errors": e, "users": u} for d, c, e, u in per_day],
        "weekly_users": [{"week": str(w), "users": u} for w, u in weekly],
        "by_model": [{"model": m, "questions": c, "latency_p50_ms": int(l) if l is not None else None, "decode_tokens_per_s_p50": r1(t)}
                     for m, c, l, t in by_model],
        "feedback": {"up": fb[0], "down": fb[1]},
    }
