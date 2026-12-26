# RAG evaluation

16 questions (13 answerable, 3 out of scope); top-k 6, minimum score 0.82, model gemini-3.5-flash-lite.

| Metric | Value |
|---|---|
| hit_at_k | 1.0 |
| mrr | 1.0 |
| answer_correct | 1.0 |
| phrase_recall | 1.0 |
| refusal_correct | 1.0 |
| false_refusals | 0 |
| citation_precision | 0.967 |
| citations_kept | 29 |
| citations_removed | 1 |
| cited_expected_doc | 1.0 |
| mean_seconds | 1.77 |
| score_in_scope_min | 0.8515 |
| score_out_of_scope_max | 0.7928 |

| ID | Category | Top score | Refused | Hit@k | Phrases | Citations kept/removed | Correct | s |
|---|---|---|---|---|---|---|---|---|
| Q01 | factual | 0.899 | False | True | 2/2 | 2/0 | True | 2.3 |
| Q02 | factual | 0.852 | False | True | 2/2 | 2/0 | True | 1.79 |
| Q03 | factual | 0.901 | False | True | 4/4 | 2/0 | True | 1.63 |
| Q04 | factual | 0.877 | False | True | 2/2 | 2/0 | True | 2.1 |
| Q05 | factual | 0.873 | False | True | 2/2 | 4/0 | True | 2.54 |
| Q06 | procedural | 0.884 | False | True | 1/1 | 2/0 | True | 2.21 |
| Q07 | procedural | 0.876 | False | True | 2/2 | 3/1 | True | 1.69 |
| Q08 | factual | 0.871 | False | True | 1/1 | 1/0 | True | 1.57 |
| Q09 | factual | 0.893 | False | True | 1/1 | 3/0 | True | 3.05 |
| Q10 | procedural | 0.898 | False | True | 1/1 | 1/0 | True | 1.67 |
| Q11 | factual | 0.894 | False | True | 1/1 | 3/0 | True | 2.28 |
| Q12 | applied | 0.864 | False | True | 1/1 | 2/0 | True | 1.65 |
| Q13 | applied | 0.889 | False | True | 1/1 | 2/0 | True | 2.68 |
| Q14 | out_of_scope | 0.793 | True | - | - | -/- | True | 0.36 |
| Q15 | out_of_scope | 0.767 | True | - | - | -/- | True | 0.38 |
| Q16 | out_of_scope | 0.734 | True | - | - | -/- | True | 0.35 |

## Answers

**Q01. How soon must a suspicious matter report be submitted?**  
A suspicious matter report relating to terrorism must be submitted within 24 hours of you forming the suspicion. For all other matters, reports must be submitted within three business days of forming the suspicion.

**Q02. What is tipping off, and what does it stop a bank from doing?**  
Tipping off prohibitions mean you must not tell anyone information about an SMR if it would or could reasonably be expected to prejudice a current or future investigation. It stops a bank from telling a customer they stopped providing services because of suspicious activity, or that they submitted an SMR.

**Q03. Which key elements should the grounds for suspicion in an SMR answer?**  
Your grounds for suspicion should aim to answer six essential key elements including who, what, where, when, why, and how.

**Q04. Should a bank submit an SMR when a customer keeps payments under $10,000?**  
Yes, examples of when to submit an SMR include if a customer tries to structure their payments in amounts under $10,000. You should submit an SMR when you suspect on reasonable grounds that they want to avoid threshold transaction reporting obligations.

**Q05. When must a reporting entity apply enhanced customer due diligence?**  
You must apply enhanced customer due diligence in all circumstances set out in this section. Enhanced customer due diligence is required if you must submit a suspicious matter report regarding the customer and intend to continue providing a designated service. You must also conduct enhanced customer due diligence if the customer's money laundering and terrorism financing risk is high. Furthermore, you must conduct enhanced customer due diligence if certain persons are physically present or formed in a high-risk jurisdiction.

**Q06. What enhanced customer due diligence measures can a bank apply to a high-risk customer?**  
Banks can apply enhanced customer due diligence by collecting and verifying more KYC information about the customer. Banks can also conduct more in-depth customer monitoring and analysis of transactions and behaviours.

**Q07. What steps should staff follow after noticing an unusual transaction?**  
Staff must take steps to respond to unusual transactions and behaviour that they identify. Then staff should check information they currently hold, such as reviewing existing records. After reviewing the activity and held information, staff are expected to take steps to appropriately mitigate and manage any ML/TF risks.

**Q08. Is a reporting entity protected from liability for information it gives in an SMR?**  
The AML/CTF Act protects a reporting entity from liability when information is provided in an SMR.

**Q09. What details must not be included in a suspicious matter report?**  
You must not include dummy data, or things like ‘N/A’, ‘unknown’ or ‘not provided’ in your reports. Reports must also not include abbreviations, titles or other notations when reporting the full name. Tax file numbers must not be disclosed in reports submitted to us.

**Q10. Can a bank end its relationship with a customer after submitting an SMR?**  
A bank is not required to end its relationship with a customer after submitting an SMR, as "You don’t have to end your relationship with a customer if you submit an SMR."

**Q11. What does the national risk assessment say about cash as a channel for money laundering?**  
Cash is a mainstay of money laundering in Australia and abroad, and is exploited for its anonymity, accessibility, widespread acceptance and availability. Common cash-related money laundering methodologies include structuring, third-party deposits, co-mingling by cash-intensive businesses, money mules and bulk cash smuggling. The use of cash as a store of value mechanism will continue to pose a very high money laundering vulnerability over the next three years.

**Q12. Which indicators does this activity match, and what should the analyst consider next?**  
The activity matches the scam indicator where a customer makes rapid domestic funds transfers from their account following the receipt of apparently stolen funds. It also matches the indicator where a customer has transactions that are inconsistent with their profile.

**Q13. What information should the grounds for suspicion include for this case?**  
An effective grounds for suspicion clearly explains: a summary of your suspicion Your grounds for suspicion should also aim to answer six essential key elements including: • who: names of individuals involved in the suspicious activity

**Q14. What is the company tax rate for small businesses in Australia this year?**  
_Refused: not covered by the loaded documents._

**Q15. How do I reset my internet banking password?**  
_Refused: not covered by the loaded documents._

**Q16. Which team won the 2022 FIFA World Cup?**  
_Refused: not covered by the loaded documents._
