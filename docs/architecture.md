# Resolvix Architecture

Resolvix contains two React/Vite applications and one FastAPI backend.

- `frontend/customer-website`: ShopSphere shopping and customer support portal.
- `frontend/staff-dashboard`: authenticated Resolvix operations workspace.
- `backend/app`: Firebase-authenticated API and Firestore persistence.
- `backend/app/services/ai_service.py`: adapter to the integrated LangGraph complaint workflow in `agentic-ai/app/agentic_ai`.
- `agentic-ai/app/knowledge_base`: policy documents retrieved by the complaint workflow.
- `agentic-ai/chroma_data`: persistent local ChromaDB index.

The customer and staff frontends send Firebase ID tokens to FastAPI. FastAPI verifies tokens and enforces customer ownership and staff roles. Sensitive Firestore writes should go through the backend.

The API invokes the AI workflow directly in-process. The workflow classifies a customer
message, retrieves policy evidence, generates and evaluates a grounded response, and
returns source references and escalation/ticket recommendations. Gemini credentials
are read from backend configuration; no model key is sent to the frontend. The included
policy files are demonstration content, not approved real-world terms.
