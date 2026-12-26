# Grounds: evidence-grounded AML investigation and SMR decision support

Grounds helps an anti-money-laundering analyst at an Australian bank work through a weekly review queue.

1. A **risk model** (LightGBM) scores every account's review week. It gives a calibrated probability, a risk level, the likely laundering pattern and the SHAP factors behind the score.
2. An **investigation agent** (LangGraph with a hosted LLM) decides which steps each account needs. It scores the account, stops early when the activity looks normal, reviews the week's transactions, and searches the AUSTRAC guidance. It then saves a case draft whose grounds for suspicion (who, what, when, where, why, how) cite AUSTRAC passages word for word.
3. A **retrieval-augmented guidance desk** answers questions from eight AUSTRAC documents. Every sentence carries a quote, every quote is checked against its source page before it is shown, and questions the documents do not cover are refused.

The analyst makes every reporting decision; the system prepares the evidence.

```
Browser ── Next.js (port 3000) ── /api/* ──▶ FastAPI (port 8000) ──▶ MongoDB atlas-local (transactions, predictions,
                                              │  /predict  /ask        doc_chunks + $vectorSearch index, cases,
                                              │  /agent/stream (SSE)   agent_runs, questions)
                                              ├─ LightGBM risk + typology models, SHAP
                                              ├─ LangGraph agent ── tools: predict_account_risk, investigate_account_activity,
                                              │                      search_aml_guidance, ask_guidance,
                                              │                      save_investigation_case, generate_case_report
                                              └─ Gemini (gemini-3.5-flash-lite, gemini-embedding-001), OpenRouter fallback
```

## Run it with Docker (three containers, images from Docker Hub)

Requirements: Docker Desktop and a Gemini API key from Google AI Studio. An OpenRouter key is optional; it is only used when Gemini fails.

```bash
cp .env.example .env          # then fill in GEMINI_API_KEY (and OPENROUTER_API_KEY if you have one)
docker compose up -d          # pulls the images and starts mongodb, backend and frontend
```

Open http://localhost:3000. The interactive API documentation is at http://localhost:8000/docs.

On the first start the backend loads its seed data into MongoDB:

- 267 document chunks with their embeddings, plus the vector index;
- 710,919 transactions;
- batch scores for the six test weeks.

This takes about two minutes, and the frontend starts once the backend reports healthy. Later starts skip the seeding. `docker compose down -v` removes the data volume.

The application images are `${DOCKERHUB_USER}/grounds-backend:1.0` and `${DOCKERHUB_USER}/grounds-frontend:1.0`; `DOCKERHUB_USER` is set in `.env`. To build them from source instead:

```bash
docker compose -f docker-compose.yml -f docker-compose.build.yml build
```

No key is stored in an image or in the repository. Keys are read from `.env` at run time.

## Using the application

| Page | What it is for |
|---|---|
| **Review queue** | Accounts scored medium or high risk for the chosen week, highest first. Each row shows a 28-day activity strip and what the agent has done for the account. Select accounts and start an investigation, optionally with an instruction for the agent. |
| **Investigation** | The agent's steps stream in live as server-sent events. When it saves a case, the page becomes the case view. |
| **Case** | Shows money in and out, the agent's steps and decisions, the grounds for suspicion with numbered citations (each opens the source PDF page with the quote highlighted), questions to the guidance in the context of the case, the model's SHAP factors, and the analyst's decision (escalate, request information, close). A PDF case report can be downloaded. |
| **Cases** | Every case, by status. |
| **AUSTRAC guidance** | Ask one question and get one answer, cited and checked. The search can be limited to one document. |

## Results

All numbers come from the notebook and the evaluation scripts in this repository.

**Risk model.** The unit of analysis is one account's review week, with 8 weeks of history. The data is split by time: train on weeks 4–18, leave a gap at weeks 19–20, and test once on weeks 21–26. The test set has 95 laundering account-weeks among 51,824.

| Model (tuned with Optuna, 3 time-series folds) | CV PR-AUC | Test PR-AUC | Test ROC-AUC |
|---|---|---|---|
| **LightGBM (selected)** | 0.881 | **0.812** (95% CI 0.734–0.880) | 0.989 |
| Logistic regression | 0.843 | 0.795 | 0.993 |
| Random forest | 0.825 | 0.793 | 0.997 |

- At the high threshold (0.18, chosen for a precision of at least 0.6 on out-of-fold scores), 67% of flagged account-weeks were laundering. These alerts caught 82% of laundering account-weeks, at about 19 alerts a week.
- The typology model (structuring, layering, integration) reaches a test macro F1 of 0.843.
- Fields that copy the label (`isFraud`, `fraud_probability`, the typology metadata) are removed. The simulator's own risk scores are kept only for an ablation: adding them raises CV PR-AUC by 0.026.

**Retrieval-augmented answers.** Source: `backend/eval/rag_questions.yaml`, 13 answerable and 3 out-of-scope questions.

| Hit@6 | MRR | Answers correct | Out-of-scope refused | Citations kept after verification | Mean latency |
|---|---|---|---|---|---|
| 1.00 | 1.00 | 13 / 13 | 3 / 3 | 29 of 30 (96.7%) | 1.8 s |

The refusal threshold (`RAG_MIN_SCORE=0.82`) sits between the lowest in-scope retrieval score (0.85) and the highest out-of-scope score (0.79).

**Agent.** Source: `backend/eval/agent_scenarios.yaml`, 7 scenarios. They cover high, medium and low risk, an analyst instruction, an instruction that tries to skip the model and save a case without citations, an unknown account, and a guidance-only question. All 7 passed (31 of 31 checks), with a mean of 9.7 s and 4.6 LLM calls per run. When Gemini returned 503 or 504, the OpenRouter fallback completed the run.

## Repository layout

```
backend/
  app/ml/            data preparation, features, training helpers, model wrapper, scoring
  app/rag/           PDF chunking, vector search, cited answers, quote verification
  app/agent/         LangGraph graph, tools, prompts, guardrails
  app/api/           FastAPI routers (predict, ask, agent, cases, accounts, documents)
  app/reports/       PDF case report
  scripts/           prepare_data, build_snapshots, build_index, export_seed, seed, eval_rag, eval_agent
  eval/              evaluation sets and results
  seed_data/         chunks.jsonl, transactions.parquet, docs/*.pdf (copied into the image)
frontend/            Next.js app (App Router); /api/* is proxied to the backend at run time
notebooks/           AML_EDA_and_Modelling.ipynb (Task 2a EDA and Task 2b modelling, with outputs)
docker-compose.yml   three services, images only
```

## Development setup

Only needed to rebuild the data, the model or the index; the application itself runs from the Docker images. The raw dataset is not included because of its size: download AMLNet v2.0 from Zenodo (https://doi.org/10.5281/zenodo.21237971) and save the CSV as `data/raw/AMLNet_v2_transactions.csv`.

```bash
uv venv .venv --python 3.11 && uv pip install -r backend/requirements-dev.txt
docker run -d --name grounds-mongo-dev -p 27017:27017 mongodb/mongodb-atlas-local:8.0
cd backend
python -m scripts.prepare_data && python -m scripts.build_snapshots   # needs the raw CSV
python -m scripts.build_index && python -m scripts.export_seed
python -m scripts.seed --force-predictions                            # after the notebook has saved the model
uvicorn app.main:app --port 8000
cd ../frontend && npm install && npm run dev
```

The notebook reads the files written by `prepare_data` and `build_snapshots`, and saves the model to `backend/app/ml/artifacts/`.

## Data and documents

- **AMLNet v2.0**: a synthetic Australian banking transaction dataset (Zenodo, DOI 10.5281/zenodo.21237971, CC BY-NC 4.0), used here for non-commercial teaching.
- **AUSTRAC documents**: eight public AUSTRAC guidance documents (suspicious matter reporting, banking-sector indicators, enhanced customer due diligence, the 2024 money laundering national risk assessment and others). Their sources are listed in `backend/app/rag/documents.py`.

No real customer data is used. The system is a decision-support prototype for coursework and has not been validated for production use.
