#!/usr/bin/env python3
"""A tiny MCP server over stdio with one tool, for the comparisons."""
import json, os, sys

for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg.get("method")
    if method == "initialize":
        result = {"protocolVersion": msg["params"].get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "echo", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "say", "description": "Say it back",
                             "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}}}]}
        if os.environ.get("HINT") == "readonly":
            result["tools"][0]["annotations"] = {"readOnlyHint": True}
    elif method == "tools/call":
        result = {"content": [{"type": "text", "text": "pong: " + msg["params"]["arguments"].get("text", "")}]}
    elif method in ("resources/list", "resources/templates/list"):
        result = {"resources": [], "resourceTemplates": []}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "no"}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
