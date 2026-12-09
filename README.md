# Freight Ops Autopilot

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![n8n](https://img.shields.io/badge/built%20with-n8n-ea4b71)](https://n8n.io)

**By [Kamran Qadir](https://kamranqadir.com), software, AI and data consultant, and founder of [Transynq](https://transynq.io), a transport management platform.** [Hire me for AI agents and integrations](https://kamranqadir.com/consulting/ai-automation/ai-integration-agents) | [Case study: transportation and freight automation](https://kamranqadir.com/projects/transportation-freight-automation) | [kamranqadir.com](https://kamranqadir.com) | [transynq.io](https://transynq.io)

**Contents:** [Workflows](#workflows) | [Design principles](#design-principles) | [Use it](#use-it) | [FAQ](#faq) | [About the author and Transynq](#about-the-author) | [Related guides and services](#related-guides-and-services)

A multi-agent **n8n** system that reads every customer message to a road carrier's operations team, works out what it is, and handles it end to end, with fail-closed human approval gates on every customer reply, write and payment until each lane earns autonomy.

**5 workflows · 122 nodes · Azure SQL + Azure (Transynq) · 6 intent lanes · 7 fail-closed human approval gates · kill switch, PII redaction, prompt-injection quarantine, full audit.** Full solution design: [docs/Transportation-Flows-Design.pdf](docs/Transportation-Flows-Design.pdf).

![Router overview](docs/images/01-router-overview.png)

## Workflows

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

## FAQ

### What is Freight Ops Autopilot?
It is a multi-agent n8n system that reads every customer message sent to a road carrier's operations team, works out what it is, and handles it end to end. Messages are sorted into six lanes: booking, tracking, invoice dispute, documents, complaint and other. It was designed by [Kamran Qadir](https://kamranqadir.com), founder of [Transynq](https://transynq.io), and the [case study](https://kamranqadir.com/projects/transportation-freight-automation) explains the thinking behind it.

### How does it work?
Five n8n workflows do the job: intake and AI routing, document processing, nightly knowledge-base ingestion, a daily operations briefing and an error handler. Claude Haiku scores sentiment and classifies each message, and each lane then runs its own steps, such as extraction and quoting for bookings or a Claude agent with read-only tools for tracking. The [workflow table](#workflows) lists every step.

### Which tools does it use?
n8n runs the workflows, Claude reads, classifies, extracts and drafts, and Azure SQL, Azure Blob Storage, Azure AI Search and Azure OpenAI hold the data layer. Gmail and a portal webhook bring messages in, Slack carries approvals and alerts, and Qdrant, Postgres memory and Redis support the tracking agent. The README also lists the credentials you need to add.

### Can the AI make a mistake with money or customers?
The design is built to limit that. Claude handles language only, while prices, re-rating of invoices, tolerances and priority are deterministic code. Seven fail-closed human approval gates cover customer replies, writes and payments until each lane earns autonomy, and the system has a kill switch, PII redaction and prompt-injection quarantine. See [AI for language, code for money](#design-principles).

### Is it safe to give an AI agent access to a TMS?
Here the agent tools are read-only and scoped by the API to the sender's own shipments, and every stage writes an audit row. Messages are de-duplicated with SHA-256 so none is lost. The same safety thinking applies to AI assistants in front of a transport management system, covered in [MCP server vs API](https://kamranqadir.com/insights/mcp-server-vs-api).

### Can it be adapted to my own systems?
Yes. The workflows are generated by `tools/build_workflows.py` and imported into n8n, and you set your own TMS, freight and helpdesk API URLs and credentials. Endpoints, company names and rates in this repository are illustrative, and it has not been run against live systems. The booking lane calls the [Freight Inbox Agent](https://kamranqadir.com/projects/freight-inbox-agent) API.

### Does it connect to a transport management system?
The workflows call a TMS API for shipments, jobs and at-risk deliveries, and write documents and records back to it. If you are planning that kind of connection, the guides on [TMS integration from order to invoice](https://kamranqadir.com/insights/tms-integration-order-to-invoice) and [EDI vs API in logistics](https://kamranqadir.com/insights/edi-vs-api-in-logistics) cover the integration side.

### Who can build something like this for me?
[Kamran Qadir](https://kamranqadir.com) offers [AI integration and agents](https://kamranqadir.com/consulting/ai-automation/ai-integration-agents) consulting, with a focus on [transportation and logistics](https://kamranqadir.com/consulting/industries/transportation-logistics). He works remotely with clients worldwide and is the founder of [Transynq](https://transynq.io).

## License
MIT. If you reuse or build on this work, please link back to [kamranqadir.com](https://kamranqadir.com) or [transynq.io](https://transynq.io).

---

## About the author

**Kamran Qadir** is a software, AI and data consultant with 18+ years of experience, based in Islamabad and working remotely worldwide, and the founder of [Transynq](https://transynq.io), a transport management platform he is building. His work includes a national telecom CRM at PTCL, BISP social protection systems, the Transfocus transport platform and an SMS complaint platform handling 200+ transactions per second.

- [Case study: transportation and freight automation](https://kamranqadir.com/projects/transportation-freight-automation)
- [Transport management and logistics consulting](https://kamranqadir.com/consulting/industries/transportation-logistics)
- Website: [kamranqadir.com](https://kamranqadir.com) | Transynq: [transynq.io](https://transynq.io)
- LinkedIn: [Kamran Qadir](https://www.linkedin.com/in/kamranqadir) | GitHub: [@qadir0108](https://github.com/qadir0108)
- [More repositories](https://qadir0108.github.io/open-source/)

## Related guides and services

- [Case study: transportation and freight automation](https://kamranqadir.com/projects/transportation-freight-automation) and its [design page](https://kamranqadir.com/projects/transportation-freight-automation/design)
- [Freight Inbox Agent](https://kamranqadir.com/projects/freight-inbox-agent), the booking API this system calls
- [AI integration and agents consulting](https://kamranqadir.com/consulting/ai-automation/ai-integration-agents)
- [Business process automation](https://kamranqadir.com/consulting/ai-automation/business-process-automation)
- [Transportation and logistics consulting](https://kamranqadir.com/consulting/industries/transportation-logistics)
- [Logistics integration and middleware](https://kamranqadir.com/consulting/industries/logistics-integration-middleware)
- [TMS integration from order to invoice](https://kamranqadir.com/insights/tms-integration-order-to-invoice)
- [EDI vs API in logistics](https://kamranqadir.com/insights/edi-vs-api-in-logistics)
- [MCP server vs API](https://kamranqadir.com/insights/mcp-server-vs-api)
- [Overview in plain language](docs/overview.md)

