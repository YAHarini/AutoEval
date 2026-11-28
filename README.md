# AutoEval — Multi-Agent Automated Project Evaluation Platform

**AutoEval** is a full-stack automated project grading and review platform built with **FastAPI**, **Microsoft AutoGen (`autogen-agentchat`)**, **MySQL (SQLAlchemy)**, and **React (Vite + Tailwind CSS)**.

It enables **students** to submit coding and ML projects via **GitHub repositories**, **SharePoint/OneDrive links**, or **direct file uploads**, and empowers **admins/supervisors** to define category-specific rubrics, attach assignment briefs, run evidence-grounded AI evaluations, detect cross-submission plagiarism, and export structured PDF evaluation reports.

---

## Key Highlights

- **6-Agent AutoGen Evaluation Pipeline:** Orchestrates specialized AI agents (`repository_analyzer_agent`, `code_review_agent`, `documentation_agent`, `plagiarism_agent`, `ml_evaluation_agent`, and `feedback_generator_agent`) using an OpenAI-compatible client (supports **Groq**, **OpenAI**, and **Azure OpenAI**).
- **Evidence-Grounded Scoring & Guardrails:** Every specialist agent must cite concrete `artifact_id`s from the extracted project files. Validation rejects hallucinated citations, unassigned criteria, or unread artifacts, and enforces an **assignment-match gate** when admin reference files are attached.
- **Plagiarism & Originality Detection:** Compares normalized code, notebook, and documentation artifacts against *earlier* student submissions using **SHA-256 content fingerprinting** and **token Jaccard similarity** (flagging exact matches or `>= 90%` similarity) while ensuring the original earliest submitter is never penalized.
- **Multi-Source Ingestion:** Extracts prioritized source files, notebooks, configs, and docs from GitHub repos (API + archive fallback), shared SharePoint/OneDrive links, or uploaded files/project folders.
- **Weighted Rubric Engine & Async Execution:** Runs evaluations asynchronously in the background, computes normalized weighted scores across category criteria, persists run history and per-agent breakdowns in MySQL, and generates downloadable **PDF evaluation reports**.
- **Role-Based Dashboards:** Dedicated **Student** and **Admin/Supervisor** interfaces with JWT authentication, category file-type validation, originality alerts, and submission approval locking.

---

## System Architecture

```mermaid
flowchart LR
    U["Student / Admin UI (React + Vite)"] -->|REST + JWT| API["FastAPI Backend"]
    API --> DB[("MySQL Database")]
    API --> ING["Evidence Extractor (GitHub / SharePoint / Uploads)"]
    ING --> PLAG["Plagiarism Detector (SHA-256 + Jaccard)"]
    ING --> GATE["Assignment-Match Gate & Repo Analyzer Agent"]
    PLAG --> SPEC
    GATE --> SPEC["Specialist Agents (Code, Docs, Plagiarism, ML)"]
    SPEC --> VAL["Citation & Rubric Validator"]
    VAL --> FB["Feedback Generator Agent"]
    FB --> SCORE["Weighted Score Calculator & PDF Generator"]
    SCORE --> DB
```

### Evaluation Workflow
1. **Submission Ingestion:** Collects code, notebooks (`.ipynb`), documentation, and admin-uploaded assignment specifications into an evidence bundle.
2. **Originality Check:** Fingerprints and compares artifacts against earlier submissions from other candidates.
3. **Assignment-Match Gate & Routing:** Verifies the submission addresses the assigned task (if specification files exist) and routes relevant artifact IDs to each specialist agent.
4. **Specialist Evaluation:**
   - **Code Review Agent** — evaluates code quality, structure, and assignment requirement alignment.
   - **Documentation Agent** — evaluates READMEs, technical documentation, and attached reports.
   - **Plagiarism Agent** — scores originality risk using similarity metrics and extracted evidence.
   - **ML Evaluation Agent** — runs conditionally when ML indicators (models, training scripts, datasets, etc.) are detected.
5. **Validation & Synthesis:** Verifies cited evidence IDs and criterion mappings, computes weighted scores out of 100, and synthesizes student-facing strengths, weaknesses, suggestions, and red-flag highlights.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend API** | Python, FastAPI, Uvicorn, Pydantic |
| **AI & Agents** | `autogen-agentchat`, `autogen-core`, `autogen-ext` (Groq / OpenAI / Azure OpenAI) |
| **Database & ORM** | MySQL, SQLAlchemy 2.0, PyMySQL |
| **Auth & Security** | JWT (`python-jose`), `passlib` (`bcrypt`), role-based access (`student` / `admin`) |
| **Frontend** | React 18, Vite 5, Tailwind CSS 3 |

---

## Project Structure

```text
AutoEval/
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── autogen_client.py            # OpenAI / Azure OpenAI / Groq model client
│   │   │   ├── autogen_team.py              # 6-agent AutoGen definitions & tool sandbox
│   │   │   └── repo_tools.py                # Repository evidence bundling & routing helpers
│   │   ├── models/                          # SQLAlchemy ORM models (Users, TechStack, Submissions, EvaluationRun, etc.)
│   │   ├── routes/
│   │   │   ├── user_routes.py               # Registration, login, profile, supervisor bootstrap
│   │   │   ├── tech_stack_routes.py         # Categories, assignment files, and rubric criteria
│   │   │   ├── submission_routes.py         # Link/file submissions, listing, approval, deletion
│   │   │   └── evaluation_routes.py         # Async evaluation trigger, history, latest run, PDF export
│   │   ├── schemas/                         # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── autogen_evaluation_service.py# Multi-agent orchestration & output validation
│   │   │   ├── evaluation_service.py        # Background lifecycle & weighted scoring engine
│   │   │   ├── plagiarism_detection_service.py # SHA-256 & Jaccard cross-submission detector
│   │   │   ├── github_service.py            # GitHub API & archive code extractor
│   │   │   ├── submission_evidence_service.py  # Unified evidence builder (GitHub/SharePoint/uploads)
│   │   │   ├── report_pdf_service.py        # Multi-page PDF evaluation report builder
│   │   │   ├── criteria_service.py          # Category rubric lookup
│   │   │   └── storage_service.py           # Local upload persistence
│   │   ├── utils/security.py                # Password hashing & JWT verification
│   │   ├── database.py                      # MySQL engine & startup schema migrations
│   │   └── main.py                          # FastAPI app initialization & CORS setup
│   ├── storage/                             # Uploaded submission & assignment artifacts
│   ├── .env.example                         # Environment variable template
│   └── requirements.txt                     # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── components/                      # AppShell, OriginalityFlag, StatusBadge
│   │   ├── lib/                             # API client & formatters
│   │   ├── pages/                           # Student & Admin dashboards, submission & rubric pages
│   │   ├── App.jsx                          # Hash routing & role-based navigation
│   │   └── main.jsx                         # React entry point
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

---

## Core API Endpoints

| Area | Endpoints |
| --- | --- |
| **Health** | `GET /` |
| **Auth & Profile** | `POST /register`, `POST /login`, `GET /me`, `PUT /me` |
| **Categories & Rubrics** | `GET/POST /tech-stack/`, `PATCH/DELETE /tech-stack/{id}`, `POST/DELETE/GET /tech-stack/{id}/assignment-files`, `GET/POST /tech-stack/{id}/criteria`, `PATCH/DELETE /tech-stack/criteria/{id}` |
| **Submissions** | `POST /submission/`, `POST /submission/upload`, `GET /submission/mine`, `GET /submission/all`, `GET /submission/{id}`, `PATCH /submission/{id}/approve`, `DELETE /submission/{id}` |
| **Evaluations & Reports** | `POST /evaluate/{submission_id}`, `GET /evaluate/submission/{id}/latest`, `GET /evaluate/submission/{id}/history`, `GET /evaluate/submission/{id}/report.pdf` |

---

## Local Setup & Installation

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+ & **npm**
- **MySQL** server (with an empty database created, e.g. `autoeval`)

### 1. Backend Setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env` from the provided template and add your credentials:

```powershell
Copy-Item .env.example .env
```

| Variable | Purpose |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | MySQL connection parameters |
| `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT token signing configuration |
| `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_BASE_URL` | LLM configuration (also supports `OPENAI_*` / `AZURE_OPENAI_*` / `MODEL_*` env vars) |
| `GITHUB_TOKEN` | GitHub personal access token for higher rate limits / repo inspection |
| `SUPERVISOR_EMAIL`, `SUPERVISOR_PASSWORD`, `SUPERVISOR_NAME` | Auto-provisioned admin/supervisor account created at startup |

Start the FastAPI server (tables and startup migrations run automatically):

```powershell
uvicorn app.main:app --reload
```

Backend URL: `http://127.0.0.1:8000` (Swagger docs at `http://127.0.0.1:8000/docs`).

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

The frontend connects to `http://127.0.0.1:8000` by default (customizable via `VITE_API_BASE_URL`).
