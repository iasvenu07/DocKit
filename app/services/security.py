"""Visible PDF edits and password operations. Coordinates follow the displayed page."""

from io import BytesIO
import math
import secrets
import zlib

import pikepdf as pdf
import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from app.config import Invalid, limits, MB
from app.services.validate import validate
from app.services.pdf import bound


def password_copy(tool, path, out, secret):
    if not secret or len(secret.encode("utf-8")) > limits["passwordBytes"] or "\x00" in secret:
        raise Invalid("password")
    if tool == "protect":
        validate([path], "pdf")
        with pdf.open(path, attempt_recovery=False) as src:
            src.save(
                out,
                encryption=pdf.Encryption(
                    owner=secrets.token_urlsafe(48), user=secret, R=6, aes=True, metadata=True
                ),
            )
    elif tool == "unlock":
        validate([path], "pdf", password=secret)
        with pdf.open(path, password=secret, attempt_recovery=False) as src:
            if not src.is_encrypted:
                raise Invalid("plain")
            src.save(out, encryption=False)
    else:
        raise Invalid("format")
    bound(out)


def render(doc, index, dpi):
    page = doc[index]
    try:
        w, h = page.get_size()
        scale = dpi / 72
        if not (0 < w <= limits["pagePoints"] and 0 < h <= limits["pagePoints"]) or math.ceil(
            w * scale
        ) * math.ceil(h * scale) > min(limits["pixels"], limits["decodedMB"] * MB // 4):
            raise Invalid("size")
        bitmap = page.render(scale=scale, draw_annots=True)
        try:
            with bitmap.to_pil() as pixels:
                return pixels.convert("RGB"), w, h
        finally:
            bitmap.close()
    finally:
        page.close()


def redact(path, out, boxes):
    # Never copy PDF objects, original images, OCR, annotations or metadata.
    budget = limits["outputMB"] * MB
    with pdfium.PdfDocument(str(path)) as src, pdf.new() as dest:
        if not 0 < len(src) <= limits["pages"] or any(b[0] > len(src) for b in boxes):
            raise Invalid("regions")
        for index in range(len(src)):
            image, w, h = render(src, index, limits["redactionDpi"])
            with image:
                draw = ImageDraw.Draw(image)
                for page, x, y, width, height in boxes:
                    if page == index + 1:
                        left = x * image.width // 10000
                        top = y * image.height // 10000
                        right = math.ceil((x + width) * image.width / 10000)
                        bottom = math.ceil((y + height) * image.height / 10000)
                        draw.rectangle((left, top, right - 1, bottom - 1), fill="black")
                data = zlib.compress(image.tobytes())
                budget -= len(data)
                if budget < 0:
                    raise Invalid("size")
                obj = dest.make_stream(
                    data,
                    Type=pdf.Name.XObject,
                    Subtype=pdf.Name.Image,
                    Filter=pdf.Name.FlateDecode,
                    Width=image.width,
                    Height=image.height,
                    ColorSpace=pdf.Name.DeviceRGB,
                    BitsPerComponent=8,
                )
                new_page = dest.add_blank_page(page_size=(w, h))
                new_page.Resources.XObject = pdf.Dictionary(PageImage=obj)
                new_page.Contents = dest.make_stream(
                    f"q {w:.6f} 0 0 {h:.6f} 0 0 cm /PageImage Do Q".encode("ascii")
                )
        dest.save(out)


def sign(paths, out, box):
    number, x, y, width, height = box
    with pdf.open(paths[0]) as doc, Image.open(paths[1], formats=["PNG"]) as stamp:
        if number > len(doc.pages):
            raise Invalid("regions")
        ink = stamp.convert("RGBA")
        if not ink.getchannel("A").getbbox():
            raise Invalid("signature")
        page = doc.pages[number - 1]
        crop = pdf.Rectangle(page.cropbox)
        w, h = float(crop.width), float(crop.height)
        if int(str(page.obj.get("/Rotate") or 0)) % 180:
            w, h = h, w
        if not (0 < w <= limits["pagePoints"] and 0 < h <= limits["pagePoints"]):
            raise Invalid("size")
        layer = BytesIO()
        canvas = Canvas(layer, pagesize=(w, h), pageCompression=0)
        canvas.drawImage(
            ImageReader(ink),
            w * x / 10000,
            h * (10000 - y - height) / 10000,
            w * width / 10000,
            h * height / 10000,
            mask="auto",
        )
        canvas.showPage()
        canvas.save()
        layer.seek(0)
        with pdf.open(layer) as overlay:
            page.add_overlay(overlay.pages[0], crop)
        doc.save(out)


def comparison_pair(a, b):
    if a is None:
        return "Added", b
    if b is None:
        return "Removed", None
    if a.size != b.size:
        return "Page dimensions changed", b
    delta = ImageChops.difference(a, b)
    bands = delta.split()
    mask = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2])
    if not mask.getbbox():
        return "No visible change", b
    mask = mask.point(lambda n: 255 if n else 0).filter(ImageFilter.MaxFilter(3))
    tinted = Image.blend(b, Image.new("RGB", b.size, "#ff385a"), 0.55)
    return "Changed", Image.composite(tinted, b, mask)


def compare(paths, out):
    report = Canvas(str(out), pagesize=(900, 650), pageCompression=0)
    budget = limits["outputMB"] * MB
    with (
        pdfium.PdfDocument(str(paths[0])) as before,
        pdfium.PdfDocument(str(paths[1])) as after,
    ):
        if len(before) + len(after) > limits["pages"]:
            raise Invalid("pages")
        for i in range(max(len(before), len(after))):
            images: list[Image.Image | None] = []
            sizes = []
            for doc in (before, after):
                if i >= len(doc):
                    images.append(None)
                    continue
                image, w, h = render(doc, i, limits["compareDpi"])
                sizes.append((w, h))
                image.thumbnail((limits["compareWidth"], limits["compareHeight"]))
                images.append(image)
            status, marked = comparison_pair(*images)
            if len(sizes) == 2 and sizes[0] != sizes[1]:
                status = "Page dimensions changed"
            report.setFillColorRGB(0.1, 0.14, 0.23)
            report.setFont("Helvetica-Bold", 18)
            report.drawString(20, 617, f"Page {i + 1}   /   {status}")
            report.setFont("Helvetica", 11)
            report.drawRightString(880, 618, "Pink marks visible differences on the revision")
            for x, label, image in [(20, "ORIGINAL", images[0]), (460, "REVISION", marked)]:
                report.drawString(x, 588, label)
                report.rect(x, 18, 420, 560)
                if image is None:
                    report.drawCentredString(x + 210, 300, "Page absent")
                else:
                    if image.mode != "RGB":
                        raise Invalid("format")
                    buf = BytesIO()
                    image.save(buf, "PNG")
                    budget -= buf.tell()
                    if budget < 0:
                        raise Invalid("size")
                    report.drawImage(
                        ImageReader(buf), x + 4, 22, 412, 552, preserveAspectRatio=True
                    )
            report.showPage()
            for img in images:
                if img:
                    img.close()
    report.save()


def process(tool, paths, out, opt):
    if tool == "redact":
        redact(paths[0], out, opt["regions"])
    elif tool == "sign":
        sign(paths, out, opt["regions"][0])
    else:
        compare(paths, out)
