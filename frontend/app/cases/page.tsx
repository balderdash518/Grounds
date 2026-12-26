"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, day, levelClass, pattern, pct, STATUS } from "@/lib/api";

type Row = {
  _id: string; account_id: string; status: string; week_ending: string; created_at: string;
  prediction: { risk_probability: number; risk_level: string; typology: { label: string } };
  decision: null | { decided_by: string; decided_at: string };
};
type Full = Row & { citations?: unknown[] };

const TABS: { k: string; label: string; statuses: string[] }[] = [
  { k: "wait", label: "Awaiting decision", statuses: ["awaiting_decision", "needs_review"] },
  { k: "esc", label: "Escalated", statuses: ["escalated"] },
  { k: "info", label: "Information requested", statuses: ["info_requested"] },
  { k: "closed", label: "Closed", statuses: ["closed"] },
];

export default function CasesPage() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [cites, setCites] = useState<Record<string, number>>({});
  const [tab, setTab] = useState("wait");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api<Row[]>("/cases?limit=300").then((r) => {
      setRows(r);
      // citation counts are kept out of the list response; fetch them for the visible cases
      Promise.all(r.slice(0, 60).map((c) => api<Full>(`/cases/${c._id}`).then((f) => [c._id, f.citations?.length ?? 0] as const).catch(() => [c._id, 0] as const)))
        .then((p) => setCites(Object.fromEntries(p)));
    }).catch((e) => setErr(e.message));
  }, []);

  const t = TABS.find((x) => x.k === tab)!;
  const shown = rows?.filter((r) => t.statuses.includes(r.status)) ?? [];
  return (
    <section className="view on">
      <div className="page">
        <div className="pagehead"><div><h1>Cases</h1><p className="muted small">Every case keeps the run, the score and the passages it was built from.</p></div></div>
        <div className="tabs" role="tablist" aria-label="Case status">
          {TABS.map((x) => (
            <button key={x.k} className="tab" role="tab" aria-selected={tab === x.k} onClick={() => setTab(x.k)}>
              {x.label} {rows ? rows.filter((r) => x.statuses.includes(r.status)).length : ""}
            </button>
          ))}
        </div>
        {err && <p className="err">{err}</p>}
        <div className="sheet tablewrap">
          <table>
            <thead><tr><th>Case</th><th>Account</th><th>Pattern</th><th>Risk</th><th className="num">Citations</th><th>Review week ending</th><th>Decided</th><th>Status</th><th><span hidden>Report</span></th></tr></thead>
            <tbody>
              {!rows && !err && <tr><td colSpan={9} className="loading">Loading cases…</td></tr>}
              {rows && shown.length === 0 && <tr><td colSpan={9} className="empty">No cases here. Cases appear when the agent drafts one from the <Link href="/queue">review queue</Link>.</td></tr>}
              {shown.map((c) => {
                const st = STATUS[c.status] ?? { dot: "", label: c.status };
                return (
                  <tr key={c._id}>
                    <td><Link className="rowlink" href={`/cases/${c._id}`}>{c._id}</Link></td>
                    <td>{c.account_id}</td>
                    <td>{pattern(c.prediction?.typology?.label)}</td>
                    <td><span className={`risk ${levelClass(c.prediction?.risk_level)}`}>{pct(c.prediction?.risk_probability ?? 0)}</span></td>
                    <td className="num">{cites[c._id] ?? "–"}</td>
                    <td>{day(c.week_ending)}</td>
                    <td>{c.decision ? `${c.decision.decided_by}, ${day(c.decision.decided_at, { day: "numeric", month: "short" })}` : "Not yet"}</td>
                    <td><span className={`status${c.status === "needs_review" ? " needs" : ""}`}><span className={`dot ${st.dot}`} />{st.label}</span></td>
                    <td><a className="btn link" href={`/api/cases/${c._id}/report.pdf`} target="_blank" rel="noreferrer">Download report</a></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
