# SQAM: Software Requirement Quality & Evolution Analyser Web Application

An end-to-end, full-stack web application for automated software requirements engineering aligned with **ISO/IEC/IEEE 29148:2018** and **IEEE 830** standards. It integrates the core 5-layer quality analysis pipeline (`sqam_analyzer`), the empirical SRS evolution comparison pipeline (`srs_evolution`), and a modern React + TypeScript frontend with a thin FastAPI REST backend.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph Frontend["React 19 + TypeScript + Vite + Tailwind CSS"]
        UI_1["1. Analyse Requirement (5-Layer Stepper)"]
        UI_2["2. Batch / SRS Upload (PDF/MD/TXT/JSON)"]
        UI_3["3. SRS Evolution (vN vs vN+1 Ground Truth)"]
        UI_4["4. Evaluation Dashboard (UAR, RRR, FSR, IPR, APL)"]
        UI_5["5. Settings & LLM/LAYA Judge Switch"]
    end

    subgraph Backend["FastAPI REST API (api/)"]
        API_A["POST /api/analyze"]
        API_B["POST /api/batch/parse & start"]
        API_E["POST /api/evolution/compare"]
        API_M["POST /api/evaluation/run"]
        API_D["POST /api/decision (Layer 5)"]
        API_S["GET & POST /api/settings"]
    end

    subgraph Pipeline["Core SQAM Engine (sqam_analyzer & srs_evolution)"]
        L1["Layer 1: Document Understanding & 7-Attribute Scoring"]
        L2["Layer 2: Contextual False-Positive Filter (LLM or LAYA)"]
        L3["Layer 3: Solution Generation (Surgical Refinement)"]
        L4["Layer 4: Independent 5-Point Validation Audit"]
        L5["Layer 5: Word-Level Diff & Human Decision Dossier"]
        EVO["SRS Evolution: Semantic Alignment & Ground-Truth Matching"]
    end

    Frontend <-->|JSON REST API| Backend
    Backend --> Pipeline
```

---

## 🚀 Quick Start Guide (Windows PowerShell)

### Prerequisites
- **Python 3.11+** or **Python 3.14** (with `fastapi`, `uvicorn`, `pydantic`, `pytest` installed)
- **Node.js v20+** and **npm**

---

### Step 1: Start the FastAPI Backend

Open a PowerShell terminal and run:

```powershell
# Navigate to the workspace directory
cd "E:\LLM vs LAYA PROJECT CODE"

# Start the FastAPI server (runs on http://127.0.0.1:8000)
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

*Interactive API documentation is immediately available at `http://127.0.0.1:8000/docs`.*

---

### Step 2: Start the React Frontend

Open a second PowerShell terminal and run:

```powershell
# Navigate to the frontend directory
cd "E:\LLM vs LAYA PROJECT CODE\frontend"

# Start the Vite development server (runs on http://localhost:5173)
npm run dev
```

Open `http://localhost:5173` in your web browser.

---

## 🧪 Running Automated Tests

### 1. Backend API Tests (FastAPI + TestClient + Mock LLM)
Verifies health checks, 5-layer pipeline execution, Layer 5 human review decisions, batch ingestion, export, and evolution endpoints:

```powershell
cd "E:\LLM vs LAYA PROJECT CODE"
python -m pytest "api\tests\test_api.py" -v
```

### 2. Frontend Unit Tests (Vitest + React Testing Library)
Verifies the word-level diff parser, side-by-side mode toggle, and the 5-layer stepper rendering:

```powershell
cd "E:\LLM vs LAYA PROJECT CODE\frontend"
npm test
```

### 3. Frontend Production Build Check
Validates TypeScript typings, Tailwind CSS compilation, and production bundle generation:

```powershell
cd "E:\LLM vs LAYA PROJECT CODE\frontend"
npm run build
```

---

## 🖥️ Screen Overview

### 1. Analyse Requirement
- Text area for raw software requirement input with sample templates (`REQ-NAV-01`, `REQ-SNS-02`, `REQ-EMG-03`, `REQ-DSH-04`).
- Collapsible document context panel (Domain summary, project glossary, neighboring requirements).
- **Judge Backend Switch**: Toggle between **Standard LLM Reasoning** and **LAYA Binary Decision Judge** with configurable probability threshold.
- Interactive vertical stepper:
  - **Layer 1**: 7-axis SVG Radar Chart of ISO 29148 attribute scores (Unambiguity, Completeness, Consistency, Conformance, Correctness, Singularity, Verifiability/Feasibility) + candidate shortcomings cards.
  - **Layer 2**: Defect evaluations with `JUSTIFIED` or `DISCARDED` badges and contextual reasoning.
  - **Layer 3**: Original vs Refined specification, surgical changes list, and functional intent preservation rationale.
  - **Layer 4**: 5-point independent audit rows (Defect Resolution, No New Ambiguity, No Unwarranted Assumptions, Intent Preserved, Syntax Conformance) with `PASS` / `FAIL` rows and overall `VALIDATED` / `REJECTED` verdict badge.
  - **Layer 5**: Word-level diff viewer (additions in emerald, deletions in rose, inline vs side-by-side toggle), inline manual editor, and reviewer action buttons (**Accept Refinement**, **Reject / Retain Original**, **Edit Manually & Save**).

### 2. Batch / SRS Upload
- Multi-format file ingestion supporting `.pdf`, `.md`, `.txt`, and `.json`.
- Quick benchmark loader for `sample_benchmark.json` and `benchmark_15_projects.json`.
- Live progress indicator during batch execution with cancellation and runtime latency metrics.
- Sortable and filterable table displaying Requirement ID, Statement, Quality Score, Defect Counts, Layer 4 Verdict, and Human Decision.
- One-click **Accept All** and **Reject All** bulk review actions with live status counters (Accepted, Rejected, Edited, Pending).
- Click any row to open the complete 5-layer detail dossier in a slide-over drawer for individual manual editing.
- Export table and results to **JSON**, **CSV**, and publication-ready **PDF** reports with executive summary and sequence order preserved.

### 3. SRS Evolution
- Side-by-side alignment comparing Version N (Working Draft) and Version N+1 (Final Release / Historical Human Revision).
- Browse all 15 versioned benchmark systems (`1_FROG`, `2_SMIRK`, `3_ONEM`, `4_UIC`, etc.) or paste custom draft and release texts.
- Empirical change taxonomy classification (`AMBIGUITY_REDUCTION`, `COMPLETENESS_IMPROVEMENT`, `CONSTRAINT_REFINEMENT`, `CONSISTENCY_CORRECTION`, `EDITORIAL_TEXTUAL`, `UNCHANGED`).
- Semantic correspondence badges: `MATCHED`, `PARTIALLY_MATCHED`, and `NOT_MATCHED` showing whether the pipeline accurately predicted the real historical change made by human authors.

### 4. Evaluation Dashboard
- Real-time research metrics calculated via `SRSEvaluator`:
  - **UAR (User Acceptance Rate)**
  - **RRR (Refinement Rejection Rate)**
  - **FSR (Flawed Suggestion Rate)**
  - **IPR (Intent Preservation Rate)**
  - **APL (Average Pipeline Latency in s/req)**
  - **Layer 2 Discard Rate**
- Historical Version Correspondence distribution cards.
- Comprehensive per-project metrics breakdown table.

### 5. Settings
- Active provider selector: **Mock LLM (Offline)**, **Google Gemini**, **OpenAI / Compatible**, and **LangChain**.
- API Key presence indicator (**Key Configured: Yes/No**) — sensitive keys are never exposed in the UI.
- Model name presets (`gemini-2.5-flash`, `gpt-4o`, `gpt-4o-mini`, etc.).
- Sampling temperature slider (default 0.0 for deterministic quality repair).
- Default Judge backend selection and LAYA probability threshold.

---

## 🔒 Security & Privacy Notes
- API keys are read strictly from server environment variables (`OPENAI_API_KEY`, `GEMINI_API_KEY`, etc.) and are never exposed in API responses or visible in the frontend.
- When no external API keys are configured, the web application runs 100% offline using the built-in deterministic `MockLLMClient`.
