# FinMate

A practice full-stack personal finance app, built to learn: React (frontend)
+ Python/Flask (backend) + an LLM (Groq) + no database (just a JSON file) +
eventually, Azure deployment.

This README is written as a **learning guide**, not just a reference — read
it top to bottom once and you should understand exactly how a request
travels through the whole system, which is the same mental model you'll
need when you move this to Azure.

---

## 1. The big picture

```
┌─────────────────────┐        HTTP (JSON / multipart)        ┌──────────────────────┐
│   frontend/          │  ───────────────────────────────────▶ │   backend/            │
│   React + Vite       │  ◀─────────────────────────────────── │   Flask API           │
│   (runs in browser,  │                                        │   (runs on your PC,   │
│   port 5173 in dev)  │                                        │   port 5000)          │
└─────────────────────┘                                        └──────────┬────────────┘
                                                                            │
                                                       reads/writes         │ calls out to
                                                                            ▼
                                                                  ┌──────────────────┐
                                                                  │ backend/data/     │
                                                                  │ data.json         │
                                                                  │ (users, expenses, │
                                                                  │  budgets)         │
                                                                  └──────────────────┘
                                                                            │
                                                                  calls out for AI
                                                                            ▼
                                                                  ┌──────────────────┐
                                                                  │ Groq API          │
                                                                  │ (hosted LLM)      │
                                                                  └──────────────────┘
```

Two processes run side by side on your machine while developing:

1. `npm run dev` in `frontend/` — serves the React app at `http://localhost:5173`.
2. `python app.py` in `backend/` — serves the API at `http://localhost:5000`.

The browser only ever talks to the frontend's own URL for the page itself;
all the *data* calls (`fetch`/`axios` requests) go straight from the
browser to `http://localhost:5000/api/...`. This two-server split is exactly
what you'll reproduce in Azure later (one App Service for the API, one
Static Web App for the React build) — that's why it's worth understanding
now.

No database exists anywhere here. Every piece of state — users, expenses,
budgets — lives in one file: `backend/data/data.json`. That's what "removed
Mongo, using local data.json" means in practice: `data_store.py` is a tiny
hand-rolled ORM that reads the whole file, mutates it in memory, and writes
it back out.

---

## 2. What each file is for

```
backend/
  app.py                    Flask app: every route ("/api/...") lives here
  config.py                 reads .env, exposes constants (API keys, categories, JWT secret)
  data_store.py              all reads/writes to data.json go through here — nothing else
                              touches the file directly
  data/data.json             the "database" — { users: [...], expenses: [...], budgets: [...] }
  services/
    auth.py                  password hashing + JWT creation/verification + the
                              @require_auth decorator used on protected routes
    groq_client.py           the only file that calls Groq's API directly
    categorizer.py           "what category is this expense?" — asks the LLM
    document_parser.py       turns an uploaded CSV/PDF into a list of raw transactions
    rag.py                   the chat assistant: embeds + retrieves + asks the LLM
    summary.py                pure math: totals by category / by month, no I/O
    insights.py               pure math + one LLM call: spending trend summary

frontend/
  src/
    api/client.js             the ONLY file that knows the backend's URL — every
                               API call in the app goes through a function exported here
    context/
      AuthContext.jsx         holds { username, token }, exposes login()/signup()/logout()
      ThemeContext.jsx        holds light/dark preference
    components/
      AuthPage.jsx             login/signup form (shown when not logged in)
      FileUpload.jsx           statement import dropzone
      ExpenseForm.jsx          add-expense form
      ExpenseList.jsx          table of expenses + CSV export button
      CategoryPieChart.jsx     recharts pie chart
      MonthlyTrendChart.jsx    recharts bar chart
      BudgetTracker.jsx        budget progress bars + "set a budget" form
      InsightsCard.jsx         "Generate insights" button + result
      ChatAssistant.jsx        the RAG chat window
      ThemeToggle.jsx          🌙/☀️ button
    App.jsx                    top-level layout: decides AuthPage vs. dashboard,
                                holds the shared `expenses`/`summary` state
```

**Rule of thumb while reading the code:** the frontend never talks to
`data.json` or Groq directly — it only ever calls functions in
`api/client.js`, which call the Flask API, which is the only thing that
touches `data_store.py` and `services/*`. That one-way chain
(`component → api/client.js → Flask route → service/data_store`) is the
core pattern to internalize before you touch Azure, because it maps
directly onto "frontend app" → "backend app" → "backend's dependencies."

---

## 3. How each feature actually works

### 3.1 Sign up / log in (JWT auth)

```
Browser                              Flask (/api/auth/login)          data.json
  │  POST {username, password} ───────▶│                                  │
  │                                     │  find_user_by_username() ──────▶│
  │                                     │◀──── user record (with hash) ───│
  │                                     │  check_password_hash()          │
  │                                     │  generate_token(user_id) using  │
  │                                     │  JWT_SECRET + a 24h expiry      │
  │◀──── { token, username } ──────────│                                  │
  │
  │  localStorage.setItem("token", ...)
  │
  │  Every later request adds a header:
  │    Authorization: Bearer <token>
```

- Passwords are never stored as-is — `hash_password()` in
  `services/auth.py` uses Werkzeug's `generate_password_hash`
  (one-way hash + per-password salt).
- A JWT (JSON Web Token) is a signed blob containing `{user_id, username,
  exp}`. "Signed" means the backend can verify nobody tampered with it
  (using `JWT_SECRET`), without needing to look anything up — that's why
  the backend doesn't need a server-side session store, which matters once
  you deploy to Azure with multiple instances: any instance can verify any
  token as long as they all share the same `JWT_SECRET`.
- `@require_auth` (in `services/auth.py`) is a decorator wrapped around
  every protected route. It reads the `Authorization` header, verifies the
  token, and attaches `request.user_id` / `request.username` for the route
  to use. Open `app.py` and notice every route except signup/login/
  categories/health has `@require_auth` right under `@app.get(...)`.
- On the frontend, `api/client.js` has an axios *request interceptor* that
  automatically attaches the token to every outgoing call, and a *response
  interceptor* that clears storage and reloads the page if the backend ever
  returns 401 (token missing/expired) — so you never have to remember to
  attach it manually anywhere in the UI code.

### 3.2 Adding an expense (with AI auto-categorization)

```
ExpenseForm.jsx                Flask (/api/expenses)         categorizer.py        Groq API
  │ POST {amount, description,   │                               │                    │
  │       date} (no category) ──▶│                               │                    │
  │                               │ category empty? ───────────▶│                    │
  │                               │                               │ builds a prompt:   │
  │                               │                               │ "pick ONE category │
  │                               │                               │  from this list" ─▶│
  │                               │                               │◀── "Food" ─────────│
  │                               │◀── "Food" ────────────────────│                    │
  │                               │ data_store.add_expense(...)   │                    │
  │◀── the saved expense ─────────│  → data.json                 │                    │
```

If you *do* pick a category in the dropdown, the LLM call is skipped
entirely — auto-categorize is purely a convenience for when you don't want
to think about it.

### 3.3 Importing a bank statement (CSV or PDF)

This is the feature that ties file upload into the AI pipeline:

```
FileUpload.jsx              Flask (/api/upload)      document_parser.py     categorizer.py    Groq API
  │ upload statement.csv ───▶│                             │                     │               │
  │                           │ parse_csv(file bytes) ────▶│                     │               │
  │                           │  (header-name matching,    │                     │               │
  │                           │   no LLM needed for CSV)   │                     │               │
  │                           │◀── [{date, description,    │                     │               │
  │                           │      amount}, ...] ────────│                     │               │
  │                           │ categorize_batch(all       │                     │               │
  │                           │  descriptions at once) ───────────────────────▶│                │
  │                           │                                                  │  ONE prompt   │
  │                           │                                                  │  lists every  │
  │                           │                                                  │  row & asks   │
  │                           │                                                  │  for N        │
  │                           │                                                  │  categories ─▶│
  │                           │◀── all categories in one reply ─────────────────│               │
  │                           │ add_expense() once per row → data.json           │               │
  │◀── {added: N, expenses}──│                                                                    │
```

For a **PDF** instead: since bank statement PDF layouts are wildly
inconsistent (different banks, different table structures), regex parsing
is unreliable — so `parse_pdf()` extracts the raw text (via `pdfplumber`)
and hands it to the *same* Groq LLM with a strict "reply with ONLY a JSON
array of transactions" instruction, then parses that JSON back into rows.
This is a good example of "LLM as a parser" — useful whenever the input
format is too messy for code to parse reliably, but you're trading
determinism for flexibility (worth understanding as a tradeoff, not just a
trick).

**Why batch-categorize instead of one call per row?** A 100-row statement
imported with one categorize() call per row would be ~100 sequential LLM
round-trips (slow, and burns your API quota fast). `categorize_batch()`
sends every description in a single prompt and parses N answers back out
of one response — a common pattern once you're doing anything at scale with
LLM APIs.

Once saved, imported expenses are indistinguishable from manually-added
ones — which is what makes the next feature work with zero extra code.

### 3.4 Asking the AI about your finances (RAG chat)

This is the core "RAG" (Retrieval-Augmented Generation) feature:

```
ChatAssistant.jsx        Flask (/api/chat)      sentence-transformers        Groq API
  │ "how much did I ────▶│                            │                          │
  │  spend on food?"      │ get_expenses(user_id)      │                          │
  │                       │  from data.json             │                          │
  │                       │ embed EVERY expense ───────▶│                          │
  │                       │◀── vectors (one per        │                          │
  │                       │     expense) ────────────────                          │
  │                       │ embed the question ────────▶│                          │
  │                       │◀── one vector ───────────────                          │
  │                       │ cosine similarity between   │                          │
  │                       │  question-vector and every  │                          │
  │                       │  expense-vector; keep top 8  │                          │
  │                       │ build a prompt: "using ONLY  │                          │
  │                       │  these 8 expenses as         │                          │
  │                       │  context, answer..." ────────────────────────────────▶│
  │                       │◀── natural-language answer ─────────────────────────────
  │◀── {reply: "..."} ───│
```

Why "retrieval-augmented" rather than just dumping *all* your expenses into
the prompt? Two reasons, both realistic concerns you'd hit at scale:
1. **Cost/limits** — an LLM prompt has a maximum size; hundreds/thousands of
   expenses wouldn't fit.
2. **Relevance** — even if it fit, most of your expenses are irrelevant to
   any one question. Embeddings let you mathematically rank "which of my
   past expenses are actually related to this question" before spending
   tokens on them.

"Embedding" = turning text into a list of numbers (a vector) such that
similar-meaning text produces similar vectors. `sentence-transformers`
(`all-MiniLM-L6-v2`, a small open model from Hugging Face) does this
**locally on your machine**, for free, with no API call — which is the
whole reason it's used here instead of doing embeddings via an API too.
Only the final "write me an answer" step goes to Groq.

### 3.5 Budgets

Straightforward CRUD, no AI involved:
- `PUT /api/budgets` with `{category, limit}` upserts one row into
  `data.json`'s `budgets` list (one row per user+category).
- `GET /api/summary` (used everywhere) computes `current_month_by_category`
  server-side — this month's spend per category, computed fresh from the
  expense list every time (nothing is pre-aggregated/cached).
- `BudgetTracker.jsx` combines those two things client-side: for each
  budget, `spent / limit` decides the progress bar's width and color.

### 3.6 AI insights

`GET /api/insights` (only called when you click "Generate insights", not
automatically):
1. `services/insights.py` computes, in plain Python, the total per category
   for the last 30 days and the 30 days before that — no LLM involved yet.
2. Those numbers are formatted as a short text table and sent to Groq with
   a "write 3-5 bullet insights from this data" prompt.
3. The reply (plain text, one bullet per line) is returned and rendered as
   a list.

This is the cheapest possible use of an LLM in the app: all the actual
number-crunching happens in normal code; the LLM's only job is turning
numbers into readable prose.

### 3.7 CSV export

`GET /api/expenses/export` writes a CSV to an in-memory buffer
(`io.StringIO` + the standard `csv` module — no external library needed)
and returns it with a `Content-Disposition: attachment` header, which tells
the browser "this is a file to download," not "this is data to display."

On the frontend, this can't just be a plain `<a href="...">` link, because
the request needs an `Authorization` header — plain link clicks are
requests axios's interceptor can't touch. So `exportExpensesCsv()` fetches
it as a `blob` (raw binary/text data) via axios (which *does* attach the
token), then JavaScript manufactures a temporary download link
(`URL.createObjectURL` + a synthetic `<a download>` click) purely in-memory.
This "fetch as blob, then synthesize a download" pattern is the standard
way to download any file that requires auth.

### 3.8 Dark mode

Purely a frontend concern, no backend involved:
- Every color in the CSS is a variable (`var(--bg)`, `var(--text)`, etc.),
  defined once for light mode on `:root` and redefined for dark mode under
  `:root[data-theme="dark"]` in `index.css`.
- `ThemeContext.jsx` holds one piece of state (`"light"` or `"dark"`),
  writes it to `localStorage` so it persists across reloads, and sets
  `document.documentElement.dataset.theme` — which is what makes the CSS
  selector above match.
- Because every component's CSS already references variables instead of
  hard-coded colors, no component needed to change — only two blocks of CSS
  had to be added to support the entire theme switch.

---

## 4. The data model

`backend/data/data.json` (created automatically, starts as `{"expenses":
[]}`):

```json
{
  "users": [
    {
      "id": "uuid",
      "username": "karan",
      "password_hash": "pbkdf2:sha256:...",
      "created_at": "2026-08-01T10:00:00+00:00"
    }
  ],
  "expenses": [
    {
      "id": "uuid",
      "user_id": "uuid (matches a user above)",
      "amount": 12.5,
      "description": "Coffee",
      "category": "Food",
      "date": "2026-08-10",
      "created_at": "2026-08-10T09:15:00+00:00"
    }
  ],
  "budgets": [
    { "id": "uuid", "user_id": "uuid", "category": "Food", "limit": 300 }
  ]
}
```

Every read (`data_store.get_expenses`, etc.) loads the *whole file*, filters
in Python, and returns it. Every write loads the whole file, mutates it,
and writes the whole thing back (atomically, via a temp file + `os.replace`
so a crash mid-write can't corrupt it). This is completely fine at
personal-practice scale (hundreds/thousands of rows) and is *the* reason
this project is easy to reason about — but it's also exactly the limitation
a real database (concurrent writes, indexing, no full-file rewrite) exists
to solve. Understanding *why* `data.json` doesn't scale is as valuable, for
learning purposes, as understanding why it works fine here.

---

## 5. Running it locally

Neither Node.js nor Python is installed on this machine — install both
first:
- Python 3.10+ — https://www.python.org/downloads/ (check "Add to PATH")
- Node.js 18+ — https://nodejs.org/
- A free Groq API key — https://console.groq.com/keys

Backend:
```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# edit .env and paste your GROQ_API_KEY
python app.py
```
Runs at `http://localhost:5000`. The first chat/categorize/insights request
downloads the embedding model (~90MB) — one-time, then cached.

Frontend:
```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```
Runs at `http://localhost:5173`, talking to the backend URL set in
`frontend/.env` (`VITE_API_URL`).

Try the golden path once both are running: sign up → add an expense (leave
category blank, watch it get auto-tagged) → ask the chat "what have I spent
money on?" → set a budget for that category → hit "Generate insights."

---

## 6. API reference

| Method | Path                    | Auth? | Purpose                                             |
|--------|-------------------------|-------|------------------------------------------------------|
| POST   | /api/auth/signup        | no    | create an account, returns a JWT                    |
| POST   | /api/auth/login         | no    | log in, returns a JWT                               |
| GET    | /api/auth/me            | yes   | current logged-in username                          |
| GET    | /api/expenses           | yes   | list your expenses                                  |
| POST   | /api/expenses           | yes   | add an expense (auto-categorizes if no category sent) |
| POST   | /api/upload             | yes   | import a CSV/PDF statement (multipart `file` field) |
| GET    | /api/expenses/export    | yes   | download your expenses as a CSV file                |
| DELETE | /api/expenses/:id       | yes   | delete an expense                                   |
| GET    | /api/summary            | yes   | totals by category, by month, current-month-by-category |
| GET    | /api/categories         | no    | list of valid categories                            |
| GET    | /api/budgets            | yes   | list your monthly budgets                           |
| PUT    | /api/budgets            | yes   | set a budget: `{category, limit}`                   |
| DELETE | /api/budgets/:category  | yes   | remove a budget                                     |
| GET    | /api/insights           | yes   | AI-generated spending insight text                  |
| POST   | /api/chat               | yes   | ask a question about your expenses (RAG)            |
| GET    | /api/health             | no    | health check                                        |

"Auth" routes require an `Authorization: Bearer <token>` header.

---

## 7. Deploying to Azure — step by step (learning path)

This maps the two-process local setup onto two Azure services, which is
the cleanest way to learn the concepts one at a time:

**Step 1 — Backend as Azure App Service (Linux, Python).**
- Create an App Service, runtime "Python 3.11", Linux plan (has a free/basic
  tier).
- Deploy `backend/` (via `az webapp up`, GitHub Actions, or ZIP deploy —
  ask me which you want to try, I can walk through any of them).
- Set `GROQ_API_KEY`, `JWT_SECRET`, `GROQ_MODEL`, etc. as **Application
  settings** in the portal (Configuration → Application settings) — this is
  Azure's equivalent of your local `.env` file; never commit `.env` to git.
- Startup command: `gunicorn -w 2 -b 0.0.0.0:8000 app:app` (App Service's
  Linux Python containers use gunicorn, not Flask's built-in dev server —
  you'd add `gunicorn` to `requirements.txt` for this).
- **Important limitation to understand:** `data.json` lives on the
  container's local disk. App Service can scale to multiple instances, and
  each would have its *own* copy of the file — so a real budget-tracking
  app would lose data or show inconsistent state across instances. Fine for
  a single-instance practice deployment; the fix for anything beyond that is
  Azure Blob Storage or an actual database (e.g. Azure Cosmos DB or Postgres)
  — a natural "next thing to learn" once this is deployed and working.

**Step 2 — Frontend as Azure Static Web Apps.**
- Static Web Apps has a generous free tier and is built exactly for
  "static build output from a JS framework" — a great fit for
  `npm run build`'s `frontend/dist` folder.
- When you connect your GitHub repo, Azure auto-generates a GitHub Actions
  workflow that builds and deploys on every push — free introduction to
  CI/CD without writing the YAML by hand.
- Set `VITE_API_URL` to your deployed backend's URL — Vite bakes env vars
  into the build at build time, so this has to be set as a **build-time**
  variable/secret in the GitHub Actions workflow, not just an App Service
  setting (a subtle but important difference from how the backend reads
  its env vars at *runtime*).

**Step 3 — CORS.**
Your backend's `CORS(app)` currently allows all origins, fine for local dev.
Once both are deployed, tighten it to only allow your Static Web App's URL
— a good moment to learn what CORS actually is (the browser blocking
cross-origin requests unless the *server* explicitly allows them via
response headers) rather than just copy-pasting `CORS(app)`.

**Step 4 — Secrets.**
`JWT_SECRET` must be a long random value in production (generate one with
`python -c "import secrets; print(secrets.token_hex(32))"`), not the
`dev-secret-change-me` default — this is the key that lets anyone forge a
login token if leaked.

Ping me when you're ready to actually provision any of these and I'll walk
through the exact Azure CLI / portal steps with you.

---

## 8. Quick glossary (for the newer concepts used here)

- **JWT (JSON Web Token)** — a signed, tamper-proof blob of data (here:
  `{user_id, username, expiry}`) that proves "this request came from an
  already-logged-in user" without the server needing to remember sessions.
- **RAG (Retrieval-Augmented Generation)** — instead of asking an LLM a
  question cold, first *retrieve* the most relevant pieces of your own data,
  then hand them to the LLM as context so it answers using facts it was
  never trained on.
- **Embedding** — converting text into a vector (list of numbers) that
  captures its meaning, so "similarity" becomes a math operation (cosine
  similarity) instead of a language problem.
- **CORS (Cross-Origin Resource Sharing)** — the browser's default rule
  that JavaScript on `siteA.com` can't call an API on `siteB.com` unless
  `siteB.com` explicitly opts in via response headers — which is what
  `flask-cors`'s `CORS(app)` adds.
- **Application settings (Azure)** — Azure App Service's equivalent of
  environment variables / a `.env` file, set through the portal or CLI
  instead of a file, so secrets never get committed to source control.
