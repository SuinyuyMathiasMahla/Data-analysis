# StatLab — research data analysis web app

Authenticated users create **projects**, state a **research question and hypothesis**, upload a **CSV or Excel**
dataset, then work through a 7-step wizard: upload → cleaning → descriptive analysis → demographic Table 1 →
inferential tests (chi-square / Fisher, t-test, ANOVA + Tukey) → charts → PDF/Word report.

All numbers come from scipy / statsmodels / pandas. Every sentence shown (hypothesis defaults, assumption
PASS/FAIL, "Decision: REJECT H0 / FAIL TO REJECT H0") is a fixed template filled with calculated values.
There is no AI/LLM anywhere in the app.

## Run it

The backend uses MySQL. Copy `backend/.env.example` to `backend/.env`, then
set the local MySQL credentials and a private `SECRET_KEY` there. The backend
loads `backend/.env` automatically; it is ignored by Git.

```sql
CREATE DATABASE statlab CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'statlab'@'127.0.0.1' IDENTIFIED BY 'change-this-password';
GRANT ALL PRIVILEGES ON statlab.* TO 'statlab'@'127.0.0.1';
```

Set `DATABASE_URL` to
`mysql+pymysql://statlab:change-this-password@127.0.0.1:3306/statlab`.
The backend creates its tables on startup. Use your own credentials and an
appropriately restricted database user outside development.

On Windows, start the API and frontend in separate PowerShell terminals:

```bash
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev
```
The frontend is at http://localhost:3000 and proxies `/api/*` to the API at
http://127.0.0.1:8000. `./run-dev.sh` is also available on Bash-compatible
systems. Tests: from `backend`, run `python -m pytest`; test fixtures use a
temporary SQLite database while application runs use MySQL.

## Stack
- **Frontend:** Next.js 15 (App Router), React 19, Tailwind. Same-origin `/api` proxy so the httpOnly JWT cookie works.
- **Backend:** FastAPI, SQLAlchemy 2, MySQL via PyMySQL (`DATABASE_URL`).
- **Auth:** bcrypt password hashes, JWT in an httpOnly cookie.

## How the spec is met
- **Project isolation:** every data table has `project_id` (FK, cascade delete); every route resolves the project
  through `owned_project` (`project_id` + current user), foreign projects return 404.
- **Raw data is never modified.** The cleaning history is a replayable action log (undo / revert supported); the
  finalized snapshot is stored separately as the "cleaned" dataset.
- **Stale tracking:** finalizing cleaning bumps `data_version`; steps/tests/charts computed on an older version are
  flagged "needs re-run" and the report export warns before using them.
- **Tests:** Welch t (default) / Student / Mann–Whitney, chi-square (+Yates option) / Fisher 2×2, one-way ANOVA with
  Tukey HSD, Welch ANOVA, Kruskal–Wallis; Shapiro-Wilk and Levene checks; effect sizes (Cramér's V, Cohen's d, η²).
- **Derived-column formulas** use a restricted AST evaluator (no `eval`). CSV exports neutralise formula injection.
- **Charts** are rendered server-side (matplotlib) so the UI, PNG downloads and reports are identical; colours are a
  colourblind-safe palette with one fixed colour per category across the project.

## Layout
```
backend/app/{routers,services,models.py,...}   backend/tests/
frontend/app/(auth)  (app)/projects/[id]/{upload,cleaning,descriptive,demographic,tests,charts,export}
```
