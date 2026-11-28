# AutoEval

AutoEval is an automated student project submission and multi-agent evaluation platform built with **FastAPI**, **AutoGen**, **MySQL**, and **React (Vite + Tailwind CSS)**.

## Features

- **Role-Based Access Control (JWT):** Separate workflows for **Students** and **Admins/Supervisors**, with automatic supervisor account provisioning from environment variables.
- **Flexible Project Submissions:** Students can submit projects via **GitHub repository**, **SharePoint link**, or **direct file upload** alongside project metadata and reports.
- **Multi-Agent Evaluation Pipeline:** Uses `autogen-agentchat` with specialized agents to inspect submission artifacts and score against configured rubrics:
  - `repository_analyzer_agent`
  - `code_review_agent`
  - `documentation_agent`
  - `plagiarism_agent`
  - `ml_evaluation_agent`
  - `feedback_generator_agent`
- **Category & Rubric Management:** Admins can configure project categories (tech stacks), allowed file extensions, assignment files, and weighted evaluation criteria.
- **Reports & History:** Tracks background evaluation runs, originality checks, per-agent feedback, and downloadable PDF evaluation reports.

## Tech Stack

- **Backend:** FastAPI, SQLAlchemy, PyMySQL (MySQL), AutoGen (`autogen-agentchat`), OpenAI-compatible Groq client, `python-jose`, `passlib` (`bcrypt`)
- **Frontend:** React 18, Vite, Tailwind CSS

## Project Structure

```text
AutoEval/
├── backend/
│   ├── app/
│   │   ├── agents/       # AutoGen client, team setup, and repo tools
│   │   ├── models/       # SQLAlchemy ORM models
│   │   ├── routes/       # FastAPI routers (users, tech-stack, submission, evaluate)
│   │   ├── schemas/      # Pydantic request/response schemas
│   │   ├── services/     # Evaluation, GitHub, plagiarism, storage, and PDF services
│   │   ├── utils/        # Password hashing and JWT auth helpers
│   │   ├── database.py   # MySQL engine and startup schema migrations
│   │   └── main.py       # FastAPI application entry point
│   ├── storage/          # Local uploaded submission and assignment files
│   ├── .env.example      # Environment variable template
│   └── requirements.txt  # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── components/   # Reusable UI components
│   │   ├── lib/          # API client and formatting helpers
│   │   ├── pages/        # Student and Admin pages
│   │   ├── App.jsx       # Root app and hash-based routing
│   │   └── main.jsx      # React entry point
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js & npm
- MySQL server

### 1. Backend Setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create your local environment file from the template and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

Environment variables in `backend/.env`:

| Variable | Description |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | MySQL database connection settings |
| `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT signing and token expiration settings |
| `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_BASE_URL` | LLM API credentials for AutoGen agents |
| `GITHUB_TOKEN` | GitHub token used when inspecting submitted repositories |
| `SUPERVISOR_EMAIL`, `SUPERVISOR_PASSWORD`, `SUPERVISOR_NAME` | Initial admin/supervisor account created on startup |

Start the FastAPI server:

```powershell
uvicorn app.main:app --reload
```

The backend runs at `http://127.0.0.1:8000` by default (interactive API docs available at `http://127.0.0.1:8000/docs`).

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

By default, the frontend connects to `http://127.0.0.1:8000` (override with `VITE_API_BASE_URL` if needed).
