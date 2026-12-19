# DocKit

Created by [Venugopal](https://github.com/iasvenu07) · [MIT License](LICENSE)

**[Installation and setup](INSTALL.md)** | [UI/UX case study](#uiux-case-study) | [Tool catalog](#available-tools) | [API](#api) | [Testing](TESTING.md)

A React and FastAPI workbench for 43 PDF, Office, image and spreadsheet tools. No user accounts, payments or premium tiers. Forty tools run locally. The three optional PDF Intelligence tools send extracted text and request settings to OpenAI with your consent. Review build for local use. Do not expose it directly to the internet.

## UI/UX case study

Follow a mobile user from searching for Merge PDF to arranging three files and downloading one document. The case study also shows how DocKit handles a password mismatch and asks for consent before sending text to OpenAI.

[View the full-resolution image](docs/design/DocKit-Design.png) · [Download the interactive HTML](docs/design/DocKit-Design.html?raw=1)

Open the downloaded HTML in a browser to switch between light and dark desktop previews. The walkthrough uses sample documents and a simulated job response.

[![DocKit desktop workspace, four mobile merge steps, password validation, AI consent and interface colors](docs/design/DocKit-Design.png)](docs/design/DocKit-Design.png)

## Run

For first launch and persistent credentials follow [the setup guide](INSTALL.md). The following is an alternative for a fresh database.

Install Docker with Compose v2. In this folder, set POSTGRES_PASSWORD to a random URL-safe value in the environment or a local .env file. For example, in PowerShell run the following.

```powershell
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
docker compose up --build --wait
```

Open http://localhost:8080 using that exact hostname. Set ORIGIN if changing the public origin. Stop with `docker compose down`. Retain the same password for an existing database volume. The job volume is temporary storage managed by cleanup. If the stack is stopped, cleanup resumes when restarted.

```mermaid
flowchart LR
 Browser -->|same origin| Nginx
 Nginx --> FastAPI
 FastAPI -->|IDs and relative random names| Redis
 Redis --> RQ
 FastAPI -->|stdin pipe for password jobs| Private[One-shot Python child]
 Private --> Jobs
 FastAPI --> Jobs[(Private job folders)]
 RQ --> Jobs
 RQ -->|page text and settings via Unix socket| Intelligence
 Intelligence -->|HTTPS| OpenAI
 RQ <-->|bounded Unix socket streams| Converter[Offline LibreOffice and Tesseract]
 FastAPI --> DB[(Job metadata)]
 RQ --> DB
 Cleanup --> Jobs
 Cleanup --> DB
```

### Enable PDF Intelligence

Set OPENAI_API_KEY in the environment of the shell running Compose. Keep it outside source control and out of logs, screenshots and shared Compose configuration dumps. In PowerShell 7, use the same shell and POSTGRES_PASSWORD as above.

```powershell
$env:OPENAI_API_KEY = Read-Host 'OpenAI API key' -MaskInput
docker compose up -d --build --wait
```

The API reports whether a key was supplied. It cannot verify credentials, quota or connectivity before a request. Without a key the three tools show setup instructions and block uploads. All users share the operator's API budget. Set provider spending controls and restrict access to trusted users. The optional OPENAI_MODEL override defaults to [gpt-5.4-mini-2026-03-17](https://developers.openai.com/api/docs/models/gpt-5.4-mini).

Press Ctrl+K or Command+K to search tools. Type part of a tool name, use the arrow keys and Enter to select, or Escape to close. Choose a PDF, review the disclosure and confirm each submission. Check answers against the source before using them. Results display as plain text and download as UTF-8 TXT.

### Check the native engines

With Compose running, use this command at the project root in PowerShell. It generates fresh fixtures inside the worker and checks six real conversions, including OCR text extraction.

```powershell
Get-Content -Raw tests/native_smoke.py | docker compose exec -T worker python -
```

The POSIX equivalent is `docker compose exec -T worker python - < tests/native_smoke.py`. The smoke test runs in CI after the stack starts. It checks PDF/A metadata and page count only. Validate with a dedicated conformance checker such as veraPDF before archival use.

### Development

Use Python 3.12 in an activated virtual environment, Node 22.22 and Redis on localhost. Use Linux or WSL for the forking worker. Run `make setup`, then run these commands in separate shells from this folder. Development defaults to SQLite jobs.db. Set DATABASE_URL to a postgresql+psycopg URL for PostgreSQL. REDIS_URL defaults to redis://localhost:6379/0. JOB_ROOT defaults to data.

```sh
uvicorn app.routes:app --no-access-log
rq worker --quiet --path .
python -m app.workers.cleanup
cd web && npm run dev
```

The local commands above cover Python-only tools. Use the full Compose stack for native conversions. Its worker connects to the converter through /bridge/convert.sock. A manually configured Linux worker may override CONVERTER_SOCKET. Do not run the converter on an unrestricted host.

The API applies ordered, idempotent SQL migrations on startup. Run `python -m app.state` separately to initialize a database. Add forward migrations as numbered, repeatable SQL statements. The runner splits on semicolons and does not support stored procedures.

## Available tools

|Category|Tool ID|Input count and format|Result and settings|
|---|---|---|---|
|PDF Security|protect|1 PDF and new password|Encrypted PDF with AES-256|
|PDF Security|unlock|1 encrypted PDF and current password|Unencrypted PDF|
|PDF Security|redact|1 PDF and up to 80 rectangles|New image-only PDF with permanently masked pixels|
|PDF Security|compare|2 PDFs, original first|Side-by-side visual report in PDF format|
|PDF Security|sign|1 PDF plus signature PNG generated by the editor|Visible signature on one selected page|
|Optimize PDF|ocr|1 PDF|Searchable PDF with English OCR on each page|
|Convert to PDF|docx-pdf|1 DOCX|Word document rendered to PDF|
|Convert to PDF|pptx-pdf|1 PPTX|Slides rendered to PDF|
|Convert to PDF and Excel tools|xlsx-pdf|1 XLSX|Workbook rendered using its print layout|
|Convert to PDF|html-pdf|1 local UTF-8 HTML|Basic text, headings, lists and tables rendered to PDF|
|Convert from PDF|pdf-docx|1 PDF|DOCX with extracted paragraphs or fallback page pictures|
|Convert from PDF|pdf-pptx|1 PDF|PPTX with one page image per slide|
|Convert from PDF and Excel tools|pdf-xlsx|1 PDF|XLSX with one worksheet per page|
|Convert from PDF|pdf-a|1 PDF|LibreOffice Draw PDF/A-2b export|
|Excel tools|csv-xlsx|1 UTF-8 CSV|XLSX with literal string cells|
|Excel tools|xlsx-csv|1 XLSX|One selected sheet to UTF-8 CSV with BOM|
|Excel tools|merge-xlsx|2–10 XLSX|One workbook with unique sheet names|
|Excel tools|split-xlsx|1 XLSX|ZIP of numbered single-sheet XLSX files|
|Organize PDF|merge|2–20 PDF|PDF in upload order|
|Organize PDF|split|1 PDF|ZIP with one PDF per page|
|Organize PDF|remove|1 PDF|PDF excluding the specified pages|
|Organize PDF|extract|1 PDF|PDF in the order specified|
|Organize PDF|reorder|1 PDF|PDF containing every page exactly once|
|Organize PDF|scan|1–30 JPG or PNG, mixed|One PDF, white background, 144 dpi|
|Optimize PDF|compress|1 PDF|Lossless rewrite, original if smaller|
|Optimize PDF|repair|1 PDF|Recovered PDF, verified by reopening without recovery|
|Convert to PDF|jpg-pdf|1–30 JPG|One PDF with one image per page|
|Convert from PDF|pdf-jpg|1 PDF|ZIP of JPGs, optional dpi and quality|
|Edit PDF|rotate|1 PDF|Rotate all pages clockwise 90, 180 or 270 degrees|
|Edit PDF|numbers|1 PDF|Bottom page numbers, start and position|
|Edit PDF|watermark|1 PDF plus optional JPG or PNG|Centered watermark, text or image and opacity|
|Edit PDF|crop|1 PDF|Adjust all visible page margins by percentage|
|Edit PDF|metadata|1 PDF|Replace title, author, subject and keywords in document info and XMP|
|Image tools|compress-image|1 JPG or PNG|Same format, adjustable JPG quality or lossless PNG optimization|
|Image tools|resize-image|1 JPG or PNG|Same format, width and height in pixels|
|Image tools|crop-image|1 JPG or PNG|Same format, trim edge percentages|
|Image tools|rotate-image|1 JPG or PNG|Same format, 90, 180 or 270 degrees clockwise|
|Image tools|jpg-png|1 JPG|PNG|
|Image tools|png-jpg|1 PNG|JPEG, white background and adjustable quality|
|Image tools|strip-exif|1 JPG or PNG|Same format, orientation applied and metadata removed|
|PDF Intelligence|summarize|1 PDF, 60,000 characters|Brief or detailed summary, TXT|
|PDF Intelligence|translate|1 PDF, 12,000 characters|Translation into one of 32 languages, TXT|
|PDF Intelligence|ask|1 PDF, 60,000 characters and a question of up to 500 characters|Single answer with requested page references, TXT|

Edit config.json and rebuild to change limits. Defaults are 50 MiB per file, 100 MiB per job, 500 aggregate pages, 32 million pixels per image or rendered page, 256 MiB decoded budget and 250 MiB output. Embedded PDF image pixels are charged in addition to stream bytes. Jobs expire 3,600 seconds from submission. The cleanup interval is 30 seconds. Processing and upload each have 180 seconds. Per IP per 60-second window, 10 submissions and 180 other requests. Polling consumes this budget.

Additional defaults in config.json include 3,000 ZIP entries per file, a maximum ratio of 250 per entry and a shared decoded budget of 256 MiB. Jobs allow 100 sheets, 100,000 rows per sheet, 1,024 columns, 1,000,000 cells, 32,767 characters per cell and 5,000,000 extracted text characters. PDF to Excel also uses the 100-sheet cap. The converter accepts up to 128 MiB per internal input, including intermediate page images. Default OCR resolution is 200 dpi.

To add a tool, add an ID, category, label, description, input kind, min/max output format and options to config.json. Choice arrays default to the first element. Text and number fields supply a label, default and maximum, with a minimum for numbers. Implement the service and dispatch it in app/services/__init__.py. Add new validators and result types as needed, then add tests. The UI generates navigation, file controls and text, number and choice fields from GET /api/tools. An icon override is optional.

## API

[OpenAPI JSON](http://localhost:8080/openapi.json) is available when running. The direct development API also exposes /docs. Each job ID grants access to the job. Treat it like a secret.

* GET /api/tools returns the catalog, limits and aiConfigured flag.
* POST /api/jobs/{tool} requires X-DocKit: 1 and X-Sizes containing a JSON array of exact byte lengths. Send application/octet-stream with files concatenated in order. X-Options accepts JSON such as `{"dpi":144,"quality":85}` for pdf-jpg. DPI choices are 144, 96, 200 and quality choices are 85, 70, 95. Successful submission returns 202 and `{"id":"<uuid-hex>"}`.
* GET /api/jobs/{id} returns ID, tool, status and Unix creation/update timestamps. Poll every 1–2 seconds until done or a terminal error. Transient states are uploading, queued and running. Errors include encrypted, format, size, pages, encoding, empty, selection, animated, crop, archive, engine, sheet, csv, textless, regions, signature and failed.
* GET /api/jobs/{id}/download streams an attachment once done. A pending result returns 409. Missing or expired jobs return 404.
* DELETE /api/jobs/{id} with X-DocKit: 1 removes the directory and metadata. It does not revoke a download already in flight.
* GET /health checks database and Redis connectivity. GET /metrics on the internal API exposes job counts by status in Prometheus text format.
* Input errors use 400, 413, 415 or 422. A missing mutation header or disallowed origin returns 403. Rate limiting returns 429. Service failures return 503.

### PDF Intelligence API

Include `X-AI-Consent: openai` on every intelligence POST alongside the ordinary binary upload headers. Missing consent returns 400 and missing server configuration returns 503. The default AI limit is four submissions per IP per 60 seconds within the overall limit. Use these X-Options examples.

* summarize accepts `{"detail":"Detailed"}` or defaults to Brief.
* translate accepts `{"language":"Hindi"}` or defaults to Spanish. See the tool registry for all choices.
* ask requires a nonblank question such as `{"question":"Which dates are mentioned?"}`. Each question is independent.

Image-only documents return textless. Run OCR first. Mixed documents include a warning listing skipped pages. The worker rejects excess text with ai_length. Extract a smaller page range and retry. Other errors include ai_unavailable, ai_busy, ai_timeout, ai_refused, ai_incomplete and ai_failed. Provider response bodies stay out of client errors.

### PDF security API

All five use the normal job endpoints. The registry supplies the editor type. For the two password operations keep X-Options empty.

* Protect and Unlock use a short-lived child process during submission. Include `X-Secret-Bytes` with the UTF-8 password length, and send the password bytes immediately followed by the PDF in a single binary body. X-Sizes counts only PDF bytes. Passwords must be nonblank, contain no NUL and fit in 127 UTF-8 bytes. The browser also checks confirmation for Protect. Successful requests return a job ID with a completed result. A wrong password returns 400 and removes the job. There is no password recovery.
* Redact accepts X-Options such as `{"regions":[[1,1000,2000,4000,800],[2,500,500,3000,1000]]}`. Each tuple is page number, left, top, width and height. Pages are one-based. All other values are integer ten-thousandths of the visible page, measured from the upper left after rotation. A width of 4000 covers 40 percent. The editor supports dragging or numeric keyboard entry. Check every page before sharing.
* Sign takes one rectangle in the same format. X-Sizes contains two lengths, for the PDF followed by a transparent PNG. The browser generates this PNG from the signature pad or typed name. Its default maximum is 1,600,000 pixels. The PDF remains otherwise editable. The mark does not authenticate a signer, verify identity or protect against changes.
* Compare accepts two PDFs and no options. It compares corresponding page indices, with a 500-page combined default limit. The report marks changed pixels in pink, flags differing dimensions and labels absent pages. It renders at 96 dpi with thumbnails bounded to 1100 × 1500 pixels. Insertions can shift all subsequent comparisons. Metadata, invisible text and subpixel differences may go undetected.

### Tool option examples

Send X-Options as JSON with non-ASCII values escaped using JSON Unicode escapes. The registry is authoritative for defaults and bounds. Tool options are held in the private job directory. The queue receives only a job ID and random input names. Keep request headers out of proxy logs.

* Excel to CSV accepts `{"sheet":2}` for the second sheet. The default is sheet 1. Other Excel tools use `{}`. Use X-Sizes for each workbook when merging.
* Page operations take `{"pages":"3,1-2"}`. Numbers begin at 1. Ascending and descending ranges are allowed. Repeated and nonexistent pages are rejected. Remove cannot delete every page.
* Rotation takes `{"clockwise":90}`. Both crops take `{"left":5,"top":0,"right":5,"bottom":0}`. Omitted edges default to 5 percent. Opposite margins must sum to less than 100.
* Numbering accepts `{"start":1,"position":"Center"}`. Other positions are Left and Right.
* Watermark accepts `{"text":"DRAFT","opacity":30}`. A second image replaces the text. Text is limited to 80 Windows-1252 characters. Use an image for other scripts.
* Metadata accepts `{"title":"Example","author":"A","subject":"B","keywords":"C"}`. Omitted or blank fields clear the corresponding values. This does not scrub the rest of the PDF.
* Resize accepts `{"width":1200,"height":0}`. Use zero on either axis to preserve proportions. Image compression and PNG to JPG accept `{"quality":80}` for JPEG output.

### Example in a POSIX shell

```sh
curl -H 'X-DocKit: 1' -H "X-Sizes: [$(wc -c < input.pdf)]" \
  -H 'Content-Type: application/octet-stream' --data-binary @input.pdf \
  http://localhost:8080/api/jobs/compress
```

## Design decisions and trade-offs

* [pikepdf](https://pypi.org/project/pikepdf/) (MPL-2.0, backed by qpdf) copies page objects and recompresses streams without rasterizing text. Merge and split preserve page content but do not promise document outlines, forms or signatures.
* [Pillow](https://pypi.org/project/pillow/) (MIT-CMU) handles JPEG decoding, orientation and encoding. [ReportLab](https://pypi.org/project/reportlab/) (BSD) places normalized images on individual pages. [pypdfium2](https://pypi.org/project/pypdfium2/) (Apache-2.0 or BSD-3-Clause) renders pages with BSD-style PDFium. Keep bundled notices for native dependencies when distributing binaries.
* RQ isolates slow work from API threads. Redis holds transient task arguments and counters. SQL stores only job metadata. A single queue and a polling client keep deployment simple. An outage that loses Redis can leave queued jobs pending until expiration.
* Raw byte framing avoids multipart spooling and sending personal filenames. The browser uses a Blob of file references. HTTP upload and download are streamed. Native parsers, output writers and the JPEG canvas may buffer document structures, decoded images or individual streams in memory.

### Third-party processing and consent

PDFium extracts page text inside the worker. Hidden or cropped text may be included and reading order can be wrong. Avoid confidential documents unless authorized to send their text. The worker passes numbered text and settings through a private socket. Only the intelligence container receives the key. It has outbound network access and no job volume, Redis or database credentials. Its HTTP client uses a fixed HTTPS endpoint, disables redirects and does not inherit proxy settings. The offline converter stays separate.

The [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create/) request uses `store: false` and no tools. [Provider data controls](https://developers.openai.com/api/docs/guides/your-data/) still apply, including possible abuse monitoring retention. Deletion cannot recall submitted text. Successful AI jobs discard local source and settings. Results and unsuccessful jobs follow the local deletion policy. Never log X-Options, which can contain the question.

Instructions treat document text as untrusted. The browser renders output as text. Embedded instructions can still bias a response. Verify page references, omissions and translations manually. There is no layout reconstruction, persistent conversation or automatic retry. The provider I/O timeout defaults to 100 seconds with a 1,000,000-byte response cap. Output budgets are 3,000 tokens for summary and questions and 20,000 for translation.

### PDF security design

* [pikepdf password security](https://pikepdf.readthedocs.io/en/latest/topics/security.html) covers PDF encryption and permission limitations. Protect uses revision 6 with an independent random owner password. Use a strong passphrase. Anyone who can open a document can potentially reproduce it. Only unlock files you have permission to modify.
* Password bytes travel through the request body and a private stdin pipe. They are excluded from filenames, job options, SQL, Redis, command arguments and application logs. The API clears its mutable byte buffer. Python, browser and OS memory copies cannot be guaranteed erased. The short-lived child exits after each job. Default settings allow two children per API process, each with a 180-second timeout and a 768 MiB address-space limit on Linux. Keep TLS, request-body logging controls and disabled proxy request buffering in place when deploying. Avoid tracing request bodies and disable core dumps and unencrypted swap on the host.
* Redact, Compare and Sign run through the normal worker. Successful security jobs discard source uploads and temporary options immediately. The output remains downloadable until deletion or expiry. Unlock outputs and comparison reports may contain sensitive cleartext. Failed queued jobs use normal cleanup.
* The editor lazy-loads [PDF.js](https://github.com/mozilla/pdf.js) (Apache-2.0) and previews local file ranges before submission. PDFium renders redaction pages at 180 dpi. The service fills marked pixels black, then rebuilds all pages with lossless RGB images and no source objects. This also removes searchability, attachments, form functionality and metadata. Manually cover every occurrence and leave a margin. Preview and output renderers can differ, especially on complex forms or fonts. Review the actual output. The tool does not discover sensitive content automatically.

### Office and OCR

* [LibreOffice](https://www.libreoffice.org/licenses/) uses MPL-2.0 with separately licensed components. Its headless filters cover DOCX, PPTX, XLSX, HTML and PDF/A without a hosted service. [Tesseract](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE) uses Apache-2.0 and provides the searchable PDF layer. The converter image pins native libraries through a dated Debian snapshot. Review and advance the snapshot regularly for security updates.
* python-docx and python-pptx (MIT) create modern Office packages. openpyxl (MIT) streams spreadsheet reads and XlsxWriter (BSD-2-Clause) writes rows in constant-memory mode. et_xmlfile (MIT) supports spreadsheet XML. lxml (BSD-3-Clause) parses package parts with entity resolution and network access disabled. Python dependencies are pinned in requirements.txt.
* PDF to Word prioritizes editable text and inserts raster images for pages without text. It does not reproduce complex layouts. PDF to PowerPoint creates images on slides. PDF to Excel groups nearby glyphs by position and splits columns at gaps. It cannot infer every table, type or missing value. Review the extracted data. Image-only PDFs need OCR first.
* XLSX exports, merges and splits use cached values. Formulas without cached results may appear blank. Formatting, charts, macros, links and workbook features are not copied. All worksheets, including hidden ones, can appear in the output. Duplicate names get numbered suffixes. CSV assumes commas and UTF-8. Import writes literal text. Export prefixes formula-like strings with an apostrophe to reduce spreadsheet injection risk.
* HTML accepts local files only. It strips attributes, scripts, styles and linked resources. LibreOffice may substitute unavailable fonts. PDF/A conversion reimports through Draw, so layout can change. OCR rasterizes every page and replaces existing text and interactive features. Accuracy depends on scan quality and language.

## Security and known limitations

Scan combines uploaded images and does not capture from a camera. Repair uses qpdf recovery and cannot recover all damaged files. Page selection rebuilds a document from page objects. PDF cropping changes the visible box only and is unsafe for concealing confidential information. Editing can invalidate signatures. Image processing may re-encode JPEGs and drop color profiles. Compression falls back to the original file if smaller, so use Strip EXIF for metadata removal. Animated PNGs are rejected.

Random UUID directories and filenames, private permissions, fixed output paths, signature checks and strict options limit upload exposure. Generic archives are rejected. Office uploads require ZIP magic and the correct content type and main part. The worker checks archive sizes, paths, XML declarations, relationships and image sizes before conversion. Password-protected packages, embedded objects, macro packages, linked resources and some uncommon media are rejected. CSV and HTML have no reliable magic bytes, so the worker also validates their decoded text and structure. The worker checks page counts, pixel dimensions, and bounded Flate expansion. It accepts unfiltered, Flate and JPEG image streams. Other PDF filters are rejected. Encrypted PDFs must go through Unlock first. These checks cannot bound every allocation made by native parsers, including parsing before validation. Compose constrains worker memory, processes and CPU. Run under an additional isolation boundary before handling public uploads. The converter uses a separate non-root container with network_mode none, no job volume or database credentials, a read-only root, temporary storage in RAM, a 1,536 MiB container memory limit and per-command process limits. The worker streams input and output through a private Unix socket. Each call gets a fresh directory and profile. The native process group has a 100-second timeout, 2,048 MiB virtual address limit and a 250 MiB file limit. RQ enforces the 180-second whole-job limit. Long scans may exceed it. A native conversion already in progress can retain its private temporary copy until completion or timeout after a user deletes the job.

The API and worker are non-root on an internal network with no public ports. The worker can reach Redis and PostgreSQL and shares job storage. Keep Redis private. Enable the optional fail-closed ClamAV hook only after providing clamdscan and a configured local daemon with access to job files. No antivirus is bundled. Output is not sanitized for active PDF content. Never open untrusted output in an unsandboxed viewer.

The reverse proxy replaces forwarded addresses. Only use trusted ingress, terminate TLS for remote access, enforce disk quotas and limit concurrent connections before deployment. Access logs are disabled. API logs contain a request ID and HTTP status. The API uses no cookies and requires a custom header and exact browser origin on mutations. Closing the tab or switching tools loses the current UI job link. Cleanup still expires it. Deleting a running job unlinks files on Linux but an existing file descriptor can remain open until the worker exits. No durable backup or recovery is provided.

## Verification

The browser tests exceed the default 10-submission window if run back-to-back. CI raises the limit to 30 only in its ephemeral test checkout. For a local Compose test, run each test file at least one minute apart or use a dedicated test configuration with submissions set to 30.

Run `make lint`, `make test`, then `cd web && npm run e2e` with the Compose stack running. See [test matrix](TESTING.md). Run `make benchmark` to measure five local service runs per operation excluding fixture creation, HTTP, queue latency and downloads. Run `make benchmark-container` with Compose running for the two-vCPU worker measurement. See TESTING.md for all five samples per tool, CPU constraints and the offline browser harness.

## Resume bullets

- Implemented 43 registry-driven tools with 136 passing Python tests and 94.21% service statement coverage.
- Verified 24 Chromium tests in 1.4 minutes, covering document workflows, keyboard navigation and automated accessibility checks.
- Measured five-run median processing times of 0.306 seconds for PDF merge, 0.484 seconds for split and 0.180 seconds for JPEG compression on two Windows logical CPUs.

## License

Copyright © 2026 Venugopal. DocKit is available under the [MIT License](LICENSE). Third-party libraries and bundled assets retain their respective licenses.

## Phase 5 file tree

```text
DocKit/
├── .github/
│   └── workflows/
│       └── ci.yml
├── app/
│   ├── services/
│   │   ├── __init__.py
│   │   ├── convert.py
│   │   ├── edit.py
│   │   ├── excel.py
│   │   ├── images.py
│   │   ├── intelligence.py
│   │   ├── office.py
│   │   ├── organize.py
│   │   ├── packages.py
│   │   ├── pdf.py
│   │   ├── security.py
│   │   └── validate.py
│   ├── workers/
│   │   ├── __init__.py
│   │   ├── ai.py
│   │   ├── cleanup.py
│   │   ├── converter.py
│   │   ├── jobs.py
│   │   └── private.py
│   ├── __init__.py
│   ├── bridge.py
│   ├── config.py
│   ├── options.py
│   ├── routes.py
│   └── state.py
├── docs/
│   └── design/
│       ├── DocKit-Design.html
│       └── DocKit-Design.png
├── migrations/
│   └── 001.sql
├── tests/
│   ├── __init__.py
│   ├── benchmark.py
│   ├── browser_server.py
│   ├── conftest.py
│   ├── native_smoke.py
│   ├── test_phase1.py
│   ├── test_phase2.py
│   ├── test_phase3.py
│   ├── test_phase4.py
│   └── test_phase5.py
├── web/
│   ├── src/
│   │   ├── Answer.tsx
│   │   ├── Placement.tsx
│   │   ├── Search.tsx
│   │   ├── main.tsx
│   │   └── style.css
│   ├── tests/
│   │   ├── flows.spec.ts
│   │   ├── phase2.spec.ts
│   │   ├── phase3.spec.ts
│   │   ├── phase4.spec.ts
│   │   └── phase5.spec.ts
│   ├── .dockerignore
│   ├── Dockerfile
│   ├── eslint.config.js
│   ├── index.html
│   ├── nginx.conf
│   ├── package-lock.json
│   ├── package.json
│   ├── playwright.config.ts
│   ├── tsconfig.json
│   └── vite.config.js
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile.api
├── Dockerfile.converter
├── Dockerfile.worker
├── INSTALL.md
├── LICENSE
├── Makefile
├── README.md
├── TESTING.md
├── config.json
├── docker-compose.yml
├── pyproject.toml
├── requirements.in
└── requirements.txt
```

