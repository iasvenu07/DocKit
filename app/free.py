"""Single-instance demo with temporary storage and one child at a time."""

import json
import os
import sys
import threading
import subprocess
from pathlib import Path


def configure():
    path = Path("config.json")
    data = json.loads(path.read_text(encoding="utf8"))
    excluded = {
        "ocr",
        "docx-pdf",
        "pptx-pdf",
        "xlsx-pdf",
        "html-pdf",
        "pdf-a",
        "summarize",
        "translate",
        "ask",
    }
    data["tools"] = [t for t in data["tools"] if t["id"] not in excluded]
    for tool in data["tools"]:
        tool["description"] += (
            " Public demo. Use non-sensitive samples only. Files go to the server."
        )
    data["limits"].update(
        fileMB=5,
        jobMB=10,
        pages=30,
        pixels=8000000,
        decodedMB=48,
        outputMB=20,
        ttl=600,
        timeout=40,
        uploadTimeout=45,
        privateProcesses=1,
        privateMemoryMB=320,
        cells=50000,
        rows=10000,
        sheets=20,
        textChars=200000,
    )
    path.write_text(json.dumps(data), encoding="utf8")


def child():
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_AS, (320 << 20, 320 << 20))
        os.environ["DOCKIT_FORKED_WORKER"] = "1"
    from app.workers.jobs import run

    run(sys.argv[2], sys.argv[3:])


def serve():
    import fakeredis
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import Response
    from concurrent.futures import ThreadPoolExecutor

    os.environ["ORIGIN"] = os.getenv("RENDER_EXTERNAL_URL", "http://localhost:10000").rstrip(
        "/"
    )
    from app import routes, state
    from app.config import limits
    from app.workers.private import execute

    state.cache = fakeredis.FakeRedis()
    pool = ThreadPoolExecutor(max_workers=1)
    slot = threading.Lock()
    capacity = threading.BoundedSemaphore(3)

    def process(key, names):
        try:
            with slot:
                subprocess.run(
                    [sys.executable, "-m", "app.free", "job", key, *names],
                    check=True,
                    timeout=limits["timeout"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except (OSError, subprocess.SubprocessError):
            for old in ("running", "queued"):
                state.change(key, old, "failed")

    def password(*args):
        with slot:
            return execute(*args)

    routes.private_job = password
    routes.enqueue = lambda key, names: pool.submit(process, key, names)
    app = routes.app

    @app.middleware("http")
    async def guard(request, call_next):
        if request.url.path in ("/metrics", "/docs", "/redoc", "/openapi.json"):
            return Response(status_code=404)
        submitting = request.method == "POST"
        if submitting and not capacity.acquire(False):
            return Response(status_code=429)
        try:
            response = await call_next(request)
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; font-src 'self' blob: data:; worker-src 'self'; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
            )
            return response
        finally:
            if submitting:
                capacity.release()

    def cleanup():
        from app.workers import cleanup as worker

        return worker

    state.migrate()
    threading.Thread(target=cleanup, daemon=True).start()
    app.mount("/", StaticFiles(directory="dist", html=True))
    return app


if __name__ == "__main__":
    if sys.argv[1] == "configure":
        configure()
    elif sys.argv[1] == "job":
        child()
else:
    app = serve()
