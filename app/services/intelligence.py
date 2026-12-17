"""Extract bounded, page-labelled text locally. Never pass PDF bytes to the model."""

import os
import httpx
import pypdfium2 as pdfium
from app.config import Invalid, limits, tools

FAILURES = {
    "ai_unavailable",
    "ai_busy",
    "ai_timeout",
    "ai_refused",
    "ai_incomplete",
    "ai_failed",
}


def extract(path, cap):
    pages = []
    missing = []
    remaining = cap
    with pdfium.PdfDocument(str(path)) as doc:
        if not 0 < len(doc) <= limits["pages"]:
            raise Invalid("pages")
        for index in range(len(doc)):
            page = doc[index]
            text = page.get_textpage()
            try:
                if text.count_chars() > remaining:
                    raise Invalid("ai_length")
                content = text.get_text_bounded().strip().replace("\x00", "")
                remaining -= len(content)
                if remaining < 0:
                    raise Invalid("ai_length")
                if content:
                    pages.append({"page": index + 1, "text": content})
                else:
                    missing.append(index + 1)
            finally:
                text.close()
                page.close()
    if not pages:
        raise Invalid("textless")
    return pages, missing


def request_model(tool, pages, options):
    transport = httpx.HTTPTransport(uds=os.getenv("AI_SOCKET", "/ai/model.sock"), retries=0)
    try:
        with httpx.Client(
            transport=transport, timeout=limits["aiSeconds"] + 10, trust_env=False
        ) as client:
            response = client.post(
                "http://localhost/process",
                json={"tool": tool, "pages": pages, "options": options},
            )
    except httpx.TimeoutException:
        raise Invalid("ai_timeout") from None
    except httpx.HTTPError:
        raise Invalid("ai_unavailable") from None
    if response.status_code != 200:
        raise Invalid(response.text if response.text in FAILURES else "ai_failed")
    if not response.text.strip() or len(response.content) > limits["aiResponseBytes"]:
        raise Invalid("ai_incomplete")
    return response.text


def process(tool, path, out, options):
    pages, missing = extract(path, tools[tool]["maxChars"])
    if not path.is_file():
        raise Invalid("failed")
    answer = request_model(tool, pages, options)
    with out.open("x", encoding="utf-8") as f:
        if missing:
            f.write(
                "Pages without extractable text were skipped: "
                + ", ".join(map(str, missing))
                + ". Run OCR first if they contain scans.\n\n"
            )
        f.write(answer.strip() + "\n")
