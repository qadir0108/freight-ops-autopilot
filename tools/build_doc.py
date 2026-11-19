"""Build the Freight Ops Autopilot design document (HTML -> PDF via headless Chrome).

python tools/build_doc.py          -> docs/Freight-Ops-Autopilot-Design.html
Then print to PDF (see README).
Node counts and the node inventory are read from workflows/*.json, so the document
can't drift from what n8n imports.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF = sorted((ROOT / "workflows").glob("*.json"))
OUT = ROOT / "docs" / "Freight-Ops-Autopilot-Design.html"

flows = [json.loads(p.read_text(encoding="utf-8")) for p in WF]
real = lambda f: [n for n in f["nodes"] if not n["type"].endswith("stickyNote")]
TOTAL = sum(len(real(f)) for f in flows)
AI_NODES = sum(1 for f in flows for n in real(f) if n["type"].startswith("@n8n/n8n-nodes-langchain."))
type_counts = Counter(n["type"].split(".")[-1] for f in flows for n in real(f))
GATES = sum(1 for f in flows for n in real(f) if n["type"].endswith(".slack") and n["parameters"].get("operation") == "sendAndWait")

FRIENDLY = {
    "gmailTrigger": "Gmail trigger", "webhook": "Webhook", "set": "Edit fields", "merge": "Merge", "code": "Code (JS)",
    "postgres": "Postgres", "sentimentAnalysis": "AI: sentiment", "lmChatAnthropic": "AI model: Claude",
    "textClassifier": "AI: text classifier", "informationExtractor": "AI: information extractor",
    "httpRequest": "HTTP request", "if": "IF", "gmail": "Gmail", "slack": "Slack", "agent": "AI agent",
    "memoryPostgresChat": "AI memory: Postgres", "toolHttpRequest": "AI tool: HTTP", "vectorStoreQdrant": "Vector store: Qdrant",
    "embeddingsOpenAi": "Embeddings", "chainLlm": "AI: LLM chain", "executeWorkflow": "Execute sub-workflow",
    "executeWorkflowTrigger": "Sub-workflow trigger", "splitOut": "Split out", "switch": "Switch",
    "extractFromFile": "Extract from file", "anthropic": "AI: Claude vision", "noOp": "No-op", "googleDrive": "Google Drive",
    "aggregate": "Aggregate", "scheduleTrigger": "Schedule trigger", "splitInBatches": "Loop over items",
    "documentDefaultDataLoader": "AI: document loader", "textSplitterRecursiveCharacterTextSplitter": "AI: text splitter",
    "errorTrigger": "Error trigger",
}


def e(s):
    return html.escape(str(s))


def inventory():
    rows = []
    for f in flows:
        for n in real(f):
            t = n["type"].split(".")[-1]
            rows.append(f"<tr><td>{e(f['name'].split(': ',1)[1])}</td><td>{e(n['name'])}</td><td>{e(FRIENDLY.get(t, t))}</td></tr>")
    return "\n".join(rows)


def wf_table():
    rows = []
    trig = {"main": "Gmail (every minute) + webhook", "docs": "Called by router", "kb": "Nightly 01:00",
            "brief": "Weekdays 06:00", "err": "Any workflow error"}
    for f in flows:
        key = next(k for k in trig if k in f["id"].lower() or {"main": "intake", "docs": "docprocessing", "kb": "knowledgebase", "brief": "dailybriefing", "err": "errorhandler"}[k] in f["id"].lower())
        ai = sum(1 for n in real(f) if n["type"].startswith("@n8n/n8n-nodes-langchain."))
        rows.append(f"<tr><td><b>{e(f['name'].split(': ',1)[1])}</b></td><td>{e(trig[key])}</td><td class=num>{len(real(f))}</td><td class=num>{ai}</td><td><code>{e(f['id'])}</code></td></tr>")
    return "\n".join(rows)


CSS = """
@page { size: A4; margin: 16mm 15mm 18mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", system-ui, sans-serif; color: #1f2937; font-size: 10.5pt; line-height: 1.5; margin: 0; }
h1 { font-size: 26pt; margin: 0 0 6pt; color: #0f172a; letter-spacing: -0.5px; }
h2 { font-size: 16pt; color: #0f766e; margin: 22pt 0 8pt; border-bottom: 2px solid #ccebe6; padding-bottom: 4pt; page-break-after: avoid; }
h3 { font-size: 12pt; color: #0f172a; margin: 14pt 0 5pt; page-break-after: avoid; }
p { margin: 0 0 7pt; }
code { font-family: Consolas, monospace; font-size: 9pt; background: #f1f5f9; padding: 0 3px; border-radius: 3px; }
pre { font-family: Consolas, monospace; font-size: 8.4pt; background: #0f172a; color: #e2e8f0; padding: 9pt 11pt; border-radius: 6px; white-space: pre-wrap; page-break-inside: avoid; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0 10pt; font-size: 9.2pt; page-break-inside: auto; }
th { background: #0f766e; color: #fff; text-align: left; padding: 5pt 6pt; font-weight: 600; }
td { border-bottom: 1px solid #e5e7eb; padding: 4pt 6pt; vertical-align: top; }
tr { page-break-inside: avoid; }
td.num { text-align: right; }
.cover { height: 255mm; display: flex; flex-direction: column; justify-content: center; page-break-after: always; }
.cover .kicker { color: #0f766e; font-weight: 700; letter-spacing: 2px; text-transform: uppercase; font-size: 10pt; }
.cover .sub { font-size: 13pt; color: #475569; margin-bottom: 26pt; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10pt; margin: 14pt 0 26pt; }
.stat { background: #ecfdf5; border: 1px solid #99d5c9; border-radius: 8px; padding: 12pt; }
.stat b { display: block; font-size: 22pt; color: #0f766e; line-height: 1.1; }
.stat span { font-size: 9pt; color: #334155; }
.meta { color: #475569; font-size: 10pt; }
.box { border: 1px solid #cbd5e1; border-radius: 8px; padding: 9pt 11pt; margin: 8pt 0; page-break-inside: avoid; }
.box.ok { background: #f0fdf4; border-color: #86efac; }
.box.warn { background: #fffbeb; border-color: #fcd34d; }
figure { margin: 8pt 0 12pt; page-break-inside: avoid; }
figure img { width: 100%; border-radius: 6px; border: 1px solid #334155; }
figcaption { font-size: 8.8pt; color: #64748b; margin-top: 3pt; }
.arch { display: grid; grid-template-columns: 1.1fr 1.6fr 1.3fr; gap: 10pt; align-items: stretch; margin: 10pt 0; page-break-inside: avoid; }
.col { border-radius: 8px; padding: 8pt; }
.col h4 { margin: 0 0 6pt; font-size: 10pt; text-transform: uppercase; letter-spacing: 1px; }
.chip { display: block; background: #fff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4pt 6pt; margin: 4pt 0; font-size: 9pt; }
.c1 { background: #fff1f2; } .c1 h4 { color: #be123c; }
.c2 { background: #ecfdf5; } .c2 h4 { color: #0f766e; }
.c3 { background: #eff6ff; } .c3 h4 { color: #1d4ed8; }
.lane { border-left: 4px solid #0f766e; padding-left: 9pt; margin: 8pt 0 12pt; page-break-inside: avoid; }
.pill { display: inline-block; font-size: 8pt; padding: 1pt 6pt; border-radius: 99px; background: #e2e8f0; margin-right: 3pt; }
.pill.ai { background: #fde68a; } .pill.human { background: #bfdbfe; } .pill.code { background: #bbf7d0; }
.small { font-size: 8.6pt; }
.pb { page-break-before: always; }
"""


def lane(title, pills, purpose, steps, out):
    pl = "".join(f'<span class="pill {c}">{t}</span>' for t, c in pills)
    st = "".join(f"<li>{s}</li>" for s in steps)
    return f'<div class="lane"><h3>{title}</h3><p>{pl}</p><p>{purpose}</p><ol class="small">{st}</ol><p class="small"><b>Output:</b> {out}</p></div>'


def build():
    body = f"""
<section class="cover">
  <div class="kicker">Solution design · AI + n8n automation</div>
  <h1>Freight Ops Autopilot</h1>
  <div class="sub">A governed, multi-agent n8n system that reads every customer message to a road carrier's operations team, decides what it is, and prepares the work end to end. Every customer reply, booking, credit and document filing passes a human approval gate until that lane has earned autonomy.</div>
  <div class="stats">
    <div class="stat"><b>{len(flows)}</b><span>n8n workflows</span></div>
    <div class="stat"><b>{TOTAL}</b><span>nodes (excluding notes)</span></div>
    <div class="stat"><b>{AI_NODES}</b><span>AI nodes: models, agent, tools, memory, RAG</span></div>
    <div class="stat"><b>{GATES}</b><span>human approval gates (Slack), all fail-closed</span></div>
  </div>
  <p class="meta"><b>Author:</b> Kamran Qadir, AI automation architect &nbsp;·&nbsp; <b>Version:</b> 1.0, November 2026<br>
  <b>Stack:</b> n8n 1.123 · Claude Opus 5.5 / Haiku 5.5 · Python FastAPI · Postgres · Qdrant · Gmail · Slack · Google Drive<br>
  <b>Status:</b> all five workflows import and render in n8n (tagged <i>Freight Ops Autopilot</i>); every node that needs an account is flagged until credentials are added. Company names, rates and endpoints are illustrative.</p>
</section>

<h2>1. The problem and the outcome</h2>
<p>A mid-size carrier's operations inbox mixes six kinds of work: new bookings, "where is my freight", invoice queries, proof-of-delivery paperwork, complaints, and noise. Today a coordinator reads each message, retypes bookings into the TMS, looks up shipments, re-rates invoices by hand and chases signatures. Response times stretch to hours, and mistakes happen at re-keying.</p>
<div class="box ok"><b>Target outcome.</b> Every message is routed within a minute. Clean bookings, tracking answers and filed documents need no human touch. Disputes, flagged bookings and complaints reach the right person in Slack with the facts, a draft reply and an Approve/Reject button. Every step is written to an audit log.</div>
<table><tr><th>Measure</th><th>Today (typical)</th><th>Target</th></tr>
<tr><td>Time to first response</td><td>2–6 hours</td><td>&lt; 2 minutes (automated lanes), &lt; 30 minutes (approval lanes)</td></tr>
<tr><td>Bookings re-keyed by hand</td><td>100%</td><td>&lt; 30% (only those flagged for review)</td></tr>
<tr><td>Invoice disputes resolved first time</td><td>~60%</td><td>&gt; 90%, because every reply is backed by a line-by-line re-rate</td></tr>
<tr><td>PODs filed against the right consignment</td><td>manual, same day</td><td>automatic, within minutes; exceptions flagged</td></tr></table>

<h2>2. Architecture</h2>
<div class="arch">
  <div class="col c1"><h4>Channels</h4>
    <span class="chip">Gmail: customer inbox (poll every minute, attachments)</span>
    <span class="chip">Webhook: customer portal / EDI (header auth)</span>
    <span class="chip">Schedules: nightly KB refresh, 06:00 briefing</span>
    <span class="chip">Slack: approvals come back into the flow</span></div>
  <div class="col c2"><h4>n8n orchestration</h4>
    <span class="chip"><b>1 Intake &amp; AI Router</b>: normalise, dedupe, audit, sentiment, classify into 6 lanes</span>
    <span class="chip"><b>2 Document Processing</b>: PDF text + Claude vision → structured POD/BOL/DG record</span>
    <span class="chip"><b>3 Knowledge Base</b>: Drive policies → chunks → embeddings → Qdrant</span>
    <span class="chip"><b>4 Daily Briefing</b>: TMS + audit stats → Claude summary</span>
    <span class="chip"><b>5 Error Handler</b>: every failure → Slack + audit</span></div>
  <div class="col c3"><h4>Systems and AI</h4>
    <span class="chip">Claude Opus 5.5: agent, extraction, vision, writing</span>
    <span class="chip">Claude Haiku 5.5: sentiment and routing (high volume)</span>
    <span class="chip">Freight Inbox API (Python): validate + rate-card quote</span>
    <span class="chip">TMS API · Helpdesk API · Google Drive</span>
    <span class="chip">Postgres: audit log + agent memory · Qdrant: policies</span>
    <span class="chip">Slack: #dispatch #finance #ops-escalations #pod-review</span></div>
</div>
<h3>Design principles</h3>
<ul>
<li><b>AI for language, code for money.</b> Claude reads, classifies, extracts and drafts. Prices, re-rating, tolerances, priority scores and every routing decision after classification are deterministic code you can test and audit.</li>
<li><b>Read-only by default.</b> The tracking agent's tools can only read, and only the sender's own shipments (enforced by the TMS API, not the prompt).</li>
<li><b>Human gates, fail-closed.</b> Customer replies, bookings, credits, document filing and knowledge-base changes wait for a Slack approval; a timeout means "no". Autonomy is earned per lane (section 5).</li>
<li><b>Never lose a message.</b> SHA-256 fingerprint de-duplication, retries on every HTTP call, an error workflow on all workflows, and an audit row at every stage.</li>
<li><b>Right model for the job.</b> Haiku 5.5 handles the two calls every message makes; Opus 5.5 is used only where reasoning or messy input needs it.</li>
</ul>

<h3>Workflows</h3>
<table><tr><th>Workflow</th><th>Trigger</th><th>Nodes</th><th>AI nodes</th><th>n8n ID</th></tr>{wf_table()}</table>

<h2 class="pb">3. Workflow 1: Intake &amp; AI Router</h2>
<figure><img src="images/01-router-overview.png"><figcaption>Figure 1. The full router in the n8n editor: intake on the left, six intent lanes on the right. Red triangles mark nodes waiting for credentials.</figcaption></figure>
<figure><img src="images/02-router-detail.png"><figcaption>Figure 2. Intake pipeline, the Claude classifier and lanes A–D at working zoom.</figcaption></figure>
<figure><img src="images/02b-intake-governance.png"><figcaption>Figure 3. Intake with governance controls: kill switch, PII redaction, prompt-injection quarantine, then Claude sentiment and routing.</figcaption></figure>
<h3>Intake pipeline (every message)</h3>
<ol class="small">
<li><b>Gmail trigger / Webhook</b> → <b>Normalise</b> each into one shape: <code>channel, message_id, thread_id, sender, subject, body, has_attachments</code>.</li>
<li><b>Merge channels</b> → <b>Fingerprint + dedupe</b> (Code): SHA-256 of channel+sender+subject+body, kept 7 days in workflow static data. Duplicates stop here.</li>
<li><b>Kill switch</b>: if <code>AUTOMATION_PAUSED=true</code>, the message goes straight to #ops-inbox for a person.</li>
<li><b>Audit: received</b> → <b>Redact PII + injection check</b> (Code): card, TFN/ABN, BSB, phone and email patterns masked before any model sees the text; instruction-like text ("ignore previous instructions", "system prompt", ...) is flagged.</li>
<li><b>Injection suspected?</b> yes → quarantined in #ops-inbox, no automated action; no → <b>Sentiment</b> (Claude Haiku) → <b>Attach sentiment</b>.</li>
<li><b>Classify intent</b> (Claude Haiku text classifier, auto-fixing on): booking · tracking · invoice_dispute · documents · complaint · other. Each category is its own output.</li>
</ol>
"""
    body += lane("Lane A: Booking", [("Claude Opus extraction", "ai"), ("Python API quote", "code"), ("Dispatcher approval", "human")],
                 "Turns a free-text booking email into a TMS booking.",
                 ["<b>Extract booking</b>: information extractor with a JSON example schema (shipper, consignee, postcodes, date, service, pieces, weight, DG, notes).",
                  "<b>Validate + quote</b>: POST to the Freight Inbox API (Python): business rules, rate card, policies, reply draft. Returns <code>auto_accept</code> or <code>needs_review</code>.",
                  "<b>Auto-accept?</b> yes → <b>Booking autonomy = auto?</b> (<code>AUTONOMY_BOOKING</code>, default off) → off: the dispatcher approves even clean bookings; on: <b>TMS: create booking</b> → <b>Reply: booking confirmed</b>.",
                  "no → <b>Dispatcher approval (Slack)</b>: issues and quote, Approve/Reject, waits up to 4 h; only an explicit approval creates the booking. Rejected or timed out: <b>Reply: need more details</b>.",
                  "<b>Audit: booking</b>."],
                 "booking in TMS + confirmation email, or a reasoned request for details.")
    body += lane("Lane B: Tracking agent", [("Claude Opus agent", "ai"), ("3 read-only tools", "code"), ("Postgres memory", "code")],
                 "Answers \"where is my freight\" from live data and keeps context across a thread.",
                 ["<b>Tracking agent</b> (AI agent, max 6 iterations) with tools: <b>get shipment</b> (TMS, scoped to the sender), <b>live ETA</b> (telematics), <b>policy search</b> (Qdrant RAG over operations policies).",
                  "<b>Memory (Postgres)</b>: last 10 turns per email thread, so follow-ups like \"and the second pallet?\" work.",
                  "System prompt: never invent a status or time; if tools return nothing, say so and offer a call back.",
                  "<b>Tracking autonomy = auto?</b> (<code>AUTONOMY_TRACKING</code>, default off) → off: <b>Gate: tracking reply</b> in #customer-service shows the draft; approved → <b>Reply: tracking answer</b>; rejected or timed out → a person replies.", "<b>Audit: tracking</b>."],
                 "a short email with consignment number, latest event and time (Australia/Sydney).")
    body += lane("Lane C: Invoice dispute", [("Claude extraction + writing", "ai"), ("Deterministic re-rate", "code"), ("Finance approval", "human")],
                 "Checks a disputed invoice line by line against the contract.",
                 ["<b>Extract dispute</b>: invoice number, disputed amount, reason.",
                  "<b>TMS: get invoice</b> → <b>TMS: contract rates</b> → <b>Re-rate invoice</b> (Code): recompute each line from lane base + per-kg, minimum charge and fuel levy.",
                  "<b>Variance over tolerance?</b> (more than $5 or 1%): no → <b>Gate: no-variance reply</b> (Finance confirms) → <b>Reply: invoice is correct</b>.",
                  "yes → <b>Draft explanation</b> (Claude) → <b>Finance approval (Slack)</b> → <b>Credit approved?</b> → <b>Reply: dispute outcome</b>, or Finance replies personally.",
                  "<b>Audit: dispute</b>."],
                 "a factual reply; credit notes only after Finance approves.")
    body += lane("Lane D: Documents", [("Sub-workflow 2", "code")],
                 "Calls Document Processing with the message's attachments, then confirms receipt.",
                 ["<b>Run: document processing</b> (waits for result) → <b>Reply: documents received</b> → <b>Audit: documents</b>."],
                 "documents filed against the consignment; exceptions in #pod-review.")
    body += lane("Lane E: Complaint", [("Priority scoring", "code"), ("Ops escalation", "human")],
                 "Gets the right person on a complaint fast.",
                 ["<b>CRM: customer tier</b> → <b>Score priority</b> (Code): sentiment strength, key-account bonus, keywords (damage, injury, legal, media) → P1/P2/P3.",
                  "<b>Helpdesk: create ticket</b> → <b>Slack: #ops-escalations</b> → <b>Gate: complaint acknowledgement</b> (30-minute window) → <b>Reply: complaint acknowledged</b>, or Ops replies personally → <b>Audit: complaint</b>."],
                 "ticket + escalation within a minute; acknowledgement once Ops approves.")
    body += lane("Lane F: Other", [("Slack", "human")], "Anything unrouted goes to #ops-inbox so nothing is silently dropped.", ["<b>Slack: #ops-inbox (unrouted)</b>."], "a person decides.")

    body += f"""
<h2 class="pb">4. Supporting workflows</h2>
<h3>Workflow 2: Document Processing</h3>
<figure><img src="images/03-documents.png"><figcaption>Figure 4. Attachments split by type: PDFs to text extraction, photos to Claude vision; a structured record is cross-checked with the TMS before filing.</figcaption></figure>
<p class="small">Governance: clean reads still pass <b>Docs autonomy = auto?</b> (<code>AUTONOMY_DOCS</code>, default off) and <b>Gate: confirm filing</b> in #pod-review before anything is written to Drive or the TMS. Cross-check rules (Code): consignment exists; pieces match the booking; a POD is signed; damage noted; read confidence ≥ 0.85. Any failure goes to <b>#pod-review</b> instead of filing. Clean reads are saved to Drive as <code>CN_TYPE_yyyyMMdd-HHmm</code> and attached to the consignment in the TMS.</p>
<h3>Workflow 3: Knowledge Base (RAG) Ingestion</h3>
<figure><img src="images/04-knowledge-base.png"><figcaption>Figure 5. Nightly re-index of changed policy documents into Qdrant (1,200-character chunks, 150 overlap). The list of changed documents must be approved in #ops-policy first, because they change what the customer-facing agent says.</figcaption></figure>
<h3>Workflow 4: Daily Ops Briefing</h3>
<figure><img src="images/05-daily-briefing.png"><figcaption>Figure 6. Three data sources in parallel, bundled, summarised by Claude, sent to Slack and email.</figcaption></figure>
<h3>Workflow 5: Error Handler</h3>
<figure><img src="images/06-error-handler.png" style="width:70%"><figcaption>Figure 7. Set as the error workflow on the other four.</figcaption></figure>

<h2 class="pb">5. Governance and human gates</h2>
<p>Governance is designed in, not added later. The default is <b>fail-closed</b>: until a lane proves itself in shadow mode, a person approves every customer-facing message and every write. Approvals are Slack "send and wait" messages with Approve/Reject buttons. A timeout counts as <i>not approved</i> and hands the item to a person.</p>
<table><tr><th>#</th><th>Gate</th><th>Where</th><th>Channel</th><th>Timeout</th><th>Lifted by</th></tr>
<tr><td>1</td><td>Booking approval (clean bookings too)</td><td>Lane A</td><td>#dispatch</td><td>4 h</td><td><code>AUTONOMY_BOOKING=auto</code> (clean bookings only; exceptions always gated)</td></tr>
<tr><td>2</td><td>Tracking reply</td><td>Lane B</td><td>#customer-service</td><td>4 h</td><td><code>AUTONOMY_TRACKING=auto</code></td></tr>
<tr><td>3</td><td>Credit note / dispute reply</td><td>Lane C</td><td>#finance</td><td>4 h</td><td>never: money always needs a person</td></tr>
<tr><td>4</td><td>"Invoice is correct" reply</td><td>Lane C</td><td>#finance</td><td>4 h</td><td>never</td></tr>
<tr><td>5</td><td>Complaint acknowledgement</td><td>Lane E</td><td>#ops-escalations</td><td>30 min</td><td>never</td></tr>
<tr><td>6</td><td>Document filing (TMS write)</td><td>Workflow 2</td><td>#pod-review</td><td>4 h</td><td><code>AUTONOMY_DOCS=auto</code> (low-confidence reads always gated)</td></tr>
<tr><td>7</td><td>Knowledge-base re-index</td><td>Workflow 3</td><td>#ops-policy</td><td>12 h</td><td>never: policy changes alter what the agent tells customers</td></tr></table>
<h3>Controls</h3>
<table><tr><th>Risk</th><th>Control</th><th>Implemented in</th></tr>
<tr><td>Runaway automation</td><td>Kill switch <code>AUTOMATION_PAUSED</code>, read on every message</td><td>Intake</td></tr>
<tr><td>PII sent to model providers</td><td>Pattern redaction (cards, TFN/ABN, BSB, phone, email) before every model call; the sender address is kept only for routing and replies</td><td>Redact PII + injection check</td></tr>
<tr><td>Prompt injection</td><td>Instruction-like text is quarantined for a human; messages reach agents as data inside a defined prompt; tools are read-only and scoped server-side</td><td>Intake, Lane B</td></tr>
<tr><td>Hallucinated facts</td><td>Agents may only state tool results; numbers come from code; confidence thresholds on documents</td><td>Lanes A-C, Workflow 2</td></tr>
<tr><td>Wrong money</td><td>Deterministic re-rating, a tolerance rule, Finance approval</td><td>Lane C</td></tr>
<tr><td>Over-privileged access</td><td>Separate read-only and write-scoped API credentials; n8n credential vault; header-auth webhook</td><td>All</td></tr>
<tr><td>Silent failure</td><td>Error workflow on all workflows, retries, fail-closed approvals</td><td>Workflow 5</td></tr>
<tr><td>No accountability</td><td>Audit row at every stage (hash, stage, intent, PII count); Slack records who approved what; workflows generated from version-controlled code</td><td>Postgres, Git</td></tr>
<tr><td>Model drift</td><td>Model IDs pinned per node; a labelled evaluation set re-run before any model or prompt change</td><td>Rollout</td></tr></table>
<div class="box warn"><b>Autonomy ladder.</b> Shadow mode (no sends, no writes) → every action gated → gates lifted per lane only after two weeks at ≥ 98% approval with no material corrections, signed off by the lane owner. Money, complaints and knowledge-base changes stay gated permanently.</div>

<h2 class="pb">6. AI design</h2>
<table><tr><th>Step</th><th>Node</th><th>Model</th><th>Why AI here</th><th>Guardrail</th></tr>
<tr><td>Sentiment</td><td>Sentiment analysis</td><td>Haiku 5.5</td><td>tone is language</td><td>only feeds a priority score; never decides alone</td></tr>
<tr><td>Routing</td><td>Text classifier</td><td>Haiku 5.5</td><td>six fuzzy categories</td><td>fallback category "other" → a human; auto-fixing on</td></tr>
<tr><td>Booking extraction</td><td>Information extractor</td><td>Opus 5.5</td><td>messy free text, units, dates</td><td>schema-bound; validation and pricing in code</td></tr>
<tr><td>Tracking answers</td><td>AI agent + 3 tools + memory</td><td>Opus 5.5</td><td>multi-step lookups, conversational follow-ups</td><td>read-only tools scoped by the API; "never invent" prompt; 6-step cap</td></tr>
<tr><td>Dispute explanation</td><td>LLM chain</td><td>Opus 5.5</td><td>clear, polite wording</td><td>numbers come from code; Finance approves before sending</td></tr>
<tr><td>Document reading</td><td>Claude vision + extractor</td><td>Opus 5.5</td><td>photos of signed PODs, handwriting</td><td>confidence score; below 0.85 goes to a person</td></tr>
<tr><td>Daily briefing</td><td>LLM chain</td><td>Opus 5.5</td><td>summarising three data sources</td><td>"facts only from this data" prompt; internal audience</td></tr>
<tr><td>Policy search</td><td>Qdrant + embeddings</td><td>text-embedding-3-small</td><td>find the right policy paragraph</td><td>retrieval only; the agent cites, the TMS decides</td></tr></table>
<h3>Key prompts</h3>
<pre>Tracking agent (system)
You answer freight tracking questions for an Australian road carrier.
- Look up shipments with the tools; never invent a status, time or location.
- Only discuss shipments that belong to the sender's account (the tools enforce this).
- If the tools return nothing, say so and offer to have the team call back.
- Reply as a short, friendly email with the consignment number and the latest event (Australia/Sydney time).

Router (classifier system template)
You route messages for an Australian road carrier's operations inbox. Choose the single best
category. If a message is both a complaint and a tracking question, choose complaint.</pre>

<h2>7. Data and integrations</h2>
<table><tr><th>System</th><th>Calls</th><th>Direction</th></tr>
<tr><td>TMS API</td><td><code>POST /bookings</code>, <code>GET /shipments/{{ref}}</code>, <code>GET /eta/{{cn}}</code>, <code>GET /invoices/{{n}}</code>, <code>GET /customers/{{id}}/rates</code>, <code>GET /consignments/{{cn}}</code>, <code>POST /consignments/{{cn}}/documents</code>, <code>GET /jobs</code>, <code>GET /deliveries/at-risk</code></td><td>read + write</td></tr>
<tr><td>Freight Inbox API (Python)</td><td><code>POST /process</code>: validate, quote, policies, reply draft</td><td>read</td></tr>
<tr><td>Helpdesk</td><td><code>POST /tickets</code></td><td>write</td></tr>
<tr><td>Google Drive</td><td>upload documents; search + download policies</td><td>read + write</td></tr>
<tr><td>Postgres</td><td><code>ops_audit</code> table; n8n chat memory</td><td>write</td></tr>
<tr><td>Qdrant</td><td>collection <code>ops_policies</code></td><td>read (agent), write (nightly)</td></tr>
<tr><td>Slack</td><td>#dispatch, #finance, #customer-service, #ops-escalations, #pod-review, #ops-policy (approvals); #ops-escalations, #pod-review, #ops-inbox, #ops-daily, #automation, #automation-alerts</td><td>write + approval callbacks</td></tr></table>
<pre>CREATE TABLE ops_audit (
  id           bigserial PRIMARY KEY,
  message_hash text        NOT NULL,
  channel      text        NOT NULL,      -- email | portal | system
  sender       text,
  stage        text        NOT NULL,      -- received | booking_done | tracking_answered | ... | error
  intent       text,
  detail       jsonb       NOT NULL DEFAULT '{{}}',
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON ops_audit (message_hash);
CREATE INDEX ON ops_audit (created_at);</pre>

<h2>8. Reliability, security and cost</h2>
<h3>Reliability</h3>
<ul class="small">
<li><b>Idempotency:</b> message fingerprint stops double-polls and retries from creating duplicate bookings or tickets.</li>
<li><b>Retries:</b> every HTTP node retries 3 times with 2 s back-off and a 20 s timeout.</li>
<li><b>Approvals can't hang forever:</b> Slack waits are capped (30 min to 12 h by gate), then the item is treated as not approved and handed to a person.</li>
<li><b>Error workflow</b> on every workflow → Slack alert with an execution link + audit row.</li>
<li><b>Scale:</b> run n8n in queue mode (main + workers + Redis + Postgres). Lanes are independent, so workers scale horizontally.</li>
</ul>
<h3>Security and privacy</h3>
<ul class="small">
<li>All secrets live in n8n's encrypted credential store; nothing is in workflow JSON. The portal webhook uses header authentication.</li>
<li>Least privilege: the TMS token used by the agent's tools is read-only and filters by customer; only the booking and document nodes use a write-scoped token.</li>
<li>The audit log stores a hash and stage per message, not the full body; message bodies stay in Gmail. Retention follows the carrier's policy.</li>
<li>AI providers: Anthropic API (no training on API data by default); embeddings provider configurable.</li>
</ul>
<h3>Monthly AI cost estimate</h3>
<p class="small">Assumptions: 3,000 messages a month (40% booking, 30% tracking, 10% disputes, 10% documents, 7% complaints, 3% other). List prices per million tokens: Haiku 5.5 $0.10 in / $0.50 out; Opus 5.5 $4 in / $20 out. Token counts are planning estimates. Measure with real traffic before committing a budget.</p>
<table><tr><th>Item</th><th>Volume</th><th>Est. tokens per call</th><th>Est. cost / month</th></tr>
<tr><td>Sentiment + routing (Haiku, 2 calls)</td><td>3,000</td><td>3k in, 200 out</td><td class=num>$1.20</td></tr>
<tr><td>Booking extraction (Opus)</td><td>1,200</td><td>2k in, 300 out</td><td class=num>$16.80</td></tr>
<tr><td>Tracking agent (Opus, ~4 model calls)</td><td>900</td><td>16k in, 1.6k out</td><td class=num>$86.40</td></tr>
<tr><td>Disputes (extract + write)</td><td>300</td><td>3.5k in, 700 out</td><td class=num>$8.40</td></tr>
<tr><td>Documents (vision + extract)</td><td>300</td><td>5k in, 800 out</td><td class=num>$10.80</td></tr>
<tr><td>Daily briefing</td><td>22</td><td>6k in, 600 out</td><td class=num>$0.80</td></tr>
<tr><td><b>Total</b></td><td></td><td></td><td class=num><b>≈ $124</b></td></tr></table>
<p class="small">The tracking agent is about 70% of spend. If evaluation shows Sonnet-class quality is enough for tracking answers, that lane is the first place to cut cost.</p>

<h2>9. Testing and rollout</h2>
<ol class="small">
<li><b>Labelled sample set:</b> 200 real messages labelled by intent. Router accuracy target ≥ 95%; check the confusion between complaint and tracking.</li>
<li><b>Pinned data in n8n</b> for every lane, so each branch runs without live systems; the Freight Inbox API has its own pytest suite (16 tests).</li>
<li><b>Shadow mode (2 weeks):</b> the flow runs and posts to Slack, but sends no customer emails and creates no bookings. Compare with what coordinators did.</li>
<li><b>Lane by lane go-live:</b> tracking and documents first (low risk), then bookings with approval on everything, then relax to auto-accept.</li>
<li><b>Ongoing:</b> daily briefing shows auto vs reviewed counts; weekly review of rejected approvals to tune rules and prompts.</li>
</ol>

<h2>10. Deployment</h2>
<pre># docker compose (production shape)
n8n main (editor + webhooks) · n8n workers × N · Redis · Postgres 16 · Qdrant · Freight Inbox API

# environment
TMS_API_URL, FREIGHT_API_URL, HELPDESK_API_URL, DOCS_FOLDER_ID, POLICY_FOLDER_ID, OPS_MANAGER_EMAIL
EXECUTIONS_MODE=queue, N8N_ENCRYPTION_KEY, WEBHOOK_URL

# import (all five; IDs are fixed so sub-workflow links resolve)
n8n import:workflow --input=workflows/1-main.workflow.json   ... 5-err.workflow.json
# then add credentials: Gmail OAuth2, Slack, Anthropic, OpenAI (embeddings), Postgres, Qdrant,
# Google Drive OAuth2, Header Auth (portal) — and activate 1, 3, 4.</pre>

<h2 class="pb">Appendix A. Node inventory ({TOTAL} nodes)</h2>
<table class="small"><tr><th>Workflow</th><th>Node</th><th>Type</th></tr>
{inventory()}
</table>
<h2>Appendix B. Node types used</h2>
<table class="small"><tr><th>Type</th><th>Count</th></tr>
{''.join(f'<tr><td>{e(FRIENDLY.get(t, t))}</td><td class=num>{c}</td></tr>' for t, c in type_counts.most_common())}
</table>
"""
    OUT.write_text(f"<!doctype html><html><head><meta charset='utf-8'><title>Freight Ops Autopilot: Solution Design</title><style>{CSS}</style></head><body>{body}</body></html>", encoding="utf-8")
    print(f"wrote {OUT.name}: {len(flows)} workflows, {TOTAL} nodes, {AI_NODES} AI nodes")


if __name__ == "__main__":
    build()
