# Phase 5 verification

## Coverage by tool

| Tool | pytest service checks | API and queue | Playwright in Chromium |
|---|---|---|---|
| Merge PDF | Page count and order, valid content with misleading extension | Shared pipeline via browser | Two uploads, PDF download, count, deletion |
| Split PDF | ZIP entries open as one-page PDFs | Shared pipeline via browser | Upload, ZIP download, deletion |
| Compress PDF | Size fallback, readability, preserved compressed content | Job lifecycle, rejection cases, expiry, rate limiting, RQ enqueue and SimpleWorker | Upload, PDF download, page count, deletion |
| JPG to PDF | Multiple photos, valid output, oversized dimensions | Shared pipeline via browser | Generated JPEG, PDF download, count, deletion |
| PDF to JPG | ZIP entries, JPEG format and dimensions | Shared pipeline via browser | Upload, ZIP download, deletion |
| Remove pages | Remaining order, invalid ranges and empty result | Real API, inline worker | — |
| Extract pages | Requested order, invalid and repeated selections | Real API, inline worker | — |
| Reorder pages | Descending ranges and complete permutation | Real API, inline worker | Reversed page widths |
| Scan to PDF | Mixed JPEG and PNG page sizes | Real API, inline worker | Two PNG inputs |
| Repair PDF | Corrupt cross-reference pointer, strict reopen | Real API, inline worker | — |
| Rotate PDF | Rotation of every page | Real API, inline worker | — |
| Page numbers | Rendered pixels and extracted sequence | Real API, inline worker | — |
| Watermark | Text and transparent image, invalid text, rendered pixels | Real API, inline worker | Optional second image |
| Crop PDF | Rotated edge, invalid margins | Real API, inline worker | — |
| Metadata | Unicode document info and XMP, clearing | API and private RQ arguments | Unicode title |
| Compress image | JPEG and PNG size checks, 16-bit PNG sample preservation | Real API, inline worker | — |
| Resize image | Both auto axes, oversized output | Real API, inline worker | Mobile width and download |
| Crop image | Four margins and output dimensions | Real API, inline worker | — |
| Rotate image | 270-degree output size | Real API, inline worker | — |
| JPG to PNG | Encoding, dimensions, wrong type | Real API, inline worker | — |
| PNG to JPG | White transparency matte, animated rejection | Real API, inline worker | — |
| Strip EXIF | PNG and JPEG metadata, orientation | Real API, inline worker | — |
| Word to PDF | DOCX package checks and converter request | API with simulated output, native CI smoke | — |
| PowerPoint to PDF | PPTX package check including printer settings | API with simulated output, native CI smoke | — |
| Excel to PDF | XLSX validation and socket transport | API with simulated output, native CI smoke | — |
| HTML to PDF | Basic formatting, stripped scripts and remote resources | API with simulated output, native CI smoke | — |
| PDF to PDF/A | Page count, acceptance and rejection of identification markers | Service with simulated output, native CI smoke | — |
| OCR | Per-page PNG rendering and searchable-layer assembly | API with simulated engine, real text check in CI | — |
| PDF to Word | Parsed editable text and image fallback | API | DOCX download and package content |
| PDF to PowerPoint | Slide count and picture dimensions | API | PPTX download and package content |
| PDF to Excel | Worksheet count, rows, columns, textless failure | API | XLSX download and package content |
| CSV to Excel | Formula-like cells, leading zeros, quoted delimiters, invalid bytes | API | XLSX download and package content |
| Excel to CSV | Selected sheet, Unicode, injection protection, invalid index | API | — |
| Merge workbooks | Duplicate names, cell values and order | API | — |
| Split sheets | ZIP count and individual XLSX files reopened | API | — |
| Protect PDF | Password required, revision 6, 256-bit key, preserved pages | Real private subprocess, no RQ, no saved secret, cleanup and timeout paths | Confirmation mismatch and encrypted download |
| Unlock PDF | Correct and wrong password, plain PDF, Unicode and round trip | Real private subprocess, wrong password cleanup and retry | Wrong password, retry, reopened PDF |
| Redact PDF | Two-page pixel inspection, retained visible content, no original fonts, metadata, annotations or attachment | Region bounds, missing page, pixel budget | Drag and keyboard placement across two pages |
| Compare PDFs | Unchanged, changed, added, removed and resized page labels | Two-file report download | Report dimensions and page count |
| Sign PDF | Stamp coordinates on cropped pages rotated by 0, 90, 180 and 270 degrees | Invalid PNG, transparent stamp and source deletion | Typed and drawn signatures on page 2 |
| Summarize PDF | Page order, mixed scans, extraction limits and short summary | Consent, configured key, simulated responses, input cleanup | Consent, safe text rendering, TXT download and deletion |
| Translate PDF | Hindi option, Unicode result, invalid language | Validated settings and simulated provider | Hindi selection, consent, TXT and deletion |
| Ask a PDF | Question validation and citation fixture | Question forwarding and simulated provider | Missing configuration, question, consent, TXT and deletion |

Phase 3 security tests check package traversal, external relationships, XML document types, macro and embedded parts, high inflation ratios, mismatched Office formats and configurable sheet, row, column, entry, cell and string limits. The bridge test exchanges real bytes over a socket pair with the command runner replaced. Native CI smoke entries identify configured checks. They have not been run on this host. No independent PDF/A compliance check has been performed.

Shared checks cover empty, one-page, 500-page, combined over-limit, corrupted and encrypted PDFs, zero bytes, unsupported content and filters, excessive Flate expansion, a ZIP bomb, path traversal, mismatched body lengths, disallowed origins and oversized declarations. The ZIP test checks rejection before archive expansion. The local API tests substitute fakeredis. One test executes a real RQ SimpleWorker against that substitute. The other local processing flows run the service in process.

## Recorded results

Windows, Python 3.12.16, Node 24.24.0. The final browser run served the Vite production bundle using FastAPI StaticFiles with the development test harness. Docker, Nginx, Linux process isolation, live Redis, PostgreSQL, LibreOffice, Tesseract and GitHub Actions were not exercised locally.

* pytest passed 136 tests in 22.90 seconds. Two warnings concerned Starlette's HTTPX test integration and the deliberate test of a password supplied to an unencrypted PDF.
* Playwright passed 24 tests in 1.4 minutes with the Nginx content security policy and nosniff response header applied to the local harness. The test harness allows 30 submissions per minute.
* Ruff, mypy with a Linux target, ESLint, TypeScript and the Vite build passed.

| Service module | Executable statements | Missed | Statement coverage |
|---|---:|---:|---:|
| Dispatch | 46 | 2 | 96% |
| Convert | 36 | 2 | 94% |
| Edit | 80 | 2 | 98% |
| Excel | 97 | 1 | 99% |
| Images | 43 | 1 | 98% |
| Intelligence | 53 | 7 | 87% |
| Office | 204 | 14 | 93% |
| Organize | 38 | 1 | 97% |
| Package validation | 80 | 6 | 92% |
| PDF | 29 | 1 | 97% |
| Security | 153 | 10 | 93% |
| Validation | 73 | 7 | 90% |
| Total | 932 | 54 | 94.21% |

## Intelligence, accessibility and security review

A simulated HTTP transport verified the page-labelled request, settings, authorization header, disabled storage flag and empty tools list. Tests cover missing consent, unavailable credentials, unsupported data, timeout, refusal, excess response size, incomplete responses and provider failures. No live OpenAI requests were made. Quality, translation fidelity, actual API availability and provider latency remain unmeasured.

The Chromium harness replaces only the model call for intelligence processing and uses SQLite, fakeredis and inline jobs. A literal script string remained inert and matched the downloaded text. The keyboard test opened search, chose a result and reached the configuration notice. Axe found no violations under the WCAG 2.0 and 2.1 A and AA tags on desktop Merge, mobile dark Ask and the mobile search dialog. This sample leaves screen-reader testing, additional browsers and a full accessibility audit outstanding.

To repeat the offline run, use a fresh development checkout with dependencies installed. Run these commands from the project root in one POSIX shell.

```sh
npm --prefix web run build
ORIGIN=http://127.0.0.1:8081 python -m tests.browser_server
```

In another shell at the project root run the following.

```sh
cd web
BASE_URL=http://127.0.0.1:8081 DOCKIT_FIXTURE=1 npm run e2e
```

Use DOCKIT_FIXTURE only with the test server. The standard Compose test run skips the three simulated answers. CI has a separate step for these tests. The fixture harness overrides rate limits and must stay on loopback. CI and Compose YAML parsed locally. Docker execution remains outstanding.

The review covered the intake boundary, options and password handling, file lifecycle, provider payloads, separation of the outbound service, response rendering and error disclosure. Job IDs grant bearer access. Treat the deployment as private. Before public deployment, verify native sandbox limits, HTTPS, quotas, monitoring and deletion under load. The review does not establish resistance to parser vulnerabilities or prompt injection.

## Local benchmark

PDF fixtures each contain ten pages of uncompressed random grayscale image data. The JPEG fixture uses 2500 × 2226 random RGB pixels at quality 90. Compression uses quality 80. Measurements in seconds include validation, processing and disk output, excluding fixture generation, HTTP and queue wait.

| Operation | Total input bytes | Five runs | Median |
|---|---:|---|---:|
| Merge | 10,009,316 | 0.306, 0.285, 0.300, 0.328, 0.318 | 0.306 |
| Split | 10,004,679 | 0.501, 0.484, 0.484, 0.466, 0.501 | 0.484 |
| JPEG compression | 5,010,286 | 0.201, 0.179, 0.173, 0.183, 0.180 | 0.180 |

Windows process affinity was set to two of eight available logical CPUs and checked before running tests.benchmark. Merge used two PDFs totaling 10 MB. Split used one 10 MB PDF. Each of the 15 local samples was below the requested 3-second PDF or 2-second image threshold. Random fixtures and host load affect repeat runs. A Linux container with a two-vCPU quota remains unverified. Run `make benchmark-container` after starting Compose or run `make benchmark` locally with the host CPU settings.
