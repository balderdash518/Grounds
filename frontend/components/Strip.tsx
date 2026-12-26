"use client";
// Money in (above the line) and money out (below) for one account. The dashed ochre lines mark the
// $10,000 reporting threshold; transfers of $5,000–$10,000 are seal red; payments of $10,000+ are ink.
// Amounts use a square-root scale so everyday payments stay visible next to large ones.
import { useMemo, useState } from "react";
import type { Activity } from "@/lib/api";

export type Dot = { d: number; a: number; out: boolean; k: "e" | "n" | "b"; tip?: string };

const SEAL = "#8c1d2b", INK = "#14231d", GREY = "#9aa59e", OCHRE = "#a8741a";

export function fromActivity(act: Activity): { dots: Dot[]; days: number; reviewStart: number } {
  const start = new Date(act.start).getTime();
  const days = (new Date(act.end).getTime() - start) / 86400000;
  const reviewStart = (new Date(act.review_start).getTime() - start) / 86400000;
  const dots = act.transactions.map((t) => {
    const d = (new Date(t.ts).getTime() - start) / 86400000;
    const k: Dot["k"] = t.amount >= act.threshold ? "b" : t.near_threshold ? "n" : "e";
    const when = new Date(t.ts).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
    const amt = Math.round(t.amount).toLocaleString("en-AU");
    const tip = `${when}, ${t.direction} $${amt} ${t.direction === "out" ? "to" : "from"} ${t.counterparty}${t.new_payee ? " (new payee)" : ""}`;
    return { d, a: t.amount, out: t.direction === "out", k, tip };
  });
  return { dots, days, reviewStart };
}

export function Strip({ dots, days, reviewStart, startDate, mini = false, label }: {
  dots: Dot[]; days: number; reviewStart?: number; startDate?: string; mini?: boolean; label: string;
}) {
  const W = mini ? 112 : 1000, H = mini ? 30 : 240, L = mini ? 2 : 70, R = mini ? 2 : 14, pad = mini ? 2 : 24;
  const mid = H / 2, amp = H / 2 - pad;
  const maxA = Math.max(15000, ...dots.map((t) => t.a));
  const x = (d: number) => L + (d / days) * (W - L - R);
  const y = (a: number, out: boolean) => mid + (out ? 1 : -1) * Math.sqrt(Math.min(a, maxA) / maxA) * amp;
  const [tip, setTip] = useState<{ t: string; x: number; y: number } | null>(null);
  const sorted = useMemo(() => [...dots].sort((a, b) => Number(a.k !== "e") - Number(b.k !== "e")), [dots]);
  const ticks = useMemo(() => {
    if (mini || !startDate) return [];
    const s = new Date(startDate);
    const out: { x: number; t: string; anchor: "start" | "middle" | "end" }[] = [];
    for (let w = 0; w <= Math.floor(days / 7); w++) {
      const dd = new Date(s); dd.setDate(dd.getDate() + Math.min(w * 7, days - 1));
      const last = w === Math.floor(days / 7);
      out.push({ x: x(last ? days : w * 7), t: dd.toLocaleDateString("en-AU", { day: "numeric", month: "short" }), anchor: last ? "end" : w ? "middle" : "start" });
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startDate, days, mini]);

  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} width={mini ? W : undefined} height={mini ? H : undefined} id={mini ? undefined : "strip"}
           role="img" aria-label={label} onMouseLeave={() => setTip(null)}>
        {reviewStart !== undefined && (
          <rect className="reviewband" x={x(reviewStart)} y={mini ? 0 : 4} width={x(days) - x(reviewStart)} height={mini ? H : H - 18} />
        )}
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={t.x} x2={t.x} y1={6} y2={H - 14} stroke="#e3e8e4" />
            <text x={t.x} y={H - 1} fontSize={11} fill="#8c978f" textAnchor={t.anchor}>{t.t}</text>
          </g>
        ))}
        {!mini && <>
          <text x={0} y={mid - amp + 4} fontSize={12} fill="#5a6760">Money in</text>
          <text x={0} y={mid + amp} fontSize={12} fill="#5a6760">Money out</text>
          {reviewStart !== undefined && <text x={x(reviewStart) + 6} y={18} fontSize={11} fill={OCHRE}>Review week</text>}
        </>}
        <line x1={L} x2={W - R} y1={mid} y2={mid} stroke={INK} strokeWidth={mini ? 0.8 : 1} />
        {[true, false].map((out) => (
          <line key={String(out)} x1={L} x2={W - R} y1={y(10000, out)} y2={y(10000, out)} stroke={OCHRE}
                strokeWidth={mini ? 0.8 : 1.3} strokeDasharray={mini ? "2 2" : "5 4"} />
        ))}
        {sorted.map((t, i) => {
          const cx = x(t.d), cy = y(t.a, t.out), col = t.k === "n" ? SEAL : t.k === "b" ? INK : GREY;
          return (
            <g key={i}>
              {!mini && <line x1={cx} x2={cx} y1={mid} y2={cy} stroke={t.k === "e" ? "#cdd5cf" : col} strokeWidth={t.k === "n" ? 1.3 : 1} />}
              <circle cx={cx} cy={cy} r={mini ? (t.k === "e" ? 1.3 : 2.2) : t.k === "n" ? 4.6 : t.k === "b" ? 5 : 2.6} fill={col}
                      className={mini ? undefined : "hit"}
                      onMouseMove={mini ? undefined : (e) => setTip({ t: t.tip || "", x: e.clientX, y: e.clientY })} />
            </g>
          );
        })}
      </svg>
      {tip && <div className="tip" style={{ opacity: 1, left: tip.x + 12, top: tip.y - 34 }}>{tip.t}</div>}
    </>
  );
}
