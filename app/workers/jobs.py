import json
import os
import subprocess
from app import state
from app.config import Invalid, limits, MB


def run(key, names):
    state.db.dispose(close=False)
    if not state.change(key, "queued", "running"):
        return
    directory = state.folder(key)
    try:
        if os.name == "posix" and os.getenv("DOCKIT_FORKED_WORKER") == "1":
            import resource

            size = limits["outputMB"] * MB
            resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        from app.services import process

        paths = [directory / name for name in names]
        if limits["clamav"]:
            subprocess.run(
                ["clamdscan", "--no-summary", *paths],
                check=True,
                timeout=limits["timeout"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        options = json.loads((directory / "options").read_text())
        tool = state.get(key)["tool"]
        process(tool, paths, directory / "result", options)
        if tool in ("redact", "sign", "compare", "summarize", "translate", "ask"):
            for source in [*paths, directory / "options"]:
                source.unlink(missing_ok=True)
        status = "done"
    except Invalid as e:
        status = str(e)
    except Exception:
        status = "failed"
    state.change(key, "running", status)


def failed(job, connection, *args):
    state.db.dispose(close=False)
    state.change(job.args[0], "running", "failed")
    state.change(job.args[0], "queued", "failed")


def enqueue(key, names):
    from rq import Callback, Queue

    Queue(connection=state.cache).enqueue(
        run,
        key,
        names,
        job_timeout=limits["timeout"],
        ttl=limits["ttl"],
        result_ttl=0,
        failure_ttl=0,
        on_failure=Callback(failed),
    )
