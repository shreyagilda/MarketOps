# MarketOps - Market Research Operations Intelligence Platform

An enterprise-style market research operations platform built with **Python, Streamlit, SQLite and Pandas**. MarketOps brings research portfolio management, market opportunity analysis, competitor benchmarking, vendor performance, budget tracking and evidence governance into one workspace.

> **Data transparency:** All seeded demonstration data is synthetic. Analytics and insights are generated using documented rules and formulas. No AI or LLM model is used.

## Screenshots

### Executive Dashboard
![Executive Dashboard](screenshots/Screenshot.png)

### Research Portfolio
![Research Portfolio](screenshots/Screenshot%20(1).png)

### Market Intelligence
![Market Intelligence](screenshots/Screenshot%20(2).png)

### Research Findings
![Research Findings](screenshots/Screenshot%20(3).png)

### Vendor Intelligence
![Vendor Intelligence](screenshots/Screenshot%20(4).png)

### Budget & Procurement
![Budget and Procurement](screenshots/Screenshot%20(5).png)

### Insights Studio
![Insights Studio](screenshots/Screenshot%20(6).png)

### Research Workspace
![Research Workspace](screenshots/Screenshot%20(7).png)

### Methodology & Governance
![Methodology and Governance](screenshots/Screenshot%20(8).png)

## Core Modules

| Module | Capabilities |
|---|---|
| Executive Dashboard | Portfolio KPIs, pipeline, spend trends, budget forecasts and priority alerts |
| Research Portfolio | Study management, milestones, progress tracking and risk monitoring |
| Market Intelligence | TAM/SAM/SOM sizing, growth projections, opportunity scoring and competitor benchmarking |
| Research Findings | Evidence-linked findings, confidence, impact, recommendations and prioritisation |
| Vendor Intelligence | Weighted scorecards, rankings, radar comparisons and performance trends |
| Budget & Procurement | Financial commitments, invoices, expenses, utilisation and overspend alerts |
| Insights Studio | Rule-based insights, management summaries and rule explanations |
| Research Workspace | Notes, meeting summaries, decisions, deliverables and action items |
| Methodology & Governance | Scoring formulas, thresholds, assumptions, limitations and data provenance |

## Analytical Capabilities

- **Opportunity prioritisation:** Weighted scoring using market size, growth, competitive intensity and evidence confidence.
- **Market-share validation:** Identifies competitor-share allocations above 100% and reports unallocated share below 100%.
- **Competitor benchmarking:** Compares market share, pricing, features and brand positioning.
- **Evidence traceability:** Links research findings to evidence sources, studies, market segments and competitors.
- **Vendor performance:** Weighted evaluations, rankings and review-based performance trends.
- **Rule-based insights:** Identifies risks, opportunities and data-quality issues with explanations of the rules used.

## Technology Stack

- **Language:** Python
- **Application:** Streamlit
- **Database:** SQLite
- **Analytics:** Pandas
- **Visualisation:** Plotly
- **Testing:** Pytest

## Architecture

```text
MarketOps/
├── app.py
├── requirements.txt
├── marketops/
│   ├── db.py
│   ├── analytics.py
│   ├── pages.py
│   └── ui.py
├── tests/
│   ├── test_core.py
│   └── test_intel.py
├── screenshots/
└── docs/
```

- `db.py` — Database schema, constraints, CRUD operations and synthetic seed data.
- `analytics.py` — Analytical calculations, scoring, risk evaluation and rule-based insights.
- `pages.py` — Application module rendering and workflows.
- `ui.py` — Reusable interface components, styling and visual elements.
- `app.py` — Application entry point and navigation.

## Run Locally

### 1. Clone the repository

```bash
git clone https://github.com/shreyagilda/MarketOps.git
cd MarketOps
```

### 2. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run tests

```bash
python -m pytest -q
```

### 5. Launch the application

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Open `http://localhost:8501` in your browser.

## Data Governance & Methodology

- Seeded records are labelled `synthetic`.
- User-created records default to `unverified`.
- Verified provenance is represented separately.
- Market opportunity weights, scoring tiers and alert thresholds are documented heuristics.
- Insights explain the rules and thresholds behind their generation.
- Demonstration data can be restored through the Governance module.

## Testing

**18 automated tests passed** during local validation.

The test suite covers database operations, analytical functions, market intelligence, findings, vendor trends and application rendering.

## Limitations

- All seeded market figures, competitor profiles, findings and vendor reviews are synthetic illustrations.
- No AI/LLM model or external market-data API is integrated.
- Opportunity scores and risk thresholds are heuristic-based.
- Competitor-share allocations above 100% trigger warnings but are not blocked.
- Findings created before competitor linking was introduced may remain unlinked until edited.
- SQLite deployment is single-user; authentication and audit logging are not implemented.
- Currency is USD, and some ratings and progress values rely on manual judgements.

---

**MarketOps** demonstrates market research operations, commercial analytics, structured evidence management and data governance in a unified application.
