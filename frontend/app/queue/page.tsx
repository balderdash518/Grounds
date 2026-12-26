"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Strip, type Dot } from "@/components/Strip";
import { api, day, levelClass, money, OUTCOME, pattern, pct, STATUS, type Prediction } from "@/lib/api";

type Queue = { week_ending: string | null; counts?: Record<string, number>; items: Prediction[] };
type Compact = { days: number; review_start_day: number; accounts: Record<string, [number, number, number, string][]> };

export default function QueuePage() {
  return <Suspense><QueueView /></Suspense>;
}

function QueueView() {
  const params = useSearchParams();
  const router = useRouter();
  const [level, setLevel] = useState("medium");
  const [q, setQ] = useState<Queue | null>(null);
  const [strips, setStrips] = useState<Compact | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const dlg = useRef<HTMLDialogElement>(null);
  const week = params.get("week") || "";

  useEffect(() => {
    setQ(null); setSel([]); setErr(null);
    api<Queue>(`/predictions?min_level=${level}&limit=200${week ? `&week_ending=${week}` : ""}`)
      .then((r) => {
        setQ(r);
        if (r.items.length && r.week_ending) {
          api<Compact>("/accounts/activity", { method: "POST", json: { account_ids: r.items.map((i) => i.account_id), as_of: r.week_ending, days: 28 } })
            .then(setStrips).catch(() => {});
        }
      })
      .catch((e) => setErr(e.message));
  }, [week, level]);

  const notRun = useMemo(() => q?.items.filter((i) => i.agent?.outcome === "not_run").length ?? 0, [q]);
  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const start = () => {
    const p = new URLSearchParams({ accounts: sel.join(","), as_of: q!.week_ending! });
    if (note.trim()) p.set("note", note.trim());
    router.push(`/investigate?${p}`);
  };

  return (
    <section className="view on">
      <div className="page">
        <div className="pagehead">
          <div>
            <h1>Accounts to review</h1>
            <p className="muted small">{q?.week_ending ? `Scored on the review week ending ${day(q.week_ending)}, with 8 weeks of history. Highest risk first.` : " "}</p>
          </div>
          <select className="filter" aria-label="Show" value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="medium">High and medium risk</option>
            <option value="high">High risk only</option>
            <option value="low">All scored accounts</option>
          </select>
        </div>
        {q?.counts && <p className="summary"><span><b>{q.counts.high}</b> high risk</span><span><b>{q.counts.medium}</b> medium risk</span><span><b>{notRun}</b> not investigated yet</span><span><b>{(q.counts.low ?? 0).toLocaleString("en-AU")}</b> low risk, not shown</span></p>}
        {err && <p className="err">{err}</p>}
        <div className="sheet tablewrap">
          <table>
            <thead><tr><th><span hidden>Select</span></th><th>Account</th><th>Risk</th><th>Likely pattern</th><th>28-day activity</th><th className="num">$5k–$10k transfers</th><th className="num">Money out</th><th className="num">New payees</th><th>Agent outcome</th></tr></thead>
            <tbody>
              {!q && !err && <tr><td colSpan={9} className="loading">Loading the queue…</td></tr>}
              {q && q.items.length === 0 && <tr><td colSpan={9} className="empty">No accounts at this risk level. <b>Choose another week</b> or show all scored accounts.</td></tr>}
              {q?.items.map((p) => {
                const s = p.summary || {};
                const raw = strips?.accounts[p.account_id];
                const dots: Dot[] = raw ? raw.map(([d, a, dir, k]) => ({ d, a, out: dir === 1, k: k as Dot["k"] })) : [];
                const ag = p.agent || { outcome: "not_run" };
                const isSel = sel.includes(p.account_id);
                return (
                  <tr key={p.prediction_id} className={isSel ? "is-sel" : ""}>
                    <td><input type="checkbox" className="chk" aria-label={`Select ${p.account_id}`} checked={isSel} onChange={() => toggle(p.account_id)} /></td>
                    <td>{ag.case_id ? <Link className="rowlink" href={`/cases/${ag.case_id}`}>{p.account_id}</Link>
                      : <button className="rowlink" onClick={() => { setSel([p.account_id]); dlg.current?.showModal(); }}>{p.account_id}</button>}</td>
                    <td><span className={`risk ${levelClass(p.risk_level)}`}>{pct(p.risk_probability)}<i><b style={{ width: `${p.risk_probability * 100}%` }} /></i></span></td>
                    <td>{pattern(p.typology?.label)}</td>
                    <td>{strips ? <Strip mini dots={dots} days={strips.days} reviewStart={strips.review_start_day} label={`28-day activity for ${p.account_id}`} /> : <svg width="112" height="30" />}</td>
                    <td className="num">{s.n_near_threshold ?? "–"}</td>
                    <td className="num">{money(s.out_sum)}</td>
                    <td className="num">{s.n_new_payees ?? "–"}</td>
                    <td><span className="outcome">
                      <span className={`dot ${ag.case_id ? STATUS[ag.status || ""]?.dot ?? "wait" : ag.outcome === "not_run" ? "" : "new"}`} />
                      {ag.case_id ? `Case ${ag.case_id.replace(/^AML-\d{4}-/, "")}` : OUTCOME[ag.outcome] ?? ag.outcome}
                    </span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className={`bulk${sel.length ? " on" : ""}`} role="region" aria-label="Selected accounts">
          <span>{sel.length} account{sel.length === 1 ? "" : "s"} selected</span>
          <button className="btn" onClick={() => dlg.current?.showModal()}>Start investigation</button>
        </div>
      </div>
      <dialog ref={dlg} aria-labelledby="sd-h">
        <form className="dlg" method="dialog" onSubmit={(e) => { if ((e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "start") start(); }}>
          <h2 id="sd-h">Start investigation</h2>
          <p className="muted small">The agent scores each account, decides how far to go, and drafts a case only when the evidence holds up. Accounts are investigated one after another.</p>
          <ul>{sel.map((i) => <li key={i}>{i}</li>)}</ul>
          <label className="field">Instruction for the agent (optional)
            <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={600} placeholder="For example: focus on the new payees" />
          </label>
          <div className="acts"><button className="btn" value="cancel">Cancel</button><button className="btn ink" value="start" disabled={!sel.length}>Start</button></div>
        </form>
      </dialog>
    </section>
  );
}
