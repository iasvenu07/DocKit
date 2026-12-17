"""Single-client, unprivileged Linux service. No IP network, job volume or credentials."""

import os
import signal
import socket
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
from app.config import limits, MB
from app.bridge import SOCKET, HEADER, transfer

FILTERS = {
    "docx": "writer_pdf_Export",
    "pptx": "impress_pdf_Export",
    "xlsx": "calc_pdf_Export",
    "html": "writer_web_pdf_Export",
    "pdf": 'draw_pdf_Export:{"SelectPdfVersion":{"type":"long","value":"2"}}',
}


def command(kind, folder):
    if kind == "ocr":
        return [
            "tesseract",
            "input.png",
            "input",
            "-l",
            "eng",
            "--dpi",
            str(limits["ocrDpi"]),
            "pdf",
        ]
    args = [
        "libreoffice",
        "-env:UserInstallation=" + (folder / "profile").as_uri(),
        "--headless",
        "--norestore",
        "--nodefault",
        "--nolockcheck",
        "--nofirststartwizard",
    ]
    if kind == "pdf":
        args.append("--infilter=draw_pdf_import")
    return args + [
        "--convert-to",
        "pdf:" + FILTERS[kind],
        "--outdir",
        str(folder / "export"),
        "input." + kind,
    ]


def run_native(kind, folder):
    env = {
        "HOME": str(folder),
        "TMPDIR": str(folder),
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "OMP_THREAD_LIMIT": "1",
        "SAL_USE_VCLPLUGIN": "svp",
    }
    args = [
        "prlimit",
        "--as=" + str(limits["engineMemoryMB"] * MB),
        "--fsize=" + str(limits["outputMB"] * MB),
        "--cpu=" + str(limits["engineSeconds"]),
        "--core=0",
        "--",
        *command(kind, folder),
    ]
    with subprocess.Popen(
        args,
        cwd=folder,
        env=env,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            if proc.wait(timeout=limits["engineSeconds"]):
                raise RuntimeError()
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def serve_one(stream):
    raw, length = HEADER.unpack(stream.read(HEADER.size))
    kind = raw.rstrip(b"\0").decode("ascii")
    if kind not in (*FILTERS, "ocr") or not 0 < length <= limits["engineInputMB"] * MB:
        raise ValueError()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "export").mkdir()
        suffix = "png" if kind == "ocr" else kind
        with (folder / ("input." + suffix)).open("xb") as dest:
            transfer(stream, dest, length)
        run_native(kind, folder)
        result = folder / ("input.pdf" if kind == "ocr" else "export/input.pdf")
        if (
            result.is_symlink()
            or not result.is_file()
            or not result.resolve().is_relative_to(folder)
        ):
            raise ValueError()
        length = result.stat().st_size
        if not 0 < length <= limits["outputMB"] * MB:
            raise ValueError()
        with result.open("rb") as src:
            stream.write(HEADER.pack(b"ok", length))
            transfer(src, stream, length)


def main():
    if os.geteuid() == 0:
        raise RuntimeError("Non-root user required")
    os.umask(0o077)
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(SOCKET))
        server.listen(4)
        while True:
            client, _ = server.accept()
            try:
                with client, client.makefile("rwb") as stream:
                    client.settimeout(limits["engineSeconds"])
                    serve_one(stream)
            except Exception:
                print('{"event":"conversion_failed"}', flush=True)


if __name__ == "__main__":
    main()
