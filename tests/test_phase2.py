import io
import json
import re

import pikepdf
import pypdfium2 as pdfium
import pytest
from PIL import Image
from app import routes, state
from app.config import Invalid, tools
from app.services import process
from app.services.validate import validate
from tests.test_phase1 import document, photo


def png():
    data = io.BytesIO()
    im = Image.new("RGBA", (80, 40), (0, 0, 255, 0))
    im.paste((200, 0, 20, 255), (20, 10, 60, 30))
    exif = Image.Exif()
    exif[315] = "private"
    im.save(data, "PNG", exif=exif)
    return data.getvalue()


def post(api, tool, parts, options=None):
    return api.post(
        "/api/jobs/" + tool,
        content=b"".join(parts),
        headers={
            "X-Sizes": json.dumps(list(map(len, parts))),
            "X-Options": json.dumps(options or {}),
        },
    )


def result(api, tool, parts, options=None, ext="pdf"):
    response = post(api, tool, parts, options)
    assert response.status_code == 202, response.text
    url = "/api/jobs/" + response.json()["id"]
    assert api.get(url).json()["status"] == "done"
    download = api.get(url + "/download")
    assert download.status_code == 200 and f".{ext}" in download.headers["content-disposition"]
    return download.content


@pytest.mark.parametrize(
    "tool,pages,widths",
    [
        ("remove", "2", [100, 102]),
        ("extract", "3, 1", [102, 100]),
        ("reorder", "3-1", [102, 101, 100]),
    ],
)
def test_order(client, tool, pages, widths):
    data = result(client, tool, [document(3)], {"pages": pages})
    with pikepdf.open(io.BytesIO(data)) as doc:
        assert [page.MediaBox[2] for page in doc.pages] == widths


@pytest.mark.parametrize(
    "tool,pages",
    [
        ("remove", "1-2"),
        ("extract", "3"),
        ("extract", "1,1"),
        ("reorder", "2"),
        ("extract", "1-700000000"),
        ("remove", "1--2"),
        ("remove", "0"),
    ],
)
def test_range_rejection(client, tool, pages):
    key = post(client, tool, [document(2)], {"pages": pages}).json()["id"]
    assert state.get(key)["status"] == "selection"


def test_scan(client):
    data = result(client, "scan", [photo(), png()])
    with pikepdf.open(io.BytesIO(data)) as doc:
        assert [p.MediaBox[2] for p in doc.pages] == [32, 40]


def test_repair(client):
    broken = re.sub(rb"startxref\s+\d+", b"startxref\n1", document(2))
    with pytest.raises(pikepdf.PdfError):
        pikepdf.open(io.BytesIO(broken), attempt_recovery=False)
    data = result(client, "repair", [broken])
    with pikepdf.open(io.BytesIO(data), attempt_recovery=False) as doc:
        assert len(doc.pages) == 2


def test_rotation_crop(client):
    data = result(client, "rotate", [document(2)], {"clockwise": 90})
    with pikepdf.open(io.BytesIO(data)) as doc:
        assert [p.Rotate for p in doc.pages] == [90, 90]
    cropped = result(client, "crop", [data], {"left": 10, "top": 0, "right": 0, "bottom": 0})
    with pikepdf.open(io.BytesIO(cropped)) as doc:
        assert list(doc.pages[0].cropbox) == [0, 15, 100, 150]


@pytest.mark.parametrize(
    "tool,options,logo",
    [
        ("numbers", {"start": 7, "position": "Left"}, False),
        ("watermark", {"text": "DRAFT"}, False),
        ("watermark", {"opacity": 60}, True),
    ],
)
def test_overlay(client, tmp_path, tool, options, logo):
    data = result(client, tool, [document(2)] + ([png()] if logo else []), options)
    file = tmp_path / "edited"
    file.write_bytes(data)
    validate([file], "pdf")
    with pdfium.PdfDocument(str(file)) as doc:
        for i in range(2):
            page = doc[i]
            bitmap = page.render(scale=2)
            with bitmap.to_pil() as image:
                assert image.convert("L").getextrema()[0] < 240
            if not logo:
                text = page.get_textpage().get_text_bounded()
                assert (str(i + 7) if tool == "numbers" else "DRAFT") in text
            bitmap.close()
            page.close()


def test_metadata(client):
    data = result(
        client,
        "metadata",
        [document()],
        {"title": "Résumé", "author": "भारत", "subject": "A", "keywords": "Test"},
    )
    with pikepdf.open(io.BytesIO(data)) as doc:
        assert str(doc.docinfo.Author) == "भारत"
        with doc.open_metadata() as meta:
            assert meta["dc:title"] == "Résumé"
    cleared = result(client, "metadata", [data], {})
    with pikepdf.open(io.BytesIO(cleared)) as doc:
        assert "/Author" not in doc.docinfo
        with doc.open_metadata() as meta:
            assert "dc:title" not in meta


@pytest.mark.parametrize(
    "tool,source,options,ext,size",
    [
        ("resize-image", png, {"width": 20}, "png", (20, 10)),
        ("resize-image", photo, {"width": 0, "height": 20}, "jpg", (40, 20)),
        (
            "crop-image",
            png,
            dict.fromkeys(("top", "left", "bottom", "right"), 25),
            "png",
            (40, 20),
        ),
        ("rotate-image", photo, {"clockwise": 270}, "jpg", (32, 64)),
        ("compress-image", png, {}, "png", (80, 40)),
        ("compress-image", photo, {}, "jpg", (64, 32)),
        ("strip-exif", png, {}, "png", (80, 40)),
        ("jpg-png", photo, {}, "png", (64, 32)),
        ("png-jpg", png, {}, "jpg", (80, 40)),
    ],
)
def test_image(client, tool, source, options, ext, size):
    original = source()
    data = result(client, tool, [original], options, ext)
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == size
        assert im.format == ("JPEG" if ext == "jpg" else "PNG")
        if tool == "strip-exif":
            assert not im.getexif()
        if tool == "png-jpg":
            assert min(im.getpixel((0, 0))) > 240
        if tool == "compress-image":
            assert len(data) <= len(original)


def test_invalid_options(client, monkeypatch):
    monkeypatch.setitem(routes.limits, "submissions", 20)
    for tool, options in [
        ("crop", {"left": 98, "right": 2}),
        ("resize-image", {"width": 0}),
        ("watermark", {"text": "😀"}),
        ("watermark", {"text": ""}),
        ("metadata", {"title": "a" * 201}),
        ("numbers", {"position": "<html>"}),
        ("remove", {}),
        ("rotate", {"clockwise": True}),
        ("numbers", {"start": -5}),
    ]:
        assert post(client, tool, [document()], options).status_code == 400
    assert post(client, "jpg-png", [png()]).status_code == 415
    assert post(client, "watermark", [document(), document()]).status_code == 415


def test_oversized_resize(tmp_path):
    source = tmp_path / "photo"
    source.write_bytes(photo())
    with pytest.raises(Invalid, match="size"):
        process("resize-image", [source], tmp_path / "out", {"width": 32000, "height": 32000})


def test_private_job_options(client, monkeypatch):
    from rq import Queue
    from app.workers.jobs import enqueue

    monkeypatch.setattr(routes, "enqueue", enqueue)
    key = post(client, "metadata", [document()], {"title": "Confidential Title"}).json()["id"]
    job = Queue(connection=state.cache).jobs[0]
    assert "Confidential" not in str(job.args)
    assert "Confidential" not in str(state.get(key))
    client.delete("/api/jobs/" + key)
    assert not state.folder(key).exists()


def test_registry():
    assert len(tools) == 43
    assert all(
        t["output"]
        in ("pdf", "zip", "source", "jpg", "png", "docx", "xlsx", "pptx", "csv", "txt")
        for t in tools.values()
    )


def test_strip_jpeg_orientation(client):
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = "Sensitive author"
    Image.new("RGB", (20, 10), "purple").save(buf, "JPEG", exif=exif)
    data = result(client, "strip-exif", [buf.getvalue()], ext="jpg")
    with Image.open(io.BytesIO(data)) as im:
        assert not im.getexif()
        assert im.size == (10, 20)
    assert b"Sensitive author" not in data


def test_animated_png(client):
    buf = io.BytesIO()
    Image.new("RGB", (12, 12), "red").save(
        buf, "PNG", save_all=True, append_images=[Image.new("RGB", (12, 12), "green")]
    )
    key = post(client, "png-jpg", [buf.getvalue()]).json()["id"]
    assert state.get(key)["status"] == "animated"


def test_lossless_png(client):
    buf = io.BytesIO()
    image = Image.new("I;16", (120, 100), 5099)
    image.save(buf, "PNG", compress_level=0)
    data = result(client, "compress-image", [buf.getvalue()], ext="png")
    with Image.open(io.BytesIO(data)) as im:
        assert im.getpixel((1, 1)) == 5099
    assert len(data) < len(buf.getvalue())
