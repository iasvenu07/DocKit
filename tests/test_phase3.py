import io
import csv
import socket
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile, ZIP_DEFLATED
import pikepdf
import pytest
from openpyxl import Workbook, load_workbook
from docx import Document
from pptx import Presentation
from reportlab.pdfgen.canvas import Canvas
from app import bridge, state
from app.workers import converter
from app.services import process, office
from app.services.packages import packages
from app.config import Invalid, limits
from tests.test_phase1 import document
from tests.test_phase2 import result, post


def save(obj):
    buf = io.BytesIO()
    obj.save(buf)
    return buf.getvalue()


def workbook():
    book = Workbook()
    book.active.title = "Sales"
    book.active.append(["ID", "Value"])
    book.active.append(["0007", 3])
    book.create_sheet("Notes").append(["Café", 12])
    return save(book)


def page_text():
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(360, 300), pageCompression=0)
    for n in range(2):
        c.drawString(20, 230, "Hello")
        c.drawString(170, 230, "World")
        c.drawString(20, 170, "Test")
        c.drawString(170, 170, str(n + 1))
        c.showPage()
    c.save()
    return buf.getvalue()


def test_csv(client):
    raw = 'id,formula,name\r\n001,=2+2,"Smith, Ann"\r\n'.encode()
    xlsx = result(client, "csv-xlsx", [raw], ext="xlsx")
    sheet = load_workbook(io.BytesIO(xlsx)).active
    assert sheet["A2"].value == "001" and sheet["B2"].data_type == "s"
    data = result(client, "xlsx-csv", [xlsx], ext="csv")
    assert list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))[1] == [
        "001",
        "'=2+2",
        "Smith, Ann",
    ]


@pytest.mark.parametrize("raw", [b"xx,\xff", b'a,"unfinished', b"\n", b"data,\x12"])
def test_bad_csv(client, raw):
    key = post(client, "csv-xlsx", [raw]).json()["id"]
    assert state.get(key)["status"] == "csv"


def test_csv_sheet(client):
    data = result(client, "xlsx-csv", [workbook()], {"sheet": 2}, "csv")
    assert data.decode("utf-8-sig").strip() == "Café,12"
    key = post(client, "xlsx-csv", [workbook()], {"sheet": 3}).json()["id"]
    assert state.get(key)["status"] == "sheet"


def test_merge_and_split(client):
    merged = result(client, "merge-xlsx", [workbook(), workbook()], ext="xlsx")
    wb = load_workbook(io.BytesIO(merged))
    assert wb.sheetnames == ["Sales", "Notes", "Sales (2)", "Notes (2)"]
    assert wb["Sales (2)"]["B2"].value == 3
    data = result(client, "split-xlsx", [merged], ext="zip")
    with ZipFile(io.BytesIO(data)) as archive:
        assert len(archive.namelist()) == 4
        for i, name in enumerate(archive.namelist()):
            sheet = load_workbook(io.BytesIO(archive.read(name)))
            assert sheet.sheetnames == [wb.sheetnames[i]]


@pytest.mark.parametrize(
    "limit,value",
    [
        ("cells", 1),
        ("columns", 1),
        ("rows", 1),
        ("sheets", 1),
        ("entries", 1),
        ("cellChars", 2),
    ],
)
def test_limits(tmp_path, monkeypatch, limit, value):
    path = tmp_path / "input"
    path.write_bytes(workbook())
    monkeypatch.setitem(limits, limit, value)
    with pytest.raises(Invalid, match="size"):
        process("xlsx-csv", [path], tmp_path / "result", {})


@pytest.mark.parametrize(
    "name,data",
    [
        ("xl/vbaProject.bin", b"x"),
        ("../outside", b"x"),
        ("xl/hyper.rels", b'<Relationship TargetMode="External" Target="remote"/>'),
        ("custom.xml", b'<!DOCTYPE x [<!ENTITY e "text">]><x>&e;</x>'),
        ("xl/embeddings/data", b"x"),
        pytest.param("bomb", b"0" * 1000000, id="inflation"),
    ],
)
def test_archive_attacks(tmp_path, name, data):
    p = tmp_path / "file"
    p.write_bytes(workbook())
    with ZipFile(p, "a", compression=ZIP_DEFLATED) as z:
        z.writestr(name, data)
    with pytest.raises(Invalid, match="archive|size"):
        packages([p], "xlsx")


def test_wrong_package(client):
    response = post(client, "docx-pdf", [workbook()])
    assert state.get(response.json()["id"])["status"] == "archive"
    assert post(client, "xlsx-csv", [document()]).status_code == 415


def test_pdf_docx(client):
    doc = Document(io.BytesIO(result(client, "pdf-docx", [page_text()], ext="docx")))
    assert "Hello" in doc.paragraphs[0].text
    scanned = Document(io.BytesIO(result(client, "pdf-docx", [document()], ext="docx")))
    assert len(scanned.inline_shapes) == 1


def test_pdf_pptx(client):
    deck = Presentation(io.BytesIO(result(client, "pdf-pptx", [page_text()], ext="pptx")))
    assert len(deck.slides) == 2
    assert deck.slides[0].shapes[0].image.size == (720, 600)


def test_pdf_xlsx(client):
    wb = load_workbook(io.BytesIO(result(client, "pdf-xlsx", [page_text()], ext="xlsx")))
    assert wb.sheetnames == ["Page 1", "Page 2"]
    assert list(wb.worksheets[1].values) == [("Hello", "World"), ("Test", "2")]
    key = post(client, "pdf-xlsx", [document()]).json()["id"]
    assert state.get(key)["status"] == "textless"


@pytest.mark.parametrize("kind", ["docx", "pptx", "xlsx", "html"])
def test_engine_contract(client, monkeypatch, kind):
    def convert(request, path, out):
        assert request == kind
        if kind == "html":
            html = path.read_text()
            assert "<h1>Title</h1>" in html
            assert "secret" not in html and "script" not in html and "src" not in html
        out.write_bytes(document())

    monkeypatch.setattr(bridge, "convert", convert)
    sources = {
        "docx": save(Document()),
        "pptx": save(Presentation()),
        "xlsx": workbook(),
        "html": b'<html><head><style>secret</style></head><h1>Title</h1><img src="secret"><script>secret</script></html>',
    }
    assert result(client, kind + "-pdf", [sources[kind]]).startswith(b"%PDF")


def test_ocr_contract(client, monkeypatch):
    calls = []

    def convert(kind, path, out):
        assert kind == "ocr" and path.read_bytes().startswith(b"\x89PNG")
        calls.append(kind)
        out.write_bytes(document())

    monkeypatch.setattr(bridge, "convert", convert)
    data = result(client, "ocr", [document(2)])
    with pikepdf.open(io.BytesIO(data)) as doc:
        assert len(doc.pages) == len(calls) == 2


def test_archival_markers(tmp_path, monkeypatch):
    path = tmp_path / "source"
    path.write_bytes(document())

    def convert(kind, src, out):
        with pikepdf.open(src) as pdf:
            with pdf.open_metadata() as meta:
                meta["pdfaid:part"] = "2"
                meta["pdfaid:conformance"] = "B"
            pdf.save(out)

    monkeypatch.setattr(bridge, "convert", convert)
    process("pdf-a", [path], tmp_path / "output", {})
    monkeypatch.setattr(bridge, "convert", lambda kind, src, out: out.write_bytes(document()))
    with pytest.raises(Invalid, match="engine"):
        process("pdf-a", [path], tmp_path / "bad", {})


def test_invalid_html(tmp_path):
    path = tmp_path / "bad"
    path.write_bytes(b"not an HTML document")
    with pytest.raises(Invalid, match="format"):
        office.sanitize(path, tmp_path / "sanitized")


def test_bridge(tmp_path, monkeypatch):
    path = tmp_path / "source"
    path.write_bytes(workbook())
    output = tmp_path / "output"

    def native(kind, folder):
        assert kind == "xlsx" and (folder / "input.xlsx").read_bytes() == path.read_bytes()
        (folder / "export/input.pdf").write_bytes(document())

    monkeypatch.setattr(converter, "run_native", native)
    left, right = socket.socketpair()
    left.settimeout(5)
    right.settimeout(5)
    with (
        left,
        right,
        left.makefile("rwb") as local,
        right.makefile("rwb") as remote,
        ThreadPoolExecutor(1) as pool,
    ):

        def serve():
            converter.serve_one(remote)
            remote.flush()

        task = pool.submit(serve)
        bridge.exchange(local, "xlsx", path, output)
        task.result()
    assert output.read_bytes().startswith(b"%PDF")


def test_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "SOCKET", tmp_path / "absent")
    with pytest.raises(Invalid, match="engine"):
        bridge.convert("ocr", tmp_path / "input", tmp_path / "out")
    with pytest.raises(ValueError):
        converter.serve_one(io.BytesIO(bridge.HEADER.pack(b"bad", 1)))
    assert "--headless" in converter.command("pptx", tmp_path)
    assert "eng" in converter.command("ocr", tmp_path)
