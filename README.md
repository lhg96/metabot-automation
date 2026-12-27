# 🧬 MetaboT-Automation — Automated Bio-Metabolomics Analysis

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-1C3C3C?logo=langchain&logoColor=white)
![FAISS](https://img.shields.io/badge/FAISS-Vector%20Store-005CB9?logo=meta&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-WebApp-FF4B4B?logo=streamlit&logoColor=white)
![Tests](https://img.shields.io/badge/tests-97%20passed-brightgreen)
![License](https://img.shields.io/badge/based%20on-MetaboT%20Apache--2.0-blue)

> **Version**: **v2** (2026-12-27) — extends the v1 pipeline with **8 Bio-API tools**, a **federated SPARQL fallback** (ENPKG → ChEBI → Wikidata), and an **accumulating Knowledge Base v2** (RAG). See the [upgrade plan & results](docs/UPGRADE_PLAN_v2.md).
>
> **"Upload an analysis request form, and an AI agent queries, validates, and cross-checks the literature — then generates the final report automatically."**
>
> 📌 **Repository**: https://github.com/lhg96/metabot-automation (public)
> 🌐 **Live demo**: https://metabot.okkorea.net — *proposal demo mode* (pick one of 5 samples → replay the pipeline; no real API calls)
> 🖼️ **Poster**: [`assets/poster.png`](assets/poster.png) · 🗺️ **Architecture diagram**: [`assets/architecture.png`](assets/architecture.png) (interactive: [`docs/architecture.html`](docs/architecture.html)) · 📄 Briefing: [`docs/브리핑_보고서.md`](docs/브리핑_보고서.md)

---

| ![MetaboT-Automation Poster](assets/poster.png) |
|:---:|
| *Project overview poster — request intake → automated analysis → final report* |

## 📖 About

MetaboT-Automation is built on the [MetaboT](https://github.com/HolobiomicsLab/MetaboT) open-source project (HolobiomicsLab, Apache-2.0) and its LangGraph multi-agent architecture, extended into a practical **"request intake → automated processing → final report"** pipeline for research labs, clinical settings, and food-industry practitioners.

### Why this exists

- LC-MS metabolomics data is huge — the ENPKG knowledge graph alone holds ~**150 million triples**. Without SPARQL and ontology expertise, practitioners cannot query it directly.
- Conventional metabolomics workflows depend on **expert manual labor** (tool usage + literature search + report writing), taking **hours to days per sample**.
- Chatbot-style Q&A does not fit real business processes that need a **result document**, not a conversation.

### What you get

**Not a chatbot — a tool.** Practitioners upload files, press **▶ Run Analysis**, and the pipeline runs end-to-end: a downloaded report, an identified-metabolite table, and a Volcano Plot dashboard come out the other side.

## 🚀 Quickstart

```bash
# 1) Create a Python 3.11 virtual environment
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2) Set credentials (see Environment Variables below)
export DEEPSEEK_API_KEY="sk-..."      # required for the pipeline
export OPENAI_API_KEY="sk-..."        # optional — enables KB v2 embeddings

# 3) Generate mock data for UI testing (30 metabolites)
python generate_mock_data.py

# 4) Start the backend (dashboard + API)
python -m uvicorn backend_app:app --host 127.0.0.1 --port 8502
# → http://localhost:8502

# 5) Or run the CLI pipeline directly
python -m app.core.main \
  -c "Analyze the uploaded request form and LC-MS data and generate the final analysis report." \
  -f samples/의뢰서_T_coffeoides.md samples/LCMS_T_coffeoides.csv
# → final_report.md written to the session directory
```

## 🖥️ Usage

1. **Main dashboard** — upload the request form (PDF/TXT) + LC-MS peak table (CSV), then press **▶ Run Analysis**.

| ![Usage — main dashboard](assets/screens/usage-main.png) |
|:---:|
| *Main screen: file upload and pipeline launch* |

2. **Live run** — the dashboard shows real-time status across the 6 pipeline stages.

| ![Usage — pipeline run](assets/screens/usage-run.png) |
|:---:|
| *Pipeline execution: stage-by-stage live progress* |

3. **Result** — identified-metabolite table, Volcano Plot (log₂FC × −log₁₀p), and report preview/download.

| ![Usage — analysis result](assets/screens/usage-result.png) |
|:---:|
| *Result view: metabolite table, Volcano Plot, and report preview* |

## ✨ Features

| Area | Feature | Details |
|---|---|---|
| Input | Unstructured request-form parsing | Extracts research purpose, sample type, detected compounds, and requested items from PDF/TXT/MD into structured JSON |
| Input | MS data summarization | CSV/TSV/XLSX → row count, columns, m/z & RT ranges, top-feature statistics |
| Query | **Korean→English entity mapping** | serum→serum, 포도당→glucose (CHEBI:17634): 70+ dictionary terms + Wikidata search fallback — Korean keywords can query the knowledge graph directly |
| Query | Knowledge-graph mining | Auto-generated SPARQL against ENPKG (1,600 plant extracts), with ReAct self-correction on query errors |
| Query | **Federated SPARQL fallback** (v2) | When ENPKG returns 0 hits, falls back sequentially to ChEBI → Wikidata; results are auto-tagged with `fallback_endpoint` provenance |
| Query | **8 Bio-API tools** (v2) | **PubChem** (ID cross-validation) · **ChEMBL activity** (full IC50/inhibition sweeps) · **KEGG** (metabolic pathways) · **UniProt** (proteins) · **GNPS extended** (SMILES resolve + mass spectra) |
| Bio-activity | ChEMBL target linkage | IC50 / inhibition rates against ChEMBL targets (Leishmania, Trypanosoma, etc.) |
| Output | **Accumulating RAG reports** (KB v2) | KG results + OpenAlex paper evidence + **KB v2 accumulated knowledge** (unified search across 3 FAISS collections) → Korean-language academic/medical report (.md); completed analyses are auto-ingested back into the KB |
| Output | Dashboard | Live pipeline status (6 stages) + identification table + **Volcano Plot** (log₂FC × −log₁₀p) + report preview/download |

## 🏗️ Architecture

- **Orchestration**: LangGraph `StateGraph` — 7 agent nodes
  (`FileParser_agent → Entry_Agent → Validator → supervisor → {ENPKG_agent, Sparql_query_runner} → ReportGenerator`)
- **LangGraph state extensions**: `parsed_request` (structured request JSON) · `korean_mappings` (Korean→ontology mappings) · `report` (final markdown)
- **LLM**: DeepSeek (`deepseek-v4-flash`) via OpenAI-compatible `tools` — no legacy function-calling dependency
- **Knowledge graph**: public ENPKG SPARQL endpoint (`enpkg.commons-lab.org`)
- **Entity resolution**: Wikidata · ChEMBL · NPC Classifier · GNPS + a custom Korean mapping layer
- **Literature RAG**: OpenAlex API (free, no key) — collects paper titles/DOIs/abstracts and cites them in the report
- **Frontend**: AI-Automation-Studio-style light-mode dashboard (static HTML/CSS/JS + locally vendored Plotly — zero external requests)
- **Backend**: FastAPI (`POST /api/analyze`, `GET /api/jobs/{id}` polling) — asynchronous job execution

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          INPUT LAYER                                        │
│   Request form (PDF/TXT/MD)          LC-MS peak table (CSV/TSV/XLSX)        │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                LANGGRAPH MULTI-AGENT PIPELINE (7 nodes)                     │
│                                                                             │
│  FileParser_agent ──▶ Entry_Agent ──▶ Validator ──▶ supervisor              │
│      │ structured                                  │                        │
│      │ request JSON                        ┌──────┴───────┐                │
│      │                                     ▼              ▼                │
│      │                             ENPKG_agent     Sparql_query_runner     │
│      │                             ┌── Bio-API tools (v2, 8):              │
│      │                             │   PUBCHEM_LOOKUP / _COMPOUND_INFO     │
│      │                             │   CHEMBL_ACTIVITY_SEARCH              │
│      │                             │   KEGG_LINK / KEGG_PATHWAY_LIST       │
│      │                             │   UNIPROT_SEARCH                      │
│      │                             │   SMILES_RESOLVER /                   │
│      │                             │   MASS_SPECTRUM_SEARCH                │
│      │                             └── Federated SPARQL fallback (v2)      │
│      ▼                                     ENPKG → ChEBI → Wikidata         │
│  Korean→ontology entity mapping                                             │
│                                   │                                         │
│                                   ▼                                         │
│                          ReportGenerator ──▶ KB v2 context injection        │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          OUTPUT LAYER                                       │
│   Final analysis report (.md)   Identified-metabolite table   Dashboard     │
│   └─ completed analyses auto-ingested into KB v2 (accumulating loop)        │
└─────────────────────────────────────────────────────────────────────────────┘
```

> 🗺️ **Full visual diagram** — a rendered dark-theme architecture figure is available at
> [`assets/architecture.png`](assets/architecture.png), and the interactive HTML version
> (pan/zoom-free standalone SVG) at [`docs/architecture.html`](docs/architecture.html).

## 🔬 Bio-API Tools (v2) — 8 tools

All 8 tools are registered on `ENPKG_agent` (alongside the existing `TARGET_RESOLVER` — ChEMBL target resolution). They follow a uniform BaseTool pattern (Pydantic `args_schema` + `requests.get(timeout)` + `RequestException` → error JSON) and are covered by 37 unit tests in `app/core/agents/enpkg/tests_bio_tools/`.

| # | Tool name | API | Purpose | File |
|---|---|---|---|---|
| 1 | `PUBCHEM_LOOKUP` | PubChem PUG-REST | Compound name/InChIKey → CID resolution (ID cross-validation) | `app/core/agents/enpkg/tool_pubchem.py` |
| 2 | `PUBCHEM_COMPOUND_INFO` | PubChem PUG-REST | CID → molecular formula, mass, IUPAC name, and other properties | `app/core/agents/enpkg/tool_pubchem.py` |
| 3 | `CHEMBL_ACTIVITY_SEARCH` | ChEMBL REST `/activity` | Full IC50 activity records per target (compound ID, IC50, units, SMILES) | `app/core/agents/enpkg/tool_chembl_activity.py` |
| 4 | `KEGG_LINK` | KEGG REST (`rest.kegg.jp`) | Compound (ID/name) → linked metabolic pathways | `app/core/agents/enpkg/tool_kegg.py` |
| 5 | `KEGG_PATHWAY_LIST` | KEGG REST | List KEGG pathways per organism | `app/core/agents/enpkg/tool_kegg.py` |
| 6 | `UNIPROT_SEARCH` | UniProt REST (`rest.uniprot.org`) | Protein search — accession, name, organism, function summary | `app/core/agents/enpkg/tool_uniprot.py` |
| 7 | `SMILES_RESOLVER` | GNPS2 API | SMILES → InChIKey conversion (pre-processing before spectrum search) | `app/core/agents/enpkg/tool_gnps_extended.py` |
| 8 | `MASS_SPECTRUM_SEARCH` | GNPS library | InChIKey → mass-spectrum similarity candidates (library ID, accession) | `app/core/agents/enpkg/tool_gnps_extended.py` |

## 🔀 Federated SPARQL Fallback (v2)

Compensates for the limits of a single ENPKG endpoint (zero hits, timeouts) with a sequential fallback chain:

```
[Query] Korean question + resolved entities
   │
   ▼
① ENPKG (enpkg.commons-lab.org) ── schema-based SPARQL generation & execution
   │ 0 hits or failure
   ▼
② ChEBI (rdf.ebi.ac.uk/sparql/chebi) ── ChEBI-specific query template
   │ 0 hits or failure
   ▼
③ Wikidata (query.wikidata.org) ── Wikidata-specific query template
```

- **Implementation**: `app/core/agents/sparql/tool_sparql.py` — `FALLBACK_ENDPOINTS` (guaranteed ChEBI → Wikidata order) and per-endpoint query templates (`FALLBACK_QUERY_TEMPLATES`) held as constants
- **`run_federated_fallback(question, entities)` helper**: extracts a search term (`_extract_search_term`), then runs ChEBI → Wikidata in order, adopting the first endpoint that returns bindings (if all fail or come back empty, returns `(None, None)` — the original ENPKG flow is untouched)
- **Provenance marking**: when a fallback yields results, the response records `fallback_used` (endpoint name) and `fallback_endpoint` (URL), and the LLM answer explicitly states it was *"retrieved from the '<fallback>' fallback endpoint"* — preventing opaque provenance
- **Tests**: `app/core/tests/test_federated_sparql.py`

## 🧠 Knowledge Base v2 — Accumulating RAG (`app/core/kb/`)

A persistent FAISS vector store that **continuously accumulates** analysis results, papers, and ontology terms (coexists losslessly with the legacy `app/data/faiss_db`).

```
app/core/kb/
├── vector_store.py   # KnowledgeBaseStore — FAISS collection management (persistent: app/data/kb/)
├── ingest.py         # Ingestors — ingest_analysis_result / ingest_papers / ingest_ontology_terms
├── retriever.py      # KnowledgeBaseRetriever — unified search across 3 collections + context formatting
└── tests_kb/         # Integration tests (KB_ROOT injected into a temp directory)
```

| Collection | Contents | Location |
|---|---|---|
| `papers` | OpenAlex paper abstracts | `app/data/kb/papers` |
| `analysis_results` | Identification results, final reports | `app/data/kb/analysis_results` |
| `ontology` | Ontology terms | `app/data/kb/ontology` |

- **3 separated collections** — each collection has its own index and accumulates/searches independently
- **`KB_ROOT` env var** — overrides the store root path (default `app/data/kb`; used to inject a temp directory in tests)
- **Graceful degrade** — embeddings require `OPENAI_API_KEY`; **without the key the store is disabled** and the workflow quietly passes through. The v1 pipeline works fine without the KB
- **No new dependencies** — faiss-cpu, langchain_community, langchain_openai are all already in requirements

## 🔗 Pipeline Integration (v2)

Two integration points connecting KB v2 to the LangGraph workflow (`app/core/workflow/langraph_workflow.py`):

1. **KB context injection at the report node** — before `report_generator_node` runs, `_build_kb_context()` performs a unified 3-collection search (`KnowledgeBaseRetriever.search`) using identified compound candidates + the question, and injects the results as `kb_context` into the report-generation prompt. **The more knowledge accumulates, the better the reports get.**
2. **Auto-ingestion hook** — immediately after report generation, `_ingest_report_to_kb()` calls `ingest_analysis_result()` to load identification results and the final report into the `analysis_results` collection.

> 🛡️ **Safety**: both hooks swallow exceptions when the KB is disabled or fails — they can never crash the workflow.

Further design details: [`docs/AUTOMATION_ARCHITECTURE.md`](docs/AUTOMATION_ARCHITECTURE.md) §7 · [`docs/UPGRADE_PLAN_v2.md`](docs/UPGRADE_PLAN_v2.md)

### 🗺️ Visual Architecture Diagram

An interactive dark-themed SVG diagram of the full system — WebApp/FastAPI entry points, the 7-agent LangGraph pipeline, v2 Bio-API tools, the federated SPARQL fallback, and the accumulating Knowledge Base — is available at [`docs/architecture.html`](docs/architecture.html):

```bash
open docs/architecture.html   # macOS (xdg-open on Linux)
```

## 📊 Sample Data

`generate_mock_data.py` instantly creates mock data (30 metabolites) for UI testing; real demo files live in `samples/`.

| File | Description |
|---|---|
| `samples/의뢰서_T_coffeoides.md` | Korean analysis request-form example (*Tabernaemontana coffeoides* seed extract; alkaloid ID + Leishmania bio-activity) |
| `samples/LCMS_T_coffeoides.csv` | LC-MS feature-table example (15 features: m/z, RT, intensity, annotations) |
| `samples/mock_metabolomics_data.csv` | Mock statistics for the Volcano Plot (30 rows, log₂FC / p-value) |
| `samples/leishmania_ic50_molecules.csv` | Real ENPKG query results (InChIKeys of Leishmania-target compounds with ChEMBL IC50 < 500 nM) |
| `samples/final_report.md` | **Actual pipeline output** — auto-generated Korean academic report example (T. coffeoides, run 2026-08-11) |
| `samples/pipeline_result_*.csv` | Pipeline SPARQL result CSVs (700+ SIRIUS structure annotations) |

> 📈 **Measured result example**: "negative-mode LC-MS feature count" = **364,967** / "Leishmania IC50 < 500 nM compounds" = InChIKey list CSV (real ENPKG query, 2026-08-11)

## 💼 Use Cases

- **Research labs** — automate requests for compound ID and bio-activity screening of plant/microbial extracts
- **Clinical / medical** — targeted serum-metabolite queries (glucose, cholesterol, amino acids, etc.) with reports
- **Food & functional ingredients** — metabolite profiles and literature-backed reports for functional raw materials
- **CRO / contract analysis** — request intake → automated report draft → expert review

## 💡 Expected Impact

| Metric | Before | After |
|---|---|---|
| Request turnaround | hours–days per sample | **minutes** (pipeline automation) |
| Korean request forms | manual ontology translation | **automated domain-term ontology mapping** |
| Report drafting | expert-written from scratch | auto-drafted; experts focus on **review & approval** (quality gate) |
| Traceability | ad-hoc citations | **DOI-cited evidence on every query result** — reproducible and auditable |

## 🗺️ Roadmap

| Phase | Scope |
|---|---|
| Phase 1 (current) | ENPKG-targeted demo complete — request parsing → Korean mapping → query → report |
| Phase 2 | Custom knowledge-graph integration (in-house data), PDF/DOCX report export |
| Phase 3 | Built-in statistics (Volcano · PCA), batch/scheduled automation, multi-request management |

## 🧪 Testing

```bash
# Run from the repo root with the venv activated
python -m pytest app/ -q
```

- **Result**: **97 passed / 1 failed** (as of 2026-12-27)
- **The 1 pre-existing failure**: `test_search_nodes_falls_back_to_env_openai_key` — the test requires the `OPENAI_API_KEY` environment variable, which is unset in CI/local environments. It is a **pre-existing failure**, not a v2 regression, and passes once the key is set.
- v2 test additions: 37 Bio-API tool tests (`app/core/agents/enpkg/tests_bio_tools/`), federated SPARQL fallback (`app/core/tests/test_federated_sparql.py`), KB integration (`app/core/kb/tests_kb/`)

## ⚙️ Environment Variables

| Variable | Purpose | Notes |
|---|---|---|
| `DEEPSEEK_API_KEY` | Main LLM (DeepSeek) — all pipeline nodes | Pipeline cannot run without it |
| `OPENAI_API_KEY` | Embeddings (OpenAIEmbeddings) — **enables KB v2** and legacy FAISS schema search | Without it, KB gracefully degrades (disabled; workflow continues) |
| `KG_ENDPOINT_URL` | Override the ENPKG SPARQL endpoint | Default `https://enpkg.commons-lab.org/graphdb/repositories/ENPKG` |
| `KB_ROOT` | Override the KB v2 vector-store root path | Default `app/data/kb` (temp-directory injection for tests) |

## 📁 Project Structure

```
metabot-automation/
├── app/
│   ├── core/
│   │   ├── agents/
│   │   │   ├── enpkg/                  # (v2) 8 Bio-API tools + 37 unit tests
│   │   │   │   ├── tool_pubchem.py         # PUBCHEM_LOOKUP, PUBCHEM_COMPOUND_INFO
│   │   │   │   ├── tool_chembl_activity.py # CHEMBL_ACTIVITY_SEARCH
│   │   │   │   ├── tool_kegg.py            # KEGG_LINK, KEGG_PATHWAY_LIST
│   │   │   │   ├── tool_uniprot.py         # UNIPROT_SEARCH
│   │   │   │   ├── tool_gnps_extended.py   # SMILES_RESOLVER, MASS_SPECTRUM_SEARCH
│   │   │   │   └── tests_bio_tools/
│   │   │   ├── sparql/
│   │   │   │   └── tool_sparql.py      # (v2) federated fallback: ENPKG → ChEBI → Wikidata
│   │   │   └── ...                     # FileParser, Entry, Validator, supervisor, report nodes
│   │   ├── kb/                         # (v2) Knowledge Base v2
│   │   │   ├── vector_store.py             # KnowledgeBaseStore (persistent FAISS)
│   │   │   ├── ingest.py                   # paper / analysis-result / ontology ingestors
│   │   │   ├── retriever.py                # unified 3-collection retriever
│   │   │   └── tests_kb/
│   │   ├── workflow/
│   │   │   └── langraph_workflow.py    # LangGraph StateGraph + KB hooks (v2)
│   │   └── main.py                     # CLI entry point
│   └── data/
│       ├── kb/                         # (v2) KB v2 persistent store (papers/analysis_results/ontology)
│       └── faiss_db/                   # legacy FAISS store (coexists losslessly)
├── assets/
│   ├── poster.png                      # project poster
│   └── screens/                        # usage screenshots
│       ├── usage-main.png
│       ├── usage-run.png
│       └── usage-result.png
├── samples/                            # demo request forms, LC-MS data, sample report
├── docs/                               # architecture docs, upgrade plan, briefing
├── backend_app.py                      # FastAPI backend (POST /api/analyze, GET /api/jobs/{id})
├── serve_demo.py                       # static demo server (proposal demo mode)
├── index.html / design/ / src/ / demo_data/   # static demo site
├── streamlit_webapp/                   # Streamlit web app
├── generate_mock_data.py               # mock data generator (30 metabolites)
└── requirements-metabot.txt            # dependencies
```

## 📝 Changelog

| Version | Date | Changes |
|---|---|---|
| **v2** | 2026-12-27 | 8 Bio-API tools added (PubChem · ChEMBL activity · KEGG · UniProt · GNPS extended); federated SPARQL fallback (ENPKG→ChEBI→Wikidata via `run_federated_fallback`); KB v2 accumulating RAG (`app/core/kb/`, 3 FAISS collections); report-node KB context injection + auto-ingestion hooks — tests: 97 passed / 1 failed (pre-existing) |
| v1 | 2026-08-11 | Request parsing → Korean mapping → ENPKG SPARQL query → OpenAlex RAG report pipeline (commit `b96df3d`) |

## 🔭 Future Work

- **Real-endpoint smoke tests for ChEBI/Wikidata** — the federated fallback is currently validated by unit tests (mocks) only; verify query templates and network behavior against `rdf.ebi.ac.uk/sparql/chebi` and `query.wikidata.org`
- **MassSpectrumSearchTool live validation** — confirm GNPS library spectrum lookup with real InChIKey data
- **KB round-trip validation with real data** — verify the full cycle (ingest_analysis_result → KnowledgeBaseRetriever.search → report context injection) end-to-end with a real `OPENAI_API_KEY`

## 📦 Deployment (mac mini 1 — metabot.okkorea.net)

```bash
# 1) Source (clone from GitHub)
git clone https://github.com/lhg96/metabot-automation.git ~/workspace/metabot-automation

# 2) Python environment
python3 -m venv venv && venv/bin/pip install fastapi uvicorn

# 3) Start the static server (demo mode — client-side simulation, no real APIs)
venv/bin/python -m uvicorn serve_demo:app --host 127.0.0.1 --port 8502
# launchd: com.aionlab.metabot (RunAtLoad + KeepAlive)
# tunnel: mini1-news-tunnel config.yml ingress + cloudflared tunnel route dns -f <tunnel-id> metabot.okkorea.net

# 4) Verify
curl -s https://metabot.okkorea.net/ | grep -c "MetaboT-Automation"
```

> For real pipeline integration (DeepSeek/SPARQL), see `backend_app.py` in the local `metabot-sample/` development workspace.

## 📚 Credits & Licenses

- **MetaboT** (base project): HolobiomicsLab, Apache-2.0 — https://github.com/HolobiomicsLab/MetaboT
- **ENPKG data**: Experimental Natural Products Knowledge Graph (1,600 plant extracts, CC-BY family)
- **This repository**: an extended implementation for proposal/demo purposes — adds DeepSeek as the main LLM plus Korean mapping and report-generation layers
