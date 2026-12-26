"use client";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, day, STATUS } from "@/lib/api";

type Overview = { latest_week: string | null; queue: number; awaiting: number; open_cases: { case_id: string; account_id: string; status: string }[] };
type Week = { week_ending: string; week: number; accounts: number; high: number; medium: number };

export function Sidebar() {
  const path = usePathname();
  const params = useSearchParams();
  const router = useRouter();
  const [ov, setOv] = useState<Overview | null>(null);
  const [weeks, setWeeks] = useState<Week[]>([]);

  useEffect(() => {
    const load = () => api<Overview>("/overview").then(setOv).catch(() => {});
    load();
    api<Week[]>("/weeks").then(setWeeks).catch(() => {});
    const t = setInterval(load, 15000);
    addEventListener("grounds:changed", load);
    return () => { clearInterval(t); removeEventListener("grounds:changed", load); };
  }, [path]);

  const week = params.get("week") || ov?.latest_week || "";
  const cur = (p: string) => (path.startsWith(p) ? { "aria-current": "page" as const } : {});

  return (
    <aside className="side" aria-label="Main navigation">
      <Link href="/queue" className="logo" style={{ textDecoration: "none" }}>
        <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="9.5" fill="none" stroke="#14231d" strokeWidth="1.4" /><path d="M4 12.5c2.3-2.6 4.7-2.6 7 0s4.7 2.6 7 0" fill="none" stroke="#2f6f5e" strokeWidth="1.4" /><path d="M4 9c2.3-2.6 4.7-2.6 7 0s4.7 2.6 7 0" fill="none" stroke="#a8741a" strokeWidth="1.4" /></svg>
        Grounds
      </Link>
      <div className="navgroup">
        <p>Work</p>
        <Link className="nav-i" href={`/queue${week ? `?week=${week}` : ""}`} {...cur("/queue")}>
          <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M3 4.5h12M3 9h12M3 13.5h7" /></svg>Review queue<span className="badge">{ov?.queue ?? ""}</span>
        </Link>
        <Link className="nav-i" href="/cases" {...(path.startsWith("/cases") || path.startsWith("/investigate") ? { "aria-current": "page" as const } : {})}>
          <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M2.5 5.5h13v9h-13zM6.5 5.5V3.5h5v2" /></svg>Cases
          {ov && ov.awaiting > 0 ? <span className="badge alert">{ov.awaiting}</span> : <span />}
        </Link>
      </div>
      <div className="navgroup">
        <p>Reference</p>
        <Link className="nav-i" href="/guidance" {...cur("/guidance")}>
          <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M3 3.5h5a2 2 0 0 1 2 2v9a1.6 1.6 0 0 0-1.6-1.6H3zM15 3.5h-5" /><path d="M15 3.5v9.4H11.6A1.6 1.6 0 0 0 10 14.5" /></svg>AUSTRAC guidance<span />
        </Link>
      </div>
      {ov && ov.open_cases.length > 0 && (
        <div className="navgroup opencases-wrap">
          <p>Open cases</p>
          <div className="opencases">
            {ov.open_cases.map((c) => (
              <Link key={c.case_id} className="oc" href={`/cases/${c.case_id}`}>
                <span className={`dot ${STATUS[c.status]?.dot ?? ""}`} />
                <span><b>{c.case_id.replace(/^AML-\d{4}-/, "AML-")}</b> {c.account_id}</span>
                <span>{c.status === "info_requested" ? "Info requested" : c.status === "needs_review" ? "Needs review" : "Awaiting you"}</span>
              </Link>
            ))}
          </div>
        </div>
      )}
      <div className="side-foot">
        <select aria-label="Scoring week" value={week} onChange={(e) => router.push(`/queue?week=${e.target.value}`)}>
          {weeks.length === 0 && <option value="">No scored weeks</option>}
          {weeks.map((w) => <option key={w.week_ending} value={w.week_ending}>Week ending {day(w.week_ending)}</option>)}
        </select>
        <div className="me"><span className="av">AN</span>Analyst</div>
      </div>
    </aside>
  );
}
