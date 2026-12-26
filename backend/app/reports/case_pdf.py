"""PDF case report: prediction, facts, grounds for suspicion with numbered citations, questions and decision."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from app.config import get_settings

INK = (20, 35, 29)
MUTED = (90, 103, 96)
SEAL = (140, 29, 43)
LINE = (201, 210, 203)

_REPLACE = {"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"',
            "…": "...", "•": "-", " ": " ", "≤": "<=", "≥": ">=", "→": "->"}


def latin(s) -> str:
    """fpdf2's core fonts are latin-1: replace typographic characters and drop anything else."""
    s = "" if s is None else str(s)
    for a, b in _REPLACE.items():
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


def reports_dir() -> Path:
    p = Path(get_settings().reports_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


class _Report(FPDF):
    def __init__(self, case_id: str):
        super().__init__(format="A4")
        self.case_id = case_id
        self.set_auto_page_break(True, margin=18)
        self.set_margins(18, 18, 18)

    def header(self):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(*SEAL)
        self.cell(0, 5, "GROUNDS  |  AML case report", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 4, latin(f"{self.case_id}  -  Confidential: for the AML/CTF compliance officer"),
                  new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*LINE)
        self.line(18, self.get_y() + 1, 192, self.get_y() + 1)
        self.ln(5)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(*MUTED)
        self.cell(0, 5, latin(f"Decision support only: the analyst makes the reporting decision.  Page {self.page_no()}"),
                  align="C")

    def heading(self, text: str):
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(*INK)
        self.cell(0, 7, latin(text), new_x="LMARGIN", new_y="NEXT")

    def para(self, text: str, size: float = 9.5, color=INK, style: str = ""):
        self.set_font("Helvetica", style, size)
        self.set_text_color(*color)
        self.multi_cell(0, 5, latin(text), new_x="LMARGIN", new_y="NEXT")

    def kv(self, rows: list[tuple[str, str]]):
        for k, v in rows:
            self.set_font("Helvetica", "", 9)
            self.set_text_color(*MUTED)
            self.cell(48, 5.5, latin(k))
            self.set_text_color(*INK)
            self.multi_cell(0, 5.5, latin(v), new_x="LMARGIN", new_y="NEXT")


def _money(x) -> str:
    return "-" if x is None else f"${x:,.2f}"


def write_case_report(case: dict) -> Path:
    pdf = _Report(case["_id"])
    pdf.add_page()
    pr = case.get("prediction", {})
    facts = case.get("facts", {})
    week = case.get("review_week") or {}

    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(*INK)
    pdf.cell(0, 9, latin(f"Account {case['account_id']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.para(case.get("summary", ""), size=10)

    pdf.heading("Case")
    status = case.get("status", "").replace("_", " ")
    pdf.kv([("Case", case["_id"]), ("Status", status),
            ("Review week", f"{week.get('start', '-')} to {week.get('end', '-')}"),
            ("Created", case["created_at"].strftime("%d %b %Y %H:%M") if isinstance(case.get("created_at"), datetime)
             else str(case.get("created_at", ""))),
            ("Agent run", case.get("run_id", "-")),
            ("Recommended by the agent", (case.get("recommended_action") or "-").replace("_", " "))])

    pdf.heading("Model assessment")
    typ = pr.get("typology", {})
    pdf.kv([("Risk", f"{pr.get('risk_probability', 0):.2f} ({pr.get('risk_level', '-')})"),
            ("Thresholds", ", ".join(f"{k} {v:.2f}" for k, v in (pr.get("thresholds") or {}).items())),
            ("Likely pattern", f"{typ.get('label', '-')} ({(typ.get('probabilities') or {}).get(typ.get('label'), 0):.2f})"),
            ("Model", pr.get("model_version", "-"))])
    for f in pr.get("top_factors", []):
        arrow = "raises" if f["direction"] == "up" else "lowers"
        pdf.para(f"- {f['label']}: {f['value']:,.2f} ({arrow} the score by {abs(f['contribution']):.2f} log-odds)",
              size=9, color=MUTED)

    pdf.heading("Facts of the review week")
    pdf.kv([("First activity seen", facts.get("first_activity_seen") or "-"),
            ("Home city", facts.get("home_city") or "-"),
            ("Payments sent", f"{facts.get('payments_sent', '-')} totalling {_money(facts.get('money_out'))}"),
            ("Payments received", f"{facts.get('payments_received', '-')} totalling {_money(facts.get('money_in'))}")])

    pdf.heading("Grounds for suspicion")
    for part in ("who", "what", "when", "where", "why", "how"):
        g = (case.get("grounds") or {}).get(part, {})
        cites = "".join(f" [{n}]" for n in g.get("cites", []))
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*SEAL)
        pdf.cell(0, 5.5, part.capitalize(), new_x="LMARGIN", new_y="NEXT")
        pdf.para(g.get("text", "") + cites)
        pdf.ln(1)

    pdf.heading("Sources")
    for c in case.get("citations", []):
        pdf.para(f"[{c['n']}] {c['doc_title']}, {c.get('section') or ''}, page {c['page']}", size=9, style="B")
        pdf.para(f"\"{c['quote']}\"", size=9, color=MUTED, style="I")
        pdf.ln(1)

    if case.get("questions"):
        pdf.heading("Questions asked of the guidance")
        for q in case["questions"]:
            a = q.get("answer") or {}
            pdf.para(f"Q ({q.get('asked_by', 'analyst')}): {q['question']}", size=9.5, style="B")
            text = " ".join(s["text"] + "".join(f" [{n}]" for n in s.get("cites", [])) for s in a.get("sentences", []))
            pdf.para(text or a.get("message") or "", size=9)
            for c in a.get("citations", []):
                pdf.para(f"  [{c['n']}] {c['doc_title']}, page {c['page']}: \"{c['quote']}\"", size=8, color=MUTED)
            pdf.ln(1)

    pdf.heading("Decision")
    d = case.get("decision")
    if d:
        label = {"escalate": "Escalated to the AML/CTF compliance officer", "request_info": "More information requested",
                 "close": "Closed with no report"}.get(d["option"], d["option"])
        pdf.kv([("Decision", label), ("Reason", d.get("reason", "")), ("Note", d.get("note") or "-"),
                ("By", d.get("decided_by", "")), ("At", str(d.get("decided_at", ""))[:16].replace("T", " "))])
    else:
        pdf.para("Awaiting the analyst's decision.", color=MUTED)

    path = reports_dir() / f"{case['_id']}.pdf"
    pdf.output(str(path))
    return path
