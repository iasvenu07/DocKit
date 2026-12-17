"""Run in the Compose worker via docker compose exec -T worker python - < tests/native_smoke.py."""

from tempfile import TemporaryDirectory
from pathlib import Path
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches
from reportlab.pdfgen.canvas import Canvas
import pikepdf
import pypdfium2 as pdfium
from app.services import process


def check():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        word = Document()
        word.add_paragraph("Document check")
        word.save(str(root / "docx"))
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_textbox(
            Inches(1), Inches(1), Inches(6), Inches(1)
        ).text = "Slide check"
        deck.save(str(root / "pptx"))
        book = Workbook()
        book.active.append(["Spreadsheet", 123])
        book.save(str(root / "xlsx"))
        (root / "html").write_text("<html><body><h1>Local HTML check</h1></body></html>")
        sheet = Canvas(str(root / "pdf"), pagesize=(540, 360), pageCompression=0)
        sheet.setFont("Helvetica-Bold", 44)
        sheet.drawString(70, 180, "ORANGE FRUIT")
        sheet.save()
        for tool in ["docx-pdf", "pptx-pdf", "xlsx-pdf", "html-pdf", "pdf-a", "ocr"]:
            kind = "pdf" if tool == "ocr" else tool.split("-")[0]
            result = root / (tool + ".pdf")
            process(tool, [root / kind], result, {})
            with pikepdf.open(result, attempt_recovery=False) as output:
                assert len(output.pages) == 1
            if tool == "ocr":
                with pdfium.PdfDocument(str(result)) as doc:
                    assert "ORANGE" in doc[0].get_textpage().get_text_bounded().upper()
            print(tool, "passed", flush=True)


if __name__ == "__main__":
    check()
