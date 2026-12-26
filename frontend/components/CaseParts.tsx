"use client";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { api, cap, dateTime, day, money, pattern, pct, STATUS, type Activity, type Answer, type Case, type Factor, type Step } from "@/lib/api";
import { featureValue } from "@/lib/format";
import { AnswerBody, Notes, processLine } from "./Answer";
import { useOverlays } from "./Overlays";
import { fromActivity, Strip } from "./Strip";

// ---------------------------------------------------------------------------------------------------
// Header with the guilloche texture and the case track
// ---------------------------------------------------------------------------------------------------
export type Station = { label: string; state: "" | "done" | "now" | "live" };

export function stationsFor(steps: Step[], c: Case | null, outcome?: string): Station[] {
  const has = (tools: string[], status?: string) => steps.some((s) => tools.includes(s.tool) && (!status || s.status === status));
  const st = (tools: string[]): Station["state"] => (has(tools, "running") && !has(tools, "done") ? "live" : has(tools) ? "done" : "");
  if (outcome === "stopped_low_risk") {
    return [{ label: "Flagged", state: "done" }, { label: "Scored", state: "done" }, { label: "Stopped: activity looked normal", state: "now" }];
  }
  const decided = !!c?.decision;
  const savedNow = c && !decided;
  return [
    { label: "Flagged", state: "done" },
    { label: "Scored", state: c ? "done" : st(["predict"]) },
    { label: "Activity reviewed", state: c ? "done" : st(["investigate"]) },
    { label: "Guidance checked", state: c ? "done" : st(["search_guidance", "ask_guidance"]) },
    { label: "Grounds drafted", state: c ? "done" : st(["draft"]) },
    { label: "Your decision", state: decided ? "done" : savedNow ? "now" : has(["save_case"], "running") ? "live" : "" },
    { label: "Filed", state: decided ? "now" : "" },
  ];
}

export function CaseHead({ title, crumb, facts, score, level, stations, children }: {
  title: ReactNode; crumb: ReactNode; facts: [string, string][]; score?: number; level?: string; stations: Station[]; children?: ReactNode;
}) {
  const head = useRef<HTMLElement>(null);
  const [guil, setGuil] = useState({ w: 0, h: 0, d: "" });
  useLayoutEffect(() => {
    const draw = () => {
      const h = head.current; if (!h) return;
      const W = h.offsetWidth, H = h.offsetHeight;
      let d = "";
      for (let k = 0; k < 18; k++) {
        let p = "";
        for (let x = 0; x <= W; x += 6) {
          const y = H * 0.55 + Math.sin(x / (70 + k * 3) + k * 0.55) * (H * 0.32) * Math.cos(x / 410 + k * 0.2);
          p += `${x ? "L" : "M"}${x} ${y.toFixed(1)}`;
        }
        d += `<path d="${p}"/>`;
      }
      setGuil({ w: W, h: H, d });
    };
    draw();
    addEventListener("resize", draw);
    return () => removeEventListener("resize", draw);
  }, [stations.length, facts.length]);
  return (
    <header className="casehead" ref={head}>
      <svg className="guil" aria-hidden="true" preserveAspectRatio="none" viewBox={`0 0 ${guil.w || 1} ${guil.h || 1}`}
           dangerouslySetInnerHTML={{ __html: `<g fill="none" stroke="#dfe7e1" stroke-opacity=".07" stroke-width="1">${guil.d}</g>` }} />
      <p className="crumb">{crumb}</p>
      <div className="ch-row">
        <div>
          <h1>{title}</h1>
          <dl className="ch-facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        </div>
        {score !== undefined && (
          <div className="scorebox"><div className="big">{pct(score)}</div>
            <span className="lvl" style={level !== "high" ? { background: level === "medium" ? "var(--ochre)" : "var(--verd)" } : undefined}>{cap(level || "")} risk</span></div>
        )}
      </div>
      <ol className="track" aria-label="Case progress">
        {stations.map((s) => <li key={s.label} className={s.state} aria-current={s.state === "now" ? "step" : undefined}>{s.label}</li>)}
      </ol>
      {children}
    </header>
  );
}

// ---------------------------------------------------------------------------------------------------
// Money in and out
// ---------------------------------------------------------------------------------------------------
export function ActivityBlock({ accountId, asOf }: { accountId: string; asOf: string }) {
  const [act, setAct] = useState<Activity | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api<Activity>(`/accounts/${accountId}/activity?as_of=${asOf}&days=28`).then(setAct).catch((e) => setErr(e.message));
  }, [accountId, asOf]);
  const s = act ? fromActivity(act) : null;
  const near = act?.transactions.filter((t) => t.near_threshold && t.in_review_week).length ?? 0;
  return (
    <section className="sheet block" aria-labelledby="m-h">
      <h2 id="m-h">Money in and out, last 28 days</h2>
      <div className="legend">
        <span><i style={{ background: "#9aa59e" }} />Everyday payments</span>
        <span><i style={{ background: "var(--seal)" }} />Transfers $5,000–$10,000</span>
        <span><i style={{ background: "var(--ink)" }} />$10,000 or more</span>
        <span><i style={{ background: "var(--ochre)", borderRadius: 0, height: 2, width: 14 }} />$10,000 reporting threshold</span>
        <span><i style={{ background: "var(--ochre-soft)", borderRadius: 0, width: 14 }} />Review week</span>
      </div>
      {err && <p className="err">{err}</p>}
      <div className="stripwrap">
        {s ? <Strip dots={s.dots} days={s.days} reviewStart={s.reviewStart} startDate={act!.start}
                    label={`${act!.transactions.length} payments in and out over 28 days, ${near} transfers between $5,000 and $10,000 in the review week.`} />
           : !err && <p className="loading">Loading transactions…</p>}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------
// The agent's steps
// ---------------------------------------------------------------------------------------------------
const TOOL: Record<string, string> = { predict: "predict", investigate: "investigate", search_guidance: "search_guidance",
  ask_guidance: "ask_guidance", draft: "draft", save_case: "save_case", generate_case_report: "report" };

export function StepsBlock({ steps, started, instruction, footer, live }: {
  steps: Step[]; started?: string; instruction?: string | null; footer?: ReactNode; live?: boolean;
}) {
  return (
    <section className="sheet block" aria-labelledby="a-h" aria-live={live ? "polite" : undefined}>
      <div className="headrow">
        <h2 id="a-h">What the agent did</h2>
        {started && <span className="muted small">Started on {dateTime(started)}{instruction ? <>, with the note “{instruction}”</> : null}</span>}
      </div>
      {steps.length === 0 && <p className="loading"><span className="spin" /> Starting the agent…</p>}
      <ol className="steps">
        {steps.map((s) => (
          <li key={s.n} className={s.status === "running" ? "live" : "done"}>
            <div>
              <h3>{s.title}</h3>
              {(s.summary || s.decided) && <p>{s.summary} {s.decided && <span className={s.title.includes("returned") ? "guard" : "decided"}>{s.decided}</span>}</p>}
            </div>
            <span className="tool">{TOOL[s.tool] ?? s.tool}</span>
          </li>
        ))}
      </ol>
      {footer}
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------
// Grounds for suspicion with numbered, verified citations
// ---------------------------------------------------------------------------------------------------
const PARTS = ["who", "what", "when", "where", "why", "how"] as const;

export function GroundsBlock({ c }: { c: Case }) {
  const { openCite } = useOverlays();
  const [lit, setLit] = useState<string | null>(null);
  const byN = new Map(c.citations.map((x) => [x.n, x]));
  const removed = c.removed_citations?.length ?? 0;
  return (
    <article className="sheet block" aria-labelledby="g-h">
      <div className="headrow">
        <h2 id="g-h">Grounds for suspicion</h2><span className="saved">Draft saved to case {c._id}</span>
      </div>
      <dl className="grounds doc">
        {PARTS.map((p) => {
          const g = c.grounds[p] || { text: "", cites: [] };
          return [
            <dt key={`${p}t`}>{cap(p)}</dt>,
            <dd key={`${p}d`}>
              <span className={`claim${lit === p ? " lit" : ""}`}>{g.text}</span>
              {g.cites.map((n) => (
                <a key={n} href="#" className="cite" aria-label={`Source ${n}`} onMouseEnter={() => setLit(p)} onMouseLeave={() => setLit(null)}
                   onClick={(e) => { e.preventDefault(); const x = byN.get(n); if (x) openCite(x, `case ${c._id}`); }}>{n}</a>
              ))}
            </dd>,
          ];
        })}
      </dl>
      <Notes citations={c.citations} context={`case ${c._id}`} />
      <p className="unverified">All {c.citations.length} quotes were matched word for word against their source passages before the draft was saved.
        {removed ? ` ${removed} citation${removed === 1 ? "" : "s"} that could not be matched ${removed === 1 ? "was" : "were"} removed.` : ""}</p>
    </article>
  );
}

// ---------------------------------------------------------------------------------------------------
// Questions to the guidance, in the context of this case
// ---------------------------------------------------------------------------------------------------
export function QuestionsBlock({ c, onChange }: { c: Case; onChange: (c: Case) => void }) {
  const { toast } = useOverlays();
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [ans, setAns] = useState<Answer | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [filed, setFiled] = useState(false);
  const pat = pattern(c.prediction.typology?.label).toLowerCase();
  const presets: [string, string][] = [
    [`Does this match ${pat}?`, `Does this activity match AUSTRAC's indicators of ${pat}?`],
    ["What to ask the customer", "What should we ask the customer under enhanced customer due diligence?"],
    ["SMR deadline", "How soon must a suspicious matter report be submitted?"],
  ];
  const ask = async (question: string) => {
    if (!question.trim()) return;
    setQ(question); setBusy(true); setAns(null); setErr(null); setFiled(false);
    try { setAns(await api<Answer>("/ask", { method: "POST", json: { question, case_id: c._id } })); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };
  const file = async () => {
    if (!ans) return;
    const updated = await api<Case>(`/cases/${c._id}/questions`, { method: "POST", json: { question: ans.question, answer: ans } });
    setFiled(true); onChange(updated); toast(`Answer added to case ${c._id}.`);
  };
  return (
    <section className="sheet block" aria-labelledby="c-h">
      <h2 id="c-h">Check this case against guidance</h2>
      <p className="sub">Questions the agent asked during the run, and your own. Answers come only from the loaded AUSTRAC documents.</p>
      {c.questions.map((x, i) => (
        <details className="qa-item" key={i}>
          <summary><b>{x.question}</b><span>Asked by {x.asked_by === "agent" ? "the agent" : "you"}</span></summary>
          <AnswerBody answer={x.answer} reveal={false} context={`case ${c._id}`} />
        </details>
      ))}
      <div className="presets" role="group" aria-label="Suggested questions">
        {presets.map(([l, full]) => <button key={l} className="preset" onClick={() => ask(full)}>{l}</button>)}
      </div>
      <form className="askbox" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
        <label htmlFor="caseQ" hidden>Question about this case</label>
        <textarea id="caseQ" rows={2} value={q} onChange={(e) => setQ(e.target.value)} maxLength={600}
                  placeholder="Ask about this case, for example: should the new payees be reviewed as well?"
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(q); } }} />
        <div className="row">
          <span className="ctx">Context: <b>{c._id}</b> {pat}, {money(c.facts.money_out as number)} out</span>
          <button className="btn ink" type="submit" disabled={busy}>{busy ? <><span className="spin" /> Searching</> : "Get answer"}</button>
        </div>
      </form>
      {err && <p className="err">{err}</p>}
      {ans && (
        <div className="answer">
          <div className="ah"><h3>{ans.question}</h3>
            {!ans.not_covered && <button className="btn" onClick={file} disabled={filed}>{filed ? "Added to case record" : "Add to case record"}</button>}</div>
          <p className="process">{processLine(ans)}</p>
          <AnswerBody answer={ans} context={`case ${c._id}`} />
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------
// Decision rail and model factors
// ---------------------------------------------------------------------------------------------------
const OPTIONS = [
  { v: "escalate", t: "Escalate for SMR review", s: "Send to the AML/CTF compliance officer with these grounds", esc: true,
    reasons: ["Pattern matches AUSTRAC indicators", "Grounds for suspicion are supported", "New payees with no known link"] },
  { v: "request_info", t: "Request information", s: "Ask the customer about the source of funds and the payments",
    reasons: ["Customer explanation needed", "Source of funds unclear", "Purpose of the payments unclear"] },
  { v: "close", t: "Close with no action", s: "The activity has a reasonable explanation",
    reasons: ["Activity has a reasonable explanation", "Model alert not supported by the activity", "Known customer behaviour"] },
];
const SUGGEST: Record<string, string> = { escalate: "escalate for SMR review", request_info: "request information from the customer", close: "close with no action" };
const DONE_LABEL: Record<string, string> = { escalate: "Escalated for SMR review", request_info: "Information requested", close: "Closed with no action" };

export function DecisionRail({ c, onChange }: { c: Case; onChange: (c: Case) => void }) {
  const { toast } = useOverlays();
  const [opt, setOpt] = useState(c.recommended_action && OPTIONS.some((o) => o.v === c.recommended_action) ? c.recommended_action : "escalate");
  const o = OPTIONS.find((x) => x.v === opt)!;
  const [reason, setReason] = useState(o.reasons[0]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => setReason(o.reasons[0]), [opt]); // eslint-disable-line react-hooks/exhaustive-deps
  const record = async () => {
    setBusy(true);
    try {
      const upd = await api<Case>(`/cases/${c._id}/decision`, { method: "PATCH", json: { option: opt, reason, note: note || null, decided_by: "Analyst" } });
      onChange(upd); toast(`Decision recorded for ${c._id}.`);
      dispatchEvent(new Event("grounds:changed"));
    } catch (e) { toast((e as Error).message); } finally { setBusy(false); }
  };
  const d = c.decision;
  return (
    <section className="sheet decide" aria-labelledby="d-h">
      <h2 id="d-h">Your decision</h2>
      {c.recommended_action && !d && <p className="muted small" style={{ marginTop: 4 }}>The agent suggests: {SUGGEST[c.recommended_action] ?? c.recommended_action}. The decision is yours.</p>}
      {OPTIONS.map((x) => (
        <label key={x.v} className={`opt${x.esc ? " esc" : ""}`}>
          <input type="radio" name="dec" value={x.v} checked={opt === x.v} onChange={() => setOpt(x.v)} disabled={!!d} />
          <span><b>{x.t}</b><small>{x.s}</small></span>
        </label>
      ))}
      <label className="field">Reason
        <select value={reason} onChange={(e) => setReason(e.target.value)} disabled={!!d}>{o.reasons.map((r) => <option key={r}>{r}</option>)}</select>
      </label>
      <label className="field">Note for the case<textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Optional" disabled={!!d} maxLength={2000} /></label>
      <button className="btn ink" onClick={record} disabled={!!d || busy}>{d ? "Decision recorded" : busy ? "Recording…" : "Record decision"}</button>
      {d && <p className="recorded">{DONE_LABEL[d.option]} on {dateTime(d.decided_at)}. Reason: {d.reason}.{d.note ? ` Note: ${d.note}` : ""}</p>}
      <a className="btn link" style={{ marginTop: 10, paddingLeft: 0 }} href={`/api/cases/${c._id}/report.pdf`} target="_blank" rel="noreferrer">Download case report (PDF)</a>
    </section>
  );
}

export function WhyBlock({ factors, account, p }: { factors: Factor[]; account: string; p: number }) {
  const { openModel } = useOverlays();
  const max = Math.max(...factors.map((f) => Math.abs(f.contribution)), 1e-9);
  return (
    <section className="sheet why" aria-labelledby="w-h">
      <h2 id="w-h">Why the model flagged it</h2>
      <p className="muted small" style={{ margin: "4px 0 8px" }}>Largest contributions to the score (SHAP)</p>
      {factors.map((f) => (
        <div className="factor" key={f.feature}>
          <span>{f.label}</span>
          <i><b className={f.direction === "down" ? "down" : undefined} style={{ width: `${(Math.abs(f.contribution) / max) * 100}%` }} /></i>
          <small>{featureValue(f.feature, f.value)} this week, {f.direction === "up" ? "raises" : "lowers"} the score</small>
        </div>
      ))}
      <button className="btn link" style={{ marginTop: 8, paddingLeft: 0 }} onClick={() => openModel({ account, p })}>How this score works</button>
    </section>
  );
}

export function caseFacts(c: Case): [string, string][] {
  const t = c.prediction.typology;
  const w = c.review_week;
  return [
    ["Likely pattern", `${pattern(t?.label)}, ${pct(t?.probabilities?.[t.label] ?? 0)}`],
    ["Review week", w ? `${day(w.start, { day: "numeric", month: "short" })} – ${day(w.end)}` : day(c.week_ending)],
    ["Home city", String(c.facts.home_city ?? "–")],
    ["First activity seen", day(c.facts.first_activity_seen as string, { month: "long", year: "numeric" })],
  ];
}

export const statusOf = (s: string) => STATUS[s] ?? { dot: "", label: s };
