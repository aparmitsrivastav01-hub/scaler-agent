# MedSathi

MedSathi is a voice-first React/Vite and FastAPI prototype for medicine catalogue lookup, medicine pricing, nearby pharmacy discovery, and prefilled WhatsApp order requests. It uses the bundled MedEasy catalogue and SQLite; the prototype does not store user conversations.

## Project layout

- `frontend/` — React 19, Vite, TypeScript, Leaflet map
- `backend/` — FastAPI app, provider integrations, SQLite models, tests
- `backend/data/MedEasy_catalogue_500_complete.csv` — source of truth for the 508 medicine records
- `docker-compose.yml` — complete local stack (frontend on 3000, backend on 8000)
- `render.yaml` — Render FastAPI service blueprint
- `frontend/vercel.json` — Vercel build settings

## Local development

Copy `.env.example` to `.env`, then add the server-side provider keys. Never put Gemini, ElevenLabs, or Geoapify keys in a `VITE_` variable. The `.env` file is ignored by Git.

Backend (Python 3.11+):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Frontend (Node 22+):

```powershell
cd frontend
npm ci
npm run dev
```

The default local SQLite file is `backend/medsathi.db`; override it with `DATABASE_URL`. On startup the backend creates the schema and reconciles the medicine rows from the bundled CSV. It validates the 508-record count and duplicate IDs. Repeated startup is idempotent and restores CSV prices if rows differ.

## Docker Compose

From the repository root, copy `.env.example` to `.env`, set the provider keys you have, and run:

```bash
docker compose up --build
```

Open <http://localhost:3000>. The API is available on <http://localhost:8000>; its health check is <http://localhost:8000/health>. Compose uses a named SQLite volume and a same-origin Nginx API proxy, so browser code does not need a Docker-internal hostname. Meko and TinyFish are disabled until configured.

## Deploy to Vercel and Render

### Render backend

Create a Web Service from the existing GitHub repository and use the included `render.yaml` blueprint. It sets the service root to `backend`, installs `requirements.txt`, runs `uvicorn main:app --host 0.0.0.0 --port $PORT --timeout-keep-alive 75`, and checks `/health`.

Set these values in the Render service environment (server-side only):

- `GEMINI_API_KEY`
- `ELEVENLABS_API_KEY`
- `GEOAPIFY_API_KEY`
- `CORS_ORIGINS` — the exact Vercel production origin, such as `https://your-project.vercel.app`
- `MEKO_ENABLED=false`
- `TINYFISH_ENABLED=false`

Do not set `DATABASE_URL` unless you intentionally need a different SQLite path. Render's default filesystem is ephemeral: the app warns at startup, rebuilds the static catalogue from the bundled CSV, and does not claim persistent user/conversation storage. A persistent Render disk can be configured later by mounting it at `/var/data` and setting `DATABASE_URL=sqlite+aiosqlite:////var/data/medsathi.db`.

### Vercel frontend

Import the same GitHub repository as a separate Vercel project. Set **Root Directory** to `frontend`; use `npm ci`, `npm run build`, and `dist`. Set this production environment variable after the Render URL is known:

```text
VITE_API_BASE_URL=https://your-render-service.onrender.com/api/v1
```

Vercel serves the app over HTTPS, which allows browser microphone permission prompts. The API base URL is public configuration; provider keys stay on Render.

## Provider behavior

- Gemini handles conversation and the Google-backed STT request. A provider 429 is returned as a friendly HTTP 429 with `Retry-After` only when Google supplies a retry delay. MedSathi does not retry in a loop. Catalogue lookup and pharmacy endpoints remain available while Gemini is quota-limited.
- ElevenLabs generates audio server-side. Text remains visible if audio generation is unavailable.
- Geoapify receives a location only after browser permission or manual address submission. Search begins at 5 km and may expand to 10 km if it finds too few results.
- WhatsApp creates a prefilled `wa.me` link only after confirmation. The user reviews the message and presses Send; the backend never sends an order.

Gemini's most recent live conversation/STT checks reached Google's free-tier daily request limit. `/health/diagnostics` reports Gemini as `not tested`, `active`, or `degraded` based on the last request in the current process. Do not call the conversational feature production-ready until a real post-deploy Gemini request succeeds.

## Environment variables

`.env.example` documents the backend's current variable names. `frontend/.env.example` is only for local Vite development. Never commit `.env`, SQLite files, or provider credentials.

## Verification

```powershell
cd backend
python -m pytest -p no:cacheprovider tests/
cd ..\frontend
npm run lint
npm run build
```

The public Vercel and Render URLs are intentionally not listed here until those services have actually been created and their public health/API routes verified.
