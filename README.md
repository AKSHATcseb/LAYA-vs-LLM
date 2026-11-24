# LLM-Based Software Requirement Quality Analyzer

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Standard: ISO/IEC/IEEE 29148](https://img.shields.io/badge/Standard-ISO%2FIEC%2FIEEE%2029148-green.svg)](https://standards.ieee.org/ieee/29148/7342/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Tests: 22 Passed](https://img.shields.io/badge/Tests-22%2F22%20Passing-brightgreen.svg)]()

An AI-assisted Software Requirements Engineering editor and quality analyzer built around a structured **5-layer LLM pipeline**. 

Unlike single-shot rewriting tools that hallucinate modifications or alter business scope, this analyzer functions as a surgical, context-aware requirements editor. It rigorously audits requirements against formal **ISO/IEC/IEEE 29148:2018** standards, eliminates contextual false positives, performs minimal targeted refinements, and enforces independent auditor validation before presenting human reviewers with transparent side-by-side diffs.

---

## 🏛 Architecture Overview

```mermaid
flowchart TD
    Req["Target Software Requirement + SRS Context (Glossary, Neighbors, Domain)"] --> L1

    subgraph L1["Layer 1: Document Understanding, Scoring & Defect Identification"]
        L1_Eval["Evaluate 7 Quality Attributes (ISO/IEC/IEEE 29148)"]
        L1_Score["Generate Scorecard (0-10) & Candidate Shortcomings"]
    end

    L1 --> L2

    subgraph L2["Layer 2: Defect Reasoning (Contextual False-Positive Elimination)"]
        L2_Filter["Cross-Reference SRS Context, Glossary & Companion Requirements"]
        L2_Verdict{"Is Defect Genuinely Justified?"}
        L2_Discard["Discard False Positives"]
        L2_Retain["Retain Legitimate Defects"]
    end

    L2_Verdict -- No --> L2_Discard
    L2_Verdict -- Yes --> L2_Retain
    L2_Retain --> L3

    subgraph L3["Layer 3: Solution Generation (Targeted Surgical Refinement)"]
        L3_Edit["Apply Minimal Targeted Edits to Resolve Specific Retained Defects"]
        L3_Intent["Strictly Preserve 100% of Original Functional Scope & Intent"]
    end

    L3 --> L4

    subgraph L4["Layer 4: Solution Reasoning & Validation (Independent Auditor)"]
        L4_Critic["Audit Check: No New Ambiguity, No Scope Creep, No Unwarranted Assumptions"]
        L4_Verdict{"Validation Passed?"}
        L4_Reject["Flag for Rejection / Needs Attention"]
        L4_Approve["Approved for Human Review"]
    end

    L4_Verdict -- Fail --> L4_Reject
    L4_Verdict -- Pass --> L4_Approve

    L4_Approve --> L5
    L4_Reject --> L5

    subgraph L5["Layer 5: Comparison & Human-in-the-Loop Decision Dossier"]
        L5_Diff["Word-Level Inline Diff & Audit Traceability Dossier"]
        L5_Decision["Reviewer Action: Accept | Retain Original | Edit Manually"]
    end
```

---

## 🔬 The 5-Layer Pipeline Explained

### Layer 1: Document Understanding, Scoring & Shortcoming Identification
- **Purpose**: Evaluates individual requirements within the context of surrounding SRS sections against 7 standard quality dimensions:
  1. **Unambiguity**: Freedom from subjective adverbs ("quickly"), vague adjectives ("intuitive", "adequate"), or open-ended phrases.
  2. **Completeness**: Explicit inputs, preconditions, expected outputs, and error handling.
  3. **Consistency**: Terminological alignment with glossary and surrounding system requirements.
  4. **Conformance**: Normative modal auxiliary verb usage ("shall") and active syntactic structure.
  5. **Correctness**: Technical realism within stated domain constraints.
  6. **Singularity**: Single, indivisible requirement without compound conjunctions ("and shall also").
  7. **Verifiability / Feasibility**: Objectively testable via finite verification criteria.
- **Output**: Detailed 7-attribute scorecard, overall weighted score, and candidate shortcomings.

### Layer 2: Defect Reasoning (False-Positive Elimination)
- **Purpose**: Isolated requirement statements often appear incomplete or ambiguous when read in isolation, yet are completely clarified by the document glossary or a companion requirement. Layer 2 applies deep contextual reasoning to verify if a defect is genuinely problematic or an irrelevant false positive.
- **Output**: Each defect categorized as `JUSTIFIED` or `DISCARDED` with explicit contextual counter-evidence.

### Layer 3: Solution Generation (Targeted Refinement)
- **Purpose**: Generates surgical, targeted edits resolving *only* the retained justified defects.
- **Guarantees**:
  - Wholesale rewrites are strictly prohibited.
  - Core business logic, parameters, and functional intent remain 100% preserved.
  - Follows standard IEEE 29148 / EARS (Easy Approach to Requirements Syntax).

### Layer 4: Solution Reasoning & Validation (Independent Critic)
- **Purpose**: Acts as an independent auditor to prevent LLM hallucination and specification drift.
- **Audit Checks**:
  1. Did the edit genuinely resolve the defect?
  2. Were any new subjective terms or ambiguities introduced?
  3. Were unwarranted architectural or protocol assumptions introduced?
  4. Was original functional intent preserved without expansion or contraction?
  5. Does the syntax strictly conform to standard requirements grammar?
- **Output**: `VALIDATED` (approved for human review) or `REJECTED`.

### Layer 5: Comparison & Human-in-the-Loop Decision
- **Purpose**: AI-assisted editor interface providing full transparency for human sign-off.
- **Capabilities**:
  - Side-by-side view with word-level insertions `[+added+]` and deletions `[-removed-]`.
  - Rich terminal ANSI color rendering (Red strikethrough vs Green addition).
  - Decision state tracking: `ACCEPTED`, `REJECTED`, `EDITED_BY_HUMAN`.
  - Comprehensive Markdown audit report export.

---

## ⚡ Quickstart

### 1. Installation
Clone the repository and install dependencies:
```bash
git clone https://github.com/your-username/sqam-requirement-analyzer.git
cd sqam-requirement-analyzer
pip install -r requirements.txt
```

### 2. Environment Setup (Mandatory)
Because this system is an **LLM-Based** software quality analyzer, a live LLM backend (Google Gemini or OpenAI) is **mandatory** to evaluate requirements, reason through defects, and validate targeted refinements.

Configure at least one API key:
```bash
cp .env.example .env
# Edit .env and enter your GEMINI_API_KEY (recommended) or OPENAI_API_KEY
```
Or export it directly in your terminal:
```powershell
# Windows PowerShell
$env:GEMINI_API_KEY = "your-gemini-key"

# Linux / macOS
export GEMINI_API_KEY="your-gemini-key"
```
*(The deterministic offline Mock client is strictly reserved for automated CI/CD unit testing via `--provider mock`).*

### 3. Run Unit Tests (100% Passing)
```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### 4. Run the Showcase Demo
```bash
python example.py
```

---

## 💻 CLI Commands & Usage

### 1. Test Real SRS Documents Directly
Test any project PDF or Markdown file from `srs doc versions/`:
```bash
# Test Project 1 (FROG Gestures Recognizer)
python test_srs_doc.py --project 1_FROG --limit 3

# Test with interactive human sign-off
python test_srs_doc.py --project 1_FROG --limit 5 --interactive

# Test using Google Gemini or OpenAI
python test_srs_doc.py --project 1_FROG --provider gemini --model gemini-2.5-flash --limit 3
python test_srs_doc.py --project 1_FROG --provider openai --model gpt-4o --limit 3
```

### 2. Inspect 15 SRS Projects Dataset
```bash
# Inventory of all 15 folders
python build_dataset.py --list

# Inspect requirements in a specific project
python build_dataset.py --inspect 1_FROG
python build_dataset.py --inspect 2_SMIRK

# Generate/update benchmark dataset JSON
python build_dataset.py --generate-benchmark
```

### 3. Empirical Research Evaluation (SQAM Metrics)
Run the blind evaluation against later historical versions ($Version_{N+1}$):
```bash
python evaluate_srs.py --benchmark benchmark_15_projects.json --output report_15_projects.md
```
This automatically computes:
* **UAR** (User Acceptance Rate)
* **RRR** (Refinement Rejection Rate)
* **FSR** (Flawed Suggestion Rate)
* **IPR** (Intent Preservation Rate)
* **APL** (Average Pipeline Latency)
### 4. Historical SRS Version Evolution Pipeline (Pipeline 2)
Extract, align, and classify human modifications across document versions and evaluate Pipeline 1's refinements against actual stakeholder edits.
> [!NOTE]
> **Benchmarking Strategy**: By default (`--mode later_vs_final`), the pipeline analyzes the **Later Working Draft** ($V_{\text{later}}$ / penultimate version, e.g. $V_2$ or $V_{N-1}$) and benchmarks directly against the **Final Version** ($V_{\text{final}}$) of that SRS document. This isolates true ISO 29148 specification quality hardening (ambiguity reduction, non-functional constraint tightening) from early functional scope volatility.

```bash
# Compare Later Working Draft vs Final Release (default mode)
python run_evolution_pipeline.py --project 14 --limit 10

# Compare Initial Skeleton vs Final Release
python run_evolution_pipeline.py --project 14 --mode earliest_vs_final --limit 10

# Compare arbitrary PDF or Markdown files directly
python run_evolution_pipeline.py --v1 "path/to/SRS_v2.0.pdf" --v2 "path/to/SRS_v3.0.pdf"

# Export Markdown report, CSV summary, and full JSON trace
python run_evolution_pipeline.py --project 1_FROG --output-markdown frog_evolution.md --output-csv frog_evolution.csv --output-json frog_trace.json

# Run with Gemini or OpenAI live LLMs
python run_evolution_pipeline.py --project 2_SMIRK --provider gemini --model gemini-2.5-flash
```

### 5. SQAM Debugging & Format-Compliance MCP Server
Audit format adherence, schema validity, and pipeline sequence integrity across documents:
```bash
# Sweep all 15 SRS projects for format escapes and sequence adherence
python sqam_mcp_server.py --cli --scan-all --limit 2

# Run adversarial fuzzing battery (prompt injection, run-ons, unclosed syntax)
python sqam_mcp_server.py --cli --fuzz

# Audit a specific project
python sqam_mcp_server.py --cli --project 1_FROG --limit 3

# Run as an MCP Server over stdio (for Antigravity / Claude Desktop):
python sqam_mcp_server.py
```

---

## 🔌 Swapping LLM Models

The pipeline is completely decoupled from any single LLM vendor via `BaseLLMClient`:

```python
from sqam_analyzer import (
    RequirementQualityPipeline,
    OpenAILLMClient,
    GeminiLLMClient,
    LangChainLLMClient,
    MockLLMClient,
)

# Option A: OpenAI (GPT-4o, GPT-4o-mini) or Local vLLM/Ollama
client = OpenAILLMClient(model_name="gpt-4o")

# Option B: Google Gemini
client = GeminiLLMClient(model_name="gemini-2.5-flash")

# Option C: Any LangChain BaseChatModel
from langchain_openai import ChatOpenAI
client = LangChainLLMClient(ChatOpenAI(model="gpt-4o"))

# Heterogeneous Pipeline (Optimizing cost and latency):
pipeline = RequirementQualityPipeline(
    layer1_llm=OpenAILLMClient(model_name="gpt-4o-mini"),  # Fast scoring
    layer2_llm=OpenAILLMClient(model_name="gpt-4o"),       # Deep reasoning
    layer3_llm=OpenAILLMClient(model_name="gpt-4o-mini"),  # Surgical editing
    layer4_llm=OpenAILLMClient(model_name="gpt-4o"),       # Adversarial critic
)
```

---

## 📦 Repository Structure

```
sqam-requirement-analyzer/
├── .gitignore                    # Comprehensive ignore rules
├── .env.example                  # Environment configuration template
├── requirements.txt              # Production dependency list
├── pyproject.toml                # Standard Python package specification
├── README.md                     # Documentation
├── main.py                       # CLI entry point for human review & export
├── example.py                    # End-to-end runnable showcase
├── test_srs_doc.py               # Direct test runner for real PDF/MD documents
├── build_dataset.py              # Dataset builder and parser for 15 SRS projects
├── evaluate_srs.py               # Research metrics & historical benchmark evaluator
├── run_evolution_pipeline.py     # Pipeline 2 runner: Version N vs N+1 evolution benchmark
├── sqam_mcp_server.py            # Custom Local MCP Server & format-compliance debugger
├── sample_benchmark.json         # Version N vs N+1 benchmark dataset
├── sqam_analyzer/                # Pipeline 1: 5-Layer Quality Analyzer
│   ├── __init__.py               # Exports
│   ├── models.py                 # Pydantic data schemas
│   ├── llm_provider.py           # Swappable LLM clients (OpenAI, Gemini, LangChain, Mock)
│   ├── prompts.py                # ISO 29148 aligned prompt templates
│   ├── diff_utils.py             # Word-level diff and ANSI color markup
│   ├── pipeline.py               # 5-Layer Pipeline Orchestrator
│   ├── cli.py                    # Rich terminal UI
│   ├── evaluator.py              # Metrics computation harness
│   └── layers/
│       ├── base.py               # BaseLayer interface
│       ├── layer1_scorer.py      # Layer 1: Document Understanding & Scoring
│       ├── layer2_reasoner.py    # Layer 2: Defect Reasoning (False Positive Filter)
│       ├── layer3_generator.py   # Layer 3: Targeted Refinement
│       ├── layer4_validator.py   # Layer 4: Independent Auditor Validation
│       └── layer5_decision.py    # Layer 5: Comparison & Human Decision Dossier
├── srs_evolution/                # Pipeline 2: Historical Version Evolution Engine
│   ├── __init__.py               # Exports
│   ├── models.py                 # Pydantic schemas (Alignment, Taxonomy, Correspondence)
│   ├── aligner.py                # Document ingestion (PDF/MD) & multi-stage requirement alignment
│   ├── change_classifier.py      # LLM taxonomy classifier (ISO 29148 quality vs scope vs editorial)
│   ├── evaluator.py              # Semantic correspondence evaluator (Matched / Partial / Not Matched)
│   └── pipeline.py               # End-to-end evolution orchestrator & CSV/JSON exporter
├── tests/
│   ├── __init__.py
│   ├── test_pipeline.py          # Pipeline 1 unit test suite (13 tests)
│   └── test_evolution.py         # Pipeline 2 unit test suite (9 tests)
└── srs doc versions/             # 15 Versioned SRS Projects dataset
```


---

## 🔬 LLM vs LAYA Comparative Benchmarking

The architecture supports evaluating decision layers (Layer 2 Defect Reasoner and Layer 4 Independent Auditor) under two distinct engines:
1. **Pure LLM Pipeline (--judge llm):** Autoregressive LLM reasoning with domain context.
2. **Hybrid LAYA Pipeline (--judge laya):** Non-autoregressive System 1 decision model (convaiinnovations/laya) computing calibrated probabilities P(true).

### 1. Head-to-Head Comparison Script
Run the automated paired comparison between LLM and LAYA across any benchmark:
\\ash
# Compare on sample benchmark (mock LLM + LAYA)
python compare_llm_vs_laya.py --benchmark sample_benchmark.json --laya-threshold 0.25

# Compare across the 15-project evaluation dataset
python compare_llm_vs_laya.py --benchmark benchmark_15_projects.json --laya-threshold 0.25

# Compare using live Gemini LLM
python compare_llm_vs_laya.py --provider gemini --model gemini-2.5-flash --laya-threshold 0.25
\This generates:
* \llm_vs_laya_comparison.csv\ (itemized row-by-row metric comparison)
* \llm_vs_laya_comparison_report.md\ (publication-grade Markdown dossier)

### 2. Standalone Evaluator with LAYA Support
Run benchmark evaluation under either decision engine:
\\ash
python evaluate_srs.py --judge laya --laya-threshold 0.25 --benchmark sample_benchmark.json
python evaluate_srs.py --judge llm --benchmark sample_benchmark.json
\
---

## 📄 License
This project is open-source under the [MIT License](LICENSE).
