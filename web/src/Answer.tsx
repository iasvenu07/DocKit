import { useEffect, useState } from "react";

export default function Answer({ url }: { url: string }) {
  const [text, setText] = useState("");
  const [error, failed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch(url, { signal: controller.signal, cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) throw Error();
        const content = await res.text();
        if (!controller.signal.aborted) setText(content);
      })
      .catch(() => {
        if (!controller.signal.aborted) failed(true);
      });
    return () => controller.abort();
  }, [url]);
  return (
    <div className="answer">
      {error ? (
        <span role="alert">Preview unavailable. Try the download.</span>
      ) : text ? (
        <div tabIndex={0} dir="auto" role="region" aria-label="AI result">
          {text}
        </div>
      ) : (
        <span>Loading answer…</span>
      )}
      <small>
        AI can make mistakes. Check important details against the PDF.
      </small>
    </div>
  );
}
