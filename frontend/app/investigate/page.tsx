"use client";
// Live agent run: POST /agent/stream and draw each server-sent event as it arrives. Accounts in one request
// are investigated one after another; when a case is saved, the page turns into that case's full view.
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { ActivityBlock, CaseHead, StepsBlock, stationsFor } from "@/components/CaseParts";
import { CaseScreen } from "@/components/CaseScreen";
import { useOverlays } from "@/components/Overlays";
import { api, day, pattern, pct, type Case, type Run, type Step } from "@/lib/api";

type Acc = {
  id: string; state: "waiting" | "running" | "done"; steps: Step[]; outcome?: string; caseId?: string; runId?: string;
  reply?: string; error?: string; pred?: { risk_probability: number; risk_level: string; typology: { label: string; probabilities: Record<string, number> }; week_ending: string };
};

export default function InvestigatePage() {
  return <Suspense><Live /></Suspense>;
}

async function* sse(res: Response) {
  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let i: number;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, i); buf = buf.slice(i + 2);
      let event = "message", data = "";
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) yield { event, data: JSON.parse(data) };
    }
  }
}

function Live() {
  const params = useSearchParams();
  const { toast } = useOverlays();
  const ids = (params.get("accounts") || "").split(",").map((s) => s.trim()).filter(Boolean);
  const asOf = params.get("as_of") || "";
  const note = params.get("note") || "";
  const [accs, setAccs] = useState<Acc[]>(ids.map((id) => ({ id, state: "waiting", steps: [] })));
  const [view, setView] = useState(ids[0]);
  const [follow, setFollow] = useState(true);
  const [cases, setCases] = useState<Record<string, Case>>({});
  const [runs, setRuns] = useState<Record<string, Run>>({});
  const [fatal, setFatal] = useState<string | null>(null);
  const [startedAt] = useState(() => new Date().toISOString());
  const started = useRef(false);

  const patch = (id: string, f: (a: Acc) => Acc) => setAccs((xs) => xs.map((a) => (a.id === id ? f(a) : a)));

  useEffect(() => {
    if (started.current || !ids.length || !asOf) return;
    started.current = true;
    (async () => {
      let res: Response;
      try {
        res = await fetch("/api/agent/stream", { method: "POST", headers: { "content-type": "application/json", accept: "text/event-stream" },
          body: JSON.stringify({ account_ids: ids, as_of: asOf, instruction: note || null }) });
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
      } catch (e) { setFatal((e as Error).message); return; }
      let current = ids[0];
      const finished = new Set<string>();
      const finish = (acc: string, r: { _id?: string; run_id?: string; outcome: string; reply: string; error?: string | null; case_id?: string | null }) => {
        finished.add(acc);
        patch(acc, (a) => ({ ...a, state: "done", outcome: r.outcome, reply: r.reply, error: r.error ?? undefined, caseId: r.case_id ?? a.caseId }));
        api<Run>(`/agent/runs/${r.run_id ?? r._id}`).then((x) => setRuns((m) => ({ ...m, [acc]: x }))).catch(() => {});
        if (r.case_id) api<Case>(`/cases/${r.case_id}`).then((c) => setCases((m) => ({ ...m, [acc]: c }))).catch(() => {});
        dispatchEvent(new Event("grounds:changed"));
      };
      try {
        await consume();
      } catch {
        // The live connection dropped (network change, laptop asleep). The runs carry on in the backend, so
        // follow them through the stored run records instead.
        setFatal("The live connection was interrupted. The agent carries on in the background; results appear here when each account finishes.");
        const since = startedAt;
        for (let tries = 0; tries < 120 && finished.size < ids.length; tries++) {
          await new Promise((r) => setTimeout(r, 5000));
          const recent = await api<Run[]>("/agent/runs?limit=40").catch(() => [] as Run[]);
          for (const r of recent) {
            const acc = r.request.account_id;
            if (acc && ids.includes(acc) && !finished.has(acc) && r.created_at >= since.slice(0, 19)) finish(acc, r as never);
          }
        }
      }
      async function consume() { for await (const { event, data } of sse(res)) {
        if (event === "account_started") {
          current = data.account_id;
          patch(current, (a) => ({ ...a, state: "running" }));
          setFollow((f) => { if (f) setView(current); return f; });
        } else if (event === "run_started") {
          patch(current, (a) => ({ ...a, runId: data.run_id }));
        } else if (event === "step") {
          const acc = current;
          patch(acc, (a) => {
            const steps = a.steps.some((s) => s.n === data.n) ? a.steps.map((s) => (s.n === data.n ? data : s)) : [...a.steps, data];
            return { ...a, steps, pred: data.prediction ?? a.pred };
          });
        } else if (event === "case_saved") {
          const acc = current;
          patch(acc, (a) => ({ ...a, caseId: data.case_id }));
          toast(`Case draft ${data.case_id} saved. Waiting for your decision.`);
        } else if (event === "run_finished") {
          finish(current, data);
        } else if (event === "error") {
          setFatal(data.message);
        }
      } }
    })();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!ids.length || !asOf) return <div className="page"><p className="err">No accounts were given. Start an investigation from the review queue.</p><Link className="btn link" href="/queue">Go to the review queue</Link></div>;

  const a = accs.find((x) => x.id === view) ?? accs[0];
  const batch = ids.length > 1 && (
    <nav className="batch" aria-label="Accounts in this run">
      {accs.map((x) => (
        <button key={x.id} className={`acc${x.id === a.id ? " cur" : ""}`} onClick={() => { setView(x.id); setFollow(false); }}
                style={{ all: "unset", cursor: "pointer" }}>
          <span className={`acc${x.id === a.id ? " cur" : ""}`}>
            {x.state === "running" ? <span className="spin" /> : <span className={`dot ${x.caseId ? "wait" : x.state === "done" ? "new" : ""}`} />}
            {x.id}{x.state === "done" ? `: ${x.caseId ? x.caseId : x.outcome === "stopped_low_risk" ? "stopped early" : x.outcome?.replace(/_/g, " ")}` : x.state === "waiting" ? ": waiting" : ""}
          </span>
        </button>
      ))}
    </nav>
  );

  const c = cases[a.id];
  if (c) return <CaseScreen c={c} setC={(u) => setCases((x) => ({ ...x, [a.id]: u }))} run={runs[a.id] ?? null} batch={batch} />;

  const p = a.pred;
  const facts: [string, string][] = [
    ["Likely pattern", p ? `${pattern(p.typology.label)}, ${pct(p.typology.probabilities[p.typology.label])}` : "Scoring…"],
    ["Review week", `Week containing ${day(asOf)}`],
    ["Status", a.state === "waiting" ? "Waiting for the accounts before it" : a.state === "running" ? "The agent is working" : "Run finished"],
  ];
  return (
    <section className="view on">
      <CaseHead crumb={<><Link href="/queue" style={{ color: "inherit" }}>Review queue</Link> / Investigation</>}
                title={<>Account <span className="id">{a.id}</span></>} facts={facts}
                score={p?.risk_probability} level={p?.risk_level} stations={stationsFor(a.steps, null, a.outcome)}>{batch}</CaseHead>
      <div className="inv">
        <div>
          {fatal && <p className="err">{fatal}</p>}
          <ActivityBlock accountId={a.id} asOf={p?.week_ending ?? asOf} />
          <StepsBlock steps={a.steps} started={startedAt} instruction={note} live />
          {a.state === "done" && (
            <section className="sheet block">
              <h2>{a.error ? "The run stopped with an error" : a.caseId ? `Case ${a.caseId} saved` : "No case drafted"}</h2>
              {a.error && <p className="err">{a.error}</p>}
              {a.reply && <div className="reply"><p className="muted small">The agent’s summary</p><p className="doc">{a.reply}</p></div>}
              {a.caseId && <p style={{ marginTop: 10 }}><span className="spin" /> Loading the case…</p>}
            </section>
          )}
        </div>
        <aside className="rail">
          <section className="sheet decide">
            <h2>Your decision</h2>
            <p className="muted small" style={{ marginTop: 6 }}>
              {a.state !== "done" ? "The decision options appear when the agent has saved a case draft." :
                a.outcome === "stopped_low_risk" ? "The model scored this account below the medium threshold, so the agent stopped without drafting a case. No decision is needed." :
                "No case was saved for this account."}
            </p>
          </section>
        </aside>
      </div>
    </section>
  );
}
