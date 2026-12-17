"""Run password jobs in a short-lived process, without serializing secrets to a job."""

import os
import subprocess
import sys
from pathlib import Path
from app.config import limits, Invalid, MB

ERRORS = {"format", "encrypted", "empty", "pages", "size", "encoding", "password", "plain"}


def execute(tool, path, secret):
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.workers.private", tool, str(path)],
            input=secret,
            env={
                k: v
                for k, v in os.environ.items()
                if k
                in {
                    "SYSTEMROOT",
                    "SystemRoot",
                    "PATH",
                    "Path",
                    "PYTHONPATH",
                    "PYTHONUTF8",
                    "PYTHONDONTWRITEBYTECODE",
                    "TMP",
                    "TEMP",
                    "TMPDIR",
                    "JOB_ROOT",
                    "LANG",
                    "LC_ALL",
                }
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=limits["timeout"],
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    status = result.stdout.decode("ascii", errors="ignore").strip()
    return status if result.returncode == 0 and status in ERRORS | {"done"} else "failed"


def main():
    if os.name == "posix":
        import resource

        for kind, size in [
            (resource.RLIMIT_CORE, 0),
            (resource.RLIMIT_FSIZE, limits["outputMB"] * MB),
            (resource.RLIMIT_AS, limits["privateMemoryMB"] * MB),
        ]:
            resource.setrlimit(kind, (size, size))
    from app.services.security import password_copy

    tool, path = sys.argv[1], Path(sys.argv[2])
    try:
        secret = sys.stdin.buffer.read(limits["passwordBytes"] + 1).decode("utf-8")
        if limits["clamav"]:
            subprocess.run(
                ["clamdscan", "--no-summary", path],
                check=True,
                timeout=limits["timeout"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        password_copy(tool, path, path.parent / "result", secret)
        print("done")
    except Invalid as exc:
        print(str(exc) if str(exc) in ERRORS else "failed")
    except Exception:
        print("failed")


if __name__ == "__main__":
    main()
