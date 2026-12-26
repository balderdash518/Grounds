"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { CaseScreen } from "@/components/CaseScreen";
import { api, type Case, type Run } from "@/lib/api";

export default function CasePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [c, setC] = useState<Case | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api<Case>(`/cases/${id}`).then((x) => {
      setC(x);
      api<Run>(`/agent/runs/${x.run_id}`).then(setRun).catch(() => {});
    }).catch((e) => setErr(e.message));
  }, [id]);

  if (err) return <div className="page"><p className="err">{err}</p><Link className="btn link" href="/cases">Back to cases</Link></div>;
  if (!c) return <div className="page"><p className="loading">Loading case {id}…</p></div>;
  return <CaseScreen c={c} setC={setC} run={run} />;
}
