# ScholarFlow AI — Implementation Report

> This report describes the first version. Drafting, editing, exports and hand-in were rebuilt since then. See [docs/pipeline-audit.md](docs/pipeline-audit.md).

## 1. Project summary

ScholarFlow AI is a student assignment workspace. The current implementation pairs a React and TypeScript single-page dashboard with a FastAPI backend. Its core local workflow lets a user create and review assignments, record course and due-date details, and attach PDF or DOCX instructions for text extraction. Optional AI analysis, web research, and Google Workspace MCP connectivity are exposed through backend integrations.

This report describes the code present in the project. It does not claim that external provider credentials are configured or that external services have been authenticated.

## 2. Implemented functionality

### Assignment management

- Create assignments with a required title and optional course, due date, and instructions.
- List assignments and retrieve an individual assignment.
- Store assignment fields, status, attachment names, and extracted document text in SQLite.
- Import legacy records from `data/assignments.json` on database initialization when the SQLite assignments table is empty.
- The default status for newly created assignments is `Not started`.

### Document attachments

- Upload one or more PDF or DOCX files for an assignment.
- Enforce an extension allowlist, reject empty files, and apply the configured per-file size limit (15 MB by default).
- Store files under a generated name in the configured upload directory, grouped by assignment ID.
- Extract text using PyMuPDF for PDF and python-docx for DOCX; append extracted text to the assignment record for later analysis.

### AI analysis and research services

- Assignment analysis combines the assignment title, description, and extracted attachment text, then calls Groq when `GROQ_API_KEY` is set.
- Assignment drafting is available through the assignment API and the detail view, with structured outline/draft output and a copy action.
- Analysis is requested as structured JSON containing a summary and requirement list. Without credentials, the API returns a clear unconfigured response.
- Topic search calls Tavily when `TAVILY_API_KEY` is set and requests up to five basic-search results. Without credentials, the API returns a clear unconfigured response.
- Provider failures are returned as user-facing status messages rather than exposing provider exceptions.

### Saved memories API

- Create, list, and delete categorized memory records through the API.
- Validate and trim memory content and category fields.
- Persist memory records in SQLite.
- Memory functionality is available in the backend API; it is not currently exposed as a dashboard page.

### Google Workspace MCP integration boundary

- Configure the official Google Classroom and Drive MCP endpoint URLs.
- Provide backend methods to check endpoint availability, discover tools, and invoke a discovered tool.
- Support a bearer access token setting as a development configuration hook.
- Report configured/available states through the integrations API and dashboard.

The project includes OAuth login/callback/status/disconnect routes, SQLite token persistence, access-token refresh, MCP initialization/tool discovery/call support, Classroom sync, Drive search, and assignment attachment endpoints. Live authenticated Google behavior still requires credentials, Google project setup, preview eligibility, and runtime verification.

### Dashboard

- Overview page with assignment counts, upcoming due-date count, completed count, and Classroom connection status.
- Assignment list with course, due date, status, and attachment count.
- Assignment detail view with description and attachment names.
- Assignment creation form with optional PDF/DOCX selection.
- Integrations page with service availability messages.
- Loading, empty, and error states, plus responsive styling.

The dashboard includes analysis and drafting actions, Google account controls, Classroom sync, Drive search/attachment, assignment status selection, and deletion. Research and memories remain API-only.

## 3. API surface

The versioned API is mounted at `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Application status and docs path |
| `GET` | `/health` | Health response |
| `GET` | `/api/v1/` | API name and version |
| `GET` | `/api/v1/assignments/` | List assignments |
| `POST` | `/api/v1/assignments/` | Create an assignment |
| `GET` | `/api/v1/assignments/{assignment_id}` | Get assignment details |
| `POST` | `/api/v1/assignments/{assignment_id}/upload` | Upload PDF/DOCX files |
| `POST` | `/api/v1/assignments/analyze` | Analyze a saved assignment |
| `GET` | `/api/v1/memories/` | List memories |
| `POST` | `/api/v1/memories/` | Create a memory |
| `DELETE` | `/api/v1/memories/{memory_id}` | Delete a memory |
| `POST` | `/api/v1/research/search` | Search a topic with Tavily |
| `GET` | `/api/v1/integrations/` | Integration status and provider configuration flags |
| `GET` | `/api/v1/classroom/status` | Google Classroom MCP status |

Interactive API documentation is provided by FastAPI at `/docs` when the backend is running.

## 4. Architecture and technology

- **Frontend:** React 19, TypeScript, Vite, and custom CSS.
- **Backend:** Python, FastAPI, Pydantic Settings, and Uvicorn.
- **Persistence:** SQLite with repository modules for assignments and memories.
- **Document handling:** PyMuPDF and python-docx.
- **External providers:** OpenAI, Tavily, and an HTTPX-based Google Workspace MCP client.
- **Structure:** API routes delegate to services; services use repositories and provider adapters.

Key implementation areas include `backend/app/api/routes/`, `backend/app/services/`, `backend/app/repositories/`, `backend/app/integrations/`, `backend/app/db/`, and `frontend/src/`.

## 5. Configuration and local run

Configuration examples are provided in the root `.env.example` and `frontend/.env.example`. Backend settings include provider keys, Google MCP endpoints, upload directory, database path, frontend origin, and upload size limit. Provider keys are optional for the local assignment workflow.

Start the backend from `backend/` after installing `requirements.txt`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend from `frontend/`:

```powershell
npm install
npm run dev
```

The frontend defaults to `http://localhost:8000` for the API and is served by Vite at `http://localhost:5173`.

## 6. Current limitations and follow-up work

- OAuth state is currently held in process memory; use a signed, expiring state store and CSRF protection suitable for multiple workers before production.
- Google Classroom and Drive MCP calls require suitable Google project setup, preview eligibility, OAuth, scopes, and user access; live authenticated integration remains unverified.
- Classroom/Drive data is not synchronized into the local assignment store.
- Groq and Tavily features depend on valid credentials and provider availability; configuration flags alone do not verify successful requests.
- The app has no user authentication or multi-user data isolation; local records are shared in the configured database.
- The frontend does not provide memory management, analysis/research workflows, assignment editing/status updates, or assignment deletion.
- No automated test suite or export-to-PDF/DOCX workflow is present in the listed project files.

## 7. Verification status

This report was prepared by inspecting the implementation files and configuration manifests. No tests, builds, or live external-provider calls were run while preparing this report. Run those checks separately in the intended development environment before relying on runtime behavior.
