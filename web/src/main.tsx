import { useEffect, useState, useRef, lazy, Suspense } from "react";
import Answer from "./Answer";
import ToolSearch from "./Search";
import type { PlacementHandle } from "./Placement";
const Placement = lazy(() => import("./Placement"));
import { createRoot } from "react-dom/client";
import {
  Languages,
  MessageSquareText,
  ListChecks,
  LockKeyhole,
  LockKeyholeOpen,
  PenLine,
  RectangleHorizontal,
  GitCompare,
  FileSpreadsheet,
  FileText,
  Presentation,
  ScanText,
  CodeXml,
  Archive,
  Scissors,
  Layers,
  ScanLine,
  Wrench,
  RotateCw,
  Hash,
  Stamp,
  Crop,
  Tags,
  Scaling,
  FileMinus,
  Eraser,
  Images,
  Files,
  Split,
  Minimize2,
  FileImage,
  Image,
  ArrowUp,
  ArrowDown,
  Moon,
  Sun,
  X,
  ShieldCheck,
  Upload,
  Download,
  Trash2,
  ChevronRight,
  Clock3,
  CheckCircle2,
} from "lucide-react";
import "./style.css";

type Rule =
  | (number | string)[]
  | {
      type: "number" | "text";
      label: string;
      default: number | string;
      min?: number;
      max: number;
    };
type Tool = {
  id: string;
  name: string;
  category: string;
  also?: string[];
  description: string;
  min: number;
  max: number;
  accept: string;
  options: Record<string, Rule>;
  output: string;
  second?: string;
  editor?: "signature" | "regions" | "password" | "ai";
  maxChars?: number;
};
type Limits = {
  pixels: number;
  passwordBytes: number;
  regions: number;
  fileMB: number;
  jobMB: number;
  ttl: number;
  pages: number;
};
type Catalog = { aiConfigured: boolean; tools: Tool[]; limits: Limits };
const icons: Record<string, typeof Files> = {
  summarize: ListChecks,
  translate: Languages,
  ask: MessageSquareText,
  protect: LockKeyhole,
  unlock: LockKeyholeOpen,
  sign: PenLine,
  redact: RectangleHorizontal,
  compare: GitCompare,
  "docx-pdf": FileText,
  "pptx-pdf": Presentation,
  "xlsx-pdf": FileSpreadsheet,
  "html-pdf": CodeXml,
  "pdf-docx": FileText,
  "pdf-pptx": Presentation,
  "pdf-xlsx": FileSpreadsheet,
  "pdf-a": Archive,
  ocr: ScanText,
  "merge-xlsx": Layers,
  "split-xlsx": Split,
  "csv-xlsx": FileSpreadsheet,
  "xlsx-csv": FileSpreadsheet,
  remove: FileMinus,
  extract: Scissors,
  reorder: Layers,
  scan: ScanLine,
  repair: Wrench,
  rotate: RotateCw,
  numbers: Hash,
  watermark: Stamp,
  crop: Crop,
  metadata: Tags,
  "resize-image": Scaling,
  "crop-image": Crop,
  "rotate-image": RotateCw,
  "strip-exif": Eraser,
  "jpg-png": Images,
  "png-jpg": Images,
  "compress-image": Minimize2,
  merge: Files,
  split: Split,
  compress: Minimize2,
  "jpg-pdf": FileImage,
  "pdf-jpg": Image,
};
const errors: Record<string, string> = {
  ai_length:
    "The PDF exceeds this tool’s text limit. Extract fewer pages and try again.",
  ai_unavailable:
    "The AI service is unavailable. Check the server configuration.",
  ai_timeout: "The provider timed out. Try a shorter document.",
  ai_busy: "The AI provider is busy or at its usage limit. Try later.",
  ai_refused: "The provider declined this request.",
  ai_incomplete: "The provider returned an incomplete answer. Try fewer pages.",
  ai_failed: "AI processing failed. Try again later.",
  regions:
    "One or more marked areas are outside this PDF. Check the page numbers.",
  signature: "The signature is blank. Draw or type a name.",
  archive:
    "Unsupported or damaged Office package. Use a modern file without macros, linked resources or embedded objects.",
  engine:
    "Conversion engine unavailable or timed out. Check the converter service and try a smaller file.",
  sheet: "That sheet does not exist. Enter its number starting at 1.",
  textless: "No usable text found. Run OCR PDF first and retry.",
  csv: "Choose a valid comma-separated UTF-8 file.",
  selection:
    "Check the page numbers and remove duplicates. For reorder, include every page once. At least one page must remain.",
  animated: "Animated images are unsupported. Choose a still JPG or PNG.",
  crop: "Check page dimensions and margins.",
  options: "Check the tool settings.",
  encrypted: "Password-protected PDFs are unsupported.",
  format: "Check the file format and try again.",
  size: "Decoded data, dimensions or output exceed the safety limit.",
  pages: "Too many pages for one job.",
  empty: "The PDF has no pages.",
  encoding: "Unsupported PDF encoding. Try exporting a standard PDF.",
  failed:
    "Processing failed. Check that your file opens correctly and try again.",
};

async function api(url: string, method = "GET") {
  const response = await fetch(url, { method, headers: { "X-DocKit": "1" } });
  const data = await response.json();
  if (!response.ok) throw Error(data.detail || "Request failed.");
  return data;
}

function App() {
  const [catalog, setCatalog] = useState<Catalog>();
  const [error, setError] = useState(false);
  const [id, select] = useState(location.hash.slice(1));
  const [dark, toggle] = useState(
    localStorage.theme === "dark" ||
      (!localStorage.theme &&
        matchMedia("(prefers-color-scheme: dark)").matches),
  );
  useEffect(() => {
    api("/api/tools")
      .then(setCatalog)
      .catch(() => setError(true));
    window.onhashchange = () => {
      select(location.hash.slice(1));
      window.scrollTo(0, 0);
    };
    return () => {
      window.onhashchange = null;
    };
  }, []);
  const active = catalog?.tools.find((t) => t.id === id) ?? catalog?.tools[0];
  useEffect(() => {
    const link = document.querySelector<HTMLElement>(
      'nav a[aria-current="page"]',
    );
    if (active) {
      document.title = active.name + " · DocKit";
      if (location.hash)
        document.getElementById("workspace")?.focus({ preventScroll: true });
    }
    if (link && link.getClientRects().length)
      link.scrollIntoView({ block: "nearest" });
  }, [active]);
  return (
    <div className={dark ? "dark" : ""}>
      <button
        className="skip"
        onClick={() => document.getElementById("workspace")?.focus()}
      >
        Skip to tool
      </button>
      <header>
        <div className="wrap">
          <strong>
            <span>
              <Files size={23} />
            </span>
            DocKit
          </strong>
          {catalog && <ToolSearch tools={catalog.tools} />}
          <button
            aria-pressed={dark}
            className="icon"
            aria-label="Toggle color theme"
            onClick={() => {
              localStorage.theme = dark ? "light" : "dark";
              toggle(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </div>
      </header>
      {catalog && active ? (
        <main className="wrap">
          <select
            className="mobile-tools"
            aria-label="Choose a tool"
            value={active.id}
            onChange={(e) => {
              location.hash = e.target.value;
            }}
          >
            {[
              ...new Set(
                catalog.tools.flatMap((t) => [t.category, ...(t.also ?? [])]),
              ),
            ].map((group) => (
              <optgroup key={group} label={group}>
                {catalog.tools
                  .filter(
                    (t) => t.category === group || t.also?.includes(group),
                  )
                  .map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
          <nav aria-label="Tools">
            {[
              ...new Set(
                catalog.tools.flatMap((t) => [t.category, ...(t.also ?? [])]),
              ),
            ].map((group) => (
              <section key={group}>
                <h2>{group}</h2>
                {catalog.tools
                  .filter(
                    (t) => t.category === group || t.also?.includes(group),
                  )
                  .map((t) => {
                    const Icon = icons[t.id] || Files;
                    return (
                      <a
                        key={t.id}
                        href={"#" + t.id}
                        aria-current={active === t ? "page" : undefined}
                      >
                        <Icon size={20} />
                        {t.name}
                        {active === t && <ChevronRight size={17} />}
                      </a>
                    );
                  })}
              </section>
            ))}
          </nav>
          <Workspace
            key={active.id}
            tool={active}
            limits={catalog.limits}
            configured={catalog.aiConfigured}
          />
        </main>
      ) : (
        <p role="status">
          {error
            ? "Could not load tools. Check the API and reload."
            : "Loading tools…"}
        </p>
      )}
    </div>
  );
}

function Workspace({
  tool: t,
  limits: l,
  configured,
}: {
  tool: Tool;
  limits: Limits;
  configured: boolean;
}) {
  const ai = t.editor === "ai";
  const [consent, agree] = useState(false);
  const [notice, announce] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [options, setOptions] = useState<Record<string, number | string>>({});
  const [drag, setDrag] = useState(false);
  const [status, setStatus] = useState("");
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [poll, tick] = useState(0);
  const [percent, progress] = useState(0);
  const placement = useRef<PlacementHandle>(null);
  const password = useRef<HTMLInputElement>(null);
  const repeat = useRef<HTMLInputElement>(null);
  const [preparing, prepare] = useState(false);
  const needsPlacement = t.editor === "regions" || t.editor === "signature";
  const url = "/api/jobs/" + key;
  const locked = !!(status || key);
  useEffect(() => {
    if (!key || !["queued", "running"].includes(status)) return;
    let live = true;
    const timer = setTimeout(
      () =>
        api(url)
          .then((row) => {
            if (!live) return;
            if (errors[row.status]) setError(errors[row.status]);
            setStatus(row.status);
            tick((n) => n + 1);
          })
          .catch((e) => {
            if (live) {
              setError(e.message);
              setStatus("offline");
            }
          }),
      1200,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [key, status, url, poll]);
  function add(list: FileList | null) {
    if (locked || !list?.length) return;
    const next = [...files, ...Array.from(list)];
    if (next.length > t.max)
      return setError("Choose up to " + t.max + " file(s).");
    if (
      next.some((f) => !f.size || f.size > l.fileMB * 1048576) ||
      next.reduce((n, f) => n + f.size, 0) > l.jobMB * 1048576
    )
      return setError("Check for empty or oversized files.");
    setError("");
    agree(false);
    announce(next.length + " of " + t.max + " files selected");
    setFiles(next);
  }
  function move(i: number, d: number) {
    const next = [...files];
    next.splice(i + d, 0, ...next.splice(i, 1));
    announce("File moved to position " + (i + d + 1));
    setFiles(next);
  }
  async function upload() {
    if (preparing || locked || (ai && (!consent || !configured))) return;
    setError("");
    const parts: Blob[] = [...files];
    let settings: Record<string, unknown> = options;
    let secret: Uint8Array<ArrayBuffer> | undefined;
    if (t.editor === "password") {
      const value = password.current!.value;
      if (t.id === "protect" && value !== repeat.current?.value)
        return setError("Passwords do not match.");
      secret = new TextEncoder().encode(value);
      if (!value.trim() || secret.length > l.passwordBytes)
        return setError(
          "Enter a nonblank password of at most " +
            l.passwordBytes +
            " UTF-8 bytes.",
        );
      password.current!.value = "";
      if (repeat.current) repeat.current.value = "";
    } else if (needsPlacement) {
      if (!placement.current) return setError("Wait for the preview to load.");
      prepare(true);
      try {
        const { regions, stamp } = await placement.current.collect();
        settings = { regions };
        if (stamp) parts.push(stamp);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Check the placement.");
        return;
      } finally {
        prepare(false);
      }
    }
    setStatus("uploading");
    progress(0);
    const req = new XMLHttpRequest();
    req.open("POST", "/api/jobs/" + t.id);
    req.setRequestHeader("X-Sizes", JSON.stringify(parts.map((f) => f.size)));
    const payload = JSON.stringify(settings).replace(
      /[^\x20-\x7e]/g,
      (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"),
    );
    req.setRequestHeader("X-Options", payload);
    req.setRequestHeader("X-DocKit", "1");
    if (ai) {
      req.setRequestHeader("X-AI-Consent", "openai");
      agree(false);
    }
    req.responseType = "json";
    req.upload.onprogress = (e) => {
      if (e.lengthComputable) progress(Math.round((100 * e.loaded) / e.total));
    };
    req.onloadend = () => {
      if (req.status === 202) {
        setKey(req.response.id);
        setStatus("queued");
      } else {
        setStatus("");
        setError(
          req.response?.detail || "Upload failed. Check your connection.",
        );
      }
    };
    if (secret) req.setRequestHeader("X-Secret-Bytes", String(secret.length));
    const body = new Blob(secret ? [secret, ...parts] : parts, {
      type: "application/octet-stream",
    });
    secret?.fill(0);
    req.send(body);
  }
  async function clear() {
    try {
      await api(url, "DELETE");
      setFiles([]);
      setOptions({});
      agree(false);
      announce("Job files deleted.");
      setKey("");
      setError("");
      setStatus("");
    } catch (e) {
      setError(String(e));
    }
  }
  const kind = files.length && t.second ? t.second : t.accept;
  const type = kind === "image" ? "JPG or PNG" : kind.toUpperCase();
  const accept: Record<string, string> = {
    pdf: "application/pdf",
    image: "image/jpeg,image/png",
    png: "image/png",
    jpg: "image/jpeg",
    docx: ".docx",
    xlsx: ".xlsx",
    pptx: ".pptx",
    csv: ".csv,text/csv",
    html: ".html,.htm,text/html",
  };
  return (
    <article id="workspace" aria-labelledby="tool-name" tabIndex={-1}>
      <h1 id="tool-name">{t.name}</h1>
      <span className="sr-only" role="status">
        {notice}
      </span>
      <p>{t.description}</p>
      {ai && !locked && (
        <aside className="disclosure" aria-label="AI and privacy">
          <ShieldCheck size={22} />
          <div>
            <b>How your text is shared</b>
            <div>
              DocKit extracts text first. OpenAI, a third party, receives that
              text and your request. The PDF file stays on this server. Deleting
              the job cannot recall text already sent.
            </div>
            <small>
              Up to {t.maxChars?.toLocaleString("en-US")} characters. For
              scanned pages, run <a href="#ocr">OCR PDF</a> first.
            </small>
            {!configured && (
              <div className="setup" role="status">
                AI is not configured. Set OPENAI_API_KEY on the server and
                restart the services. Other tools remain available.
              </div>
            )}
          </div>
        </aside>
      )}
      {!locked && (!ai || configured) && files.length < t.max && (
        <div
          className={"drop " + (drag ? "over" : "")}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            add(e.dataTransfer.files);
          }}
        >
          {!files.length && (
            <>
              <div className="folder" aria-hidden>
                <i />
                <b>{kind === "image" ? "IMG" : type}</b>
              </div>
              <div className="drop-title">
                Drop {type} {t.max > 1 && !t.second ? "files" : "file"} here
              </div>
            </>
          )}
          <label className="primary">
            <Upload size={18} />
            {files.length
              ? t.second
                ? "Add watermark image"
                : "Add more"
              : t.max > 1
                ? "Choose files"
                : "Choose file"}
            <input
              type="file"
              multiple={t.max > 1 && !t.second}
              accept={accept[kind]}
              onChange={(e) => {
                add(e.target.files);
                e.target.value = "";
              }}
            />
          </label>
          <small>
            {t.max > 1 ? t.min + "–" + t.max + " files · " : ""}
            {l.fileMB} MB per file
            {t.max > 1 ? " · " + l.jobMB + " MB total" : ""}
          </small>
        </div>
      )}
      {!locked &&
        files.map((f, i) => (
          <div className="row" key={i}>
            <span>{f.name}</span>
            <small>{(f.size / 1048576).toFixed(2)} MB</small>
            {files.length > 1 && !t.second && (
              <>
                <button
                  disabled={!i}
                  aria-label={"Move up " + f.name}
                  onClick={() => move(i, -1)}
                >
                  <ArrowUp />
                </button>
                <button
                  disabled={i === files.length - 1}
                  aria-label={"Move down " + f.name}
                  onClick={() => move(i, 1)}
                >
                  <ArrowDown />
                </button>
              </>
            )}
            <button
              aria-label={"Remove " + f.name}
              onClick={() => {
                setFiles(t.second && !i ? [] : files.filter((_, j) => j !== i));
                agree(false);
                announce("File removed.");
                setError("");
              }}
            >
              <X />
            </button>
          </div>
        ))}
      {!locked && files.length > 0 && (
        <form
          className="actions"
          onSubmit={(e) => {
            e.preventDefault();
            upload();
          }}
        >
          {t.editor === "password" && (
            <div className="passwords">
              <label>
                {t.id === "protect" ? "New password" : "Current password"}
                <input
                  ref={password}
                  type="password"
                  autoComplete="off"
                  required
                  maxLength={l.passwordBytes}
                />
              </label>
              {t.id === "protect" && (
                <label>
                  Confirm password
                  <input
                    ref={repeat}
                    type="password"
                    autoComplete="off"
                    required
                    maxLength={l.passwordBytes}
                  />
                </label>
              )}
              <small>Passwords are processed in memory only.</small>
            </div>
          )}
          {needsPlacement && (
            <Suspense fallback={<span>Loading editor…</span>}>
              <Placement
                ref={placement}
                sign={t.editor === "signature"}
                file={files[0]}
                maxRegions={l.regions}
                maxPages={l.pages}
                maxPixels={l.pixels}
              />
            </Suspense>
          )}
          {!needsPlacement &&
            Object.entries(t.options).map(([k, rule]) => {
              if (k === "text" && files.length === 2) return null;
              const update = (v: string | number) =>
                setOptions({ ...options, [k]: v });
              return (
                <label key={k}>
                  {Array.isArray(rule) ? (
                    <>
                      {k === "dpi" ? "DPI" : k[0].toUpperCase() + k.slice(1)}
                      <select
                        value={options[k] ?? rule[0]}
                        onChange={(e) =>
                          update(
                            typeof rule[0] === "number"
                              ? Number(e.target.value)
                              : e.target.value,
                          )
                        }
                      >
                        {rule.map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </>
                  ) : (
                    <>
                      {rule.label}
                      <input
                        type={rule.type}
                        min={rule.min}
                        max={rule.max}
                        required={
                          rule.type === "number" ||
                          k === "pages" ||
                          k === "text" ||
                          k === "question"
                        }
                        maxLength={rule.type === "text" ? rule.max : undefined}
                        value={options[k] ?? rule.default}
                        onChange={(e) =>
                          update(
                            rule.type === "number" && e.target.value !== ""
                              ? Number(e.target.value)
                              : e.target.value,
                          )
                        }
                      />
                    </>
                  )}
                </label>
              );
            })}
          {ai && (
            <label className="consent">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => agree(e.target.checked)}
                required
              />
              I agree to send the extracted PDF text and my request to OpenAI
              for this job.
            </label>
          )}
          <button
            className="primary"
            disabled={files.length < t.min || preparing || (ai && !consent)}
            type="submit"
          >
            {t.name}
          </button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {locked && (
        <div className="result" role="status">
          {status === "uploading" && (
            <>
              {percent === 100 ? "Processing…" : "Uploading " + percent + "%"}{" "}
              <progress
                aria-label="Upload progress"
                value={percent}
                max="100"
              />
            </>
          )}
          {status === "queued" && "Waiting in queue…"}
          {status === "running" && "Processing…"}
          {status === "offline" && (
            <button
              onClick={() => {
                setStatus("queued");
                setError("");
              }}
            >
              Retry status
            </button>
          )}
          {status === "done" && (
            <>
              <CheckCircle2 size={42} />
              <div className="drop-title">
                {ai ? "Your result is ready" : "Your download is ready"}
              </div>
              {ai && <Answer url={url + "/download"} />}
              {t.id === "redact" && (
                <small>
                  Check the downloaded pages before sharing. The result is
                  image-only.
                </small>
              )}
              <a className="primary" href={url + "/download"} download>
                <Download size={18} />
                Download{" "}
                {t.output === "source" ? "image" : t.output.toUpperCase()}
              </a>
            </>
          )}
          {key && (
            <button onClick={clear}>
              <Trash2 size={16} />
              Delete files
            </button>
          )}
        </div>
      )}
      <footer>
        <span>
          <ShieldCheck size={17} />
          No account required
        </span>
        <span>
          <Clock3 size={16} />
          Files expire after {l.ttl / 60} minutes
        </span>
        <span className="credit">© 2026 <a href="https://github.com/iasvenu07" target="_blank" rel="noopener">Venugopal</a> · <a href="https://github.com/iasvenu07/DocKit/blob/main/LICENSE" target="_blank" rel="noopener">MIT License</a></span>
      </footer>
    </article>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
