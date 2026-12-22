# Resolvix
AI powered customer support and complaint resolution agent
# Resolvix

Resolvix is an end-to-end customer support and complaint-resolution MVP for the fictional ShopSphere retail brand. It includes a customer shopping portal, a staff operations dashboard, and a modular FastAPI backend.

## Stack

- React 19 + Vite + React Router
- Firebase Authentication and Firestore
- FastAPI, Firebase Admin SDK, Pydantic, HTTPX
- Lucide React

## Project structure

```text
frontend/customer-website/  Customer shopping and support portal
frontend/staff-dashboard/   Staff/admin operations dashboard
backend/app/                FastAPI application
database/                   Firestore schema and security rules
docs/                       Architecture and API documentation
```

## Prerequisites

- Node.js 20+
- Python 3.11+
- A Firebase project

## Firebase setup

1. Create a Firebase web app and enable Email/Password Authentication.
2. Create a service account and save its JSON file outside the repository or at a private local path.
3. Create the trusted staff/customer records under the Firestore `users` collection.
4. Set customer, staff, and backend environment variables from the provided `.env.example` files.
5. Deploy `database/firestore.rules` from the Firebase console or Firebase CLI.

Staff role values are `support_agent` or `admin`. Customers must use `customer`. Do not set staff roles from public frontend code.

## Install

```powers
npm install --prefix frontend/customer-website
npm install --prefix frontend/staff-dashboard
python -m pip install -r backend/requirements.txt
```

## Configure

Copy the environment examples:

```powers
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/customer-website/.env.example frontend/customer-website/.env
Copy-Item frontend/staff-dashboard/.env.example frontend/staff-dashboard/.env
```

Backend variables:

- `FIREBASE_PROJECT_ID`
- `FIREBASE_SERVICE_ACCOUNT_PATH`
- `GEMINI_API_KEY`
- `GEMINI_MODEL` (defaults to `gemini-3.5-flash-lite`)
- `CORS_ORIGINS`

The FastAPI process imports the integrated workflow from `agentic-ai/app/agentic_ai`.
Keep the `agentic-ai` folder alongside `backend` when running or deploying the API.
Policy documents are loaded from `agentic-ai/app/knowledge_base`; persistent vectors
are stored under `agentic-ai/chroma_data` by default. The included ShopSphere policy
files are unverified baseline guidance and must be approved before real customer use.
Use `agentic-ai/app/knowledge_base/policy_metadata.json` to record approved versions
and effective dates; draft or out-of-date policies are excluded from retrieval.

## Run

Terminal 1:

```powers
Set-Location backend
python -m uvicorn app.main:app --reload --reload-dir app --reload-dir ../agentic-ai/app --port 8000
```

Terminal 2:

```powers
npm run dev --prefix frontend/customer-website
```

Terminal 3:

```powers
npm run dev --prefix frontend/staff-dashboard
```

- Portal selection: http://localhost:5173/
- Customer portal: http://localhost:5173/shop
- Staff sign-in: http://localhost:5174/staff/login
- API documentation: http://localhost:8000/docs
- Health check: http://localhost:8000/health

The production portal selector is served at `/`, with the customer and staff apps under `/shop` and `/staff`. Since the selector is part of the customer build, serve its `index.html` at `/` and as the SPA fallback for `/shop/*`; serve the staff build's `index.html` as the fallback for `/staff/*`. Keep the built assets available under `/shop/assets` and `/staff/assets`, and route `/api` requests to FastAPI.

## Seed sample products

With the backend running, send:

```powers
curl.exe -X POST http://localhost:8000/api/products/seed
```

This append-only seed adds any missing sample products and leaves existing catalogue records unchanged. It can be run again safely.

## AI integration

The customer support chat calls FastAPI `POST /api/chat/message`. FastAPI invokes
the integrated LangGraph complaint workflow, which classifies the message, retrieves
ShopSphere policy excerpts from ChromaDB, drafts and evaluates a grounded reply, and
returns sources and ticket/escalation recommendations. It uses recent owned conversation
messages and issue summaries for follow-ups, checks ticket status for the signed-in
customer, and can perform a read-only lookup of a customer's own
`orders/{order_id}` document. No order records are currently seeded, so order status
cannot be verified until that collection is populated using the documented schema.
Opening the chat starts a fresh conversation; earlier conversations remain available in
the customer's conversation history.
The workflow asks for an order number before looking up an order, keeps a concise case
summary, and returns a user-safe activity trace for order checks, policy evidence,
response review, and next steps. AI-recommended tickets require a separate customer
confirmation; the backend derives ticket context from the persisted recommendation.
It does not expose private model reasoning or perform unconfirmed order changes.
No separate AI service URL is needed. Configure `GEMINI_API_KEY` in `backend/.env`;
without it or when the AI service fails, the chat offers a human-support ticket and still
waits for the customer's explicit confirmation before creating it. Customers can rate
assistant answers; staff can review aggregate quality and handoff context.
The first policy retrieval downloads the `all-MiniLM-L6-v2` embedding model and indexes
the included policy text; this requires internet access and may take longer than later
requests.

## Testing

```powers
npm run build --prefix frontend/customer-website
npm run build --prefix frontend/staff-dashboard
python -m compileall backend/app
python -m pytest tests/test_backend_health.py -q
python -m pytest agentic-ai/test_agentic_ai.py -q
```
