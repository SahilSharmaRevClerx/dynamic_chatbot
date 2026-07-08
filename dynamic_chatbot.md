# Dynamic Chatbot Platform — Architecture

This document extends the generic multi-tenant shell pattern (`structure.md`)
for a specific product: a **white-labeled, RAG-powered chatbot**. Each client
gets their own branded chatbot instance, configured entirely from a central
admin panel — no code changes, no per-client forks.

---

## 1. What's different from the generic shell pattern

The base pattern has two kinds of per-tenant values: **branding** (logo,
name) and **config** (feature flags), both injected as env vars at deploy
time. This product adds a third kind of value that doesn't fit that model:

| | Branding / config | **Knowledge (RAG)** |
|---|---|---|
| Where it lives | Env vars, baked in at deploy | Vector store, read at query time |
| Changes require | Redeploy | Nothing — same container picks it up |
| Owned by | Admin shell's Postgres | Shared Weaviate instance, partitioned per tenant |
| Code impact | None — Settings object just has more fields | None — retrieval code is generic, parameterized by tenant |

Knowledge is **tenant data**, not **tenant config**. It's exactly the kind of
thing the base pattern already anticipates the user shell owning ("may own
its own runtime data store... as a separate concern from deploy-time
config") — it just happens to live in a shared multi-tenant store rather than
a private one, because embedding/retrieval infra is expensive to duplicate
per tenant.

---

## 2. The two shells, chatbot edition

### User Shell — the chatbot itself

One deployed instance per client. Same Docker image for every client;
identity comes entirely from injected env vars + a scoped Weaviate partition.

Responsibilities at runtime:
1. Serve the chat widget/UI, branded with the client's logo and name.
2. On each user message: embed the query, retrieve top-k chunks from the
   client's Weaviate partition, assemble a prompt (system prompt + retrieved
   context + conversation history), call the primary LLM, fall back to the
   secondary LLM on failure/timeout.
3. Never write to Weaviate. Never touch the admin DB. Never know about other
   tenants.

### Admin Shell — control plane

Single global deployment. Adds one new responsibility to the base pattern:
**knowledge ingestion**, alongside tenant CRUD and deploy orchestration.

Responsibilities:
1. CRUD for tenants — name, logo, system prompt, LLM provider keys, model
   choice, fallback order.
2. **Knowledge source management** — upload a document, trigger a background
   ingestion job, track status, allow re-upload/delete which re-syncs the
   tenant's Weaviate partition.
3. Deployment orchestration — same as the base pattern: flatten config to
   env vars, chunk oversized values, call the cloud deploy API.
4. Auth, migrations — same as the base pattern.

---

## 3. RAG architecture: one pipeline, N tenants

### Store: Weaviate, native multi-tenancy

Single Weaviate collection (e.g. `KnowledgeChunks`) with multi-tenancy
enabled. Each client is a **tenant partition** inside that one collection —
not a separate collection, not a `tenant_id` filter column. Isolation is
enforced by Weaviate itself at the storage layer:

- Create tenant: when a new client is onboarded, admin backend calls
  Weaviate's add-tenant API for that client's slug/ID.
- Write: ingestion job upserts objects scoped to that tenant.
- Read: user shell queries scoped to `tenant=<its own id>` only. There is no
  code path that can accidentally read another tenant's data — the SDK call
  itself requires a tenant parameter.

This keeps retrieval code **identical across every client** — the only
per-deployment variable is which tenant string gets passed in, and that
comes from an env var.

### Ingestion pipeline (lives in the admin shell)

Triggered when staff upload or replace a knowledge source for a client:

1. Extract text (PDF/DOCX/plain text/URL — whatever formats are supported).
2. Chunk (fixed-size or semantic chunking, consistent chunking strategy
   across all tenants — the chunking logic is also shared code).
3. Embed each chunk.
4. Upsert into Weaviate under that tenant's partition, replacing/versioning
   as needed.
5. Write status back to the `knowledge_sources` table (processing → indexed
   / failed), so the admin UI can show progress.

Runs as a background job (same pattern as the deploy call) so the upload
request returns immediately.

### Query pipeline (lives in the user shell)

Generic, no per-tenant branching:

```
user message
  → embed query
  → Weaviate.query(collection="KnowledgeChunks", tenant=WEAVIATE_TENANT_ID, top_k=N)
  → assemble prompt: SYSTEM_PROMPT + retrieved chunks + chat history + user message
  → call primary LLM (provider from config)
  → on failure/timeout → call fallback LLM
  → return response
```

### Updating knowledge later

Because RAG content is read at query time (not baked into the deployed
image), updating a client's knowledge base **does not require a redeploy**.
Staff re-upload a doc in the admin panel → ingestion job updates that
tenant's Weaviate partition → the next chat query against the live container
sees the new content immediately. This is a meaningful difference from
branding/system-prompt changes, which still require redeploying with new
env vars.

---

## 4. Runtime configuration contract (user shell Settings object)

Extends the base pattern's Settings object with chatbot- and RAG-specific
fields. All still env-var driven, all still safe-defaulted for local dev.

| Field | Purpose |
|---|---|
| `COMPANY_NAME` | Frontend branding |
| `COMPANY_LOGO_URL` | Frontend branding |
| `SYSTEM_PROMPT` | Injected into every LLM call |
| `LLM_PRIMARY_PROVIDER` / `LLM_PRIMARY_MODEL` | e.g. `openai` / `gpt-4o-mini` |
| `LLM_FALLBACK_PROVIDER` / `LLM_FALLBACK_MODEL` | e.g. `gemini` / `gemini-2.0-flash` |
| `OPENAI_API_KEY`, `GEMINI_API_KEY` | Per-tenant keys (or shared platform keys, per your billing model) |
| `WEAVIATE_URL`, `WEAVIATE_API_KEY` | Usually shared across all tenants — one Weaviate instance |
| `WEAVIATE_TENANT_ID` | **The one field that makes shared RAG code answer per-tenant** |
| `RAG_TOP_K` | Retrieval depth, tunable per client if needed |
| `RAG_ENABLED` | Flag to run as a plain LLM chatbot with no retrieval, if a client has no knowledge source yet |

The existing chunking convention (`KEY__0`, `KEY__1`...) still applies if
`SYSTEM_PROMPT` or any field risks exceeding a platform's env var size limit.

---

## 5. Schema additions (admin shell DB)

Extends the base pattern's `tenants` / `tenant_config` / `deployments`
tables with:

- **`knowledge_sources`** — `id`, `tenant_id`, `filename`, `source_type`
  (pdf/docx/url/text), `status` (processing / indexed / failed),
  `chunk_count`, `uploaded_at`, `indexed_at`, `error_message`.
- **`tenant_config`** gains the chatbot fields: `system_prompt`,
  `llm_primary_provider`, `llm_primary_model`, `llm_fallback_provider`,
  `llm_fallback_model`, `rag_top_k`, `rag_enabled`.
- No new table is needed for the vector data itself — that lives entirely in
  Weaviate, addressed by `tenant_id` as the tenant partition key. The admin
  DB only tracks ingestion *status*, not the vectors.

---

## 6. End-to-end flow: onboarding a new client chatbot

1. Staff create a tenant record: name, logo, system prompt, LLM
   provider/model choices and keys.
2. Staff upload a knowledge source (or several). Admin backend kicks off the
   ingestion job → chunks, embeds, upserts into a newly created Weaviate
   tenant partition → `knowledge_sources` row moves to `indexed`.
3. Staff click "Deploy". Admin backend flattens `tenant_config` (including
   `WEAVIATE_TENANT_ID`) into env vars, calls the cloud deploy API with the
   shared user-shell image.
4. Cloud platform starts the container. Backend's Settings object reads the
   env vars — this tenant's system prompt, LLM keys, and Weaviate tenant
   scope are now live.
5. Frontend loads, branded via `GET /config`. First chat message triggers
   the RAG query pipeline scoped to this tenant's partition.
6. Later knowledge updates: re-upload in admin panel, no redeploy needed.
   Branding/prompt/model changes: edit config, redeploy same image with new
   env vars — same as the base pattern.

---

## 7. Why this still holds the "one codebase, N tenants" invariant

- The user shell's code — chat handling, retrieval, LLM fallback — is
  **byte-identical across every client**. Nothing branches on which tenant
  is running.
- The only two things that differ per deployment are (a) env vars, exactly
  as in the base pattern, and (b) which Weaviate tenant partition is being
  read, which is itself just one more env var (`WEAVIATE_TENANT_ID`).
- The admin shell remains the only stateful, single-deployment control
  plane — it now also owns the ingestion pipeline, but that pipeline is
  shared code too, not duplicated per client.
- Swapping the vector store (Weaviate → pgvector, Pinecone, etc.) only
  touches the retrieval adapter — the tenant-partition-per-client shape and
  the rest of the pattern hold regardless of which store backs it.
