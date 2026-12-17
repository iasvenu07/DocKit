/// <reference types="vite/client" />
import {
  useEffect,
  useRef,
  useState,
  useImperativeHandle,
  forwardRef,
} from "react";
import type { PointerEvent } from "react";
import {
  getDocument,
  GlobalWorkerOptions,
  PDFDataRangeTransport,
} from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ChevronLeft, ChevronRight, Undo2 } from "lucide-react";

GlobalWorkerOptions.workerSrc = worker;
type Box = [number, number, number, number, number];
export type PlacementHandle = {
  collect: () => Promise<{ regions: Box[]; stamp?: Blob }>;
};
type Props = {
  file: File;
  sign: boolean;
  maxRegions: number;
  maxPages: number;
  maxPixels: number;
};
type Point = [number, number];

function point(e: PointerEvent<HTMLCanvasElement>): Point {
  const r = e.currentTarget.getBoundingClientRect();
  return [
    Math.max(
      0,
      Math.min(10000, Math.round(((e.clientX - r.left) * 10000) / r.width)),
    ),
    Math.max(
      0,
      Math.min(10000, Math.round(((e.clientY - r.top) * 10000) / r.height)),
    ),
  ];
}
function stampBlob(el: HTMLCanvasElement) {
  return new Promise<Blob>((resolve, reject) =>
    el.toBlob(
      (b) =>
        b ? resolve(b) : reject(Error("Could not create the signature.")),
      "image/png",
    ),
  );
}

export default forwardRef<PlacementHandle, Props>(function Placement(
  { file, sign, maxRegions, maxPages, maxPixels },
  ref,
) {
  const [doc, setDoc] = useState<PDFDocumentProxy>();
  const [page, setPage] = useState(1);
  const [ready, setReady] = useState(false);
  const [warning, setWarning] = useState("");
  const [boxes, setBoxes] = useState<Box[]>([]);
  const [draft, setDraft] = useState<Box>();
  const [mode, setMode] = useState("Type");
  const [name, setName] = useState("");
  const [ink, setInk] = useState(false);
  const [revision, refresh] = useState(0);
  const [coords, update] = useState([10, 10, 30, 10]);
  const preview = useRef<HTMLCanvasElement>(null);
  const marks = useRef<HTMLCanvasElement>(null);
  const pen = useRef<HTMLCanvasElement>(null);
  const origin = useRef<Point | null>(null);
  const drawing = useRef(false);
  const full = !sign && boxes.length >= maxRegions;

  useEffect(() => {
    let live = true;
    class LocalRange extends PDFDataRangeTransport {
      requestDataRange(begin: number, end: number) {
        file
          .slice(begin, end)
          .arrayBuffer()
          .then((b) => {
            if (live) this.onDataRange(begin, new Uint8Array(b));
          })
          .catch(() => {
            if (live) setWarning("Cannot read this file.");
          });
      }
    }
    const task = getDocument({
      range: new LocalRange(file.size, null),
      disableAutoFetch: true,
      disableStream: true,
      enableXfa: false,
      maxImageSize: maxPixels,
      stopAtErrors: true,
    });
    task.promise
      .then((pdf) => {
        if (!live) return;
        if (pdf.numPages > maxPages)
          return setWarning("This PDF exceeds the page limit.");
        setDoc(pdf);
      })
      .catch(() => {
        if (live)
          setWarning(
            "Preview unavailable. Check that the PDF opens and is unlocked.",
          );
      });
    return () => {
      live = false;
      void task.destroy();
    };
  }, [file, maxPages, maxPixels]);
  useEffect(() => {
    if (!doc) return;
    let live = true;
    let cancel = () => {};
    setReady(false);
    setDraft(undefined);
    origin.current = null;
    doc
      .getPage(page)
      .then(async (source) => {
        if (!live) return;
        const view = source.getViewport({ scale: 1 });
        const scale = Math.min(1260 / view.width, 1650 / view.height);
        const viewport = source.getViewport({ scale });
        const canvas = preview.current!,
          overlay = marks.current!;
        canvas.width = overlay.width = Math.ceil(viewport.width);
        canvas.height = overlay.height = Math.ceil(viewport.height);
        const task = source.render({ canvas, viewport });
        cancel = () => task.cancel();
        await task.promise;
        if (live) setReady(true);
        source.cleanup();
      })
      .catch(() => {
        if (live) setWarning("This page could not be rendered.");
      });
    return () => {
      live = false;
      cancel();
    };
  }, [doc, page]);

  useEffect(() => {
    if (!sign) return;
    const canvas = pen.current!,
      ctx = canvas.getContext("2d")!;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    setInk(false);
    if (mode === "Type") {
      ctx.font = "italic 116px Georgia, serif";
      ctx.fillStyle = "#162e59";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(name.trim(), 450, 104, 850);
    }
    refresh((n) => n + 1);
  }, [mode, name, sign]);

  useEffect(() => {
    if (!ready) return;
    const canvas = marks.current!,
      ctx = canvas.getContext("2d")!;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const visible = draft ? (sign ? [draft] : [...boxes, draft]) : boxes;
    for (const [n, x, y, w, h] of visible) {
      if (n !== page) continue;
      const rect: [number, number, number, number] = [
        (x * canvas.width) / 10000,
        (y * canvas.height) / 10000,
        (w * canvas.width) / 10000,
        (h * canvas.height) / 10000,
      ];
      if (sign) {
        ctx.drawImage(pen.current!, ...rect);
        ctx.strokeStyle = "#5547d8";
        ctx.setLineDash([8, 6]);
        ctx.lineWidth = 2;
        ctx.strokeRect(...rect);
      } else {
        ctx.fillStyle = "black";
        ctx.fillRect(...rect);
      }
    }
  }, [page, ready, draft, boxes, sign, revision]);

  useImperativeHandle(ref, () => ({
    collect: async () => {
      if (!ready || warning || draft || !boxes.length)
        throw Error("Place at least one area on the page first.");
      if (!sign) return { regions: boxes };
      if (mode === "Draw" ? !ink : !name.trim())
        throw Error("Type or draw a signature first.");
      return { regions: boxes, stamp: await stampBlob(pen.current!) };
    },
  }));

  function add(box: Box) {
    if (full) return;
    setBoxes((prev) => (sign ? [box] : [...prev, box]));
  }
  function region(e: PointerEvent<HTMLCanvasElement>): Box {
    const [x, y] = origin.current!,
      [a, b] = point(e);
    return [
      page,
      Math.min(x, a),
      Math.min(y, b),
      Math.abs(a - x),
      Math.abs(b - y),
    ];
  }
  function change(delta: number) {
    setReady(false);
    setWarning("");
    setPage(page + delta);
  }
  function draw(e: PointerEvent<HTMLCanvasElement>, start: boolean) {
    if (mode !== "Draw") return;
    const el = e.currentTarget,
      ctx = el.getContext("2d")!;
    const [a, b] = point(e),
      x = (a * el.width) / 10000,
      y = (b * el.height) / 10000;
    if (start) {
      el.setPointerCapture(e.pointerId);
      drawing.current = true;
      ctx.beginPath();
      ctx.moveTo(x, y);
    } else if (drawing.current) {
      ctx.strokeStyle = "#162e59";
      ctx.lineCap = "round";
      ctx.lineWidth = 6;
      ctx.lineJoin = "round";
      ctx.lineTo(x, y);
      ctx.stroke();
      setInk(true);
      refresh((n) => n + 1);
    }
  }
  const [x, y, w, h] = coords;
  return (
    <div className="placement">
      {sign && (
        <div className="signature">
          <div className="bar">
            {["Type", "Draw"].map((label) => (
              <button
                type="button"
                aria-pressed={mode === label}
                key={label}
                onClick={() => setMode(label)}
              >
                {label}
              </button>
            ))}
            {mode === "Draw" && (
              <button
                type="button"
                onClick={() => {
                  pen.current!.getContext("2d")!.clearRect(0, 0, 900, 200);
                  setInk(false);
                  refresh((n) => n + 1);
                }}
              >
                Clear ink
              </button>
            )}
          </div>
          {mode === "Type" && (
            <label>
              Signature text
              <input
                value={name}
                maxLength={80}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
                autoComplete="off"
              />
            </label>
          )}
          <canvas
            width={900}
            height={200}
            ref={pen}
            aria-label="Signature pad"
            onPointerDown={(e) => draw(e, true)}
            onPointerMove={(e) => draw(e, false)}
            onLostPointerCapture={() => (drawing.current = false)}
          />
        </div>
      )}
      <div className="bar">
        <button
          type="button"
          disabled={!doc || page === 1}
          aria-label="Previous page"
          onClick={() => change(-1)}
        >
          <ChevronLeft />
        </button>
        <span>
          Page {page} of {doc?.numPages ?? "…"}
        </span>
        <button
          type="button"
          disabled={!doc || page === doc.numPages}
          aria-label="Next page"
          onClick={() => change(1)}
        >
          <ChevronRight />
        </button>
        <button
          type="button"
          disabled={!boxes.length}
          onClick={() => setBoxes(boxes.slice(0, -1))}
        >
          <Undo2 /> Undo
        </button>
      </div>
      <small>
        {sign
          ? "Drag a box for your signature. A new box replaces the last one."
          : "Drag a box over each area to remove. Leave a margin around sensitive content."}
      </small>
      {warning && <div role="alert">{warning}</div>}
      {!ready && !warning && <div role="status">Loading preview…</div>}
      <div className="sheet" hidden={!ready}>
        <canvas ref={preview} aria-label={"PDF page " + page} />
        <canvas
          ref={marks}
          aria-label="Placement area"
          onPointerDown={(e) => {
            if (!full && e.isPrimary) {
              origin.current = point(e);
              e.currentTarget.setPointerCapture(e.pointerId);
            }
          }}
          onPointerMove={(e) => {
            if (origin.current && e.isPrimary) setDraft(region(e));
          }}
          onPointerUp={(e) => {
            if (!origin.current || !e.isPrimary) return;
            const b = region(e);
            if (b[3] > 0 && b[4] > 0) add(b);
            origin.current = null;
            setDraft(undefined);
          }}
          onPointerCancel={() => {
            origin.current = null;
            setDraft(undefined);
          }}
        />
      </div>
      <div className="summary" aria-live="polite">
        {boxes.length
          ? sign
            ? "Signature on page " + boxes[0][0]
            : boxes.length +
              " marked · pages " +
              [...new Set(boxes.map((b) => b[0]))].join(", ")
          : "No placement yet"}
      </div>
      <details>
        <summary>Place by coordinates</summary>
        <small>Percentages from the top-left of the displayed page.</small>
        <div className="coords">
          {["Left", "Top", "Width", "Height"].map((label, i) => (
            <label key={label}>
              {label} %
              <input
                type="number"
                value={coords[i]}
                min={i < 2 ? 0 : 1}
                max={100}
                onChange={(e) =>
                  update(
                    coords.map((v, j) =>
                      i === j ? Number(e.target.value) : v,
                    ),
                  )
                }
              />
            </label>
          ))}
        </div>
        <button
          type="button"
          disabled={
            !ready ||
            full ||
            x + y < 0 ||
            Math.min(x, y) < 0 ||
            Math.min(w, h) < 1 ||
            x + w > 100 ||
            y + h > 100 ||
            !coords.every(Number.isInteger)
          }
          onClick={() => add([page, x * 100, y * 100, w * 100, h * 100])}
        >
          Place on page {page}
        </button>
      </details>
      {full && <small>Area limit reached. Undo a mark to change it.</small>}
    </div>
  );
});
