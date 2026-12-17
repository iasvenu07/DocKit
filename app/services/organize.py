import re
import pikepdf as pdf
from app.config import Invalid


def selection(expression, count, tool):
    indices = []
    seen = set()
    for token in expression.split(","):
        match = re.fullmatch(r"\s*([0-9]+)(?:\s*-\s*([0-9]+))?\s*", token)
        if not match:
            raise Invalid("selection")
        a = int(match[1])
        b = int(match[2] or a)
        if min(a, b) < 1 or max(a, b) > count:
            raise Invalid("selection")
        step = 1 if a <= b else -1
        for i in range(a - 1, b - 1 + step, step):
            if i in seen:
                raise Invalid("selection")
            seen.add(i)
            indices.append(i)
    if tool == "remove":
        indices = [i for i in range(count) if i not in seen]
    if not indices or (tool == "reorder" and len(indices) != count):
        raise Invalid("selection")
    return indices


def organize(tool, path, out, options):
    with pdf.open(path, attempt_recovery=tool == "repair") as src:
        if tool == "repair":
            src.save(out)
            with pdf.open(out, attempt_recovery=False) as check:
                if len(check.pages) != len(src.pages):
                    raise Invalid("failed")
            return
        indices = selection(options["pages"], len(src.pages), tool)
        with pdf.new() as dest:
            for index in indices:
                dest.pages.append(src.pages[index])
            dest.save(out)
