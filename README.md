# Freight Ops Autopilot

A multi-agent **n8n** system that reads every customer message to a road carrier's operations team, works out what it is, and handles it end to end, with fail-closed human approval gates on every customer reply, write and payment until each lane earns autonomy.

**5 workflows · 122 nodes · Azure SQL + Azure (Transynq) · 6 intent lanes · 7 fail-closed human approval gates · kill switch, PII redaction, prompt-injection quarantine, full audit.** Full solution design: [docs/Transportation-Flows-Design.pdf](docs/Transportation-Flows-Design.pdf).

![Router overview](docs/images/01-router-overview.png)

| # | Workflow | Trigger | What it does |
|---|---|---|---|
| 1 | Intake & AI Router (71 nodes) | Gmail + portal webhook | Normalise, dedupe, audit, sentiment (Claude Haiku), classify (Claude Haiku) into 6 lanes: **booking** (Claude extraction → Python rate-card quote → TMS, Slack approval on exceptions), **tracking** (Claude agent with TMS tools, Qdrant RAG and Postgres memory), **invoice dispute** (code re-rates the invoice; Claude drafts; Finance approves in Slack), **documents**, **complaint** (priority score → ticket → Slack), **other** |
| 2 | Document Processing (20) | Called by router | PDFs → text, photos → Claude vision → structured POD/BOL/DG record → TMS cross-check → Drive + TMS, or #pod-review |
| 3 | Knowledge Base ingestion (16) | Nightly | Changed policy files in Azure Blob Storage → approval gate → chunks → Azure OpenAI embeddings → Azure AI Search |
| 4 | Daily Ops Briefing (10) | Weekdays 06:00 | TMS jobs + at-risk deliveries + audit stats → Claude summary → Slack + email |
| 5 | Error Handler (4) | Any failure | Slack alert with execution link + audit row |

**Combined Transynq logistics design (Freight Inbox Agent + Freight Ops Autopilot, Azure):** [docs/Transportation-Flows-Design.pdf](docs/Transportation-Flows-Design.pdf), with an architecture diagram and readable n8n canvas sections for every workflow.

## Design principles
- **AI for language, code for money.** Claude reads, classifies, extracts and drafts; prices, re-rating, tolerances and priority are deterministic code.
- **Read-only agent tools**, scoped by the API to the sender's own shipments.
- **Human approval** (Slack send-and-wait, 4-hour cap) for booking exceptions, credit notes and low-confidence documents.
- **Never lose a message:** SHA-256 de-duplication, retries on every HTTP call, an error workflow, an audit row at every stage.
- **Right model for the job:** Haiku 5.5 for the two calls every message makes, Opus 5.5 where reasoning or messy input needs it.

## Repository
```
workflows/   5 importable n8n workflows (generated)
tools/       build_workflows.py (generates the workflows), build_transport_doc.py (Transynq logistics design document), azure_layer.py (Azure data layer)
docs/        design PDF + HTML, n8n editor screenshots
```

## Use it
```bash
python tools/build_workflows.py            # regenerate workflows/*.json
n8n import:workflow --input=workflows/1-main.workflow.json   # repeat for 2-5 (fixed IDs keep sub-workflow links)
```
Add credentials (Gmail OAuth2, Slack, Anthropic, Azure SQL (Microsoft SQL), Azure Storage, Azure AI Search, Azure OpenAI, Redis, Header Auth) and set `TMS_API_URL`, `FREIGHT_API_URL`, `HELPDESK_API_URL`, `DOCS_FOLDER_ID`, `POLICY_FOLDER_ID`, `OPS_MANAGER_EMAIL`. The booking lane calls the [Freight Inbox Agent](../freight-inbox-agent) API.

Rebuild the PDF:
```bash
python tools/build_transport_doc.py   # diagrams + docs/Transportation-Flows-Design.pdf via headless Chrome
```

**Status:** all five workflows import into n8n 1.123 and render; only nodes that need credentials are flagged. Endpoints, company names and rates are illustrative. Not run against live systems.

## License
MIT

---

## About the author

**Kamran Qadir** is a software, AI and data consultant and the founder of [Transynq](https://transynq.io), a transport management system.

- [Case study: transportation and freight automation](https://kamranqadir.com/projects/transportation-freight-automation)
- [Transport management and logistics consulting](https://kamranqadir.com/consulting/industries/transportation-logistics)

[kamranqadir.com](https://kamranqadir.com) · [More repositories](https://qadir0108.github.io/open-source/) · [LinkedIn](https://www.linkedin.com/in/kamranqadir)
