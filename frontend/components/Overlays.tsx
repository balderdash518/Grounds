"use client";
// Toast messages and the right-hand drawer (a source page with the cited lines highlighted, or the model card).
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, money, pct, type Citation, type Doc } from "@/lib/api";

type Marker = { account: string; p: number } | null;
type DrawerState =
  | { kind: "doc"; cite: Citation; page: number; context?: string }
  | { kind: "model"; marker: Marker }
  | null;

const Ctx = createContext<{
  toast: (m: string) => void;
  openCite: (c: Citation, context?: string) => void;
  openModel: (m: Marker) => void;
  docs: Doc[];
}>({ toast: () => {}, openCite: () => {}, openModel: () => {}, docs: [] });

export const useOverlays = () => useContext(Ctx);

export function Overlays({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState<string | null>(null);
  const [drawer, setDrawer] = useState<DrawerState>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const lastFocus = useRef<HTMLElement | null>(null);
  const closeBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => { api<Doc[]>("/documents").then(setDocs).catch(() => {}); }, []);

  const toast = useCallback((m: string) => {
    setMsg(m);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setMsg(null), 2800);
  }, []);
  const open = (s: DrawerState) => {
    lastFocus.current = document.activeElement as HTMLElement;
    setDrawer(s);
    setTimeout(() => closeBtn.current?.focus(), 260);
  };
  const close = useCallback(() => {
    setDrawer(null);
    lastFocus.current?.focus();
  }, []);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  }, [close]);

  const doc = drawer?.kind === "doc" ? docs.find((d) => d.file === drawer.cite.file) : undefined;
  const pages = doc?.pages ?? 999;
  const turn = (dp: number) => drawer?.kind === "doc" &&
    setDrawer({ ...drawer, page: Math.min(pages, Math.max(1, drawer.page + dp)) });

  return (
    <Ctx.Provider value={{ toast, openCite: (c, context) => open({ kind: "doc", cite: c, page: c.page, context }), openModel: (m) => open({ kind: "model", marker: m }), docs }}>
      {children}
      <div className={`scrim${drawer ? " on" : ""}`} onClick={close} />
      <aside className={`drawer${drawer ? " on" : ""}`} aria-hidden={!drawer} role="dialog" aria-modal="true" aria-labelledby="drTitle">
        <div className="dr-head">
          <div>
            <h2 id="drTitle">{drawer?.kind === "doc" ? drawer.cite.doc_title : drawer?.kind === "model" ? "How this score works" : ""}</h2>
            <p>{drawer?.kind === "doc" ? `${doc?.publisher ?? "AUSTRAC"}, page ${drawer.page}${doc?.pages ? ` of ${doc.pages}` : ""}` : drawer?.kind === "model" ? "Risk model card" : ""}</p>
          </div>
          <div className="dr-tools">
            {drawer?.kind === "doc" && <>
              <button className="iconbtn" aria-label="Previous page" onClick={() => turn(-1)} disabled={drawer.page <= 1}>
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M10 3L5 8l5 5" /></svg></button>
              <button className="iconbtn" aria-label="Next page" onClick={() => turn(1)} disabled={drawer.page >= pages}>
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M6 3l5 5-5 5" /></svg></button>
            </>}
            <button className="iconbtn" aria-label="Close" ref={closeBtn} onClick={close}>
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M3.5 3.5l9 9M12.5 3.5l-9 9" /></svg></button>
          </div>
        </div>
        <div className="dr-body">
          {drawer?.kind === "doc" && <DocPage cite={drawer.cite} page={drawer.page} context={drawer.context} />}
          {drawer?.kind === "model" && <ModelCard marker={drawer.marker} />}
        </div>
      </aside>
      <div className={`toast${msg ? " on" : ""}`} role="status" aria-live="polite">{msg}</div>
    </Ctx.Provider>
  );
}

function DocPage({ cite, page, context }: { cite: Citation; page: number; context?: string }) {
  const cited = page === cite.page;
  const ref = useRef<HTMLDivElement>(null);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => setLoaded(false), [cite.file, page]);
  useEffect(() => {
    if (loaded && cited) ref.current?.querySelector(".box")?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [loaded, cited]);
  return (
    <>
      <div className="pdfimg" ref={ref}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/api/documents/${cite.file}/pages/${page}.png`} alt={`${cite.doc_title}, page ${page}`} onLoad={() => setLoaded(true)} />
        {cited && loaded && cite.rects.map((r, i) => (
          <span key={i} className="box" style={{ left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` }} />
        ))}
      </div>
      {cited && <p className="quoteblock">“{cite.quote}”</p>}
      <div className="drfoot">
        <span>{cited ? (cite.rects.length ? `Highlighted where the quote appears on the page${context ? `. Cited in ${context}` : ""}.` : "The quote was verified in the passage text; its position on the page could not be drawn.") : `Cited on page ${cite.page}.`}</span>
        <a className="btn link" href={`/api/documents/${cite.file}#page=${page}`} target="_blank" rel="noreferrer">Open the PDF</a>
      </div>
    </>
  );
}

type Card = {
  model_version: string; algorithm: string; selected_over: string[]; unit: string;
  train_weeks: number[]; test_weeks: number[]; thresholds: Record<string, number>;
  test: Record<string, Record<string, number>>; test_pr_auc_ci95: number[];
  removed_fields: string[]; score_histogram: { bins: number[]; normal: number[]; laundering: number[] };
  typology?: { algorithm: string; test_macro_f1: number };
};

function ModelCard({ marker }: { marker: Marker }) {
  const [card, setCard] = useState<Card | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<Card>("/model/info").then(setCard).catch((e) => setErr(e.message)); }, []);
  if (err) return <p className="err">{err}</p>;
  if (!card) return <p className="loading">Loading the model card…</p>;
  const h = card.score_histogram, W = 520, H = 200, L = 10, B = 170, n = h.normal.length, bw = (W - 2 * L) / n;
  // log scale on counts: normal account-weeks outnumber laundering ones by about 500 to 1
  const top = Math.log10(Math.max(...h.normal, ...h.laundering) + 1);
  const hgt = (c: number) => (Math.log10(c + 1) / top) * 140;
  const X = (v: number) => L + v * (W - 2 * L);
  const t = card.thresholds;
  const test = card.test[card.algorithm] || {};
  return (
    <>
      <section className="sheet block">
        <h2>Where this account sits</h2>
        <p className="sub">Scores of every account-week in the test weeks (log scale). Grey: no laundering. Red: laundering.</p>
        <svg className="model-hist" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Distribution of test scores with the risk thresholds">
          {h.normal.map((c, i) => <rect key={`n${i}`} x={L + i * bw + 1} y={B - hgt(c)} width={bw / 2 - 1} height={hgt(c)} fill="#b9c3bc" />)}
          {h.laundering.map((c, i) => <rect key={`l${i}`} x={L + i * bw + bw / 2} y={B - hgt(c)} width={bw / 2 - 1} height={hgt(c)} fill="#8c1d2b" />)}
          <line x1={L} x2={W - L} y1={B} y2={B} stroke="#14231d" />
          <line x1={X(t.medium)} x2={X(t.medium)} y1={20} y2={B} stroke="#a8741a" strokeDasharray="4 3" />
          <text x={X(t.medium) + 4} y={30} fontSize={11} fill="#a8741a">Medium {pct(t.medium)}</text>
          <line x1={X(t.high)} x2={X(t.high)} y1={20} y2={B} stroke="#8c1d2b" strokeDasharray="4 3" />
          <text x={X(t.high) + 4} y={44} fontSize={11} fill="#8c1d2b">High {pct(t.high)}</text>
          {marker && <>
            <line x1={X(marker.p)} x2={X(marker.p)} y1={58} y2={B} stroke="#14231d" strokeWidth={2} />
            <circle cx={X(marker.p)} cy={58} r={4} fill="#14231d" />
            <text x={marker.p > 0.5 ? X(marker.p) - 6 : X(marker.p) + 6} y={74} fontSize={12} fontWeight={600} fill="#14231d" textAnchor={marker.p > 0.5 ? "end" : "start"}>{marker.account}, {pct(marker.p)}</text>
          </>}
          <text x={L} y={H - 10} fontSize={11} fill="#8c978f">0</text>
          <text x={W - L} y={H - 10} fontSize={11} fill="#8c978f" textAnchor="end">1</text>
        </svg>
        <p className="small muted">Accounts above {pct(t.high)} are high risk; above {pct(t.medium)} they are medium risk and still reviewed. The high threshold was set where at least 6 in 10 flagged account-weeks were laundering in cross-validation; the medium threshold keeps 9 in 10 laundering account-weeks in the queue.</p>
      </section>
      <section className="sheet block">
        <h2>About the model</h2>
        <dl className="kv">
          <dt>Algorithm</dt><dd>{card.algorithm}, chosen over {card.selected_over.join(" and ").toLowerCase()}</dd>
          <dt>Unit scored</dt><dd>{card.unit}</dd>
          <dt>Trained on</dt><dd>Weeks {card.train_weeks[0]} to {card.train_weeks[1]} of the AMLNet simulation</dd>
          <dt>Tested on</dt><dd>Weeks {card.test_weeks[0]} to {card.test_weeks[1]}, kept apart from training</dd>
          {Object.entries(test).slice(0, 6).map(([k, v]) => <FragmentRow key={k} k={k} v={v} />)}
          {card.test_pr_auc_ci95 && <><dt>PR-AUC 95% interval</dt><dd>{pct(card.test_pr_auc_ci95[0])} to {pct(card.test_pr_auc_ci95[1])}</dd></>}
          {card.typology && <><dt>Pattern model</dt><dd>{card.typology.algorithm}, macro F1 {pct(card.typology.test_macro_f1)} on test</dd></>}
          <dt>Removed before training</dt><dd>{card.removed_fields.join(", ")}</dd>
          <dt>Version</dt><dd>{card.model_version}</dd>
        </dl>
      </section>
    </>
  );
}

function FragmentRow({ k, v }: { k: string; v: number }) {
  const show = k.toLowerCase().includes("alerts") ? v.toFixed(1) : k.toLowerCase().includes("money") ? money(v) : v <= 1 ? v.toFixed(3) : v.toFixed(1);
  return <><dt>{k} (test)</dt><dd>{show}</dd></>;
}
