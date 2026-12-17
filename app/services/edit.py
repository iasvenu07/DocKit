from io import BytesIO
import math
import pikepdf as pdf
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from app.config import Invalid
from app.services.images import oriented


def metadata(doc, options):
    fields = {
        "title": "dc:title",
        "author": "dc:creator",
        "subject": "dc:description",
        "keywords": "pdf:Keywords",
    }
    with doc.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as meta:
        for name, xmp in fields.items():
            value = options[name]
            key = "/" + name.title()
            if value:
                doc.docinfo[key] = value
                meta[xmp] = [value] if name == "author" else value
            else:
                if key in doc.docinfo:
                    del doc.docinfo[key]
                if xmp in meta:
                    del meta[xmp]


def draw(canvas, w, h, index, opt, logo):
    if "start" in opt:
        text = str(index + opt["start"])
        size = min(12, h / 14, w / (len(text) + 2))
        canvas.setFont("Helvetica", size)
        pos = {"Left": 0.1, "Center": 0.5, "Right": 0.9}[opt["position"]]
        x = max(size * len(text) / 2, min(w - size * len(text) / 2, w * pos))
        canvas.drawCentredString(x, h * 0.04, text)
        return
    canvas.setFillAlpha(opt["opacity"] / 100)
    canvas.translate(w / 2, h / 2)
    if logo:
        width, height = logo.getSize()
        factor = min(w * 0.55 / width, h * 0.55 / height)
        width, height = width * factor, height * factor
        canvas.drawImage(logo, -width / 2, -height / 2, width, height, mask="auto")
    else:
        text = opt["text"]
        size = min(h / 6, w * 0.75 / canvas.stringWidth(text, "Helvetica-Bold", 1))
        canvas.setFont("Helvetica-Bold", size)
        canvas.rotate(25)
        canvas.drawCentredString(0, -size * 0.32, text)


def edit(tool, paths, out, opt):
    logo = None
    if len(paths) == 2:
        with Image.open(paths[1]) as source:
            logo = ImageReader(oriented(source))
    with pdf.open(paths[0]) as doc:
        if tool == "metadata":
            metadata(doc, opt)
        else:
            overlays = {}
            for index, page in enumerate(doc.pages):
                if tool == "rotate":
                    page.rotate(opt["clockwise"], relative=True)
                    continue
                x, y, right, top = (float(page.cropbox[i]) for i in range(4))
                w, h = right - x, top - y
                if not (math.isfinite(w) and math.isfinite(h) and min(w, h) > 0):
                    raise Invalid("crop")
                rotation = int(str(page.obj.get("/Rotate") or 0)) % 360
                if tool == "crop":
                    edges = [opt[k] / 100 for k in ("left", "top", "right", "bottom")]
                    shift = rotation // 90
                    left, upper, r, bottom = edges[shift:] + edges[:shift]
                    page.cropbox = pdf.Array(
                        [x + w * left, y + h * bottom, right - w * r, top - h * upper]
                    )
                    continue
                if rotation in (90, 270):
                    w, h = h, w
                key = (w, h, index if tool == "numbers" else 0)
                if key not in overlays:
                    data = BytesIO()
                    canvas = Canvas(data, pagesize=(w, h), pageCompression=0)
                    draw(canvas, w, h, index, opt, logo)
                    canvas.showPage()
                    canvas.save()
                    data.seek(0)
                    with pdf.open(data) as layer:
                        overlays[key] = doc.copy_foreign(layer.pages[0].as_form_xobject())
                page.add_overlay(overlays[key], pdf.Rectangle(page.cropbox))
        doc.save(out)
