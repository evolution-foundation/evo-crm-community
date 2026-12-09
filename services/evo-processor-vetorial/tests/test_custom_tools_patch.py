"""Run inside the processor image:  python -m pytest or  python this_file.py"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

from src.services.adk.custom_tools import CustomToolBuilder

received = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("content-length", 0))
        received.append(json.loads(self.rfile.read(n)))
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *a):
        pass


def _server():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _tool(port):
    cfg = {
        "name": "enviar_lead",
        "description": "Envia o lead.",
        "method": "POST",
        "endpoint": f"http://127.0.0.1:{port}/hook",
        "headers": {},
        "parameters": {
            "body_params": {
                "conversation_id": {"source": "conversation_id"},
                "origem": {"source": "constant", "value": "instagram"},
                "nome": {"type": "string", "required": False, "description": "Nome"},
                "whatsapp": {"type": "string", "required": False, "description": "WhatsApp"},
                "resumo": {"type": "string", "required": True, "description": "Resumo"},
            }
        },
    }
    return CustomToolBuilder().build_tools({"http_tools": [cfg]})[0]


def test_declaration_lists_model_params_only():
    srv = _server()
    decl = _tool(srv.server_port)._get_declaration()
    props = set(decl.parameters.properties)
    assert props == {"nome", "whatsapp", "resumo"}
    assert decl.parameters.required == ["resumo"]


def test_call_sends_only_obtained_data_plus_session():
    srv = _server()
    tool = _tool(srv.server_port)
    ctx = SimpleNamespace(session=SimpleNamespace(id="conv-uuid-1_agent-uuid-2"))
    out = tool.func(resumo="quer orçamento", nome="Ana", whatsapp="", tool_context=ctx)
    assert json.loads(out) == {"ok": True}
    assert received[-1] == {
        "conversation_id": "conv-uuid-1",
        "nome": "Ana",
        "resumo": "quer orçamento",
        "origem": "instagram",
    }
    assert "whatsapp" not in received[-1]


def test_adk_run_async_injects_context_and_reports_missing_required():
    import asyncio

    srv = _server()
    tool = _tool(srv.server_port)
    ctx = SimpleNamespace(session=SimpleNamespace(id="conv-9_agent-9"))
    out = asyncio.run(tool.run_async(args={"resumo": "oi"}, tool_context=ctx))
    assert json.loads(out) == {"ok": True}
    assert received[-1]["conversation_id"] == "conv-9"
    missing = asyncio.run(tool.run_async(args={"nome": "Ana"}, tool_context=ctx))
    assert "resumo" in json.dumps(missing)
