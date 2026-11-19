"""Azure data layer for the Transynq logistics flows (Freight Ops Autopilot).

Transynq runs on Azure: Azure SQL for operational data and audit, Azure Blob Storage for documents,
Azure AI Search + Azure OpenAI embeddings for the policy knowledge base, Azure Cache for Redis for
agent memory, Key Vault for secrets. This pass swaps the generic nodes for their Azure equivalents
after the governance layer has been applied, renaming nodes everywhere they are referenced.
"""

from __future__ import annotations

import json

from layout import declutter

B = "n8n-nodes-base."
LC = "@n8n/n8n-nodes-langchain."


def sq(expr: str) -> str:
    """Escape an n8n expression for a T-SQL N'' literal (the Microsoft SQL node has no bind variables)."""
    return "{{ String(" + expr + ").replace(/'/g, \"''\") }}"


def rename(f, old, new):
    raw = json.dumps({"nodes": f.nodes, "conn": f.conn})
    raw = raw.replace(json.dumps(old), json.dumps(new)).replace(f"$('{old}')", f"$('{new}')")
    d = json.loads(raw)
    f.nodes, f.conn = d["nodes"], d["conn"]


def node(f, name):
    return next(n for n in f.nodes if n["name"] == name)


def swap(f, name, type_, version, params, new_name=None):
    n = node(f, name)
    n.update(type=type_, typeVersion=version, parameters=params)
    if new_name:
        rename(f, name, new_name)


def audit_sql(stage_expr_from_param: dict) -> dict:
    return stage_expr_from_param


WIDE = ("agent", "chainLlm", "textClassifier", "informationExtractor", "sentimentAnalysis")


def spread(f, gap=340):
    """Push nodes right when a wide AI node would overlap its neighbour (as drawn by the n8n editor)."""
    main = [n for n in f.nodes if not n["type"].endswith("stickyNote")]
    for _ in range(30):
        moved = False
        for w in main:
            if w["type"].split(".")[-1] not in WIDE:
                continue
            wx, wy = w["position"]
            hit = [n for n in main if n is not w and wx < n["position"][0] < wx + gap and abs(n["position"][1] - wy) < 90]
            if hit:
                x0 = min(n["position"][0] for n in hit)
                for n in f.nodes:
                    if n["position"][0] >= x0:
                        n["position"][0] += wx + gap - x0
                moved = True
        if not moved:
            break


def azure(flows):
    for f in flows:
        spread(f)
        for n in list(f.nodes):
            p = n["parameters"]
            if n["type"] == B + "postgres" and "INSERT INTO ops_audit" in p.get("query", ""):
                stage = p["options"]["queryReplacement"].split("'")[1]
                n.update(type=B + "microsoftSql", typeVersion=1.1, parameters={"operation": "executeQuery", "query":
                         "=INSERT INTO ops.audit_log (message_hash, channel, sender, stage, intent, detail, created_at) VALUES ("
                         f"N'{sq('$json.message_hash || $execution.id')}', N'{sq('$json.channel || \"\"')}', N'{sq('$json.sender || \"\"')}', "
                         f"N'{stage}', N'{sq('$json.intent || \"\"')}', N'{sq('JSON.stringify($json.audit || {})')}', SYSUTCDATETIME())"})
        names = {n["name"] for n in f.nodes}

        if "Inbox stats (yesterday)" in names:
            swap(f, "Inbox stats (yesterday)", B + "microsoftSql", 1.1, {"operation": "executeQuery", "query":
                 "SELECT intent, stage, COUNT(*) AS n FROM ops.audit_log WHERE created_at >= DATEADD(day, -1, CAST(SYSUTCDATETIME() AS date)) "
                 "AND created_at < CAST(SYSUTCDATETIME() AS date) GROUP BY intent, stage ORDER BY intent, stage"})

        if "Memory (Postgres)" in names:
            sk = node(f, "Memory (Postgres)")["parameters"]["sessionKey"]
            swap(f, "Memory (Postgres)", LC + "memoryRedisChat", 1.5,
                 {"sessionIdType": "customKey", "sessionKey": sk, "sessionTTL": 604800, "contextWindowLength": 10}, "Memory (Azure Cache for Redis)")
        if "Tool: policy search (Qdrant)" in names:
            old = node(f, "Tool: policy search (Qdrant)")["parameters"]
            swap(f, "Tool: policy search (Qdrant)", LC + "vectorStoreAzureAISearch", 1.3,
                 {"mode": "retrieve-as-tool", "toolName": old["toolName"], "toolDescription": old["toolDescription"],
                  "indexName": "ops-policies", "topK": 4, "options": {}}, "Tool: policy search (Azure AI Search)")
        for e in ("Embeddings (policies)", "Embeddings"):
            if e in names:
                swap(f, e, LC + "embeddingsAzureOpenAi", 1, {"model": "text-embedding-3-small", "options": {}}, e.replace("Embeddings", "Embeddings (Azure OpenAI)") if e == "Embeddings" else "Embeddings (Azure OpenAI)")

        if "Drive: file document" in names:
            blob = "={{ $json.consignment }}/{{ $json.document_type }}-{{ $execution.id }}.pdf"
            swap(f, "Drive: file document", B + "azureStorage", 1,
                 {"authentication": "oAuth2", "resource": "blob", "operation": "create",
                  "container": {"__rl": True, "mode": "id", "value": "ops-documents"}, "blobCreate": blob,
                  "from": "binary", "binaryPropertyName": "data", "options": {}}, "Blob: file document")
            tms = node(f, "TMS: attach + update status")
            tms["parameters"]["jsonBody"] = tms["parameters"].get("jsonBody", "").replace(
                "drive_file_id: $json.id", "blob: 'ops-documents/' + $('Cross-check').item.json.consignment + '/' + $('Cross-check').item.json.document_type + '-' + $execution.id + '.pdf'")

        if "Drive: changed policy docs" in names:
            swap(f, "Drive: changed policy docs", B + "azureStorage", 1,
                 {"authentication": "oAuth2", "resource": "blob", "operation": "getAll",
                  "container": {"__rl": True, "mode": "id", "value": "ops-policies"}, "returnAll": True, "options": {}}, "Blob: policy docs")
            # keep only documents changed in the last 24 hours, before the approval gate
            x, y = node(f, "Blob: policy docs")["position"]
            f.node("Changed in last 24h", B + "code", 2, (x + 110, y + 160), {"jsCode":
                   "const since = Date.now() - 24 * 3600 * 1000;\n"
                   "return $input.all().filter(i => new Date(i.json.properties?.lastModified || i.json.lastModified || 0).getTime() > since);"})
            nxt = f.conn["Blob: policy docs"]["main"][0]
            f.conn["Blob: policy docs"]["main"][0] = [{"node": "Changed in last 24h", "type": "main", "index": 0}]
            f.conn["Changed in last 24h"] = {"main": [nxt]}
            for n in f.nodes:
                if n["type"] == B + "code" and "$('Blob: policy docs').all()" in n["parameters"].get("jsCode", ""):
                    n["parameters"]["jsCode"] = "return $('Changed in last 24h').all();"
            swap(f, "Drive: download", B + "azureStorage", 1,
                 {"authentication": "oAuth2", "resource": "blob", "operation": "get",
                  "container": {"__rl": True, "mode": "id", "value": "ops-policies"},
                  "blob": {"__rl": True, "mode": "id", "value": "={{ $json.name }}"}, "options": {}}, "Blob: download")
            swap(f, "Qdrant: upsert chunks", LC + "vectorStoreAzureAISearch", 1.3,
                 {"mode": "insert", "indexName": "ops-policies", "options": {}}, "Azure AI Search: upsert chunks")
            for n in f.nodes:
                if n["name"] == "Load document":
                    vals = n["parameters"]["options"]["metadata"]["metadataValues"]
                    for v in vals:
                        v["value"] = v["value"].replace("modifiedTime", "properties?.lastModified")

        for n in f.nodes:  # sticky notes: say what is really used
            if n["type"] == B + "stickyNote":
                c = n["parameters"]["content"]
                c = (c.replace("policy knowledge base (Qdrant)", "policy knowledge base (Azure AI Search)")
                      .replace("Conversation memory per customer thread in Postgres", "Conversation memory per customer thread in Azure Cache for Redis")
                      .replace("in the Ops Policies Drive folder", "in the ops-policies Blob container")
                      .replace("into the Qdrant collection", "into the Azure AI Search index")
                      .replace("Google Drive and updates the TMS", "Azure Blob Storage and updates the TMS"))
                n["parameters"]["content"] = c


def tidy(flows):
    for f in flows:
        assert declutter(f.nodes, f.conn), f'could not remove overlaps in {f.name}'
