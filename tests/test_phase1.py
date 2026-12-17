import io
import json
import time
import zlib
from zipfile import ZipFile

import pikepdf
import pytest
from PIL import Image

from app import routes, state
from app.config import Invalid, limits, MB
from app.services import process
from app.services.validate import validate
from app.workers import jobs


def document(n=1, password=False):
    buf = io.BytesIO()
    with pikepdf.new() as pdf:
        for i in range(n):
            pdf.add_blank_page(page_size=(100 + i, 150))
        pdf.save(
            buf,
            encryption=pikepdf.Encryption(owner="owner", user="test") if password else False,
        )
    return buf.getvalue()


def photo():
    buf = io.BytesIO()
    Image.new("RGB", (64, 32), "orange").save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def paths(tmp_path):
    a, b, j, out = [tmp_path / name for name in ["wrong.exe", "b", "photo.txt", "out"]]
    a.write_bytes(document(2))
    b.write_bytes(document())
    j.write_bytes(photo())
    return a, b, j, out


def test_merge(paths):
    a, b, _, out = paths
    process("merge", [a, b], out, {})
    with pikepdf.open(out) as result:
        assert [p.MediaBox[2] for p in result.pages] == [100, 101, 100]


def test_split(paths):
    a, _, _, out = paths
    process("split", [a], out, {})
    with ZipFile(out) as z:
        assert len(z.namelist()) == 2
        for name in z.namelist():
            with pikepdf.open(io.BytesIO(z.read(name))) as page:
                assert len(page.pages) == 1


def test_compress(paths):
    _, b, _, out = paths
    process("compress", [b], out, {})
    assert out.stat().st_size <= b.stat().st_size
    with pikepdf.open(out) as result:
        assert len(result.pages) == 1


def test_jpg_pdf(paths):
    _, _, j, out = paths
    process("jpg-pdf", [j, j], out, {})
    validate([out], "pdf")
    with pikepdf.open(out) as result:
        assert len(result.pages) == 2


def test_pdf_jpg(paths):
    a, _, _, out = paths
    process("pdf-jpg", [a], out, {"dpi": 144})
    with ZipFile(out) as z:
        assert len(z.namelist()) == 2
        with Image.open(io.BytesIO(z.read("page-0001.jpg"))) as im:
            assert im.size == (200, 300) and im.format == "JPEG"


@pytest.mark.parametrize(
    "data,reason",
    [
        (document(0), "empty"),
        (document(1, True), "encrypted"),
        (b"", "format"),
        (photo(), "format"),
    ],
)
def test_invalid(paths, data, reason):
    a, *_ = paths
    a.write_bytes(data)
    with pytest.raises(Invalid, match=reason):
        validate([a], "pdf")


def test_page_limit(paths):
    a, b, *_ = paths
    a.write_bytes(document(500))
    validate([a], "pdf")
    with pytest.raises(Invalid, match="pages"):
        validate([a, b], "pdf")


def test_pixel_limit(paths):
    _, _, j, _ = paths
    data = bytearray(photo())
    start = data.index(b"\xff\xc0") + 5
    data[start : start + 4] = b"\x17\x70" * 2
    j.write_bytes(data)
    with pytest.raises(Invalid, match="size"):
        validate([j], "jpg")


def test_inflation(paths, monkeypatch):
    a, *_ = paths
    monkeypatch.setitem(limits, "decodedMB", 1)
    with pikepdf.new() as doc:
        page = doc.add_blank_page()
        page.Contents = doc.make_stream(
            zlib.compress(b" " * 2 * MB), Filter=pikepdf.Name.FlateDecode
        )
        doc.save(a)
    with pytest.raises(Invalid, match="size"):
        validate([a], "pdf")


def send(client, data, **headers):
    return client.post(
        "/api/jobs/compress",
        content=data,
        headers={"X-Sizes": json.dumps([len(data)]), **headers},
    )


def test_api(client):
    key = send(client, document()).json()["id"]
    url = "/api/jobs/" + key
    assert client.get(url).json()["status"] == "done"
    result = client.get(url + "/download")
    assert result.content.startswith(b"%PDF")
    assert result.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in result.headers["content-disposition"]
    assert client.get("/health").status_code == 200
    assert "done" in client.get("/metrics").text
    assert client.delete(url).status_code == 200
    assert not state.folder(key).exists()
    assert client.get(url).status_code == 404


def test_expire(client):
    key = send(client, document()).json()["id"]
    state.execute("UPDATE jobs SET created=:old", old=int(time.time()) - limits["ttl"])
    assert client.get("/api/jobs/" + key).status_code == 404
    state.cleanup()
    assert not state.folder(key).exists()


def test_invalid_api(client):
    assert send(client, b"").status_code == 400
    assert send(client, b"not PDF").status_code == 415
    assert send(client, b"%PDF-", **{"X-Sizes": "[999999999]"}).status_code == 413
    assert send(client, b"%PDF-x", **{"X-Sizes": "[5]"}).status_code == 413
    assert send(client, b"%PDF-", **{"X-Sizes": "[100]"}).status_code == 400
    assert send(client, document(), origin="https://other.invalid").status_code == 403
    assert send(client, document(), **{"X-Options": '{"path":"../"}'}).status_code == 400
    assert client.get("/api/jobs/..%2Fprivate/download").status_code == 404


def test_zip_bomb(client):
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=8) as z:
        z.writestr("../../attack", b"A" * 4 * MB)
    assert send(client, buf.getvalue()).status_code == 415


def test_corrupt(client):
    key = send(client, b"%PDF-broken").json()["id"]
    assert state.get(key)["status"] == "failed"
    assert client.get("/api/jobs/" + key + "/download").status_code == 409


def test_rate(client, monkeypatch):
    monkeypatch.setitem(limits, "submissions", 0)
    assert send(client, b"x").status_code == 429


def test_queue(client, monkeypatch):
    from rq import Queue

    monkeypatch.setattr(routes, "enqueue", jobs.enqueue)
    key = send(client, document()).json()["id"]
    queue = Queue(connection=state.cache)
    assert queue.count == 1 and state.get(key)["status"] == "queued"
    job = queue.jobs[0]
    assert job.args[0] == key
    state.delete(key)
    jobs.run(*job.args)
    assert not state.folder(key).exists()


def test_compressed_content(paths):
    a, _, _, out = paths
    with pikepdf.new() as doc:
        page = doc.add_blank_page()
        page.Contents = doc.make_stream(b"q 1 0 0 1 0 0 cm Q\n" * 1000)
        doc.save(a)
    process("compress", [a], out, {})
    validate([out], "pdf")
    with pikepdf.open(out) as result:
        assert result.pages[0].Contents.read_bytes().count(b"cm") == 1000


def test_unsupported_filter(paths):
    a, *_ = paths
    with pikepdf.new() as doc:
        page = doc.add_blank_page()
        page.Contents = doc.make_stream(b"00>", Filter=pikepdf.Name.ASCIIHexDecode)
        doc.save(a, compress_streams=False, stream_decode_level=pikepdf.StreamDecodeLevel.none)
    with pytest.raises(Invalid, match="encoding"):
        validate([a], "pdf")


def test_worker_roundtrip(client, monkeypatch):
    from rq import Queue, SimpleWorker

    monkeypatch.setattr(routes, "enqueue", jobs.enqueue)
    key = send(client, document()).json()["id"]
    queue = Queue(connection=state.cache)
    worker = SimpleWorker([queue], connection=state.cache)
    worker.work(burst=True, logging_level="WARNING")
    assert state.get(key)["status"] == "done"
    assert client.get("/api/jobs/" + key + "/download").content.startswith(b"%PDF-")
