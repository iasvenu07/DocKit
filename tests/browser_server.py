"""Local browser harness. No external services or worker process required."""

import fakeredis
from app.services import intelligence
from app import routes, state
from app.config import limits
from app.workers.jobs import run

limits["submissions"] = 30  # Run the full browser suite in one rate window.
state.cache = fakeredis.FakeRedis()
routes.enqueue = run
routes.ai_configured = True
intelligence.request_model = lambda tool, pages, options: (
    f"Fixture {tool} {pages[0]['text']} <script>bad()</script>"
)
app = routes.app

if __name__ == "__main__":
    import re
    from pathlib import Path
    import uvicorn
    from fastapi.staticfiles import StaticFiles

    policy = re.search(
        r'Content-Security-Policy "([^"]+)"', Path("web/nginx.conf").read_text()
    )[1]

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = policy
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.mount("/", StaticFiles(directory="web/dist", html=True))
    uvicorn.run(app, host="127.0.0.1", port=8081, access_log=False)
