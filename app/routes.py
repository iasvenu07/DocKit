import asyncio
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID
import anyio
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, PlainTextResponse
from starlette.concurrency import run_in_threadpool as thread
from app import state
from app.config import catalog, limits, tools, MB, Invalid
from app.options import matches, identify, normalized
from app.workers.jobs import enqueue
from app.workers.private import execute as private_job

ai_configured = os.getenv("AI_CONFIGURED") == "yes"
origin = os.getenv("ORIGIN", "http://localhost:8080")


@asynccontextmanager
async def lifespan(app):
    state.migrate()
    app.state.private_slots = asyncio.Semaphore(limits["privateProcesses"])
    yield


app = FastAPI(title="DocKit", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=[
        "Content-Type",
        "X-Sizes",
        "X-Options",
        "X-DocKit",
        "X-Secret-Bytes",
        "X-AI-Consent",
    ],
)


def allowed(ip, submit, ai=False):
    window = limits["window"]
    bucket = f"rate:{ip}:{int(time.time()) // window}:{int(submit)}:{int(ai)}"
    pipeline = state.cache.pipeline()
    pipeline.incr(bucket)
    pipeline.expire(bucket, window * 2)
    count = pipeline.execute()[0]
    return count <= limits["aiSubmissions" if ai else ("submissions" if submit else "requests")]


@app.middleware("http")
async def protect(request: Request, call_next):
    rid = uuid.uuid4().hex
    try:
        if request.method in ("POST", "DELETE") and (
            request.headers.get("origin", origin) != origin
            or request.headers.get("x-dockit") != "1"
        ):
            response = JSONResponse({"detail": "Request origin or header rejected."}, 403)
        elif not await thread(
            allowed, request.client.host if request.client else "-", request.method == "POST"
        ):
            response = JSONResponse({"detail": "Too many requests. Try again shortly."}, 429)
        else:
            response = await call_next(request)
    except Exception:
        response = JSONResponse({"detail": "Service unavailable. Please retry."}, 503)
    response.headers.update(
        {
            "X-Request-ID": rid,
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        }
    )
    print(json.dumps({"request_id": rid, "status": response.status_code}), flush=True)
    return response


@app.get("/health")
def health():
    state.execute("SELECT 1")
    state.cache.ping()
    return {"status": "ok"}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    return "".join(
        'dockit_jobs{status="%s"} %s\n' % (row["status"], row["n"])
        for row in state.execute("SELECT status,count(*) AS n FROM jobs GROUP BY status")
    )


@app.get("/api/tools")
def registry():
    return {**catalog, "aiConfigured": ai_configured}


async def store(request, key, sizes, spec, secret_length, secret):
    directory = state.folder(key)
    directory.mkdir(mode=0o700)
    names = []
    stream = request.stream()
    chunk = memoryview(b"")
    while len(secret) < secret_length:
        data = await anext(stream, b"")
        if not data:
            raise HTTPException(400, "Incomplete password input.")
        needed = secret_length - len(secret)
        secret.extend(data[:needed])
        chunk = memoryview(data)[needed:]
    for size in sizes:
        name = uuid.uuid4().hex
        names.append(name)
        prefix = bytearray()
        async with await anyio.open_file(directory / name, "xb") as f:
            while size:
                if not chunk:
                    incoming = await anext(stream, b"")
                    chunk = memoryview(incoming)
                    if not chunk:
                        raise HTTPException(400, "Incomplete upload.")
                part = chunk[:size]
                prefix.extend(part[: 8 - len(prefix)])
                await f.write(part)
                size -= len(part)
                chunk = chunk[len(part) :]
        kind = (
            spec.get("attachment", spec.get("second", spec["accept"]))
            if len(names) == 2
            else spec["accept"]
        )
        if not matches(prefix, kind):
            raise HTTPException(415, "File contents do not match the required format.")
    if bool(chunk) or bool(await anext(stream, b"")):
        raise HTTPException(413, "Unexpected upload data.")
    return names


@app.post(
    "/api/jobs/{tool}",
    status_code=202,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def submit(
    tool: str,
    request: Request,
    x_sizes: Annotated[str, Header()],
    x_dockit: Annotated[str, Header()],
    x_options: Annotated[str, Header()] = "{}",
    x_secret_bytes: Annotated[int, Header()] = 0,
    x_ai_consent: Annotated[str, Header()] = "",
):
    spec = tools.get(tool)
    if not spec:
        raise HTTPException(404, "Unknown tool.")
    if spec.get("editor") == "ai":
        if x_ai_consent != "openai":
            raise HTTPException(400, "Confirm that extracted text may be sent to OpenAI.")
        if not ai_configured:
            raise HTTPException(503, "AI is not configured on this server.")
        ip = request.client.host if request.client else "-"
        if not await thread(allowed, ip, True, True):
            raise HTTPException(429, "AI request limit reached. Please try later.")
    private = spec.get("editor") == "password"
    if private:
        if not 1 <= x_secret_bytes <= limits["passwordBytes"]:
            raise HTTPException(400, "Enter a valid password within the UTF-8 byte limit.")
    elif x_secret_bytes:
        raise HTTPException(400, "Unexpected password field.")
    extra = int("attachment" in spec)
    try:
        sizes = json.loads(x_sizes)
        options = json.loads(x_options)
        if (
            not isinstance(sizes, list)
            or not spec["min"] <= len(sizes) - extra <= spec["max"]
            or any(type(n) is not int or n <= 0 for n in sizes)
        ):
            raise ValueError()
        options = normalized(spec, options, len(sizes))
    except Invalid as exc:
        messages = {
            "question": "Enter a question about this PDF.",
            "regions": "Select a valid page and placement area.",
            "selection": "Enter a page list.",
            "crop": "Opposite margins must total less than 100%.",
            "dimensions": "Enter at least one nonzero dimension.",
            "text": "Enter watermark text using Western European characters, or use an image.",
        }
        raise HTTPException(400, messages.get(str(exc), "Check tool settings.")) from None
    except (ValueError, RecursionError):
        raise HTTPException(400, "Check file count, nonempty files and options.") from None
    if max(sizes) > limits["fileMB"] * MB or sum(sizes) > limits["jobMB"] * MB:
        raise HTTPException(413, "Upload exceeds file or job limit.")
    key = uuid.uuid4().hex
    secret = bytearray()
    await thread(state.create, key, tool)
    try:
        async with asyncio.timeout(limits["uploadTimeout"]):
            names = await store(request, key, sizes, spec, x_secret_bytes, secret)
        if private:
            try:
                value = secret.decode("utf-8")
                if "\x00" in value or not value.strip():
                    raise ValueError()
                del value
            except ValueError:
                raise HTTPException(400, "Enter a valid password.") from None
            async with request.app.state.private_slots:
                await thread(state.change, key, "uploading", "running")
                status = await thread(private_job, tool, state.folder(key) / names[0], secret)
            if status != "done":
                message = {
                    "plain": "This document is already unlocked.",
                    "password": "Incorrect PDF password.",
                    "encrypted": "Unlock this file before protecting it again.",
                    "pages": "Page limit exceeded.",
                    "size": "File exceeds the decoded or output limit.",
                    "encoding": "Unsupported PDF encoding.",
                    "timeout": "Processing timed out.",
                }
                raise HTTPException(
                    400,
                    message.get(
                        status, "Could not process this PDF. Check the document and retry."
                    ),
                )
            await thread((state.folder(key) / names[0]).unlink)
            await thread(state.change, key, "running", "done")
        else:
            async with await anyio.open_file(state.folder(key) / "options", "x") as f:
                await f.write(json.dumps(options))
            await thread(state.change, key, "uploading", "queued")
            await thread(enqueue, key, names)
    except BaseException as exc:
        with anyio.CancelScope(shield=True):
            await thread(state.delete, key)
        if isinstance(exc, TimeoutError):
            raise HTTPException(408, "Upload timed out.") from None
        raise
    finally:
        secret[:] = bytes(len(secret))
    return {"id": key}


def lookup(key):
    row = state.get(key)
    if not row or row["status"] == "deleting" or row["created"] + limits["ttl"] <= time.time():
        raise HTTPException(404, "Job expired or missing.")
    if row["status"] == "running" and time.time() - row["updated"] > limits["timeout"] + 10:
        state.change(key, "running", "failed")
        return state.get(key)
    return row


@app.get("/api/jobs/{key}")
def status(key: UUID):
    return dict(lookup(key.hex))


@app.get("/api/jobs/{key}/download")
def download(key: UUID):
    row = lookup(key.hex)
    if row["status"] != "done":
        raise HTTPException(409, "Result is not ready.")
    ext = tools[row["tool"]]["output"]
    if ext == "source":
        with (state.folder(key.hex) / "result").open("rb") as f:
            ext = identify(f.read(8))
        if ext not in ("jpg", "png"):
            raise HTTPException(409, "Invalid image output.")
    return FileResponse(
        state.folder(key.hex) / "result", filename=f"dockit-{row['tool']}.{ext}"
    )


@app.delete("/api/jobs/{key}")
def remove(key: UUID, x_dockit: Annotated[str, Header()]):
    state.delete(key.hex)
    return {"deleted": True}
