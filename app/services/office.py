"""Office exports, bounded page rendering and OCR assembly."""

import math
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import pikepdf
import pypdfium2 as pdfium
from docx import Document
from docx.shared import Inches
from pptx import Presentation
from pptx.util import Inches as SlideInches
from app import bridge
from app.config import Invalid, limits, MB
from app.services import excel
from app.services.pdf import bound


class LocalHTML(HTMLParser):
    tags = set(
        "p br h1 h2 h3 h4 h5 h6 table thead tbody tr th td strong em b i u pre code ul ol li div blockquote hr".split()
    )

    def __init__(self, target):
        super().__init__()
        self.target = target
        self.found = False
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self.skip += 1
        if tag in self.tags or tag in ("html", "body"):
            self.found = True
        if not self.skip and tag in self.tags:
            self.target.write("<" + tag + ">")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self.skip = max(0, self.skip - 1)
        if not self.skip and tag in self.tags:
            self.target.write("</" + tag + ">")

    def handle_data(self, data):
        if not self.skip:
            self.target.write(escape(data))


def sanitize(path, dest):
    try:
        with path.open(encoding="utf-8-sig") as src, dest.open("w", encoding="utf-8") as f:
            f.write('<html><head><meta charset="utf-8"></head><body>')
            parser = LocalHTML(f)
            total = 0
            while chunk := src.read(65536):
                total += len(chunk)
                if total > limits["textChars"]:
                    raise Invalid("size")
                if "\0" in chunk:
                    raise Invalid("format")
                parser.feed(chunk)
            parser.close()
            if not parser.found:
                raise Invalid("format")
            f.write("</body></html>")
    except (UnicodeError, AssertionError):
        raise Invalid("format") from None


def render(page, dpi, path):
    w, h = page.get_size()
    scale = dpi / 72
    if min(w, h) <= 0 or math.ceil(w * scale) * math.ceil(h * scale) > limits["pixels"]:
        raise Invalid("size")
    bitmap = page.render(scale=scale)
    try:
        with bitmap.to_pil() as image:
            image.save(path, "PNG")
    finally:
        bitmap.close()
    bound(path)
    return w, h


def text_rows(text):
    # Split at actual column gaps as well as explicit tabular whitespace.
    lines: dict[int, list[tuple[float, float, float, str]]] = {}
    for i in range(text.count_chars()):
        char = text.get_text_range(i, 1)
        if not char or not char.isprintable() or char.isspace():
            continue
        left, bottom, right, top = text.get_charbox(i)
        if not all(math.isfinite(x) for x in (left, bottom, right, top)):
            continue
        baseline = round(bottom / 4)
        key = next((k for k in (baseline, baseline - 1, baseline + 1) if k in lines), baseline)
        lines.setdefault(key, []).append((left, right, top - bottom, char))
    for key in sorted(lines, reverse=True):
        cells = [""]
        end = None
        for left, right, height, char in sorted(lines[key]):
            if end is not None:
                gap = left - end
                if gap > max(8, height * 1.2):
                    cells.append("")
                elif gap > max(1.5, height * 0.22):
                    cells[-1] += " "
            cells[-1] += char
            end = right
        yield cells


def spreadsheet(doc, out):
    if len(doc) > limits["sheets"]:
        raise Invalid("size")
    budget = [limits["cells"]]
    remaining = limits["textChars"]
    with excel.writer(out) as dest:
        for index in range(len(doc)):
            page = doc[index]
            text = page.get_textpage()
            remaining -= text.count_chars()
            if remaining < 0:
                raise Invalid("size")
            sheet = dest.add_worksheet(f"Page {index + 1}")
            sheet.set_column(0, 15, 20)
            excel.copy_rows(sheet, text_rows(text), budget)
            text.close()
            page.close()
    if budget[0] == limits["cells"]:
        raise Invalid("textless")


def export(doc, out, tool, tmp):
    word = Document() if tool == "pdf-docx" else None
    deck = Presentation() if tool == "pdf-pptx" else None
    if deck:
        deck.slide_width = SlideInches(10)
        deck.slide_height = SlideInches(7.5)
    remaining = limits["textChars"]
    binary = limits["outputMB"] * MB
    image = tmp / "page.png"
    for index in range(len(doc)):
        page = doc[index]
        if word is not None:
            if index:
                word.add_page_break()
            text = page.get_textpage()
            remaining -= text.count_chars()
            if remaining < 0:
                raise Invalid("size")
            content = re.sub(
                r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text.get_text_bounded()
            ).strip()
            text.close()
            if content:
                for line in content.splitlines():
                    word.add_paragraph(line)
                page.close()
                continue
        w, h = render(page, 144, image)
        page.close()
        binary -= image.stat().st_size
        if binary < 0:
            raise Invalid("size")
        if word is not None:
            word.add_picture(str(image), width=Inches(min(6, 8 * w / h)))
        elif deck is not None:
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            if index == 0:
                ratio = max(0.2, min(5, w / h))
                deck.slide_width = SlideInches(10 * min(1, ratio))
                deck.slide_height = SlideInches(10 * min(1, 1 / ratio))
            sw, sh = deck.slide_width, deck.slide_height
            assert sw is not None and sh is not None
            factor = min(sw / w, sh / h)
            width, height = int(w * factor), int(h * factor)
            slide.shapes.add_picture(
                str(image), (sw - width) // 2, (sh - height) // 2, width, height
            )
    if word is not None:
        word.save(str(out))
    elif deck is not None:
        deck.save(str(out))


def ocr(doc, out, tmp):
    image = tmp / "page.png"
    part = tmp / "searchable.pdf"
    remaining = limits["outputMB"] * MB
    with pikepdf.new() as dest:
        for index in range(len(doc)):
            page = doc[index]
            render(page, limits["ocrDpi"], image)
            page.close()
            bridge.convert("ocr", image, part)
            remaining -= part.stat().st_size
            if remaining < 0:
                raise Invalid("size")
            with pikepdf.open(part, attempt_recovery=False) as layer:
                if len(layer.pages) != 1:
                    raise Invalid("engine")
                dest.pages.append(layer.pages[0])
            part.unlink()
        dest.save(out)


def convert(tool, path, out):
    with TemporaryDirectory(dir=out.parent) as folder:
        tmp = Path(folder)
        if tool.endswith("-pdf") or tool == "pdf-a":
            kind = tool.split("-")[0]
            if kind == "html":
                sanitize(path, tmp / "safe.html")
                path = tmp / "safe.html"
            bridge.convert(kind, path, out)
            with pikepdf.open(out, attempt_recovery=False) as result:
                if not 0 < len(result.pages) <= limits["pages"]:
                    raise Invalid("pages")
                if tool == "pdf-a":
                    with pikepdf.open(path) as source, result.open_metadata() as meta:
                        if (
                            len(source.pages) != len(result.pages)
                            or str(meta.get("pdfaid:part")) != "2"
                            or str(meta.get("pdfaid:conformance")).upper() != "B"
                        ):
                            raise Invalid("engine")
            return
        with pdfium.PdfDocument(str(path)) as doc:
            if not 0 < len(doc) <= limits["pages"]:
                raise Invalid("pages")
            if tool == "pdf-xlsx":
                spreadsheet(doc, out)
            elif tool == "ocr":
                ocr(doc, out, tmp)
            else:
                export(doc, out, tool, tmp)
