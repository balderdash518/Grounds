"use client";
import { useEffect, useState } from "react";
import { AnswerBody, processLine } from "@/components/Answer";
import { useOverlays } from "@/components/Overlays";
import { api, type Answer } from "@/lib/api";

const PRESETS: [string, string][] = [
  ["Grounds for suspicion", "What should the grounds for suspicion in an SMR cover?"],
  ["When ECDD applies", "When must enhanced customer due diligence be applied?"],
  ["Structuring", "Should a bank submit an SMR when a customer keeps payments under $10,000?"],
  ["Tipping off", "What is tipping off, and what does it stop a bank from doing?"],
  ["A question the documents do not cover", "What is the GST rate on bank fees?"],
];

type Recent = { _id: string; question: string; not_covered: boolean };

export default function GuidancePage() {
  const { docs } = useOverlays();
  const [q, setQ] = useState("How soon must a suspicious matter report be submitted?");
  const [doc, setDoc] = useState("");
  const [busy, setBusy] = useState(false);
  const [ans, setAns] = useState<Answer | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [recent, setRecent] = useState<Recent[]>([]);

  const loadRecent = () => api<Recent[]>("/questions?limit=20").then((r) => setRecent(r.filter((x, i) => r.findIndex((y) => y.question === x.question) === i).slice(0, 6))).catch(() => {});
  useEffect(() => { loadRecent(); }, []);

  const ask = async (question: string) => {
    if (!question.trim()) return;
    setQ(question); setBusy(true); setErr(null); setAns(null);
    try {
      setAns(await api<Answer>("/ask", { method: "POST", json: { question, doc: doc || null } }));
      loadRecent();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const total = docs.length || 8;

  return (
    <section className="view on">
      <div className="page">
        <div className="pagehead"><div><h1>AUSTRAC guidance</h1><p className="muted small">Look up an obligation or an indicator. Every answer cites the page it comes from, and every quote is checked against that page.</p></div></div>
        <div className="g-grid">
          <div>
            <form className="askbox" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
              <label htmlFor="gQ" hidden>Question</label>
              <textarea id="gQ" rows={2} value={q} onChange={(e) => setQ(e.target.value)} maxLength={600}
                        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(q); } }} />
              <div className="row">
                <span className="ctx">Search in <select aria-label="Documents to search" value={doc} onChange={(e) => setDoc(e.target.value)}>
                  <option value="">All {total} documents</option>
                  {docs.map((d) => <option key={d.file} value={d.file}>{d.short}</option>)}
                </select></span>
                <button className="btn ink" type="submit" disabled={busy}>{busy ? <><span className="spin" /> Searching</> : "Get answer"}</button>
              </div>
            </form>
            <div className="presets" role="group" aria-label="Suggested questions">
              {PRESETS.map(([l, full]) => <button key={l} className="preset" onClick={() => ask(full)}>{l}</button>)}
            </div>
            {err && <p className="err">{err}</p>}
            {busy && <div className="answer"><h3>{q}</h3><p className="process">Searching {doc ? "1 document" : `${total} documents`}…</p></div>}
            {ans && !busy && (
              <div className="answer">
                <h3>{ans.question}</h3>
                <p className="process">{processLine(ans)}</p>
                <AnswerBody answer={ans} />
              </div>
            )}
          </div>
          <aside>
            <div className="sheet library">
              <h2>Documents loaded</h2>
              <ul>
                {docs.map((d) => (
                  <li key={d.file}>
                    <a href={`/api/documents/${d.file}`} target="_blank" rel="noreferrer" style={{ textDecoration: "none" }}>{d.short}</a>
                    <span>{d.pages ? `${d.pages} page${d.pages === 1 ? "" : "s"}, ` : ""}{d.chunks} passage{d.chunks === 1 ? "" : "s"}</span>
                  </li>
                ))}
              </ul>
            </div>
            {recent.length > 0 && (
              <div className="recent">
                <h3>Recent questions</h3>
                {recent.map((r) => <button key={r._id} onClick={() => ask(r.question)}>{r.question}</button>)}
              </div>
            )}
          </aside>
        </div>
      </div>
    </section>
  );
}
