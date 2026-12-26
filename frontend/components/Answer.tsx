"use client";
// A cited answer from POST /ask. Sentences appear word by word once the answer arrives (skipped when the
// reader prefers reduced motion); each sentence keeps its numbered citations, which open the source page.
import { useEffect, useState } from "react";
import type { Answer as A, Citation } from "@/lib/api";
import { useOverlays } from "./Overlays";

export function AnswerBody({ answer, reveal = true, context }: { answer: A; reveal?: boolean; context?: string }) {
  const { openCite } = useOverlays();
  const [shown, setShown] = useState(reveal ? 0 : Infinity);
  const [lit, setLit] = useState<number | null>(null);
  const words = answer.sentences.map((s) => s.text.split(/\s+/));
  const total = words.reduce((n, w) => n + w.length + 1, 0);
  const done = shown >= total;

  useEffect(() => {
    if (!reveal || matchMedia("(prefers-reduced-motion: reduce)").matches) { setShown(Infinity); return; }
    setShown(0);
    const t = setInterval(() => setShown((n) => { if (n >= total) clearInterval(t); return n + 2; }), 28);
    return () => clearInterval(t);
  }, [answer, reveal, total]);

  if (answer.not_covered) {
    return <p className="nocover doc">{answer.message || "The loaded AUSTRAC documents do not cover this question."}</p>;
  }
  const byN = new Map(answer.citations.map((c) => [c.n, c]));
  let k = 0;
  return (
    <>
      <div className="doc">
        <p>
          {answer.sentences.map((s, i) => {
            const start = k;
            k += words[i].length + 1;
            return (
              <span key={i}>
                <span className={`claim${lit === i ? " lit" : ""}`}>
                  {words[i].map((w, j) => <span key={j} className={`w${start + j < shown ? " v" : ""}`}>{w} </span>)}
                </span>
                {s.cites.map((n) => (
                  <a key={n} href="#" className={`cite w${start + words[i].length < shown ? " v" : ""}`} aria-label={`Source ${n}`}
                     onMouseEnter={() => setLit(i)} onMouseLeave={() => setLit(null)}
                     onClick={(e) => { e.preventDefault(); const c = byN.get(n); if (c) openCite(c, context); }}>{n}</a>
                ))}{" "}
              </span>
            );
          })}
        </p>
      </div>
      {done && <Notes citations={answer.citations} context={context} />}
    </>
  );
}

export function Notes({ citations, context }: { citations: Citation[]; context?: string }) {
  const { openCite } = useOverlays();
  if (!citations.length) return null;
  return (
    <ol className="notes">
      {citations.map((c) => (
        <li key={c.n}>
          <span className="n">{c.n}</span>
          <span>{c.doc_title}{c.section && c.section !== c.doc_title ? `, ${c.section}` : ""}, page {c.page}<q>{c.quote}</q></span>
          <button className="btn link" onClick={() => openCite(c, context)}>Open</button>
        </li>
      ))}
    </ol>
  );
}

export function processLine(a: A) {
  if (a.not_covered)
    return `Searched ${a.process.searched}; no passage answers the question (best match ${a.process.top_score.toFixed(2)})`;
  const used = new Set(a.citations.map((c) => c.chunk_id)).size;
  const removed = a.verification?.rejected_citations ?? 0;
  return `Searched ${a.process.searched}, used ${used} passage${used === 1 ? "" : "s"}` +
    (removed ? `; ${removed} quote${removed === 1 ? "" : "s"} could not be matched and ${removed === 1 ? "was" : "were"} removed` : "") +
    ` (${a.seconds.toFixed(1)} s)`;
}
