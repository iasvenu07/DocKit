import math
from zipfile import ZipFile
import pypdfium2 as pdfium
from PIL import Image
from app.services.images import oriented, flatten
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from app.config import Invalid, limits
from app.services.pdf import bound


def jpg_pdf(paths, out):
    canvas = Canvas(str(out), pageCompression=0)
    for path in paths:
        with Image.open(path) as im:
            image = flatten(oriented(im))
            size = tuple(x * 0.5 for x in image.size)
            canvas.setPageSize(size)
            canvas.drawImage(ImageReader(image), 0, 0, *size)
            canvas.showPage()
            image.close()
    canvas.save()


def pdf_jpg(path, out, dpi=144, quality=85):
    scale = dpi / 72
    with pdfium.PdfDocument(str(path)) as doc, ZipFile(out, "w") as archive:
        if len(doc) > limits["pages"]:
            raise Invalid("pages")
        for i in range(len(doc)):
            page = doc[i]
            width, height = page.get_size()
            if (
                min(width, height) <= 0
                or math.ceil(width * scale) * math.ceil(height * scale) > limits["pixels"]
            ):
                raise Invalid("size")
            bitmap = page.render(scale=scale)
            with bitmap.to_pil() as image, archive.open(f"page-{i + 1:04}.jpg", "w") as target:
                image.convert("RGB").save(target, "JPEG", quality=quality)
            bitmap.close()
            page.close()
            bound(out)
