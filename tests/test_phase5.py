import io
import json
import httpx
import pytest
import pikepdf
from fastapi.testclient import TestClient
from app import routes, state
from app.config import limits, tools, Invalid
from app.services import intelligence as intel
from app.workers import ai
from tests.test_phase1 import document
from tests.test_phase3 import page_text


def response(text):
    return {
        "status": "completed",
        "output": [
            {"type": "reasoning"},
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": text}],
            },
        ],
    }


def submit(client, tool="summarize", opt=None, source=None, consent="openai"):
    data = source or page_text()
    return client.post(
        "/api/jobs/" + tool,
        content=data,
        headers={
            "X-Sizes": json.dumps([len(data)]),
            "X-Options": json.dumps(opt or {}),
            "X-AI-Consent": consent,
        },
    )


@pytest.mark.parametrize(
    "tool,settings,answer",
    [
        ("summarize", {"detail": "Brief"}, "Overview [1]"),
        ("translate", {"language": "Hindi"}, "नमस्ते दुनिया"),
        ("ask", {"question": "Which word comes first?"}, "Hello [1]"),
    ],
)
def test_ai_flow(client, monkeypatch, tool, settings, answer, capsys):
    monkeypatch.setattr(routes, "ai_configured", True)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key-only")
    seen = []

    def reply(req):
        assert str(req.url) == ai.URL
        assert req.headers["Authorization"] == "Bearer fixture-key-only"
        payload = json.loads(req.content)
        assert payload["store"] is False and not payload["tools"]
        assert b"%PDF" not in req.content
        assert "Hello" not in payload["instructions"]
        content = json.loads(payload["input"])
        assert content["settings"] == settings
        assert [p["page"] for p in content["document_pages"]] == [1, 2]
        assert "Hello" in content["document_pages"][0]["text"]
        seen.append(True)
        return httpx.Response(200, json=response(answer))

    original = ai.generate
    monkeypatch.setattr(
        ai, "generate", lambda *args: original(*args, transport=httpx.MockTransport(reply))
    )
    with TestClient(ai.app) as gateway:

        def request(tool, pages, options):
            res = gateway.post(
                "/process", json={"tool": tool, "pages": pages, "options": options}
            )
            assert res.status_code == 200
            return res.text

        monkeypatch.setattr(intel, "request_model", request)
        r = submit(client, tool, settings)
        assert r.status_code == 202
        key = r.json()["id"]
        url = "/api/jobs/" + key
        assert client.get(url).json()["status"] == "done" and seen == [True]
        download = client.get(url + "/download")
        assert download.text.strip() == answer
        assert download.headers["content-type"].startswith("text/plain")
        assert [p.name for p in state.folder(key).iterdir()] == ["result"]
        assert "Hello" not in str(state.get(key))
        assert client.delete(url).status_code == 200 and not state.folder(key).exists()
        output = capsys.readouterr()
        assert all(
            x not in output.out + output.err
            for x in ("fixture-key-only", "Hello", "Which word", answer)
        )


def test_no_consent_or_key(client, monkeypatch):
    monkeypatch.setattr(routes, "ai_configured", False)
    assert not client.get("/api/tools").json()["aiConfigured"]
    assert submit(client, consent="").status_code == 400
    assert submit(client).status_code == 503
    monkeypatch.setattr(routes, "ai_configured", True)
    assert submit(client, consent="yes").status_code == 400
    assert submit(client, "ask", {"question": "   "}).status_code == 400
    assert submit(client, "translate", {"language": "unknown"}).status_code == 400
    assert not state.execute("SELECT * FROM jobs")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(Invalid, match="ai_unavailable"):
        ai.generate("ask", [], {})


def test_limits_before_request(client, monkeypatch):
    monkeypatch.setattr(routes, "ai_configured", True)
    monkeypatch.setattr(intel, "request_model", lambda *args: pytest.fail("unexpected request"))
    monkeypatch.setitem(tools["summarize"], "maxChars", 5)
    for source, reason in [
        (page_text(), "ai_length"),
        (document(), "textless"),
        (document(password=True), "encrypted"),
    ]:
        key = submit(client, source=source).json()["id"]
        assert state.get(key)["status"] == reason
    monkeypatch.setitem(limits, "aiSubmissions", 0)
    assert submit(client).status_code == 429


def test_partial_scan(tmp_path, monkeypatch):
    src = tmp_path / "in"
    with pikepdf.open(io.BytesIO(page_text())) as doc:
        doc.add_blank_page()
        doc.save(src)
    monkeypatch.setattr(intel, "request_model", lambda *args: "Summary")
    intel.process("summarize", src, tmp_path / "out", {})
    assert "skipped: 3." in (tmp_path / "out").read_text()


@pytest.mark.parametrize(
    "status,reason",
    [
        (401, "ai_unavailable"),
        (403, "ai_unavailable"),
        (429, "ai_busy"),
        (500, "ai_failed"),
        (302, "ai_failed"),
        (200, "ai_failed"),
    ],
)
def test_http_errors(monkeypatch, status, reason):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")

    def fail(request):
        return httpx.Response(
            status, text="Private details", headers={"Location": "https://invalid.invalid"}
        )

    with pytest.raises(Invalid, match=reason):
        ai.generate("summarize", [], {}, httpx.MockTransport(fail))


def test_timeout_and_cap(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")

    def slow(req):
        raise httpx.ReadTimeout("test")

    with pytest.raises(Invalid, match="ai_timeout"):
        ai.generate("ask", [], {}, httpx.MockTransport(slow))
    monkeypatch.setitem(limits, "aiResponseBytes", 5)
    with pytest.raises(Invalid, match="ai_incomplete"):
        ai.generate(
            "ask",
            [],
            {},
            httpx.MockTransport(lambda req: httpx.Response(200, json=response("Hi"))),
        )


def test_gateway_rejections(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(ai.app) as api:
        good = {"tool": "summarize", "options": {}, "pages": [{"page": 1, "text": "Hello"}]}
        assert api.post("/process", json=good).text == "ai_unavailable"
        for bad in [
            {},
            {"tool": "merge"},
            {"pages": []},
            {"pages": [{"page": 0, "text": "oops"}]},
            {"pages": [{"page": 1, "text": " "}]},
            {"pages": [{"page": 1, "text": "x" * 60001}]},
        ]:
            assert api.post("/process", json={**good, **bad}).status_code == 502
        assert api.post("/process", content=b"private").text == "ai_failed"
        monkeypatch.setitem(limits, "aiResponseBytes", 1)
        assert api.post("/process", json=good).text == "ai_failed"


@pytest.mark.parametrize("body", [{}, {"status": "incomplete"}, response("")])
def test_no_partial(body):
    with pytest.raises(Invalid, match="ai_incomplete"):
        ai.parse(body)


def test_refusal():
    body = response("hello")
    body["output"][1]["content"] = [{"type": "refusal", "refusal": "No"}]
    with pytest.raises(Invalid, match="ai_refused"):
        ai.parse(body)


@pytest.mark.parametrize(
    "code,text,expected",
    [
        (200, "OK", "OK"),
        (200, "", "ai_incomplete"),
        (502, "ai_busy", "ai_busy"),
        (502, "Private details", "ai_failed"),
    ],
)
def test_local_transport(monkeypatch, code, text, expected):
    transport = httpx.MockTransport(lambda req: httpx.Response(code, text=text))
    monkeypatch.setattr(httpx, "HTTPTransport", lambda **kw: transport)
    if code == 200 and text:
        assert intel.request_model("summarize", [], {}) == expected
    else:
        with pytest.raises(Invalid, match=expected):
            intel.request_model("summarize", [], {})
