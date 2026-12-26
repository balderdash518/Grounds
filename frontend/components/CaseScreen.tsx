"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { ActivityBlock, CaseHead, caseFacts, DecisionRail, GroundsBlock, QuestionsBlock, StepsBlock, stationsFor, WhyBlock } from "./CaseParts";
import type { Case, Run } from "@/lib/api";

export function CaseScreen({ c, setC, run, live, batch }: {
  c: Case; setC: (c: Case) => void; run: Run | null; live?: boolean; batch?: ReactNode;
}) {
  const steps = run?.steps ?? [];
  return (
    <section className="view on">
      <CaseHead
        crumb={<><Link href="/cases" style={{ color: "inherit" }}>Cases</Link> / Case {c._id}</>}
        title={<>Account <span className="id">{c.account_id}</span></>}
        facts={caseFacts(c)} score={c.prediction.risk_probability} level={c.prediction.risk_level}
        stations={stationsFor(steps.length ? steps : [{ n: 1, title: "", tool: "save_case", status: "done" }], c)}>
        {batch}
      </CaseHead>
      <div className="inv">
        <div>
          <ActivityBlock accountId={c.account_id} asOf={c.week_ending} />
          <StepsBlock steps={steps} started={run?.created_at} instruction={c.instruction} live={live}
            footer={run && <p className="small muted" style={{ marginTop: 8 }}>
              {run.tool_calls} tool calls and {run.llm_calls.length} LLM calls ({[...new Set(run.llm_calls.map((l) => l.model))].join(", ")}) in {Math.round(run.seconds)} s.
              {c.summary ? <span className="instr">Agent’s summary: {c.summary}</span> : null}</p>} />
          <GroundsBlock c={c} />
          <QuestionsBlock c={c} onChange={setC} />
        </div>
        <aside className="rail">
          <DecisionRail c={c} onChange={setC} />
          <WhyBlock factors={c.prediction.top_factors} account={c.account_id} p={c.prediction.risk_probability} />
        </aside>
      </div>
    </section>
  );
}
