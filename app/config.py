import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
catalog = json.loads((BASE / "config.json").read_text())
limits = catalog["limits"]
tools = {t["id"]: t for t in catalog["tools"]}
ROOT = Path(os.getenv("JOB_ROOT", "data")).resolve()
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
MB = 1024**2


class Invalid(Exception):
    pass
