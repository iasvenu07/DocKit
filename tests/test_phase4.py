import io
import json

import pikepdf as pdf
import pypdfium2 as pdfium
import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from app import state, routes
from app.config import Invalid, limits
from app.services import security
from tests.test_phase1 import document, photo
from tests.test_phase2 import post, result


def private(client, tool, data, secret):
    return client.post(
        "/api/jobs/" + tool,
        content=secret + data,
        headers={"X-Sizes": json.dumps([len(data)]), "X-Secret-Bytes": str(len(secret))},
    )


def sample():
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(200, 200), pageCompression=0)
    c.setTitle("CLASSIFIED")
    c.drawString(10, 160, "PRIVATE LINE")
    c.drawString(10, 40, "VISIBLE")
    c.showPage()
    c.drawString(10, 40, "PAGE TWO")
    c.save()
    buf.seek(0)
    with pdf.open(buf) as src:
        src.attachments["hidden.txt"] = b"CONFIDENTIAL"
        out = io.BytesIO()
        src.save(out)
        return out.getvalue()


def picture(data, index=0):
    with pdfium.PdfDocument(io.BytesIO(data)) as doc:
        return security.render(doc, index, 72)[0]


def test_password_round_trip(client, monkeypatch, capsys):
    def no_queue(*args):
        pytest.fail("Password jobs must never enter RQ")

    monkeypatch.setattr(routes, "enqueue", no_queue)
    secret = "PrivateCafé#417".encode()
    source = sample()
    r = private(client, "protect", source, secret)
    assert r.status_code == 202, r.text
    key = r.json()["id"]
    url = "/api/jobs/" + key
    assert client.get(url).json()["status"] == "done"
    assert not (state.folder(key) / "options").exists()
    files = list(state.folder(key).iterdir())
    assert files == [state.folder(key) / "result"] and all(
        secret not in f.read_bytes() for f in files
    )
    encrypted = client.get(url + "/download").content
    with pytest.raises(pdf.PasswordError):
        pdf.open(io.BytesIO(encrypted))
    with pdf.open(io.BytesIO(encrypted), password=secret.decode()) as doc:
        assert doc.is_encrypted and doc.encryption.R == 6 and doc.encryption.bits == 256
        assert len(doc.pages) == 2
    bad = private(client, "unlock", encrypted, b"incorrect-pass")
    assert bad.status_code == 400 and "Incorrect" in bad.text
    assert len(state.execute("SELECT * FROM jobs")) == 1
    r = private(client, "unlock", encrypted, secret)
    assert r.status_code == 202, r.text
    assert [p.name for p in state.folder(r.json()["id"]).iterdir()] == ["result"]
    restored = client.get("/api/jobs/" + r.json()["id"] + "/download").content
    with pdf.open(io.BytesIO(restored)) as doc:
        assert not doc.is_encrypted and len(doc.pages) == 2
        assert str(doc.docinfo.Title) == "CLASSIFIED"
    captured = capsys.readouterr()
    assert "PrivateCaf" not in captured.out + captured.err + str(
        state.execute("SELECT * FROM jobs")
    )
    assert "incorrect-pass" not in captured.out + captured.err
    client.delete(url)
    assert not state.folder(key).exists()


@pytest.mark.parametrize("secret", [b"", b"abc\0", b"\xff", b"\t", b"a" * 128])
def test_bad_secret(client, secret):
    assert private(client, "protect", document(), secret).status_code == 400
    assert not state.execute("SELECT * FROM jobs")


def test_wrong_transport(client):
    assert post(client, "protect", [document()], {"password": "test"}).status_code == 400
    assert private(client, "compress", document(), b"bad").status_code == 400
    assert private(client, "protect", photo(), b"key").status_code == 415


def test_password_status(tmp_path):
    src = tmp_path / "src"
    out = tmp_path / "out"
    src.write_bytes(document())
    with pytest.raises(Invalid, match="plain"):
        security.password_copy("unlock", src, out, "pw")
    with pytest.raises(Invalid, match="password"):
        security.password_copy("protect", src, out, "")
    src.write_bytes(document(password=True))
    with pytest.raises(Invalid, match="encrypted"):
        security.password_copy("protect", src, out, "pw")


def test_redact(client):
    raw = sample()
    data = result(
        client, "redact", [raw], {"regions": [[1, 0, 0, 8000, 3500], [2, 0, 6500, 9000, 3000]]}
    )
    with pdf.open(io.BytesIO(data)) as doc:
        assert len(doc.pages) == 2
        assert not doc.attachments and not doc.docinfo
        assert "/Metadata" not in doc.Root
        for page in doc.pages:
            assert "/Annots" not in page
            assert "/Font" not in page.Resources
            assert len(page.images) == 1
        for obj in doc.objects:
            if isinstance(obj, pdf.Stream):
                assert b"PRIVATE LINE" not in obj.read_bytes()
    assert b"CLASSIFIED" not in data
    im = picture(data)
    assert im.crop((1, 1, 155, 68)).convert("L").getextrema() == (0, 0)
    assert im.crop((1, 120, 180, 185)).convert("L").getextrema()[0] < 100
    assert picture(data, 1).getpixel((40, 160)) == (0, 0, 0)


@pytest.mark.parametrize(
    "regions",
    [
        [],
        [[0, 0, 0, 100, 100]],
        [[1, -1, 2, 3, 4]],
        [[1, 9000, 0, 1500, 400]],
        [[True, 1, 1, 1, 1]],
        [[1, 0, 1, 0, 1]],
        [[1, 2, 3, 4]],
        [[1, 0, 0, 10, 10]] * 81,
    ],
)
def test_invalid_regions(client, regions):
    assert post(client, "redact", [document()], {"regions": regions}).status_code == 400


def stamp(color="blue"):
    buf = io.BytesIO()
    Image.new("RGBA", (100, 20), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_sign(client, rotation):
    buf = io.BytesIO()
    with pdf.new() as doc:
        doc.add_blank_page(page_size=(100, 100))
        page = doc.add_blank_page(page_size=(300, 180))
        page.cropbox = pdf.Array([10, 10, 290, 170])
        page.rotate(rotation, relative=False)
        doc.save(buf)
    data = result(
        client, "sign", [buf.getvalue(), stamp()], {"regions": [[2, 2000, 1000, 4000, 2000]]}
    )
    assert picture(data).convert("L").getextrema() == (255, 255)
    img = picture(data, 1)
    assert img.getpixel((int(img.width * 0.4), int(img.height * 0.2))) == (0, 0, 255)
    assert img.getpixel((int(img.width * 0.8), int(img.height * 0.8))) == (255, 255, 255)


def test_sign_failures(client):
    boxes = {"regions": [[1, 0, 0, 5000, 5000]]}
    assert post(client, "sign", [document()], boxes).status_code == 400
    assert post(client, "sign", [document(), photo()], boxes).status_code == 415
    key = post(client, "sign", [document(), stamp((1, 2, 3, 0))], boxes).json()["id"]
    assert state.get(key)["status"] == "signature"
    key = post(client, "redact", [document()], {"regions": [[2, 1, 1, 1, 1]]}).json()["id"]
    assert state.get(key)["status"] == "regions"


def test_compare(client):
    sources = [sample(), sample()]
    data = result(client, "compare", sources)
    with pdfium.PdfDocument(io.BytesIO(data)) as doc:
        assert "No visible change" in doc[0].get_textpage().get_text_bounded()
    buf = io.BytesIO()
    with pdf.new() as doc:
        doc.add_blank_page(page_size=(200, 200))
        doc.save(buf)
    for pair, status in (
        ([buf.getvalue(), sources[0]], "Added"),
        ([sources[0], buf.getvalue()], "Removed"),
    ):
        data = result(client, "compare", pair)
        with pdfium.PdfDocument(io.BytesIO(data)) as doc:
            assert len(doc) == 2
            assert "Changed" in doc[0].get_textpage().get_text_bounded()
            assert status in doc[1].get_textpage().get_text_bounded()


def test_bounds(tmp_path, monkeypatch):
    a = tmp_path / "a"
    a.write_bytes(document())
    with pytest.raises(Invalid, match="regions"):
        security.sign([a, io.BytesIO(stamp())], tmp_path / "out", [2, 10, 10, 30, 20])
    monkeypatch.setitem(limits, "pixels", 1)
    with pytest.raises(Invalid, match="size"):
        security.redact(a, tmp_path / "out", [[1, 10, 10, 30, 20]])


def test_security_cleanup(client):
    r = post(client, "sign", [document(), stamp()], {"regions": [[1, 1000, 1000, 5000, 1000]]})
    key = r.json()["id"]
    assert state.get(key)["status"] == "done"
    assert [f.name for f in state.folder(key).iterdir()] == ["result"]


def test_compare_dimensions(client):
    data = result(client, "compare", [document(), sample()])
    with pdfium.PdfDocument(io.BytesIO(data)) as doc:
        assert "Page dimensions changed" in doc[0].get_textpage().get_text_bounded()


def test_private_limits(client, monkeypatch):
    def failed(tool, path, secret):
        assert secret == bytearray(b"test")
        assert path.read_bytes().startswith(b"%PDF")
        assert not (path.parent / "options").exists()
        return "timeout"

    monkeypatch.setattr(routes, "private_job", failed)
    response = private(client, "protect", document(), b"test")
    assert response.status_code == 400 and "timed out" in response.text
    assert not state.execute("SELECT * FROM jobs")
