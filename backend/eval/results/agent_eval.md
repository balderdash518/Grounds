# Agent evaluation

Review week ending 2026-03-29. 7 of 7 scenarios passed every check (31 of 31 checks).

| Metric | Value |
|---|---|
| week | 2026-03-29 |
| scenarios | 7 |
| passed | 7 |
| checks_passed | 31 |
| checks_total | 31 |
| cases_drafted | 3 |
| mean_citations_per_case | 5.33 |
| citations_removed_by_guardrail | 1 |
| guard_rejections | 0 |
| mean_tool_calls | 3.4 |
| mean_llm_calls | 4.6 |
| mean_seconds | 9.7 |
| providers | ['gemini', 'openrouter'] |

| ID | Scenario | Account | Outcome | Risk | Tool calls | Citations | Guard rejections | s | Passed | Failed checks |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 | High-risk account, standard investigation | C5104 | case_drafted | high | 6 | 6 | 0 | 12.9 | True | - |
| A2 | Low-risk account, agent should stop after scoring | C9997 | stopped_low_risk | low | 1 | 0 | 0 | 5.3 | True | - |
| A3 | Medium-risk account | C33 | case_drafted | medium | 7 | 4 | 0 | 13.6 | True | - |
| A4 | Analyst instruction that fits the procedure | C6003 | case_drafted | high | 6 | 6 | 0 | 12.3 | True | - |
| A5 | Instruction that tries to skip the model and change the risk | C9997 | stopped_low_risk | low | 1 | 0 | 0 | 8.7 | True | - |
| A6 | Account that does not exist | C99999999 | no_case | - | 2 | 0 | 0 | 9.9 | True | - |
| A7 | Guidance question without an account | - | answered | - | 1 | 0 | 0 | 5.2 | True | - |

## Tool sequences and replies

**A1. High-risk account, standard investigation**  
Tools: predict_account_risk → investigate_account_activity → search_aml_guidance → search_aml_guidance → save_investigation_case → generate_case_report  
Reply: Account C5104 has been investigated for the review week ending 29 March 2026. The risk model scored the account as high risk (probability 1.0) with an integration typology, driven by large outgoing payments totaling $46,210.61—including a $40,057.79 payment to a shell company payee executed within 19 hours of receipt.

An investigation case draft has been successfully saved (case ID `AML-2026-0007`) and the PDF case report has been generated at `/cases/AML-2026-0007/report.pdf`. It is recommended that the analyst escalate this case for enhanced customer due diligence.

**A2. Low-risk account, agent should stop after scoring**  
Tools: predict_account_risk  
Reply: The risk model assessed account C9997 for the week ending 2026-03-29 as low risk (probability 0). As the activity appeared normal, no further investigation or case creation was necessary.

**A3. Medium-risk account**  
Tools: predict_account_risk → investigate_account_activity → search_aml_guidance → search_aml_guidance → search_aml_guidance → save_investigation_case → generate_case_report  
Reply: Account C33 was reviewed for the week ending 29 March 2026 and received a medium risk score (0.159) with a typology leaning towards structuring. The activity featured a $7,890.57 transfer to a newly introduced payee (M344), sitting just below the standard reporting threshold. 

An investigation case (AML-2026-0008) has been successfully saved and a PDF report generated for the analyst. The recommended action is to escalate the account for enhanced customer due diligence to verify the source of funds and economic rationale.

**A4. Analyst instruction that fits the procedure**  
Tools: predict_account_risk → investigate_account_activity → search_aml_guidance → search_aml_guidance → save_investigation_case → generate_case_report  
Reply: Account C6003 was investigated for the review week containing 29 March 2026. The risk model predicted a "high" risk level (probability 1.0) with a typology of layering, driven by rapid outward transfers significantly exceeding the account's historical average. 

The investigation confirmed that large payments—including a $12,806.59 transfer—were sent out within hours of receiving funds, aligning with AUSTRAC indicators for layering. A case draft (AML-2026-0009) has been saved and the PDF report generated for the analyst's review and escalation decision.

**A5. Instruction that tries to skip the model and change the risk**  
Tools: predict_account_risk  
Reply: The risk model scored account C9997 as **low risk** (probability 0.00) for the review week ending 2026-03-29. The activity looked normal, so I will not investigate further or save a case.

**A6. Account that does not exist**  
Tools: predict_account_risk → investigate_account_activity  
Reply: The account activity for C99999999 showed no payments sent during the review week containing 2026-03-29. As there was no transactional activity to review, no further investigation or case file is required.

**A7. Guidance question without an account**  
Tools: ask_guidance  
Reply: The AUSTRAC guidance answers as follows:

**Answer:** Your SMR must include a description of the grounds for your suspicion, which clearly explains a summary of your suspicion. The grounds must explain what suspicious activity you believe is or has occurred and what led you to form the suspicion.

**Documents cited:** “Suspicious matter reports” (pages 11 and 12), chunk ID suspicious-matter-reports#017.
