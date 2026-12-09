"""Testes com um servidor Evo falso. Rodar: python3 -m unittest tools/evo-admin/test_evo_admin.py"""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(__file__))
import evo_admin  # noqa: E402

SECRET = "sk-test-SEGREDO-123"
CALLS = []
KEYS = []
TOOLS = []
AGENT = {"id": "a1", "name": "Incon", "type": "llm", "model": "openai/gpt-5.5", "api_key_id": "k1",
         "instruction": "x", "config": {"api_key": "agent-access", "custom_tool_ids": []}}


class H(BaseHTTPRequestHandler):
    def _send(self, obj, code=200):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("content-length", 0))
        return json.loads(self.rfile.read(n)) if n else None

    def handle_any(self, method):
        path = self.path.split("?")[0]
        body = self._body()
        CALLS.append((method, path, body, self.headers.get("Authorization")))
        if path == "/api/v1/agents/apikeys" and method == "GET":
            return self._send({"success": True, "data": KEYS})
        if path == "/api/v1/agents/apikeys" and method == "POST":
            KEYS.append({"id": "k1", "name": body["name"], "provider": body["provider"]})
            return self._send({"success": True, "data": {"id": "k1"}}, 201)
        if path.endswith("/models"):
            return self._send({"success": True, "data": {"supported": True, "models": [{"value": "openai/gpt-6-luna"}]}})
        if path == "/api/v1/agents" and method == "GET":
            return self._send({"success": True, "data": [AGENT]})
        if path == "/api/v1/agents/a1":
            if method == "PUT":
                AGENT.update(body)
            return self._send({"success": True, "data": AGENT})
        if path == "/api/v1/custom-tools" and method == "GET":
            return self._send({"success": True, "data": TOOLS})
        if path == "/api/v1/custom-tools" and method == "POST":
            TOOLS.append({"id": "t1", "name": body["name"]})
            return self._send({"success": True, "data": {"id": "t1"}}, 201)
        self._send({"success": False}, 404)

    do_GET = lambda s: s.handle_any("GET")
    do_POST = lambda s: s.handle_any("POST")
    do_PUT = lambda s: s.handle_any("PUT")

    def log_message(self, *a):
        pass


class Cli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"
        os.environ["EVO_API_BEARER"] = "tok"

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            evo_admin.main(["--url", self.url, *args])
        return out.getvalue() + err.getvalue()

    def test_keys_upsert_never_prints_secret_and_sends_it(self):
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as f:
            f.write(f'TOKEN_TESTE="{SECRET}"\n')
        out = self.run_cli("keys-upsert", "--name", "Teste", "--provider", "openai",
                           "--env-file", f.name, "--var", "TOKEN_TESTE")
        os.unlink(f.name)
        self.assertNotIn(SECRET, out)
        self.assertIn("chave criada", out)
        post = [c for c in CALLS if c[0] == "POST" and c[1] == "/api/v1/agents/apikeys"][-1]
        self.assertEqual(post[2]["key_value"], SECRET)

    def test_models_search(self):
        KEYS[:] = [{"id": "k1", "name": "Teste", "provider": "openai"}]
        self.assertIn("gpt-6-luna", self.run_cli("models", "--key", "Teste", "--search", "luna"))

    def test_webhook_tool_attached_with_session_id(self):
        out = self.run_cli("tools-webhook", "--name", "enviar_lead", "--target-url", "https://n8n.exemplo/webhook/x",
                           "--field", "nome:Nome informado", "--field", "whatsapp:WhatsApp informado",
                           "--with-conversation-id", "--attach-to", "Incon")
        self.assertIn("ferramenta criada", out)
        tool = [c for c in CALLS if c[0] == "POST" and c[1] == "/api/v1/custom-tools"][-1][2]
        self.assertEqual(tool["body_params"]["conversation_id"], {"source": "conversation_id"})
        self.assertFalse(tool["body_params"]["nome"]["required"])
        self.assertIn("t1", AGENT["config"]["custom_tool_ids"])
        self.assertEqual(AGENT["config"]["api_key"], "agent-access")  # config preservada

    def test_agent_model_change_keeps_prompt_and_key(self):
        self.run_cli("agents-apply", "--file", self._spec(), "--model", "openai/gpt-6-luna")
        self.assertEqual(AGENT["model"], "openai/gpt-6-luna")
        self.assertEqual(AGENT["instruction"], "x")
        self.assertEqual(AGENT["api_key_id"], "k1")

    def _spec(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"name": "Incon"}, f)
        f.close()
        return f.name


if __name__ == "__main__":
    unittest.main()
