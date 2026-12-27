# ScholarFlow pipeline audit (Phase 0)

Date: 28 December 2026. Code read: commit `a734422` plus the uncommitted frontend redesign. No application code was changed.

**How findings were checked.** "Reproduced" means I ran the project's own code against a throwaway database with outside services stubbed. "Read" means it follows from the code but was not run. No real Groq, Tavily, Unsplash, Classroom or Drive call was made.

## Status after the rebuild

Phases 1 to 4 are built on the branch `feature/pipeline-v2`. The rest of this document describes the code **before** the rebuild and the plan, and is kept as the record of why things changed.

| Phase | Result |
|---|---|
| 1. Agent | Typed steps, one LLM helper with pacing, retries and a fallback provider, a call limit per run, saved checkpoints with resume, live progress |
| 2. Diagrams | Eight Mermaid types, checked by Mermaid's parser on the server and drawn in strict mode in the browser. PDF exports keep vectors, and Word gets a 3x PNG |
| 3. Editor | Tiptap page with citations, formulas, diagrams, pictures, tables, autosave, versions, single-section rewrites and exports through Pandoc and Typst |
| 4. Hand-in | `associatedWithDeveloper` decides between direct hand-in after approval and numbered steps in Classroom |

Two choices differ from the plan. References are formatted by Pandoc on the server, so `citation-js` is not used. Matplotlib stays only to draw charts in drafts made before the rebuild.

What Google still has to verify is listed under [Google verification](#google-verification).

## Summary

The agent runs, but it loses work and writes weak drafts for structural reasons:

1. **It can destroy a student's draft.** If Groq fails while drafting, the saved draft is replaced by the brief repeated in every section (P1).
2. **It can throw away a finished draft.** A rate limit in the last, cosmetic step discards everything before it (P2).
3. **It never reads the teacher's attached files.** Sync stores file names and links, not contents (P3).
4. **It writes from very little evidence.** One search per assignment, at most 4 results, 220 characters of each (P4).
5. **It forces a computer-science outline on other subjects.** A history essay can get a "Fault Tolerance" section (P5).

Seven decisions are needed before Phase 1. They are listed in section 9.

---

## 1. Stack

| Part | What is there |
|---|---|
| Frontend | React 19, Vite 8, TypeScript 5.9, Tailwind 4 (reset only), `motion`, Chart.js, `react-markdown`. Own router in `frontend/src/lib/router.ts` |
| Backend | Python 3.14, FastAPI 0.165, Pydantic 2.14, LangGraph 1.2, `langchain-groq` 1.2 |
| Database | One SQLite file, `data/scholarflow.sqlite3`, using `sqlite3` directly. No migration tool; missing columns are added at startup (`backend/app/db/database.py:72`) |
| Files | Uploads in `uploads/`, generated figures in `backend/export_assets/` |
| Hosting | None configured: no Dockerfile, CI or deployment files. Runs on localhost |
| Packages | npm with a lock file; pip with version ranges and no lock file |
| On this computer | Node 24 and Docker are installed. Pandoc is not |

**Run it**

```powershell
# backend/
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# frontend/
npm install
npm run dev          # http://localhost:5173
```

**Test it**

```powershell
# backend/
.\.venv\Scripts\python.exe -m pytest -q     # 17 tests, all passing

# frontend/
npm run lint
npm run build        # includes the type check
```

There are no frontend tests in the project.

`IMPLEMENTATION_REPORT.md` is out of date. It names OpenAI as a provider and says there are no tests, exports or Classroom import.

## 2. Classroom integration

### Scopes requested

Set in `backend/app/core/config.py:26` and `GOOGLE_SCOPES`.

| Scope | Used for |
|---|---|
| `classroom.courses.readonly` | List courses |
| `classroom.coursework.me.readonly` | List a student's coursework |
| `classroom.coursework.students.readonly` | A teacher or admin scope. Requested as a workaround for refused coursework (`workspace_google.py:95`) |
| `classroom.coursework.me` | Attach files and turn in |
| `drive.readonly` | Read any Drive file |
| `drive.file` | Save exports to Drive |

### API calls

| Action | Calls | Code |
|---|---|---|
| Sync | Google's Classroom MCP server first (`list_courses`, `list_course_work_summaries`), then REST `courses` and `courseWork` | `backend/app/api/routes/workspace_google.py:28-110` |
| Drive search and attach | MCP only (`search_files`, `read_file_content`); no REST fallback | `workspace_google.py:162-175` |
| Drive upload | REST: find or create the "ScholarFlow AI" folder, then upload | `backend/app/services/drive_upload_service.py` |
| Hand in | REST: `studentSubmissions.list`, `modifyAttachments`, `turnIn` | `backend/app/services/classroom_service.py:19` |

### What is stored

Title, description, course name, due date, course and coursework ids, the Classroom link, attachment names, and a text block of links. Not stored: attached file contents, link/YouTube/Form materials, points, rubric, submission state and `associatedWithDeveloper`.

The Google access and refresh tokens are stored unencrypted in one row, so the app supports one Google account at a time.

### How submission works now

The student picks a version and format, ticks an approval box and clicks Hand in. The server requires `approved: true`, uploads the file to Drive, tries to attach it, and turns it in. If Google answers `ProjectPermissionDenied`, the app shows the Classroom link and says to attach the file by hand.

**Google's documentation confirms the limit in your brief.** `modifyAttachments` must come from the same Cloud project that created the coursework, or an add-on attachment on it. Both `CourseWork` and `StudentSubmission` have a read-only `associatedWithDeveloper` field. The app does not check it, so it finds out by failing.

## 3. LangGraph agent

Code: `backend/app/agents/`. Entry point: `draft_service.draft_assignment_record`.

```mermaid
flowchart TD
    S([Start]) --> C{"Saved analysis?"}
    C -->|no| A["analyze_assignment"]
    C -->|yes| R["research_and_tools_agent"]
    A --> R
    R -->|"tool calls"| T["tools"]
    T --> K["collect_tool_results"]
    K --> R
    R -->|"no tool calls"| D["section_drafter"]
    D --> V["rubric_and_citation_validator"]
    V -->|"failed, first time"| P["prepare_revision"]
    P --> D
    V -->|"passed, or already revised"| H["term_locked_humanizer"]
    H --> O["output_sanitizer"]
    O --> E([End])
```

A second graph, `humanize_only`, has one node and serves the Polish step.

| Node | What it does | LLM calls |
|---|---|---|
| `analyze_assignment` | Summary, requirements, outline of 5 or 6 headings. Skipped if an analysis is saved | 1 |
| `research_and_tools_agent` | Lets the model choose tools once. On the second visit, or with no tool calls, fixed code does one search and draws one diagram | 1 |
| `tools` | Runs the three tools below | 0 |
| `collect_tool_results` | Merges sources and charts, removes duplicate URLs | 0 |
| `section_drafter` | Writes every section in one request | 1 (2 if revised) |
| `rubric_and_citation_validator` | Code checks only: empty text, ending punctuation, citation numbers, at least 3 citations, length | 0 |
| `prepare_revision` | Clears the draft and raises the counter | 0 |
| `term_locked_humanizer` | Rewords the whole draft while protecting citations and numbers | 1 |
| `output_sanitizer` | Plain punctuation, removes leaked link lines, adds the author name | 0 |

**Tools** (`agents/tools.py`): `tavily_academic_search`, `generate_matplotlib_chart`, `generate_architecture_diagram`.

**Conditional routes** (`graph.py:19-40`): skip analysis when saved; go to tools when the model asked for them; revise once at most. `_continue_drafting` always returns the validator, so its loop back to the drafter is unused.

**State schema** (`state.py:8`), a `TypedDict` with untyped lists:

| Group | Fields |
|---|---|
| Input | `assignment_id`, `assignment_title`, `course_name`, `instructions`, `attachments_text`, `author_name`, `load_author_profile` |
| Analysis | `summary`, `requirements`, `needs_external_research`, `needs_charts`, `outline`, `analysis_cached` |
| Research | `messages`, `sources`, `charts`, `tool_iterations`, `tavily_search_count`, `fallback_tools_attempted` |
| Draft | `draft_title`, `draft_sections`, `references`, `humanized_sections`, `humanize_result`, `tone`, `style_sample`, `personal_notes` |
| Control | `validation_passed`, `critique_notes`, `revision_count`, `stage_logs`, `configured`, `generation_message` |

Compared with your target state: no source ids tied to sections, no figures list, no per-section status or review, no errors list, no live progress. There is no checkpointer (`graph.py:67`), so a failed run always starts again.

## 4. LLM use

| Topic | Now |
|---|---|
| Models | `openai/gpt-oss-120b` for analysis and drafting; `openai/gpt-oss-20b` for rewording and as the fallback |
| Prompts | Written inline in `nodes.py:104`, `:156`, `:252`, `:314`. Not versioned |
| Parsing | `with_structured_output` with Pydantic. `outline` is a list of free dictionaries, so its contents are not validated. No retry with the validation error |
| Retries | `429` only, in `llm.py:44`: try the small model, wait if Groq says 8 seconds or less, try once more. `5xx` and timeouts are not retried |
| Second provider | None. Both models are on Groq |
| Limits | 3,500 output tokens per call, 25-second read timeout |
| Usage logging | None |
| Failures | Analysis falls back to local text rules; drafting falls back to copying the brief; rewording keeps the original |

## 5. Research, images and citations

- **Tavily:** one query per assignment, built from title, summary and requirements (`nodes.py:187`). Basic depth, 4 results, limited to a domain list weighted toward computing (`tools.py:17`). Results are cached in memory for 30 minutes.
- **Unsplash: never used.** The only caller, `analysis_service.draft_assignment` (line 29), is not called anywhere. The same dead code holds the Wikimedia search, and it keeps only a URL, with no author or licence.
- **Sources stored:** only title, URL and a "title, year, URL" string inside the draft JSON. No authors, DOI, snippet or section link.
- **Citations:** the model is given numbered sources and asked to write `[n]`. The browser turns `[n]` into a link with a hover card. There is no APA, MLA or Harvard formatting.

## 6. Draft output

- **Format:** JSON with `title`, `author`, `sections[]` (`heading`, Markdown `body`, one `chart`, one `image`) and `references[]` (`backend/app/schemas/assignment.py:93`).
- **Storage:** two columns on the assignment, `draft_json` and `humanized_draft_json`. Each save overwrites the last; there is no history.
- **What the student sees:** a plain text box per section with Markdown marks, bold and italic buttons, one image per section and a manual Save button (`frontend/src/components/DraftEditor.tsx`). The Polish step shows the reworded copy, which cannot be edited.
- **Waiting:** one request held open for up to 180 seconds with a timer. No real progress.
- **Export:** `python-docx` for Word and ReportLab for PDF (`backend/app/services/export_service.py`).

## 7. Problems found

### Loses or damages work

| # | Problem | Where | Checked |
|---|---|---|---|
| P1 | If Groq returns a `5xx`, times out or sends bad output, every section is filled with the brief, and this overwrites the saved draft, including the student's edits | `nodes.py:264-270`, `draft_service.py:68` | Reproduced with a `500` |
| P2 | A `429` in the final rewording step fails the whole run. The finished draft is not saved | `nodes.py:331`, `draft_service.py:37` | Reproduced |
| P3 | Teacher attachments are not read. The model gets only file names and links | `workspace_google.py:141-159` | Reproduced |
| P6 | Polishing drops the reference list and renames the draft "Assignment" | `nodes.py:406-409` | Reproduced |
| P7 | Export deletes asterisks, underscores, hash signs and backticks from text: "C# and snake_case; a*b" becomes "C and snakecase; ab". Bold, italics and Word lists are lost | `export_service.py:50-53`, `:216` | Reproduced |
| P8 | PDF export replaces characters outside Latin-1 with "?": Greek letters, ≥, Urdu, Arabic and others | `export_service.py:56-58` | Reproduced |
| P9 | Saving during generation is not locked, so whichever finishes last wins | `routes/assignments.py:94-99` | Read |

### Weak drafts

| # | Problem | Where | Checked |
|---|---|---|---|
| P4 | One search, up to 4 results, 220 characters each for the whole assignment. The writer cannot support detailed claims from that | `tools.py:59`, `:87`; `nodes.py:193` | Read |
| P5 | An outline without exactly 5 or 6 sections, or with a heading such as "Discussion", is replaced by fixed computing headings. A sound 4-section history plan became "Core Concepts and System Model", "Fault Tolerance and Operational Trade-offs" and so on | `nodes.py:55-94` | Reproduced |
| P10 | The brief's word count is ignored when analysis succeeds but the model gives no targets: a 1,500-word brief got a 600-word plan | `nodes.py:71`, `:118` | Reproduced |
| P11 | All sections share one 3,500-token reply, so long assignments cannot fit | `nodes.py:255` | Read |
| P12 | The fallback diagram is the outline's headings joined in a line, and is always placed in section 1 | `nodes.py:200-215`, `:271-277` | Read |
| P13 | Charts can contain invented numbers. The prompt forbids it, but nothing checks | `state.py:55`, `tools.py:134` | Read |
| P14 | An unresolved citation such as `[9]` is flagged, but the draft is accepted after one revision and still contains it | `graph.py:30` | Reproduced |
| P15 | The validator never compares the draft with the requirements or rubric | `nodes.py:286-302` | Read |
| P16 | Tables in Word files are skipped. Rubrics are often tables | `assignment_service.py:32` | Reproduced |

### Reliability and integration

| # | Problem | Where | Checked |
|---|---|---|---|
| P17 | Up to 100,000 characters of attachments are sent in full with several calls. That is about 25,000 tokens against Groq's published free limit of 8,000 a minute | `nodes.py:39-47`, `assignment_service.py:63` | Read |
| P18 | After a file is attached, each sync appends the Classroom link text again: 4 copies after 3 more syncs. (Plain syncs with no attachment do not duplicate) | `assignment_repository.py:64` | Reproduced |
| P19 | Sync reads only the first 50 courses and 50 assignments per course | `workspace_google.py:81`, `:92` | Read |
| P20 | One course that refuses access stops the whole sync | `workspace_google.py:94` | Read |
| P21 | Due dates are UTC in Google's API but shown as local dates, so some appear a day early or late. The due time is only added as text | `workspace_google.py:112`, `:138` | Read |
| P22 | The MCP route uses a "summaries" call. If it omits descriptions or materials, briefs arrive incomplete with no fallback | `workspace_google.py:67` | Read; needs a live check |
| P23 | Declining Google's consent screen shows a raw `422` error | `google_auth.py:25` | Reproduced |
| P24 | `POST /humanizer/analyze` returns `500` when the assignment has a draft. The current frontend does not call it | `humanizer.py:24` | Reproduced |
| P25 | The root `.env.example` names `llama-3.3-70b-versatile`, which Groq shut down on 16 August 2026. `backend/.env.example` is correct | `.env.example:5`, `:8` | Read |
| P26 | Sign-in state and locks are kept in memory, so a restart during sign-in breaks it, and more than one server process is unsafe | `google_auth.py:12`, `assignment_lock_service.py:3` | Read |

### Security, before any public hosting

| # | Problem | Where | Checked |
|---|---|---|---|
| P27 | The API has no login. Anyone who can reach the port can read and change everything. Acceptable on localhost only | all routes | Reproduced |
| P28 | A saved draft can name any image path on the server, and export will read it. It can also make the server fetch any `https` address | `export_service.py:135-172` | Read |
| P29 | Google tokens are stored unencrypted | `database.py:25` | Read |

## 8. Proposed plan

### Where your brief and the facts differ

| Your brief | What I found | Proposal |
|---|---|---|
| About 25 LLM calls per assignment | Groq publishes free limits of 10 requests and 8,000 tokens a minute, 100 requests and 200,000 tokens a day, per model. At an estimated 2,500 tokens a call, 25 calls use about 62,000 tokens: at least 8 minutes, and about 3 drafts a day | Aim for 12 to 16 calls, stop at 25, and pace calls to the limits |
| OpenAlex needs no key | It works without one, on a shared budget of $0.10 a day per network address. A search costs $0.001, so about 100 a day. A free key gives 10 times more | Work without a key; support an optional `OPENALEX_API_KEY` |
| `citation-js` with APA, MLA, Harvard | APA and Harvard are built in. MLA is not (tested) | Add the open MLA style file |
| Mermaid | 2.7 MB minified, over your 1 MB limit | Needs your approval. Load it only when a document has a diagram |
| Check Mermaid with a Node helper | Works in plain Node: all 8 diagram types accepted, 3 broken samples rejected with usable messages (tested) | Go ahead. The backend will then need Node installed |
| Pandoc or Gotenberg | Neither is installed. Gotenberg needs Docker running | Pandoc for Word, and Pandoc with Typst for PDF. Both install through pip (41 MB and 30 MB) |
| `docx` npm package | Would need extra work to turn LaTeX into Word equations; Pandoc does this itself | Use Pandoc |

### Phase 1: agent

- **Save safely first.** A run writes to its own record. The student's draft is replaced only after a successful run they confirm. Fixes P1, P2 and P9.
- **Run in the background.** `POST /assignments/{id}/runs` starts a run, `GET /runs/{id}/events` streams progress by SSE, and `POST /runs/{id}/resume` continues a failed one. The existing `/draft` route stays and returns the same shape.
- **Checkpoints:** `langgraph-checkpoint-sqlite`, in the current SQLite setup.
- **Ingest:** download Classroom Drive files by REST (Google Docs exported as text), read Word tables, fetch the rubric when Google allows it, and record anything unreadable. Fixes P3 and P16.
- **Call budget for a 6-section report:**

| Step | Usual calls |
|---|---|
| Plan | 1 |
| Research (Tavily, OpenAlex) | 0 |
| Write | 6 |
| Diagram | 1 to 2 |
| Review, all sections in one call | 1 |
| Rewrite failed sections, then review again | 2 to 4 |
| **Total** | **11 to 14** |

- **Citation integrity in code:** any `[Sx]` missing from state is sent back, then removed and reported if it survives.
- **Old drafts:** converted when opened, with the original JSON kept.

| Add | Change | Remove when replaced |
|---|---|---|
| `agents/schemas.py`, `agents/nodes/*.py`, `agents/prompts/v1/*.md` | `agents/state.py`, `graph.py`, `llm.py` | `agents/nodes.py`, unused parts of `agents/tools.py` |
| `integrations/ai/providers.py`, `integrations/openalex.py`, `integrations/images.py` | `db/database.py` (tables `runs`, `sources`, `llm_usage`) | `groq_adapter.py`, `image_search.py`, dead code in `analysis_service.py` |
| `services/run_service.py`, `services/ingest_service.py`, `routes/runs.py` | `draft_service.py`, `assignment_service.py`, `workspace_google.py` | |
| `tests/` for schemas, citations, duplicates, retries, one full run | `frontend/src/pages/AssignmentPage.tsx` (progress), both `.env.example` files | |

### Phase 2: Mermaid

- **Add:** `backend/mermaid-check/` (small Node helper with its own `package.json`), `agents/nodes/diagram.py`, `frontend/src/components/MermaidView.tsx`.
- **Remove:** the Matplotlib heading diagram.
- **Export:** the browser renders each diagram and sends SVG and PNG with the export request, so the server needs no headless Chrome.

### Phase 3: editor

- **Add:** `frontend/src/editor/` (Tiptap setup, toolbar, and Mermaid, maths, image and citation blocks), `services/document_service.py` (autosave, versions), `services/pandoc_export.py`.
- **Change:** `AssignmentPage.tsx`, `HandIn.tsx`, `lib/types.ts`, `export_service.py`; new tables `documents` and `document_versions`.
- **Replace:** `DraftEditor.tsx`. `Paper.tsx` stays while old drafts need it.
- **Unsplash rules:** show the hotlinked image in the app, credit the photographer and Unsplash with links, and call the download endpoint when an image is used.

### Phase 4: hand-in

- Read `associatedWithDeveloper` before offering anything. If true, show Attach and turn in. Otherwise show the numbered manual steps and the Classroom link.
- Convert to a Google Doc on upload with `drive.file`.
- **Change:** `classroom_service.py`, `drive_upload_service.py`, `HandIn.tsx`, and the tests for both routes.

In practice, assignments teachers create in Classroom take the manual route, so that is the one to make excellent.

### Google verification

| Item | What it means |
|---|---|
| `drive.readonly` | A **restricted** scope: Google's strictest review, which can include a security assessment. It is what lets the app read teacher attachments |
| `drive.file` | Not sensitive. Enough for uploading and converting exports |
| Classroom scopes | Likely sensitive, which needs standard verification. Confirm each label in the Cloud console |
| Testing mode | Usable now without verification by listed test users, but **sign-in expires every 7 days**. If Google keeps asking you to reconnect, this is a likely cause |
| `coursework.students.readonly` | Looks unnecessary for a student app. Test sync without it on a real account before removing it |

## 9. Decisions needed before Phase 1

1. **Git.** Your brief asks for a new branch with commits; you earlier said not to branch, commit or push. The frontend redesign is also still uncommitted. *Recommended: commit the redesign, then create `feature/pipeline-v2` and commit locally per phase, with no push.*
2. **Fallback provider.** *Recommended: Gemini, which has free Flash models. Its free tier may use submitted text to improve Google's products, so assignment text would be covered by that.* OpenRouter's free models allow 50 requests a day.
3. **Large packages.** Approve Mermaid (2.7 MB), Tiptap, KaTeX, `citation-js`, Pandoc (41 MB) and Typst (30 MB)? All are free. The last two are installed on the server only.
4. **Polish step.** Your new flow does not mention it. *Recommended: keep it as an optional button in the editor, and remove it from drafting, where it causes P2.*
5. **Reading teacher attachments.** *Recommended: keep `drive.readonly` while you are in testing mode.* For a public launch, students could pick each file themselves under `drive.file`, which avoids the restricted scope.
6. **Users.** The app holds one Google account and has no login. *Recommended: keep it so for these phases, and treat multiple users as separate work required before hosting.*
7. **Numeric charts.** Your brief covers diagrams and images only. *Recommended: keep showing charts in old drafts, but stop generating them, because of P13.*

## Sources

- Classroom: [modifyAttachments](https://developers.google.com/workspace/classroom/reference/rest/v1/courses.courseWork.studentSubmissions/modifyAttachments), [StudentSubmission](https://developers.google.com/workspace/classroom/reference/rest/v1/courses.courseWork.studentSubmissions), [CourseWork](https://developers.google.com/workspace/classroom/reference/rest/v1/courses.courseWork)
- Google: [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth), [OAuth token expiry](https://developers.google.com/identity/protocols/oauth2)
- Groq: [rate limits](https://console.groq.com/docs/rate-limits), [deprecations](https://console.groq.com/docs/deprecations)
- [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [OpenRouter limits](https://openrouter.ai/docs/api-reference/limits), [OpenAlex limits](https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication), [Unsplash guidelines](https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines)
