"""Structured logs (LOG_FORMAT=json), a one-line access log per request, and Sentry when SENTRY_DSN is set.

Nothing here logs request bodies, query strings, questions or answers: only method, route, status and timing.
"""
import json
import logging
import os
import time

from fastapi import Request


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname, "logger": record.name,
               "msg": record.getMessage(), **getattr(record, "fields", {})}
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str)


def setup() -> None:
    if os.getenv("LOG_FORMAT", "text") == "json":
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), handlers=[handler], force=True)
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            logging.getLogger(name).handlers = [handler]
            logging.getLogger(name).propagate = False
        logging.getLogger("uvicorn.access").disabled = True  # replaced by access_log below (no query strings)
    else:
        logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    if dsn := os.getenv("SENTRY_DSN"):
        import sentry_sdk

        sentry_sdk.init(dsn=dsn, environment=os.getenv("SENTRY_ENVIRONMENT", "production"), send_default_pii=False,
                        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0")), max_request_body_size="never",
                        before_send=_scrub)


def _scrub(event, _hint):
    """Errors only: drop anything that could carry user content or credentials."""
    req = event.get("request") or {}
    for k in ("data", "cookies", "query_string"):
        req.pop(k, None)
    if "headers" in req:
        req["headers"] = {k: v for k, v in req["headers"].items() if k.lower() not in ("cookie", "authorization")}
    return event


access = logging.getLogger("access")


async def access_log(request: Request, call_next):
    t0 = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        access.info("request", extra={"fields": {
            "method": request.method, "path": getattr(route, "path", request.url.path), "status": status,
            "ms": round((time.perf_counter() - t0) * 1000, 1)}})
