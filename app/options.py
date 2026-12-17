from typing import Any
from app.config import Invalid, limits

MAGIC = {"jpg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n", "pdf": b"%PDF-"}


def identify(prefix):
    return next((kind for kind, magic in MAGIC.items() if prefix.startswith(magic)), None)


def matches(prefix, kind):
    if kind in ("docx", "pptx", "xlsx"):
        return prefix.startswith(b"PK\x03\x04")
    if kind in ("csv", "html"):
        return (
            bool(prefix)
            and b"\x00" not in prefix
            and not identify(prefix)
            and not prefix.startswith(b"PK\x03\x04")
        )
    actual = identify(prefix)
    return actual in ("jpg", "png") if kind == "image" else actual == kind


def normalized(spec, raw, count):
    schema = spec["options"]
    if not isinstance(raw, dict) or raw.keys() - schema.keys():
        raise Invalid("options")
    result: dict[str, Any] = {}
    for key, rule in schema.items():
        if isinstance(rule, dict) and rule["type"] == "rectangles":
            boxes = raw.get(key)
            maximum = 1 if spec["editor"] == "signature" else limits["regions"]
            if not isinstance(boxes, list) or not 1 <= len(boxes) <= maximum:
                raise Invalid("regions")
            for box in boxes:
                if (
                    not isinstance(box, list)
                    or len(box) != 5
                    or any(type(n) is not int for n in box)
                ):
                    raise Invalid("regions")
                page, x, y, w, h = box
                if not (
                    1 <= page <= limits["pages"]
                    and min(x, y) >= 0
                    and min(w, h) > 0
                    and x + w <= 10000
                    and y + h <= 10000
                ):
                    raise Invalid("regions")
            result[key] = boxes
            continue
        if isinstance(rule, list):
            value = raw.get(key, rule[0])
            if type(value) is not type(rule[0]) or value not in rule:
                raise Invalid("options")
        else:
            value = raw.get(key, rule["default"])
            if rule["type"] == "number":
                if type(value) is not int or not rule["min"] <= value <= rule["max"]:
                    raise Invalid("options")
            elif (
                not isinstance(value, str)
                or len(value) > rule["max"]
                or not value.isprintable()
            ):
                raise Invalid("options")
        result[key] = value
    if "question" in result and not result["question"].strip():
        raise Invalid("question")
    if "pages" in result and not result["pages"].strip():
        raise Invalid("selection")
    if "left" in result and (
        result["left"] + result["right"] >= 100 or result["top"] + result["bottom"] >= 100
    ):
        raise Invalid("crop")
    if "width" in result and not (result["width"] or result["height"]):
        raise Invalid("dimensions")
    if "text" in result and count == 1:
        if not result["text"].strip():
            raise Invalid("text")
        try:
            result["text"].encode("cp1252")
        except UnicodeError:
            raise Invalid("text") from None
    return result
