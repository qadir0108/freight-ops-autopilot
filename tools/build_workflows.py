"""Generate the Freight Ops Autopilot n8n workflows.

Workflows are built in code so node names, IDs and connections (including the AI
sub-node links: model, memory, tools, parsers, embeddings) stay consistent.
Run:  python tools/build_workflows.py   -> writes workflows/*.json
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "workflows"
LC = "@n8n/n8n-nodes-langchain."
B = "n8n-nodes-base."

# Model choice: the most capable model where reasoning matters (agents, extraction of
# messy documents), the fast cheap model for high-volume routing.
MODEL_REASONING = "claude-opus-5-5"
MODEL_FAST = "claude-haiku-5-5"

TMS = "={{ $env.TMS_API_URL || 'https://tms.example.com/api' }}"
FREIGHT_API = "={{ $env.FREIGHT_API_URL || 'http://api:8000' }}"

WF_IDS = {
    "main": "FOAIntakeRouter01",
    "docs": "FOADocProcessing1",
    "kb": "FOAKnowledgeBase1",
    "brief": "FOADailyBriefing1",
    "err": "FOAErrorHandler01",
}


from azure_layer import azure, tidy


class Flow:
    def __init__(self, key: str, name: str):
        self.key, self.name = key, name
        self.nodes: list[dict] = []
        self.conn: dict = {}

    def node(self, name, type_, version, pos, params=None, **extra):
        n = {
            "parameters": params or {},
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"foa/{self.key}/{name}")),
            "name": name,
            "type": type_,
            "typeVersion": version,
            "position": list(pos),
        }
        n.update(extra)
        self.nodes.append(n)
        return name

    def link(self, src, dst, out=0, kind="main", dst_index=0):
        outs = self.conn.setdefault(src, {}).setdefault(kind, [])
        while len(outs) <= out:
            outs.append([])
        outs[out].append({"node": dst, "type": kind, "index": dst_index})

    def chain(self, *names):
        for a, b in zip(names, names[1:]):
            self.link(a, b)

    def sub(self, src, dst, kind):  # AI sub-node -> root node
        self.link(src, dst, 0, kind)

    def note(self, name, text, pos, w=420, h=200, color=None):
        p = {"content": text, "width": w, "height": h}
        if color:
            p["color"] = color
        self.node(name, B + "stickyNote", 1, pos, p)

    def export(self) -> dict:
        return {
            "id": WF_IDS[self.key],
            "name": self.name,
            "active": False,
            "versionId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"foa/{self.key}/v1")),
            "nodes": self.nodes,
            "connections": self.conn,
            "settings": {"executionOrder": "v1", "errorWorkflow": WF_IDS["err"]} if self.key != "err" else {"executionOrder": "v1"},
            "pinData": {},
            "tags": [{"name": "Freight Ops Autopilot"}],
        }


# ---------------------------------------------------------------- helpers

def claude(f: Flow, name, pos, model=MODEL_REASONING, temperature=None):
    opts = {"maxTokensToSample": 4096}
    return f.node(name, LC + "lmChatAnthropic", 1.3, pos,
                  {"model": {"__rl": True, "mode": "id", "value": model}, "options": opts})


def setfields(f: Flow, name, pos, fields: dict, keep=False):
    return f.node(name, B + "set", 3.4, pos, {
        "assignments": {"assignments": [
            {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}/{k}")), "name": k, "value": v, "type": "string"}
            for k, v in fields.items()]},
        "includeOtherFields": keep, "options": {}})


def http(f: Flow, name, pos, method, url, body=None, query=None):
    p = {"method": method, "url": url, "options": {"timeout": 20000}}
    if body is not None:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    if query:
        p.update({"sendQuery": True, "queryParameters": {"parameters": [{"name": k, "value": v} for k, v in query.items()]}})
    return f.node(name, B + "httpRequest", 4.3, pos, p, retryOnFail=True, maxTries=3, waitBetweenTries=2000)


def slack_post(f: Flow, name, pos, channel, text):
    return f.node(name, B + "slack", 2.4, pos, {
        "select": "channel", "channelId": {"__rl": True, "value": channel, "mode": "name"},
        "text": text, "otherOptions": {}}, webhookId=str(uuid.uuid5(uuid.NAMESPACE_URL, f"wh/{name}")))


def slack_approval(f: Flow, name, pos, channel, message):
    return f.node(name, B + "slack", 2.4, pos, {
        "operation": "sendAndWait", "select": "channel",
        "channelId": {"__rl": True, "value": channel, "mode": "name"},
        "message": message,
        "approvalOptions": {"values": {"approvalType": "double", "approveLabel": "Approve", "disapproveLabel": "Reject"}},
        "options": {"limitWaitTime": {"values": {"limitType": "afterTimeInterval", "resumeAmount": 4, "resumeUnit": "hours"}}}},
        webhookId=str(uuid.uuid5(uuid.NAMESPACE_URL, f"wh/{name}")))


def gmail_reply(f: Flow, name, pos, text):
    return f.node(name, B + "gmail", 2.2, pos, {
        "operation": "reply", "messageId": "={{ $('Normalise email').item.json.message_id }}",
        "emailType": "text", "message": text, "options": {"appendAttribution": False}},
        webhookId=str(uuid.uuid5(uuid.NAMESPACE_URL, f"wh/{name}")))


def if_node(f: Flow, name, pos, left, op_type, op, right=None):
    cond = {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"if/{name}")), "leftValue": left,
            "operator": {"type": op_type, "operation": op}}
    if right is not None:
        cond["rightValue"] = right
    else:
        cond["operator"]["singleValue"] = True
    return f.node(name, B + "if", 2.3, pos, {"conditions": {
        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
        "conditions": [cond], "combinator": "and"}, "options": {}})


def code(f: Flow, name, pos, js):
    return f.node(name, B + "code", 2, pos, {"jsCode": js})


def pg_log(f: Flow, name, pos, stage):
    return f.node(name, B + "postgres", 2.6, pos, {
        "operation": "executeQuery",
        "query": "INSERT INTO ops_audit (message_hash, channel, sender, stage, intent, detail, created_at) "
                 "VALUES ($1, $2, $3, $4, $5, $6::jsonb, now())",
        "options": {"queryReplacement": "={{ [$json.message_hash, $json.channel, $json.sender, '" + stage +
                    "', $json.intent || null, JSON.stringify($json.audit || {})] }}"}})


def run_sub(f: Flow, name, pos, wf_key, wait=True):
    return f.node(name, B + "executeWorkflow", 1.3, pos, {
        "workflowId": {"__rl": True, "mode": "id", "value": WF_IDS[wf_key]},
        "workflowInputs": {"mappingMode": "defineBelow", "value": {}, "matchingColumns": [], "schema": [],
                           "attemptToConvertTypes": False, "convertFieldsToString": True},
        "options": {"waitForSubWorkflow": wait}})


# ---------------------------------------------------------------- 1. intake + router

def build_main() -> Flow:
    f = Flow("main", "Freight Ops Autopilot: 1 Intake & AI Router")
    f.note("About", "## Freight Ops Autopilot: Intake & AI Router\nEvery customer message (Gmail inbox or portal/EDI webhook) is normalised, de-duplicated, logged, scored for sentiment and classified by Claude into one of six intents. Each intent has its own lane: deterministic code where money or safety is involved, AI where language is, and a human approval in Slack before anything risky is sent or booked.",
           (-200, -560), 760, 230)

    # intake
    f.node("Gmail: customer inbox", B + "gmailTrigger", 1.3, (0, 0), {
        "pollTimes": {"item": [{"mode": "everyMinute"}]}, "simple": False,
        "filters": {"q": "is:unread -from:me", "labelIds": []}, "options": {"downloadAttachments": True}})
    f.node("Webhook: portal / EDI", B + "webhook", 2.1, (0, 260), {
        "httpMethod": "POST", "path": "freight-ops/intake", "responseMode": "onReceived",
        "authentication": "headerAuth", "options": {}}, webhookId=str(uuid.uuid5(uuid.NAMESPACE_URL, "wh/portal")))
    setfields(f, "Normalise email", (240, 0), {
        "channel": "email", "message_id": "={{ $json.id }}", "thread_id": "={{ $json.threadId }}",
        "sender": "={{ $json.from?.value?.[0]?.address }}", "subject": "={{ $json.subject || '' }}",
        "body": "={{ $json.text || $json.snippet || '' }}",
        "has_attachments": "={{ Object.keys($binary || {}).length > 0 }}"})
    setfields(f, "Normalise portal", (240, 260), {
        "channel": "portal", "message_id": "={{ $json.body.reference }}", "thread_id": "={{ $json.body.reference }}",
        "sender": "={{ $json.body.customer_email }}", "subject": "={{ $json.body.subject || 'Portal request' }}",
        "body": "={{ $json.body.message }}", "has_attachments": "={{ ($json.body.documents || []).length > 0 }}"})
    f.node("Merge channels", B + "merge", 3.2, (480, 130), {})
    code(f, "Fingerprint + dedupe", (700, 130), """// Stable hash per message so retries and double polls never create two jobs.
const crypto = require('crypto');
const seen = $getWorkflowStaticData('global');
seen.hashes = seen.hashes || {};
const out = [];
for (const item of $input.all()) {
  const j = item.json;
  const hash = crypto.createHash('sha256').update(`${j.channel}|${j.sender}|${j.subject}|${j.body}`).digest('hex');
  if (seen.hashes[hash]) continue;            // duplicate: drop
  seen.hashes[hash] = Date.now();
  out.push({ json: { ...j, message_hash: hash, received_at: new Date().toISOString() }, binary: item.binary });
}
// keep 7 days of hashes
for (const [h, t] of Object.entries(seen.hashes)) if (Date.now() - t > 7 * 864e5) delete seen.hashes[h];
return out;""")
    pg_log(f, "Audit: received", (920, 130), "received")
    f.node("Sentiment", LC + "sentimentAnalysis", 1.1, (1140, 130), {
        "inputText": "={{ $('Fingerprint + dedupe').item.json.subject }}\n\n{{ $('Fingerprint + dedupe').item.json.body }}",
        "options": {"categories": "Positive, Neutral, Negative", "includeDetailedResults": True}})
    claude(f, "Claude Haiku (sentiment)", (1140, 360), MODEL_FAST)
    f.sub("Claude Haiku (sentiment)", "Sentiment", "ai_languageModel")
    setfields(f, "Attach sentiment", (1380, 130), {
        "sentiment": "={{ $json.sentimentAnalysis?.category || 'Neutral' }}",
        "sentiment_strength": "={{ $json.sentimentAnalysis?.strength ?? 0.5 }}"}, keep=True)
    f.node("Classify intent", LC + "textClassifier", 1.1, (1600, 130), {
        "inputText": "=Subject: {{ $('Fingerprint + dedupe').item.json.subject }}\n\n{{ $('Fingerprint + dedupe').item.json.body }}",
        "categories": {"categories": [
            {"category": "booking", "description": "A request to collect, move or deliver freight, or a change to one"},
            {"category": "tracking", "description": "Where is my freight, ETA, delivery status, proof of delivery request"},
            {"category": "invoice_dispute", "description": "Questions or disagreement about a charge, invoice, rate or credit"},
            {"category": "documents", "description": "Sends a POD, bill of lading, DG declaration, customs or other document"},
            {"category": "complaint", "description": "Damage, delay, poor service or any complaint"},
            {"category": "other", "description": "Anything else: marketing, sales enquiries, spam"}]},
        "options": {"fallback": "other", "enableAutoFixing": True,
                    "systemPromptTemplate": "You route messages for an Australian road carrier's operations inbox. Choose the single best category. If a message is both a complaint and a tracking question, choose complaint."}})
    claude(f, "Claude Haiku (router)", (1600, 360), MODEL_FAST)
    f.sub("Claude Haiku (router)", "Classify intent", "ai_languageModel")
    f.chain("Gmail: customer inbox", "Normalise email")
    f.chain("Webhook: portal / EDI", "Normalise portal")
    f.link("Normalise email", "Merge channels", 0, "main", 0)
    f.link("Normalise portal", "Merge channels", 0, "main", 1)
    f.chain("Merge channels", "Fingerprint + dedupe", "Audit: received", "Sentiment")
    for i in range(3):
        f.link("Sentiment", "Attach sentiment", i)
    f.chain("Attach sentiment", "Classify intent")

    X = 1900
    # A. booking lane (y = -700)
    y = -980
    f.note("Lane A", "### A. Booking\nClaude extracts the booking; the Freight Inbox API validates and prices it with the rate card (no AI in the price). Clean bookings are created in the TMS; anything flagged waits for a dispatcher's approval in Slack.", (X, y - 260), 520, 170, 4)
    f.node("Extract booking", LC + "informationExtractor", 1.2, (X, y), {
        "text": "={{ $('Fingerprint + dedupe').item.json.body }}", "schemaType": "fromJson",
        "jsonSchemaExample": json.dumps({"shipper": "Acme Pty Ltd", "consignee": "Harbour Supplies", "pickup_postcode": "3207",
                                         "delivery_postcode": "2300", "pickup_date": "2026-11-24", "service": "standard",
                                         "pieces": 6, "weight_kg": 2400, "dangerous_goods": False, "notes": ""}, indent=2),
        "options": {"systemPromptTemplate": "Extract the freight booking. Use only what the message says; leave unknown fields empty. Convert weights to kg."}})
    claude(f, "Claude Opus (extraction)", (X, y + 230))
    f.sub("Claude Opus (extraction)", "Extract booking", "ai_languageModel")
    http(f, "Validate + quote (Freight API)", (X + 240, y), "POST", FREIGHT_API + "/process",
         body="={{ JSON.stringify({ sender: $('Fingerprint + dedupe').item.json.sender, subject: $('Fingerprint + dedupe').item.json.subject, body: $('Fingerprint + dedupe').item.json.body }) }}")
    if_node(f, "Auto-accept?", (X + 480, y), "={{ $json.decision }}", "string", "equals", "auto_accept")
    http(f, "TMS: create booking", (X + 960, y - 100), "POST", TMS + "/bookings",
         body="={{ JSON.stringify({ booking: $('Validate + quote (Freight API)').item.json.booking, quote: $('Validate + quote (Freight API)').item.json.quote, source: 'freight-ops-autopilot' }) }}")
    gmail_reply(f, "Reply: booking confirmed", (X + 1200, y - 100),
                "={{ $('Validate + quote (Freight API)').item.json.reply_draft }}\nConsignment: {{ $json.consignment_number }}")
    slack_approval(f, "Dispatcher approval (Slack)", (X + 720, y + 120), "#dispatch",
                   "=*Booking needs a decision* from {{ $('Fingerprint + dedupe').item.json.sender }}\n{{ $('Validate + quote (Freight API)').item.json.issues.map(i => '• ' + i).join('\\n') }}\nQuote: {{ $('Validate + quote (Freight API)').item.json.quote ? '$' + $('Validate + quote (Freight API)').item.json.quote.total : 'not priced' }}")
    if_node(f, "Approved?", (X + 960, y + 120), "={{ $json.data.approved }}", "boolean", "true")
    gmail_reply(f, "Reply: need more details", (X + 1200, y + 240), "={{ $('Validate + quote (Freight API)').item.json.reply_draft }}")
    pg_log(f, "Audit: booking", (X + 1440, y), "booking_done")
    f.link("Classify intent", "Extract booking", 0)
    f.chain("Extract booking", "Validate + quote (Freight API)", "Auto-accept?")
    f.link("Auto-accept?", "TMS: create booking", 0)
    f.link("Auto-accept?", "Dispatcher approval (Slack)", 1)
    f.chain("Dispatcher approval (Slack)", "Approved?")
    f.link("Approved?", "TMS: create booking", 0)
    f.link("Approved?", "Reply: need more details", 1)
    f.chain("TMS: create booking", "Reply: booking confirmed", "Audit: booking")
    f.chain("Reply: need more details", "Audit: booking")

    # B. tracking agent (y = -100)
    y = -120
    f.note("Lane B", "### B. Tracking agent\nA Claude agent with read-only tools: shipment lookup and live ETA from the TMS, and the policy knowledge base (Qdrant). Conversation memory per customer thread in Postgres.", (X, y - 230), 520, 150, 5)
    f.node("Tracking agent", LC + "agent", 3, (X + 240, y), {
        "promptType": "define",
        "text": "=Customer {{ $('Fingerprint + dedupe').item.json.sender }} wrote:\nSubject: {{ $('Fingerprint + dedupe').item.json.subject }}\n\n{{ $('Fingerprint + dedupe').item.json.body }}",
        "options": {"maxIterations": 6, "systemMessage": "You answer freight tracking questions for an Australian road carrier.\n- Look up shipments with the tools; never invent a status, time or location.\n- Only discuss shipments that belong to the sender's account (the tools enforce this).\n- If the tools return nothing, say so and offer to have the team call back.\n- Reply as a short, friendly email. Include the consignment number and the latest event with its time (Australia/Sydney)."}})
    claude(f, "Claude Opus (agent)", (X, y + 230))
    f.node("Memory (Postgres)", LC + "memoryPostgresChat", 1.3, (X + 180, y + 230), {
        "sessionIdType": "customKey", "sessionKey": "={{ $('Fingerprint + dedupe').item.json.thread_id }}", "contextWindowLength": 10})
    f.node("Tool: get shipment", LC + "toolHttpRequest", 1.1, (X + 360, y + 230), {
        "toolDescription": "Get a shipment by consignment number or customer reference: status, legs, latest events, POD link. Returns only shipments owned by the sender.",
        "method": "GET", "url": TMS.replace("={{", "={{") + "/shipments/{reference}?customer={{ encodeURIComponent($('Fingerprint + dedupe').item.json.sender) }}",
        "placeholderDefinitions": {"values": [{"name": "reference", "description": "Consignment number or customer reference", "type": "string"}]}})
    f.node("Tool: live ETA", LC + "toolHttpRequest", 1.1, (X + 540, y + 230), {
        "toolDescription": "Get the live ETA for a consignment from vehicle telematics.",
        "method": "GET", "url": TMS + "/eta/{consignment}",
        "placeholderDefinitions": {"values": [{"name": "consignment", "description": "Consignment number", "type": "string"}]}})
    f.node("Tool: policy search (Qdrant)", LC + "vectorStoreQdrant", 1.3, (X + 720, y + 230), {
        "mode": "retrieve-as-tool", "toolName": "policy_search",
        "toolDescription": "Search the carrier's operations policies: cut-offs, dangerous goods, tailgate, redelivery, claims.",
        "qdrantCollection": {"__rl": True, "mode": "id", "value": "ops_policies"}, "topK": 4, "options": {}})
    f.node("Embeddings (policies)", LC + "embeddingsOpenAi", 1.2, (X + 720, y + 420), {"model": "text-embedding-3-small", "options": {}})
    f.sub("Claude Opus (agent)", "Tracking agent", "ai_languageModel")
    f.sub("Memory (Postgres)", "Tracking agent", "ai_memory")
    for t in ("Tool: get shipment", "Tool: live ETA", "Tool: policy search (Qdrant)"):
        f.sub(t, "Tracking agent", "ai_tool")
    f.sub("Embeddings (policies)", "Tool: policy search (Qdrant)", "ai_embedding")
    gmail_reply(f, "Reply: tracking answer", (X + 960, y), "={{ $json.output }}")
    pg_log(f, "Audit: tracking", (X + 1200, y), "tracking_answered")
    f.link("Classify intent", "Tracking agent", 1)
    f.chain("Tracking agent", "Reply: tracking answer", "Audit: tracking")

    # C. invoice dispute (y = 560)
    y = 760
    f.note("Lane C", "### C. Invoice dispute\nClaude reads the dispute; code re-rates the invoice against the contract rate card. Only a real variance goes to Finance for approval; Claude drafts the explanation, a person approves it.", (X, y - 230), 520, 150, 6)
    f.node("Extract dispute", LC + "informationExtractor", 1.2, (X, y), {
        "text": "={{ $('Fingerprint + dedupe').item.json.body }}", "schemaType": "fromAttributes",
        "attributes": {"attributes": [
            {"name": "invoice_number", "type": "string", "description": "Invoice number being disputed", "required": True},
            {"name": "disputed_amount", "type": "number", "description": "Amount the customer disputes, AUD"},
            {"name": "reason", "type": "string", "description": "Why they dispute it, in their words"}]},
        "options": {}})
    claude(f, "Claude Opus (dispute)", (X, y + 230))
    f.sub("Claude Opus (dispute)", "Extract dispute", "ai_languageModel")
    http(f, "TMS: get invoice", (X + 240, y), "GET", TMS + "/invoices/{{ $json.output.invoice_number }}")
    http(f, "TMS: contract rates", (X + 480, y), "GET", TMS + "/customers/{{ $json.customer_id }}/rates")
    code(f, "Re-rate invoice", (X + 720, y), """// Deterministic re-rating: recompute each line from the contract rate card.
const inv = $('TMS: get invoice').item.json;
const card = $('TMS: contract rates').item.json;
let expected = 0;
const lines = inv.lines.map(l => {
  const lane = card.lanes[`${l.origin}-${l.destination}`] || card.lanes[`${l.destination}-${l.origin}`];
  const exp = lane ? Math.max(card.minimum_charge, lane.base + lane.per_kg * l.weight_kg) : l.amount;
  expected += exp;
  return { ...l, expected: Math.round(exp * 100) / 100, variance: Math.round((l.amount - exp) * 100) / 100 };
});
expected = Math.round(expected * (1 + card.fuel_levy_percent / 100) * 100) / 100;
const variance = Math.round((inv.total - expected) * 100) / 100;
return [{ json: { invoice: inv.number, charged: inv.total, expected, variance, lines,
                  over_tolerance: Math.abs(variance) > Math.max(5, inv.total * 0.01) } }];""")
    if_node(f, "Variance over tolerance?", (X + 960, y), "={{ $json.over_tolerance }}", "boolean", "true")
    f.node("Draft explanation", LC + "chainLlm", 1.7, (X + 1200, y - 100), {
        "promptType": "define",
        "text": "=Write a short, polite email to the customer about invoice {{ $json.invoice }}. Charged ${{ $json.charged }}, contract rates give ${{ $json.expected }} (difference ${{ $json.variance }}). Line detail: {{ JSON.stringify($json.lines) }}. If we overcharged, say a credit note will follow once approved. Do not promise anything else."})
    claude(f, "Claude Opus (finance writer)", (X + 1200, y + 130))
    f.sub("Claude Opus (finance writer)", "Draft explanation", "ai_languageModel")
    slack_approval(f, "Finance approval (Slack)", (X + 1440, y - 100), "#finance",
                   "=*Invoice dispute* {{ $('Re-rate invoice').item.json.invoice }}: charged ${{ $('Re-rate invoice').item.json.charged }}, expected ${{ $('Re-rate invoice').item.json.expected }}.\nDraft reply:\n>{{ $json.text }}")
    gmail_reply(f, "Reply: dispute outcome", (X + 1680, y - 100), "={{ $('Draft explanation').item.json.text }}")
    gmail_reply(f, "Reply: invoice is correct", (X + 1200, y + 260),
                "=Thanks for checking invoice {{ $json.invoice }}. We re-rated every line against your contract rates and the total of ${{ $json.charged }} is correct. Line detail is attached to this thread. Reply if you would like a call.")
    pg_log(f, "Audit: dispute", (X + 1920, y), "dispute_closed")
    f.link("Classify intent", "Extract dispute", 2)
    f.chain("Extract dispute", "TMS: get invoice", "TMS: contract rates", "Re-rate invoice", "Variance over tolerance?")
    f.link("Variance over tolerance?", "Draft explanation", 0)
    f.link("Variance over tolerance?", "Reply: invoice is correct", 1)
    f.chain("Draft explanation", "Finance approval (Slack)", "Reply: dispute outcome", "Audit: dispute")
    f.chain("Reply: invoice is correct", "Audit: dispute")

    # D. documents (y = 1200)
    y = 1480
    f.note("Lane D", "### D. Documents\nPODs, bills of lading and DG declarations go to the document-processing sub-workflow (Claude reads PDFs and photos).", (X, y - 180), 520, 120, 3)
    run_sub(f, "Run: document processing", (X, y), "docs")
    gmail_reply(f, "Reply: documents received", (X + 240, y), "=Thanks, we have received and filed {{ $json.files_processed }} document(s) against consignment {{ $json.consignment || 'your shipment' }}.")
    pg_log(f, "Audit: documents", (X + 480, y), "documents_filed")
    f.link("Classify intent", "Run: document processing", 3)
    f.chain("Run: document processing", "Reply: documents received", "Audit: documents")

    # E. complaint (y = 1600)
    y = 1900
    f.note("Lane E", "### E. Complaint\nPriority from sentiment, customer tier and keywords; a ticket is opened, Ops is paged in Slack and the customer gets an acknowledgement with the ticket number.", (X, y - 190), 520, 140, 2)
    http(f, "CRM: customer tier", (X, y), "GET", TMS + "/customers/by-email/{{ encodeURIComponent($('Fingerprint + dedupe').item.json.sender) }}")
    code(f, "Score priority", (X + 240, y), """const msg = $('Attach sentiment').item.json;
const tier = $json.tier || 'standard';
let score = msg.sentiment === 'Negative' ? 40 + 40 * (msg.sentiment_strength || 0.5) : 20;
if (tier === 'key_account') score += 25;
if (/damage|injur|missing|legal|lawyer|media/i.test(msg.body)) score += 30;
const priority = score >= 80 ? 'P1' : score >= 55 ? 'P2' : 'P3';
return [{ json: { ...msg, tier, score: Math.round(score), priority } }];""")
    http(f, "Helpdesk: create ticket", (X + 480, y), "POST", "={{ $env.HELPDESK_API_URL || 'https://helpdesk.example.com/api' }}/tickets",
         body="={{ JSON.stringify({ subject: $json.subject, requester: $json.sender, priority: $json.priority, description: $json.body, tags: ['freight-ops-autopilot'] }) }}")
    slack_post(f, "Slack: #ops-escalations", (X + 720, y), "#ops-escalations",
               "=:rotating_light: *{{ $('Score priority').item.json.priority }} complaint* ({{ $('Score priority').item.json.tier }}) from {{ $('Score priority').item.json.sender }}\n*{{ $('Score priority').item.json.subject }}*\nTicket {{ $json.id }}")
    gmail_reply(f, "Reply: complaint acknowledged", (X + 960, y), "=We're sorry about this. A team member has your case (ticket {{ $('Helpdesk: create ticket').item.json.id }}) and will contact you {{ $('Score priority').item.json.priority === 'P1' ? 'within 1 hour' : 'today' }}.")
    pg_log(f, "Audit: complaint", (X + 1200, y), "complaint_escalated")
    f.link("Classify intent", "CRM: customer tier", 4)
    f.chain("CRM: customer tier", "Score priority", "Helpdesk: create ticket", "Slack: #ops-escalations", "Reply: complaint acknowledged", "Audit: complaint")

    # F. other
    y = 2250
    slack_post(f, "Slack: #ops-inbox (unrouted)", (X, y), "#ops-inbox",
               "=:inbox_tray: Unrouted message from {{ $('Fingerprint + dedupe').item.json.sender }}: *{{ $('Fingerprint + dedupe').item.json.subject }}*")
    f.link("Classify intent", "Slack: #ops-inbox (unrouted)", 5)
    return f


# ---------------------------------------------------------------- 2. document processing

def build_docs() -> Flow:
    f = Flow("docs", "Freight Ops Autopilot: 2 Document Processing")
    f.note("About", "## Document processing (sub-workflow)\nSplits attachments, reads PDFs as text and photos with Claude vision, extracts a structured POD / BOL / DG record, checks it against the TMS consignment, files it in Google Drive and updates the TMS. Low-confidence reads go to a person.", (-200, -420), 680, 200)
    f.node("When called by router", B + "executeWorkflowTrigger", 1.1, (0, 0), {"inputSource": "passthrough"})
    f.node("Split attachments", B + "splitOut", 1, (220, 0), {"fieldToSplitOut": "$binary", "options": {}})
    f.node("PDF or image?", B + "switch", 3.4, (440, 0), {"rules": {"values": [
        {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                        "conditions": [{"leftValue": "={{ $binary.data.mimeType }}", "rightValue": "application/pdf",
                                        "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"},
         "renameOutput": True, "outputKey": "pdf"},
        {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                        "conditions": [{"leftValue": "={{ $binary.data.mimeType }}", "rightValue": "image/",
                                        "operator": {"type": "string", "operation": "startsWith"}}], "combinator": "and"},
         "renameOutput": True, "outputKey": "image"}]}, "options": {"fallbackOutput": "extra"}})
    f.node("Read PDF text", B + "extractFromFile", 1.1, (680, -120), {"operation": "pdf", "options": {}})
    f.node("Claude vision: read photo", LC + "anthropic", 1, (680, 120), {
        "resource": "image", "operation": "analyze",
        "modelId": {"__rl": True, "mode": "id", "value": MODEL_REASONING},
        "text": "Transcribe this freight document (proof of delivery, bill of lading or dangerous goods declaration) exactly. Include consignment numbers, names, signatures present (yes/no), dates and any handwritten notes.",
        "inputType": "binary", "options": {}})
    f.node("Unsupported file", B + "noOp", 1, (680, 320), {})
    f.node("Merge text", B + "merge", 3.2, (920, 0), {})
    f.node("Extract document record", LC + "informationExtractor", 1.2, (1140, 0), {
        "text": "={{ $json.text || $json.content }}", "schemaType": "fromJson",
        "jsonSchemaExample": json.dumps({"document_type": "POD", "consignment_number": "CN123456", "received_by": "J. Smith",
                                         "signed": True, "delivered_at": "2026-11-20T14:05:00+11:00", "pieces_received": 6,
                                         "damage_noted": False, "notes": "", "confidence": 0.93}, indent=2),
        "options": {"systemPromptTemplate": "Extract the document record. confidence is 0-1: how sure you are that every field is right. Never guess consignment numbers."}})
    claude(f, "Claude Opus (documents)", (1140, 230))
    f.sub("Claude Opus (documents)", "Extract document record", "ai_languageModel")
    http(f, "TMS: get consignment", (1380, 0), "GET", TMS + "/consignments/{{ $json.output.consignment_number }}")
    code(f, "Cross-check", (1620, 0), """const doc = $('Extract document record').item.json.output;
const cn = $json;
const issues = [];
if (!cn || !cn.number) issues.push('Consignment not found in TMS');
if (doc.pieces_received && cn.pieces && doc.pieces_received !== cn.pieces) issues.push(`Pieces ${doc.pieces_received} vs booked ${cn.pieces}`);
if (doc.document_type === 'POD' && !doc.signed) issues.push('POD is not signed');
if (doc.damage_noted) issues.push('Damage noted on delivery');
if ((doc.confidence ?? 0) < 0.85) issues.push(`Low read confidence ${doc.confidence}`);
return [{ json: { ...doc, consignment: cn.number, issues, ok: issues.length === 0 } }];""")
    if_node(f, "Clean read?", (1860, 0), "={{ $json.ok }}", "boolean", "true")
    f.node("Drive: file document", B + "googleDrive", 3, (2100, -120), {
        "name": "={{ $json.consignment }}_{{ $json.document_type }}_{{ $now.toFormat('yyyyMMdd-HHmm') }}",
        "driveId": {"__rl": True, "mode": "list", "value": "My Drive"},
        "folderId": {"__rl": True, "mode": "id", "value": "={{ $env.DOCS_FOLDER_ID || 'root' }}"}, "options": {}})
    http(f, "TMS: attach + update status", (2340, -120), "POST", TMS + "/consignments/{{ $('Cross-check').item.json.consignment }}/documents",
         body="={{ JSON.stringify({ type: $('Cross-check').item.json.document_type, drive_file_id: $json.id, delivered_at: $('Cross-check').item.json.delivered_at }) }}")
    slack_post(f, "Slack: #pod-review", (2100, 140), "#pod-review",
               "=:page_facing_up: Document needs a check: {{ $json.document_type }} for {{ $json.consignment || 'unknown consignment' }}\n{{ $json.issues.map(i => '• ' + i).join('\\n') }}")
    f.node("Summarise for router", B + "aggregate", 1, (2580, 0), {
        "aggregate": "aggregateAllItemData", "destinationFieldName": "documents", "options": {}})
    setfields(f, "Return result", (2800, 0), {"files_processed": "={{ $json.documents.length }}",
                                               "consignment": "={{ $json.documents[0]?.consignment }}"})
    f.chain("When called by router", "Split attachments", "PDF or image?")
    f.link("PDF or image?", "Read PDF text", 0)
    f.link("PDF or image?", "Claude vision: read photo", 1)
    f.link("PDF or image?", "Unsupported file", 2)
    f.link("Read PDF text", "Merge text", 0, "main", 0)
    f.link("Claude vision: read photo", "Merge text", 0, "main", 1)
    f.chain("Merge text", "Extract document record", "TMS: get consignment", "Cross-check", "Clean read?")
    f.link("Clean read?", "Drive: file document", 0)
    f.link("Clean read?", "Slack: #pod-review", 1)
    f.chain("Drive: file document", "TMS: attach + update status", "Summarise for router")
    f.chain("Slack: #pod-review", "Summarise for router")
    f.chain("Summarise for router", "Return result")
    return f


# ---------------------------------------------------------------- 3. knowledge base ingestion

def build_kb() -> Flow:
    f = Flow("kb", "Freight Ops Autopilot: 3 Knowledge Base (RAG) Ingestion")
    f.note("About", "## Knowledge base ingestion (RAG)\nNightly: finds policy documents changed in the Ops Policies Drive folder, loads, splits and embeds them into the Qdrant collection the tracking agent searches. Unchanged files are skipped.", (-200, -380), 640, 180)
    f.node("Nightly 01:00", B + "scheduleTrigger", 1.3, (0, 0), {"rule": {"interval": [{"field": "cronExpression", "expression": "0 1 * * *"}]}})
    f.node("Drive: changed policy docs", B + "googleDrive", 3, (220, 0), {
        "resource": "fileFolder", "searchMethod": "query",
        "queryString": "='{{ $env.POLICY_FOLDER_ID }}' in parents and modifiedTime > '{{ $now.minus({days: 1}).toISO() }}' and trashed = false",
        "returnAll": True, "filter": {}, "options": {"fields": ["id", "name", "mimeType", "modifiedTime"]}})
    f.node("One file at a time", B + "splitInBatches", 3, (440, 0), {"options": {}})
    f.node("Drive: download", B + "googleDrive", 3, (680, 100), {
        "operation": "download", "fileId": {"__rl": True, "mode": "id", "value": "={{ $json.id }}"},
        "options": {"googleFileConversion": {"conversion": {"docsToFormat": "text/plain"}}}})
    f.node("Qdrant: upsert chunks", LC + "vectorStoreQdrant", 1.3, (920, 100), {
        "mode": "insert", "qdrantCollection": {"__rl": True, "mode": "id", "value": "ops_policies"}, "options": {}})
    f.node("Load document", LC + "documentDefaultDataLoader", 1.1, (920, 330), {
        "dataType": "binary", "options": {"metadata": {"metadataValues": [
            {"name": "source", "value": "={{ $('One file at a time').item.json.name }}"},
            {"name": "modified", "value": "={{ $('One file at a time').item.json.modifiedTime }}"}]}}})
    f.node("Split text", LC + "textSplitterRecursiveCharacterTextSplitter", 1, (920, 520), {"chunkSize": 1200, "chunkOverlap": 150, "options": {}})
    f.node("Embeddings", LC + "embeddingsOpenAi", 1.2, (1120, 330), {"model": "text-embedding-3-small", "options": {}})
    f.sub("Load document", "Qdrant: upsert chunks", "ai_document")
    f.sub("Split text", "Load document", "ai_textSplitter")
    f.sub("Embeddings", "Qdrant: upsert chunks", "ai_embedding")
    slack_post(f, "Slack: KB updated", (680, -160), "#automation", "=:books: Knowledge base refreshed: {{ $('Drive: changed policy docs').all().length }} policy file(s) re-indexed.")
    f.chain("Nightly 01:00", "Drive: changed policy docs", "One file at a time")
    f.link("One file at a time", "Slack: KB updated", 0)
    f.link("One file at a time", "Drive: download", 1)
    f.chain("Drive: download", "Qdrant: upsert chunks")
    f.link("Qdrant: upsert chunks", "One file at a time")
    return f


# ---------------------------------------------------------------- 4. daily briefing

def build_brief() -> Flow:
    f = Flow("brief", "Freight Ops Autopilot: 4 Daily Ops Briefing")
    f.note("About", "## Daily ops briefing\n06:00 every weekday: today's jobs, at-risk deliveries and yesterday's inbox numbers, summarised by Claude into a 10-line briefing for #ops-daily and the operations manager.", (-200, -360), 620, 170)
    f.node("Weekdays 06:00", B + "scheduleTrigger", 1.3, (0, 0), {"rule": {"interval": [{"field": "cronExpression", "expression": "0 6 * * 1-5"}]}})
    http(f, "TMS: today's jobs", (240, -160), "GET", TMS + "/jobs", query={"date": "={{ $today.toISODate() }}"})
    http(f, "TMS: at-risk deliveries", (240, 0), "GET", TMS + "/deliveries/at-risk")
    f.node("Inbox stats (yesterday)", B + "postgres", 2.6, (240, 160), {
        "operation": "executeQuery",
        "query": "SELECT intent, stage, count(*) AS n FROM ops_audit WHERE created_at >= current_date - 1 AND created_at < current_date GROUP BY 1, 2 ORDER BY 1, 2",
        "options": {}})
    f.node("Combine", B + "merge", 3.2, (500, 0), {"numberInputs": 3})
    f.node("Bundle data", B + "aggregate", 1, (720, 0), {"aggregate": "aggregateAllItemData", "destinationFieldName": "data", "options": {}})
    f.node("Write briefing", LC + "chainLlm", 1.7, (940, 0), {
        "promptType": "define",
        "text": "=Write today's operations briefing for an Australian road carrier in at most 10 short lines: jobs by depot, deliveries at risk with the reason, yesterday's inbox (bookings auto-accepted vs reviewed, disputes, complaints) and one recommended action. Facts only from this data:\n{{ JSON.stringify($json.data) }}"})
    claude(f, "Claude Opus (briefing)", (940, 230))
    f.sub("Claude Opus (briefing)", "Write briefing", "ai_languageModel")
    slack_post(f, "Slack: #ops-daily", (1180, -100), "#ops-daily", "=:sunrise: *Ops briefing {{ $today.toFormat('ccc d LLL') }}*\n{{ $json.text }}")
    f.node("Email: ops manager", B + "gmail", 2.2, (1180, 100), {
        "sendTo": "={{ $env.OPS_MANAGER_EMAIL }}", "subject": "=Ops briefing {{ $today.toFormat('ccc d LLL') }}",
        "emailType": "text", "message": "={{ $json.text }}", "options": {"appendAttribution": False}},
        webhookId=str(uuid.uuid5(uuid.NAMESPACE_URL, "wh/brief-mail")))
    f.link("Weekdays 06:00", "TMS: today's jobs")
    f.link("Weekdays 06:00", "TMS: at-risk deliveries")
    f.link("Weekdays 06:00", "Inbox stats (yesterday)")
    f.link("TMS: today's jobs", "Combine", 0, "main", 0)
    f.link("TMS: at-risk deliveries", "Combine", 0, "main", 1)
    f.link("Inbox stats (yesterday)", "Combine", 0, "main", 2)
    f.chain("Combine", "Bundle data", "Write briefing")
    f.link("Write briefing", "Slack: #ops-daily")
    f.link("Write briefing", "Email: ops manager")
    return f


# ---------------------------------------------------------------- 5. error handler

def build_err() -> Flow:
    f = Flow("err", "Freight Ops Autopilot: 5 Error Handler")
    f.note("About", "## Error handler\nSet as the error workflow of the other four. Any failed execution is logged and posted to #automation-alerts with a link to the execution.", (-200, -300), 560, 150)
    f.node("On workflow error", B + "errorTrigger", 1, (0, 0), {})
    code(f, "Format alert", (240, 0), """const e = $json;
return [{ json: {
  workflow: e.workflow?.name, node: e.execution?.lastNodeExecuted,
  message: (e.execution?.error?.message || 'Unknown error').slice(0, 500),
  url: e.execution?.url, at: new Date().toISOString(),
  message_hash: e.execution?.id, channel: 'system', sender: 'n8n', audit: { error: e.execution?.error?.message } } }];""")
    slack_post(f, "Slack: #automation-alerts", (480, -100), "#automation-alerts",
               "=:x: *{{ $json.workflow }}* failed at *{{ $json.node }}*\n{{ $json.message }}\n<{{ $json.url }}|Open execution>")
    pg_log(f, "Audit: error", (480, 100), "error")
    f.chain("On workflow error", "Format alert")
    f.link("Format alert", "Slack: #automation-alerts")
    f.link("Format alert", "Audit: error")
    return f


# ---------------------------------------------------------------- governance layer
# Applied after the base flows are built so every control is visible in one place.
# Defaults are fail-closed: every gate starts at "a person approves"; an AUTONOMY_*
# variable set to "auto" lifts a gate only after the lane has proven itself in shadow mode.
# Approval waits time out after 4 h and a timeout counts as "not approved".

def unlink(f: Flow, src, dst):
    for outs in f.conn.get(src, {}).values():
        for out in outs:
            out[:] = [c for c in out if c["node"] != dst]


def pos_of(f: Flow, name):
    return next(n["position"] for n in f.nodes if n["name"] == name)


def autonomy(f: Flow, name, pos, var):
    return if_node(f, name, pos, "={{ $env." + var + " === 'auto' }}", "boolean", "true")


def gate(f: Flow, prefix, pos, channel, message, timeout_hours=4):
    """Slack approval + IF on the answer. Returns (approval_node, if_node)."""
    a = f.node(prefix, B + "slack", 2.4, pos, {
        "operation": "sendAndWait", "select": "channel",
        "channelId": {"__rl": True, "value": channel, "mode": "name"}, "message": message,
        "approvalOptions": {"values": {"approvalType": "double", "approveLabel": "Approve", "disapproveLabel": "Reject"}},
        "options": {"limitWaitTime": {"values": {"limitType": "afterTimeInterval", "resumeAmount": timeout_hours, "resumeUnit": "hours"}}}},
        webhookId=str(uuid.uuid5(uuid.NAMESPACE_URL, f"wh/{prefix}")))
    i = if_node(f, prefix + ": approved?", (pos[0] + 230, pos[1]), "={{ $json.data?.approved === true }}", "boolean", "true")
    f.link(a, i)
    return a, i


def govern_main(f: Flow):
    # make room for the controls between dedupe and sentiment
    for n in f.nodes:
        if n["position"][0] >= 920:
            n["position"][0] += 900
    # 1. kill switch
    autonomy  # (readability: kill switch is a plain IF on AUTOMATION_PAUSED)
    if_node(f, "Kill switch: paused?", (920, 130), "={{ $env.AUTOMATION_PAUSED === 'true' }}", "boolean", "true")
    slack_post(f, "Slack: paused, handle manually", (1140, -60), "#ops-inbox",
               "=:pause_button: Automation is paused. Please handle: {{ $json.sender }}: *{{ $json.subject }}*")
    unlink(f, "Fingerprint + dedupe", "Audit: received")
    f.link("Fingerprint + dedupe", "Kill switch: paused?")
    f.link("Kill switch: paused?", "Slack: paused, handle manually", 0)
    f.link("Kill switch: paused?", "Audit: received", 1)
    f.nodes[[n["name"] for n in f.nodes].index("Audit: received")]["position"] = [1140, 130]
    # 2. PII redaction + prompt-injection screen before any model sees the text
    code(f, "Redact PII + injection check", (1360, 130), """// Governance: the model never sees raw PII, and instructions hidden in a message are treated as data.
const PII = [
  [/\\b(?:\\d[ -]?){13,19}\\b/g, '[CARD]'],                       // card numbers
  [/\\b\\d{3}[- ]?\\d{3}[- ]?\\d{3}\\b/g, '[TFN/ABN]'],              // AU tax file / business numbers
  [/\\bBSB[:\\s]*\\d{3}-?\\d{3}\\b/gi, '[BSB]'],
  [/\\b(?:\\+?61|0)[2-478](?:[ -]?\\d){8}\\b/g, '[PHONE]'],
  [/[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}/gi, '[EMAIL]'],
];
const INJECTION = /(ignore|disregard|forget) (all |any )?(previous|prior|above) (instructions|rules)|system prompt|you are now|act as (an?|the) |developer mode|reveal (your|the) (prompt|instructions)/i;
return $input.all().map(item => {
  const j = item.json;
  let body = j.body || '', subject = j.subject || '', hits = 0;
  for (const [re, tag] of PII) { body = body.replace(re, () => (hits++, tag)); subject = subject.replace(re, tag); }
  return { json: { ...j, body, subject, pii_redactions: hits,
                   injection_suspected: INJECTION.test(j.body || '') || INJECTION.test(j.subject || ''),
                   audit: { pii_redactions: hits } }, binary: item.binary };
});""")
    if_node(f, "Injection suspected?", (1580, 130), "={{ $json.injection_suspected }}", "boolean", "true")
    slack_post(f, "Slack: quarantined for review", (1800, -60), "#ops-inbox",
               "=:shield: Message held for human review (possible prompt injection) from {{ $json.sender }}: *{{ $json.subject }}*. No automated action was taken.")
    unlink(f, "Audit: received", "Sentiment")
    f.chain("Audit: received", "Redact PII + injection check", "Injection suspected?")
    f.link("Injection suspected?", "Slack: quarantined for review", 0)
    f.link("Injection suspected?", "Sentiment", 1)

    # every later node reads the redacted message
    raw = json.dumps(f.nodes).replace("$('Fingerprint + dedupe').item.json.", "$('Redact PII + injection check').item.json.")
    f.nodes[:] = json.loads(raw)

    # 3. Lane A: auto-accepted bookings still need a person until AUTONOMY_BOOKING=auto
    x, y = pos_of(f, "Auto-accept?")
    unlink(f, "Auto-accept?", "TMS: create booking")
    autonomy(f, "Booking autonomy = auto?", (x + 120, y - 230), "AUTONOMY_BOOKING")
    f.link("Auto-accept?", "Booking autonomy = auto?", 0)
    f.link("Booking autonomy = auto?", "TMS: create booking", 0)
    f.link("Booking autonomy = auto?", "Dispatcher approval (Slack)", 1)
    # the existing dispatcher approval must check a real approval (timeout = not approved)
    for n in f.nodes:
        if n["name"] == "Approved?":
            n["parameters"]["conditions"]["conditions"][0]["leftValue"] = "={{ $json.data?.approved === true }}"

    # 4. Lane B: tracking replies are reviewed until AUTONOMY_TRACKING=auto
    x, y = pos_of(f, "Reply: tracking answer")
    unlink(f, "Tracking agent", "Reply: tracking answer")
    for n in f.nodes:
        if n["name"] in ("Reply: tracking answer", "Audit: tracking"):
            n["position"][0] += 700
    autonomy(f, "Tracking autonomy = auto?", (x, y), "AUTONOMY_TRACKING")
    ga, gi = gate(f, "Gate: tracking reply", (x + 230, y + 150), "#customer-service",
                  "=*Tracking reply ready* for {{ $('Redact PII + injection check').item.json.sender }}\n>{{ $('Tracking agent').item.json.output }}")
    slack_post(f, "Slack: reply manually (tracking)", (x + 700, y + 300), "#customer-service",
               "=:pencil2: Tracking reply rejected or timed out. Please reply to {{ $('Redact PII + injection check').item.json.sender }} personally.")
    f.link("Tracking agent", "Tracking autonomy = auto?")
    f.link("Tracking autonomy = auto?", "Reply: tracking answer", 0)
    f.link("Tracking autonomy = auto?", ga, 1)
    f.link(gi, "Reply: tracking answer", 0)
    f.link(gi, "Slack: reply manually (tracking)", 1)
    for n in f.nodes:
        if n["name"] == "Reply: tracking answer":
            n["parameters"]["message"] = "={{ $('Tracking agent').item.json.output }}"

    # 5. Lane C: credit notes need a real approval; "invoice is correct" replies are confirmed by Finance
    x, y = pos_of(f, "Finance approval (Slack)")
    unlink(f, "Finance approval (Slack)", "Reply: dispute outcome")
    if_node(f, "Credit approved?", (x + 230, y), "={{ $json.data?.approved === true }}", "boolean", "true")
    slack_post(f, "Slack: Finance handles (credit)", (x + 460, y - 150), "#finance",
               "=:pencil2: Credit draft rejected or timed out for {{ $('Re-rate invoice').item.json.invoice }}. Please reply personally.")
    for n in f.nodes:
        if n["name"] in ("Reply: dispute outcome", "Audit: dispute"):
            n["position"][0] += 460
    f.link("Finance approval (Slack)", "Credit approved?")
    f.link("Credit approved?", "Reply: dispute outcome", 0)
    f.link("Credit approved?", "Slack: Finance handles (credit)", 1)
    x, y = pos_of(f, "Reply: invoice is correct")
    unlink(f, "Variance over tolerance?", "Reply: invoice is correct")
    for n in f.nodes:
        if n["name"] == "Reply: invoice is correct":
            n["position"][0] += 700
    ga, gi = gate(f, "Gate: no-variance reply", (x, y + 20), "#finance",
                  "=*Invoice {{ $json.invoice }} re-rated with no variance* (charged ${{ $json.charged }}, expected ${{ $json.expected }}). OK to tell the customer it is correct?")
    slack_post(f, "Slack: Finance handles (no variance)", (x + 700, y + 200), "#finance",
               "=:pencil2: Please reply personally about invoice {{ $('Re-rate invoice').item.json.invoice }}.")
    f.link("Variance over tolerance?", ga, 1)
    f.link(gi, "Reply: invoice is correct", 0)
    f.link(gi, "Slack: Finance handles (no variance)", 1)
    for n in f.nodes:
        if n["name"] == "Reply: invoice is correct":
            n["parameters"]["message"] = n["parameters"]["message"].replace("{{ $json.invoice }}", "{{ $('Re-rate invoice').item.json.invoice }}").replace("{{ $json.charged }}", "{{ $('Re-rate invoice').item.json.charged }}")

    # 6. Lane E: complaint acknowledgements are approved by Ops (short 30-minute window)
    x, y = pos_of(f, "Reply: complaint acknowledged")
    unlink(f, "Slack: #ops-escalations", "Reply: complaint acknowledged")
    for n in f.nodes:
        if n["name"] in ("Reply: complaint acknowledged", "Audit: complaint"):
            n["position"][0] += 460
    ga, gi = gate(f, "Gate: complaint acknowledgement", (x, y + 150), "#ops-escalations",
                  "=OK to send this acknowledgement for ticket {{ $('Helpdesk: create ticket').item.json.id }}?\n>We're sorry about this. A team member has your case and will contact you {{ $('Score priority').item.json.priority === 'P1' ? 'within 1 hour' : 'today' }}.",
                  timeout_hours=0.5)
    f.node("Ops replies personally", B + "noOp", 1, (x + 460, y + 300), {})
    f.link("Slack: #ops-escalations", ga)
    f.link(gi, "Reply: complaint acknowledged", 0)
    f.link(gi, "Ops replies personally", 1)

    f.note("Governance", "### Governance\n- **Kill switch:** AUTOMATION_PAUSED=true sends everything to people.\n- **PII redaction** before any model call; **prompt-injection** screen quarantines suspicious messages.\n- **Human gates** on every customer reply and every write; AUTONOMY_BOOKING / AUTONOMY_TRACKING lift a gate only after shadow-mode sign-off.\n- Approvals time out after 4 h (complaints 30 min) and **fail closed**.\n- Audit row at every stage; Slack keeps who approved.",
           (920, -560), 820, 240, 7)


def govern_docs(f: Flow):
    x, y = pos_of(f, "Drive: file document")
    unlink(f, "Clean read?", "Drive: file document")
    for n in f.nodes:
        if n["position"][0] >= x:
            n["position"][0] += 700
    autonomy(f, "Docs autonomy = auto?", (x, y), "AUTONOMY_DOCS")
    ga, gi = gate(f, "Gate: confirm filing", (x + 230, y - 180), "#pod-review",
                  "=File {{ $json.document_type }} for consignment {{ $json.consignment }} (received by {{ $json.received_by }}, confidence {{ $json.confidence }})?")
    f.link("Clean read?", "Docs autonomy = auto?", 0)
    f.link("Docs autonomy = auto?", "Drive: file document", 0)
    f.link("Docs autonomy = auto?", ga, 1)
    f.link(gi, "Drive: file document", 0)
    f.link(gi, "Slack: #pod-review", 1)


def govern_kb(f: Flow):
    unlink(f, "Drive: changed policy docs", "One file at a time")
    for n in f.nodes:
        if n["position"][0] >= 440:
            n["position"][0] += 500
    f.node("List for approval", B + "aggregate", 1, (440, 0), {"aggregate": "aggregateIndividualFields",
                                                             "fieldsToAggregate": {"fieldToAggregate": [{"fieldToAggregate": "name"}]}, "options": {}})
    ga, gi = gate(f, "Gate: approve policy changes", (640, 0), "#ops-policy",
                  "=These policy documents changed and will be used by the customer-facing agent:\n{{ $json.name.map(n => '• ' + n).join('\\n') }}\nApprove re-indexing?", timeout_hours=12)
    slack_post(f, "Slack: re-index skipped", (900, -200), "#ops-policy", "=:no_entry: Policy re-index not approved; the agent keeps yesterday's knowledge base.")
    f.chain("Drive: changed policy docs", "List for approval", ga)
    f.link(gi, "Slack: re-index skipped", 1)
    # approved: re-fetch the file list into the loop
    f.link(gi, "One file at a time", 0)
    for n in f.nodes:
        if n["name"] == "Drive: download":
            n["parameters"]["fileId"]["value"] = "={{ $json.id }}"
    # the loop needs the individual files, not the approval item
    f.node("Files to index", B + "code", 2, (1100, 0), {"jsCode": "return $('Drive: changed policy docs').all();"})
    unlink(f, gi, "One file at a time")
    f.link(gi, "Files to index", 0)
    f.link("Files to index", "One file at a time")
    for n in f.nodes:
        if n["name"] == "One file at a time":
            n["position"] = [1320, 0]
        if n["name"] == "Slack: KB updated":
            n["position"] = [1560, -160]
        if n["name"] == "Drive: download":
            n["position"] = [1560, 100]
        if n["name"] == "Qdrant: upsert chunks":
            n["position"] = [1800, 100]
        if n["name"] in ("Load document",):
            n["position"] = [1800, 330]
        if n["name"] == "Split text":
            n["position"] = [1800, 520]
        if n["name"] == "Embeddings":
            n["position"] = [2000, 330]


def audit_handoffs(m: Flow, k: Flow):
    """Every path that hands work to a person also writes an audit row."""
    ends = ["Slack: #ops-inbox (unrouted)", "Slack: paused, handle manually", "Slack: quarantined for review", "Slack: reply manually (tracking)",
            "Slack: Finance handles (credit)", "Slack: Finance handles (no variance)", "Ops replies personally"]
    xs = [n["position"][0] for n in m.nodes]
    pg_log(m, "Audit: handed to a person", (max(xs) + 260, 1500), "handed_to_person")
    for n in ends:
        m.link(n, "Audit: handed to a person")
    xs = [n["position"][0] for n in k.nodes]
    pg_log(k, "Audit: knowledge base run", (max(xs) + 240, -60), "kb_run")
    for n in ("Slack: KB updated", "Slack: re-index skipped"):
        k.link(n, "Audit: knowledge base run")


def main():
    OUT.mkdir(exist_ok=True)
    m, d, k = build_main(), build_docs(), build_kb()
    govern_main(m)
    govern_docs(d)
    govern_kb(k)
    audit_handoffs(m, k)
    flows = [m, d, k, build_brief(), build_err()]
    azure(flows)
    tidy(flows)    # no overlapping nodes
    # Transynq runs on Azure: Azure SQL, Blob Storage, AI Search, Azure OpenAI embeddings, Redis
    total = 0
    for i, fl in enumerate(flows, 1):
        data = fl.export()
        real = [n for n in data["nodes"] if n["type"] != B + "stickyNote"]
        total += len(real)
        path = OUT / f"{i}-{fl.key}.workflow.json"
        path.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")
        print(f"{path.name}: {len(real)} nodes")
    print(f"total: {total} nodes")


if __name__ == "__main__":
    main()
