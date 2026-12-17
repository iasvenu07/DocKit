import { useState, useRef, useEffect } from "react";
import { Search, X, ArrowUpRight } from "lucide-react";

type Item = { name: string; id: string; category: string };

export default function ToolSearch({ tools }: { tools: Item[] }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, change] = useState("");
  const matches = tools.filter((item) =>
    query
      .toLowerCase()
      .trim()
      .split(/\s+/)
      .every((term) =>
        (item.name + " " + item.category + " " + item.id)
          .toLowerCase()
          .includes(term),
      ),
  );
  function open() {
    change("");
    dialog.current?.showModal();
    input.current?.focus();
  }
  function choose(id: string) {
    dialog.current?.close();
    window.location.hash = id;
    if (location.hash === "#" + id)
      document.getElementById("workspace")?.focus();
  }
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        open();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  return (
    <>
      <button
        type="button"
        className="find"
        aria-label="Search tools"
        aria-haspopup="dialog"
        onClick={open}
      >
        <Search size={18} />
        <span>Search {tools.length} tools</span>
        <kbd>Ctrl K</kbd>
      </button>
      <dialog
        ref={dialog}
        aria-label="Search tools"
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current?.close();
        }}
      >
        <div className="finder">
          <div className="search-field">
            <Search />
            <input
              ref={input}
              type="search"
              autoComplete="off"
              aria-label="Tool name or category"
              placeholder="Find a tool or category"
              value={query}
              onChange={(e) => change(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && matches.length) choose(matches[0].id);
                if (e.key === "ArrowDown") {
                  e.preventDefault();
                  dialog.current
                    ?.querySelector<HTMLButtonElement>(".matches button")
                    ?.focus();
                }
              }}
            />
            <button
              type="button"
              aria-label="Close search"
              onClick={() => dialog.current?.close()}
            >
              <X />
            </button>
          </div>
          <small role="status">
            {matches.length
              ? matches.length + " tools found"
              : "No tools found. Try a different name."}
          </small>
          <div
            className="matches"
            onKeyDown={(e) => {
              const target = e.target as HTMLElement;
              if (e.key === "ArrowDown") {
                e.preventDefault();
                (target.nextElementSibling as HTMLElement)?.focus();
              }
              if (e.key === "ArrowUp") {
                e.preventDefault();
                (
                  (target.previousElementSibling as HTMLElement) ??
                  input.current
                )?.focus();
              }
            }}
          >
            {matches.map((t) => (
              <button type="button" key={t.id} onClick={() => choose(t.id)}>
                {t.name}
                <small>{t.category}</small>
                <ArrowUpRight />
              </button>
            ))}
          </div>
        </div>
      </dialog>
    </>
  );
}
