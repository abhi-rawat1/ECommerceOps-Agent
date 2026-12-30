# Local setup guide for CustomerSupportAssist

## 1. Prerequisites

Install the following on your machine:

- Python 3.11+
- PostgreSQL 14+ or later
- pgAdmin or psql (optional but helpful)
- Git
- VS Code (recommended)

## 2. Clone and navigate

```bash
cd c:\ECommerceOps-Agent
```

## 3. Create a virtual environment

```bash
cd ECommerceOps-Agent
python -m venv .venv
.venv\Scripts\activate
```

## 4. Install dependencies

```bash
pip install -r requirements.txt
```

## 5. Configure environment

Create a `.env` file from `.env.example`:

```bash
copy .env.example .env
```

Then edit `.env` with values like:

```env
POSTGRES_URL=postgresql+psycopg://postgres:your_password@localhost:5432/postgres
DB_SCHEMA=ecommerce
OPENAI_API_KEY=your_openai_api_key_here
MODEL_NAME=gpt-4o-mini
ALLOWED_TABLES=customers,orders,order_items,products,returns,refunds,inventory,shipments
APPROVAL_REQUIRED_ACTIONS=refund_order,create_return,cancel_order,update_inventory
LOG_DIR=logs
LANGGRAPH_CHECKPOINT_STORE=postgresql
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com
```

## 6. Create PostgreSQL database and schema

Open psql and run:

```sql
CREATE DATABASE postgres;
```

If using an existing database like `postgres`, ensure the user has access and then run:

```sql
CREATE SCHEMA IF NOT EXISTS ecommerce;
```

## 7. Load migrations and seed dataset

Set PostgreSQL-backed LangGraph checkpoints in `.env`:

```env

=postgresql
```

Run:

```bash
python -m scripts.load_ecommerce_data
```

This applies numbered SQL migrations, creates the agent memory tables and LangGraph checkpoint infrastructure, and loads the e-commerce seed data.

The migration enables the PostgreSQL `vector` extension and creates feedback, evaluator-job,
embedding-cache, and golden-example tables. The PostgreSQL role used by the application must be
allowed to create the extension and use pgvector.

Install pgvector on the PostgreSQL server before applying migrations. For Docker-based local
PostgreSQL, use a pgvector-enabled image such as `pgvector/pgvector:pg16`. A normal PostgreSQL
package does not provide the `vector` extension unless pgvector is installed separately.

Load approved golden examples after the main seed:

```powershell
python -m scripts.seed_feedback_examples
python -m scripts.run_feedback_evaluator
```

For a continuously running evaluator worker:

```powershell
python -m scripts.run_feedback_evaluator --loop --interval 10
```

Configure separate judge and embedding models:

```env
JUDGE_MODEL_NAME=gpt-4o
EMBEDDING_MODEL_NAME=text-embedding-3-small
```

`EMBEDDING_MODEL_NAME` must produce 1536-dimensional vectors for the current schema. The seed
script uses the configured embedding provider to create real embeddings and is safe to rerun:
the same curated example IDs are upserted, not duplicated. It currently loads 15 synthetic
reviewed examples across the four task types. It will require a valid `OPENAI_API_KEY`.

## 8. Run the approval API first

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

Open the API docs at:

http://localhost:8000/docs

## 9. Run the dashboard with the JWT API configured

In a second terminal, set the API URL and start Streamlit:

```bash
set CUSTOMER_SUPPORT_API_URL=http://localhost:8000
streamlit run app.py
```

Open the browser at:

http://localhost:8501

The dashboard logs in through the FastAPI `/login` endpoint and keeps a bearer token in session state. Protected approval actions use the JWT token in the `Authorization` header.

## 10. Default demo users

The app ships with the following seeded users:

- support_agent / support123
- ops_manager / ops123
- finance_analyst / finance123

## 11. Example API calls

### Create a refund approval request

```bash
curl -X POST "http://localhost:8000/approvals" -H "Content-Type: application/json" -d "{\"order_id\":\"10021\",\"action_type\":\"refund_order\",\"reason\":\"damaged item\",\"requested_by\":\"support-agent@example.com\"}"
```

### View pending approvals

```bash
curl http://localhost:8000/approvals/pending
```

### Approve a request

```bash
curl -X POST "http://localhost:8000/approvals/decision" -H "Content-Type: application/json" -d "{\"request_id\":\"your_request_id\",\"approved_by\":\"ops-manager@example.com\"}"
```

## 12. Docker local deployment

From the project root:

```bash
docker-compose up --build
```

Then access:

- Streamlit: http://localhost:8501
- API: http://localhost:8000/docs

## 13. Useful commands

```bash
python -m pytest -q
python -m scripts.load_ecommerce_data
streamlit run app.py
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```
