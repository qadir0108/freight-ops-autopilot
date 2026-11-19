"""Transportation & freight automation design document: Freight Inbox Agent + Freight Ops Autopilot in one PDF.

python tools/build_transport_doc.py -> docs/Transportation-Flows-Design.pdf
(reads ../freight-inbox-agent/n8n/*.json and workflows/*.json)
"""

from pathlib import Path

from designdoc import build

ROOT = Path(__file__).resolve().parent.parent
INBOX = ROOT.parent / "freight-inbox-agent" / "n8n"
SYSTEMS = {"FREIGHT_API_URL": "Freight Inbox Agent API (FastAPI + Claude)", "TMS_API_URL": "TMS: shipments, PODs, invoices",
           "HELPDESK_API_URL": "Helpdesk (tickets)"}

BEFORE = """
<h2>1. The problem</h2>
<p>A mid-size carrier, 3PL or forwarder runs on its operations inbox: new bookings, "where is my freight", invoice queries,
proof-of-delivery paperwork, complaints and noise. A coordinator reads every message, re-keys bookings into the TMS, looks up shipments,
re-rates invoices by hand and chases signatures. Response times stretch to hours and re-keying causes errors.</p>
<h2>2. Two solutions, one pattern</h2>
<table><tr><th></th><th>Freight Inbox Agent</th><th>Freight Ops Autopilot</th></tr>
<tr><td>Scope</td><td>Booking emails → validated, priced booking</td><td>The whole operations inbox: six intent lanes, documents, knowledge base, daily briefing</td></tr>
<tr><td>Where the AI runs</td><td>Python FastAPI service: Claude structured outputs, rules, rate card, BM25 policy retrieval</td><td>n8n LangChain nodes: classifier, extractors, tracking agent with tools, RAG over policies</td></tr>
<tr><td>n8n role</td><td>Gmail trigger → API → Slack (bookings or review)</td><td>Orchestration of 5 workflows with gates, audit and an error workflow</td></tr>
<tr><td>Human control</td><td>Risky or incomplete bookings go to <code>#freight-review</code></td><td>Slack approval gates for replies, disputes, complaints, filings and policy changes</td></tr>
<tr><td>Status</td><td>Working code: 16 tests, Docker, runs locally with n8n</td><td>Importable n8n design, 119 nodes</td></tr></table>
<div class="box ok"><b>Target outcome.</b> Every message routed within a minute. Clean bookings, tracking answers and filed documents need
no human touch; disputes, flagged bookings and complaints reach the right person in Slack with the facts, a draft reply and an
Approve/Reject button. Every step is written to an audit log.</div>
<table><tr><th>Measure</th><th>Today (typical)</th><th>Target</th></tr>
<tr><td>Time to first response</td><td>2–6 hours</td><td>&lt; 2 minutes (automated lanes), &lt; 30 minutes (approval lanes)</td></tr>
<tr><td>Bookings re-keyed by hand</td><td>100%</td><td>&lt; 30% (only those flagged for review)</td></tr>
<tr><td>Invoice disputes resolved first time</td><td>~60%</td><td>&gt; 90%, every reply backed by a line-by-line re-rate</td></tr>
<tr><td>PODs filed against the right consignment</td><td>manual, same day</td><td>automatic within minutes; exceptions flagged</td></tr></table>
"""

N = "n8n-freight-inbox.png"
WORKFLOWS = {
    "FreightInboxGmailSl1": dict(
        purpose="The production path of the Freight Inbox Agent: new booking emails in Gmail are sent to the Python API, which returns a decision; n8n posts to the right Slack channel.",
        steps=["Gmail trigger polls the bookings mailbox every minute.",
               "HTTP request to <code>POST /process</code> on the FastAPI service. Inside: Claude extracts a structured booking (Pydantic schema), rules validate it (required fields, weight limits, service area, dangerous goods), the rate card prices it, BM25 retrieves the operations policies that apply, and a reply is drafted.",
               "<code>auto_accept</code> → <code>#freight-bookings</code> (or the TMS API); <code>needs_review</code> → <code>#freight-review</code> with reasons, quote and policies. A person decides every flagged booking."],
        n8n=N, n8n_caption="Freight Inbox Agent in n8n: Gmail trigger, the Python API call and the two Slack outcomes."),
    "FreightInboxSelfTst": dict(
        purpose="Manual self-test: sends a sample booking to the API and checks the decision, so the stack can be verified after deployment without a real email."),
    "FreightInboxWebhook1": dict(
        purpose="Webhook version of the same flow for portals and demos: POST a booking email, get the decision and quote back in the response, with the same Slack routing."),
    "FOAIntakeRouter01": dict(
        purpose="The Freight Ops Autopilot entry point. Gmail and a portal/EDI webhook feed one intake with governance controls; Claude scores sentiment and routes each message to one of six lanes.",
        steps=["Kill switch, PII redaction and a prompt-injection check that quarantines suspicious mail; then Claude sentiment and the intent classifier (Haiku).",
               "<b>Booking</b>: Claude Opus extracts the booking; the Freight Inbox Agent API validates and quotes; dispatcher approval for flagged bookings.",
               "<b>Tracking</b>: a Claude agent with three read-only TMS tools and Postgres memory drafts the answer; customer-service gate unless autonomy is on.",
               "<b>Invoice dispute</b>: Claude extracts the disputed lines; deterministic re-rate in code; finance approval (maker-checker for credit notes).",
               "<b>Documents</b>: runs the document-processing workflow. <b>Complaint</b>: priority scoring and an ops-escalation gate. <b>Other</b>: <code>#ops-inbox</code>, nothing silently dropped."],
        n8n="01-router-overview.png", n8n_caption="Intake & AI Router in the n8n editor: intake and governance on the left, six intent lanes on the right."),
    "FOADocProcessing1": dict(
        purpose="Splits attachments by type: PDFs to text extraction, photos to Claude vision. A structured record is cross-checked with the TMS before filing; mismatches wait for POD review.",
        n8n="03-documents.png"),
    "FOAKnowledgeBase1": dict(
        purpose="Nightly re-index of changed policy documents into Qdrant. Because these documents change what the customer-facing agent says, the list of changes is approved in <code>#ops-policy</code> first.",
        n8n="04-knowledge-base.png"),
    "FOADailyBriefing1": dict(
        purpose="Weekdays 06:00: three data sources in parallel, bundled and summarised by Claude, sent to Slack and email for the morning operations meeting.",
        n8n="05-daily-briefing.png"),
    "FOAErrorHandler01": dict(purpose="Error workflow for the Freight Ops flows: Slack alert with execution link and an audit row."),
}

GOV = """
<table><tr><th>Control</th><th>Freight Inbox Agent</th><th>Freight Ops Autopilot</th></tr>
<tr><td>Kill switch</td><td>Stop the n8n workflow; API returns decisions only</td><td><code>AUTOMATION_PAUSED</code> IF at the start of intake</td></tr>
<tr><td>PII and injection</td><td>Only the email body goes to Claude, with structured output validated by Pydantic</td><td>Redaction + injection quarantine before any model</td></tr>
<tr><td>AI cannot act alone</td><td>Risky/incomplete bookings always go to review</td><td>Agent tools are read-only; writes sit behind gates</td></tr>
<tr><td>Money</td><td>Rate card in code, not AI</td><td>Re-rate in code; credit notes need maker-checker</td></tr>
<tr><td>Fail-closed</td><td>Errors → review channel</td><td>Gate timeout = not approved; error workflow</td></tr>
<tr><td>Audit</td><td>Decision, reasons and quote returned per booking</td><td><code>audit_log</code> rows on every lane</td></tr></table>
"""

AFTER = """
<h2 class="pb">Freight Inbox Agent: service internals</h2>
<figure><img src="images/freight-inbox-service-architecture.png"><figcaption>The Python service behind the Freight Inbox Agent: extract (Claude structured outputs, with an offline rules fallback), validate, quote, retrieve policies, draft reply.</figcaption></figure>
<h2>Deployment</h2>
<p><b>Freight Inbox Agent</b>: <code>docker compose up</code> starts the FastAPI service and n8n; 16 automated tests; Gmail and Slack credentials
in n8n. <b>Freight Ops Autopilot</b>: n8n (queue mode for production), Postgres for audit and chat memory, Qdrant for policies, Claude through
the Anthropic API; workflows import inactive with <code>n8n import:workflow</code>.</p>
"""

if __name__ == "__main__":
    build(dict(
        title="Transportation & Freight Automation", kicker="Design document · n8n + Claude + Python · logistics",
        subtitle="Freight Inbox Agent (booking emails to priced bookings) and Freight Ops Autopilot (the whole operations inbox), with human gates and audit.",
        disclaimer="Reference designs and working code by the author.",
        out=ROOT / "docs" / "Transportation-Flows-Design.html", images="images",
        wf_paths=sorted(INBOX.glob("*.json")) + sorted((ROOT / "workflows").glob("*.json")), systems=SYSTEMS,
        triggers={"FreightInboxGmailSl1": "Gmail, every minute", "FreightInboxSelfTst": "Manual", "FreightInboxWebhook1": "Webhook",
                  "FOAIntakeRouter01": "Gmail + portal/EDI webhook", "FOADocProcessing1": "Called by router", "FOAKnowledgeBase1": "Nightly 01:00",
                  "FOADailyBriefing1": "Weekdays 06:00", "FOAErrorHandler01": "Any workflow error"},
        sections_before=BEFORE, workflows=WORKFLOWS, governance=GOV, sections_after=AFTER))
