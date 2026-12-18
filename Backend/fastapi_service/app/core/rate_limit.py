from collections import defaultdict, deque
from time import monotonic

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class ProfileRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        max_requests: int | None = None,
        window_seconds: float | None = None,
    ) -> None:
        super().__init__(app)
        self.default_max_requests = max_requests or 60
        self.default_window_seconds = window_seconds or 60.0
        self.requests: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        rate_limited_paths = (
            request.url.path.startswith("/api/v1/voice/"),
            request.url.path.startswith("/api/v1/profile"),
            request.url.path in ("/api/v1/ml/predict", "/api/v1/feedback/submit"),
        )
        if not any(rate_limited_paths):
            return await call_next(request)

        settings = getattr(request.app.state, "settings", None)
        max_requests = (
            settings.rate_limit_requests
            if settings is not None
            else self.default_max_requests
        )
        window_seconds = (
            settings.rate_limit_window_seconds
            if settings is not None
            else self.default_window_seconds
        )

        client = request.client.host if request.client else "unknown"
        key = f"{client}:{request.url.path}"
        now = monotonic()
        timestamps = self.requests[key]

        while timestamps and now - timestamps[0] >= window_seconds:
            timestamps.popleft()

        if len(timestamps) >= max_requests:
            retry_after = max(
                1,
                int(window_seconds - (now - timestamps[0])) + 1,
            )
            return JSONResponse(
                status_code=429,
                content={
                    "success": False,
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": "Too many requests. Please retry later.",
                    },
                },
                headers={"Retry-After": str(retry_after)},
            )

        timestamps.append(now)
        return await call_next(request)

