"""The AUSTRAC document collection: source files, served file names and display titles."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Doc:
    file: str            # served file name (no spaces), in seed_data/docs
    source: str          # file name as downloaded into data/docs
    title: str           # full title shown in citations
    short: str           # short name for lists and filters
    publisher_note: str  # where it came from
    url: str


DOCS: list[Doc] = [
    Doc("smr-reference-guide-2025.pdf", "AUSTRAC Suspicious Matter Reporting - Reference Guide December 2025.pdf",
        "Suspicious matter reporting: reference guide", "SMR reference guide", "AUSTRAC, December 2025",
        "https://www.austrac.gov.au/sites/default/files/2025-12/AUSTRAC%20Suspicious%20Matter%20Reporting%20-%20Reference%20Guide%20December%202025.pdf"),
    Doc("suspicious-matter-reports.pdf", "Suspicious matter reports.pdf",
        "Suspicious matter reports", "Suspicious matter reports", "AUSTRAC guidance page",
        "https://www.austrac.gov.au/industry-and-business/obligations-and-guidance/your-amlctf-program/reporting-us/suspicious-matter-reports"),
    Doc("smr-checklist.pdf", "AUSTRAC_suspicious matter reporting_checklist.pdf",
        "Suspicious matter reporting checklist", "SMR checklist", "AUSTRAC",
        "https://www.austrac.gov.au/sites/default/files/2021-04/AUSTRAC_suspicious%20matter%20reporting_checklist.pdf"),
    Doc("smr-factsheet.pdf", "SMR_Factsheet_FINAL_WEB.pdf",
        "Effective suspicious matter reporting factsheet", "Effective SMR factsheet", "AUSTRAC",
        "https://www.austrac.gov.au/sites/default/files/2020-12/SMR_Factsheet_FINAL_WEB.pdf"),
    Doc("banking-indicators.pdf", "Indicators of suspicious activity for the banking sector.pdf",
        "Indicators of suspicious activity for the banking sector", "Banking sector indicators", "AUSTRAC guidance page",
        "https://www.austrac.gov.au/industry-and-business/education-and-resources/publications-and-resources/indicators-suspicious-activity-banking-sector"),
    Doc("enhanced-cdd.pdf", "Enhanced customer due diligence.pdf",
        "Enhanced customer due diligence", "Enhanced customer due diligence", "AUSTRAC guidance page",
        "https://www.austrac.gov.au/industry-and-business/obligations-and-guidance/your-amlctf-program/customer-due-diligence/enhanced-customer-due-diligence"),
    Doc("responding-unusual-transactions.pdf", "Responding to unusual transactions and behaviour.pdf",
        "Responding to unusual transactions and behaviour", "Responding to unusual transactions", "AUSTRAC guidance page",
        "https://www.austrac.gov.au/industry-and-business/obligations-and-guidance/your-amlctf-program/customer-due-diligence/ongoing-customer-due-diligence/responding-unusual-transactions-and-behaviour"),
    Doc("ml-national-risk-assessment-2024.pdf", "2024 AUSTRAC Money Laundering NRA.pdf",
        "Money laundering in Australia: national risk assessment", "National risk assessment 2024", "AUSTRAC, 2024",
        "https://www.austrac.gov.au/sites/default/files/2024-07/2024%20AUSTRAC%20Money%20Laundering%20NRA.pdf"),
]
BY_FILE = {d.file: d for d in DOCS}
