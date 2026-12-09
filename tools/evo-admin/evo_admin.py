#!/usr/bin/env python3
"""evo-admin: configura o Evo CRM (agentes nativos, chaves de modelo, ferramentas, canais) por API.

Só biblioteca padrão. Nunca imprime segredos: chaves de modelo são lidas de um arquivo .env
(ou variável de ambiente) e enviadas por HTTPS direto à API; respostas que carregam segredo
nunca são exibidas. Ver README.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_URL = "https://evo-api.agenciavetorial.com"
DEFAULT_TOKEN_FILE = "/Users/ricardohenrique/Private/credenciais/Evo/evo.env"
SECRET_KEYS = re.compile(r"(key|token|secret|password|authorization)", re.I)


class EvoError(SystemExit):
    pass


def die(msg: str) -> "EvoError":
    print(f"erro: {msg}", file=sys.stderr)
    raise EvoError(1)


# ---------------------------------------------------------------- segredos ----
def read_env_file(path: str, names: list[str]) -> dict[str, str]:
    """Lê só os nomes pedidos de um arquivo KEY=VALUE (sem expandir nada)."""
    p = Path(path).expanduser()
    if not p.is_file():
        die(f"arquivo de ambiente não encontrado: {p}")
    found: dict[str, str] = {}
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k.startswith("export "):
            k = k[7:].strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if k in names:
            found[k] = v
    return found


def load_secret(env_file: str | None, var: str) -> str:
    if env_file:
        value = read_env_file(env_file, [var]).get(var, "")
    else:
        value = os.environ.get(var, "")
    if not value:
        die(f"variável {var} vazia ou ausente ({'arquivo ' + env_file if env_file else 'ambiente'})")
    return value


# --------------------------------------------------------------------- HTTP ----
class Client:
    def __init__(self, url: str, token_file: str | None):
        self.base = url.rstrip("/") + "/api/v1"
        self.headers = {"Accept": "application/json", "User-Agent": "evo-admin/1"}
        bearer = os.environ.get("EVO_API_BEARER")
        access = os.environ.get("EVO_API_ACCESS_TOKEN")
        if not (bearer or access):
            tf = token_file or (DEFAULT_TOKEN_FILE if Path(DEFAULT_TOKEN_FILE).is_file() else None)
            if tf:
                vals = read_env_file(tf, ["EVO_API_ACCESS_TOKEN", "EVO_API_BEARER"])
                bearer, access = vals.get("EVO_API_BEARER"), vals.get("EVO_API_ACCESS_TOKEN")
        if bearer:
            self.headers["Authorization"] = f"Bearer {bearer}"
        elif access:
            self.headers["api_access_token"] = access
        else:
            die(
                "sem credencial: defina EVO_API_ACCESS_TOKEN (ou EVO_API_BEARER) no ambiente "
                f"ou em {DEFAULT_TOKEN_FILE} (veja README, seção Autenticação)"
            )

    def call(self, method: str, path: str, body=None, query: dict | None = None, quiet_body=False):
        url = self.base + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = json.dumps(body).encode() if body is not None else None
        headers = dict(self.headers)
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode() or "null"
        except urllib.error.HTTPError as e:
            detail = "" if quiet_body else e.read().decode(errors="replace")[:300]
            die(f"{method} {path} -> HTTP {e.code} {detail}".strip())
        except urllib.error.URLError as e:
            die(f"{method} {path} -> {e.reason}")
        try:
            return json.loads(raw)
        except ValueError:
            return raw


def unwrap(payload):
    """Aceita {success,data}, {data:{items}}, {items} ou lista pura."""
    if isinstance(payload, dict):
        if "data" in payload:
            payload = payload["data"]
        if isinstance(payload, dict):
            for k in ("items", "agents", "models", "tools", "custom_tools", "api_keys", "payload"):
                if k in payload and isinstance(payload[k], list):
                    return payload[k]
    return payload


def items(client: Client, path: str, **q):
    out, page = [], 1
    while True:
        res = unwrap(client.call("GET", path, query={"page": page, "page_size": 100, **q}))
        chunk = res if isinstance(res, list) else []
        out += chunk
        if len(chunk) < 100:
            return out
        page += 1


def redact(obj):
    if isinstance(obj, dict):
        return {k: ("[oculto]" if SECRET_KEYS.search(k) and isinstance(v, str) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def show(obj):
    print(json.dumps(redact(obj), ensure_ascii=False, indent=2))


# ------------------------------------------------------------------- lookups ----
def find_by_name(rows, name, what):
    hits = [r for r in rows if r.get("name") == name or r.get("id") == name]
    if not hits:
        die(f"{what} não encontrado: {name}")
    if len(hits) > 1:
        die(f"{what} ambíguo: {name}")
    return hits[0]


def get_key(c: Client, name: str):
    return find_by_name(items(c, "/agents/apikeys"), name, "chave de API")


def get_agent(c: Client, name: str):
    rows = items(c, "/agents")
    hit = find_by_name(rows, name, "agente")
    full = unwrap(c.call("GET", f"/agents/{hit['id']}"))
    return full if isinstance(full, dict) else hit


# ----------------------------------------------------------------- comandos ----
def cmd_whoami(c, a):
    r = unwrap(c.call("GET", "/agents", query={"page": 1, "page_size": 1}))
    print("ok: credencial aceita pela API de agentes" if isinstance(r, list) else "resposta inesperada")


def cmd_models(c, a):
    key = get_key(c, a.key)
    data = c.call("GET", f"/agents/apikeys/{key['id']}/models")
    inner = (data.get("data") or data) if isinstance(data, dict) else {}
    needle = (a.search or "").lower()
    for m in inner.get("models", []):
        if needle in m["value"].lower():
            print(m["value"])


def cmd_keys_list(c, a):
    for k in items(c, "/agents/apikeys"):
        print(f"{k['id']}  {k.get('provider'):<12} {k.get('name')}  ativa={k.get('is_active', True)}")


def cmd_keys_upsert(c, a):
    secret = load_secret(a.env_file, a.var)
    rows = items(c, "/agents/apikeys")
    existing = [r for r in rows if r.get("name") == a.name]
    body = {"name": a.name, "provider": a.provider, "key_value": secret}
    if existing:
        c.call("PUT", f"/agents/apikeys/{existing[0]['id']}", body, quiet_body=True)
        key_id, verb = existing[0]["id"], "atualizada"
    else:
        res = unwrap(c.call("POST", "/agents/apikeys", body, quiet_body=True))
        key_id, verb = (res or {}).get("id"), "criada"
    secret = None  # noqa: F841
    print(f"chave {verb}: nome={a.name} provedor={a.provider} id={key_id}")
    if a.provider in ("openai", "anthropic", "gemini", "openrouter", "deepseek", "together_ai", "fireworks_ai") and key_id:
        data = c.call("GET", f"/agents/apikeys/{key_id}/models")
        inner = (data.get("data") or data) if isinstance(data, dict) else {}
        n = len(inner.get("models", []))
        print(f"validação: {n} modelos listados pelo provedor" if n else "AVISO: o provedor não listou modelos (chave inválida?)")


def build_agent_body(spec: dict, c: Client, current: dict | None):
    body = {
        "name": spec.get("name") or (current or {}).get("name"),
        "description": spec.get("description", (current or {}).get("description", "")),
        "type": spec.get("type", (current or {}).get("type", "llm")),
        "model": spec.get("model", (current or {}).get("model", "")),
        "instruction": spec.get("instruction", (current or {}).get("instruction", "")),
        "role": spec.get("role", (current or {}).get("role", "")),
        "goal": spec.get("goal", (current or {}).get("goal", "")),
        "folder_id": (current or {}).get("folder_id"),
        "config": {**((current or {}).get("config") or {}), **(spec.get("config") or {})},
    }
    key_name = spec.get("api_key_name")
    if key_name:
        key = get_key(c, key_name)
        body["api_key_id"] = key["id"]
        # a chave em si fica no servidor; não a copiamos para a config
    else:
        body["api_key_id"] = (current or {}).get("api_key_id")
    if not body["name"]:
        die("o agente precisa de 'name'")
    return body


def cmd_agents_list(c, a):
    for r in items(c, "/agents"):
        print(f"{r['id']}  {r.get('type'):<6} {r.get('model') or '-':<32} {r['name']}")


def cmd_agents_get(c, a):
    show(get_agent(c, a.name))


def cmd_agents_apply(c, a):
    spec = json.loads(Path(a.file).read_text(encoding="utf-8"))
    if a.prompt_file:
        spec["instruction"] = Path(a.prompt_file).read_text(encoding="utf-8")
    if a.model:
        spec["model"] = a.model
    if a.key:
        spec["api_key_name"] = a.key
    rows = items(c, "/agents")
    cur = next((r for r in rows if r.get("name") == spec.get("name")), None)
    if cur:
        cur = unwrap(c.call("GET", f"/agents/{cur['id']}"))
    body = build_agent_body(spec, c, cur)
    if cur:
        res = unwrap(c.call("PUT", f"/agents/{cur['id']}", body))
        print(f"agente atualizado: {body['name']} id={cur['id']} modelo={body['model']}")
    else:
        res = unwrap(c.call("POST", "/agents", body))
        print(f"agente criado: {body['name']} id={(res or {}).get('id')} modelo={body['model']}")


def webhook_tool_body(a) -> dict:
    body_params = {}
    for spec in a.field:
        name, _, desc = spec.partition(":")
        body_params[name.strip()] = {"type": "string", "required": False, "description": desc.strip() or name}
    for name in a.required_field:
        if name not in body_params:
            body_params[name] = {"type": "string", "description": name}
        body_params[name]["required"] = True
    if a.with_conversation_id:
        body_params["conversation_id"] = {"source": "conversation_id"}
    for kv in a.constant:
        k, _, v = kv.partition("=")
        body_params[k] = {"source": "constant", "value": v}
    headers = {"Content-Type": "application/json"}
    for kv in a.header:
        k, _, v = kv.partition("=")
        headers[k] = v
    return {
        "name": a.name,
        "description": a.description,
        "method": "POST",
        "endpoint": a.target_url,
        "headers": headers,
        "path_params": {},
        "query_params": {},
        "body_params": body_params,
        "error_handling": {"timeout": 20, "retry_count": 0, "fallback_response": {"error": "webhook_indisponivel"}},
        "values": {},
        "tags": ["webhook"],
        "examples": [],
        "input_modes": ["text"],
        "output_modes": ["text"],
    }


def cmd_tools_list(c, a):
    for t in items(c, "/custom-tools"):
        print(f"{t['id']}  {t.get('method'):<5} {t['name']}  {t.get('endpoint')}")


def cmd_tools_webhook(c, a):
    body = webhook_tool_body(a)
    rows = items(c, "/custom-tools")
    cur = next((r for r in rows if r.get("name") == a.name), None)
    if cur:
        c.call("PUT", f"/custom-tools/{cur['id']}", body)
        tool_id, verb = cur["id"], "atualizada"
    else:
        tool_id, verb = (unwrap(c.call("POST", "/custom-tools", body)) or {}).get("id"), "criada"
    print(f"ferramenta {verb}: {a.name} id={tool_id} -> {a.target_url}")
    if a.attach_to:
        attach_tool(c, a.attach_to, tool_id)


def attach_tool(c: Client, agent_name: str, tool_id: str):
    ag = get_agent(c, agent_name)
    cfg = dict(ag.get("config") or {})
    ids = [i for i in (cfg.get("custom_tool_ids") or [])]
    if tool_id not in ids:
        ids.append(tool_id)
    cfg["custom_tool_ids"] = ids
    spec = {"config": cfg}
    body = build_agent_body(spec, c, ag)
    c.call("PUT", f"/agents/{ag['id']}", body)
    print(f"ferramenta ligada ao agente {agent_name}")


def cmd_tools_attach(c, a):
    tool = find_by_name(items(c, "/custom-tools"), a.tool, "ferramenta")
    attach_tool(c, a.agent, tool["id"])


def cmd_inboxes(c, a):
    for i in unwrap(c.call("GET", "/inboxes")) or []:
        print(f"{i['id']}  {i.get('channel_type','')[:28]:<28} {i.get('name')}")


def cmd_bots_list(c, a):
    for b in unwrap(c.call("GET", "/agent_bots")) or []:
        print(f"{b['id']}  {b.get('bot_provider'):<16} {b['name']}")


def cmd_bots_ensure(c, a):
    """Cria/atualiza o bot do CRM que fala com um agente nativo (provedor evo_ai)."""
    agent = get_agent(c, a.agent)
    api_key = (agent.get("config") or {}).get("api_key")
    if not api_key:
        die("o agente não tem config.api_key (chave de acesso do processor)")
    body = {
        "name": a.name or agent["name"],
        "description": a.description or agent.get("description", ""),
        "bot_provider": "evo_ai_provider",
        "outgoing_url": f"http://evo_processor:8000/api/v1/a2a/{agent['id']}",
        "api_key": api_key,
        "debounce_time": a.debounce,
    }
    bots = unwrap(c.call("GET", "/agent_bots")) or []
    cur = next((b for b in bots if b["name"] == body["name"]), None)
    if cur:
        c.call("PATCH", f"/agent_bots/{cur['id']}", body, quiet_body=True)
        print(f"bot atualizado: {body['name']} id={cur['id']}")
    else:
        res = unwrap(c.call("POST", "/agent_bots", body, quiet_body=True))
        print(f"bot criado: {body['name']} id={(res or {}).get('id')}")


def label_ids(c: Client, titles: list[str]) -> list[str]:
    if not titles:
        return []
    labels = unwrap(c.call("GET", "/labels")) or []
    out = []
    for t in titles:
        hit = [l for l in labels if l.get("title") == t or l.get("id") == t]
        if not hit:
            die(f"etiqueta não encontrada: {t}")
        out.append(hit[0]["id"])
    return out


def cmd_channels_attach(c, a):
    """Liga o bot a um canal (inbox) e define quem ele atende."""
    inboxes = unwrap(c.call("GET", "/inboxes")) or []
    inbox = find_by_name(inboxes, a.inbox, "canal")
    bots = unwrap(c.call("GET", "/agent_bots")) or []
    bot = find_by_name(bots, a.bot, "bot")
    cfg = {"allowed_conversation_statuses": a.statuses or ["pending"]}
    if a.only_labels is not None:
        cfg["allowed_label_ids"] = label_ids(c, a.only_labels)
    if a.ignore_labels is not None:
        cfg["ignored_label_ids"] = label_ids(c, a.ignore_labels)
    c.call("POST", f"/inboxes/{inbox['id']}/set_agent_bot", {"agent_bot_id": bot["id"], "agent_bot_config": cfg})
    print(f"canal {inbox['name']} -> bot {bot['name']} | status={cfg['allowed_conversation_statuses']}"
          + (f" | só etiquetas={a.only_labels}" if a.only_labels else "")
          + (f" | ignora etiquetas={a.ignore_labels}" if a.ignore_labels else ""))


def cmd_channels_show(c, a):
    inbox = find_by_name(unwrap(c.call("GET", "/inboxes")) or [], a.inbox, "canal")
    show(unwrap(c.call("GET", f"/inboxes/{inbox['id']}/agent_bot")))


# --------------------------------------------------------------------- CLI ----
def parser():
    p = argparse.ArgumentParser(prog="evo_admin.py", description=__doc__.split("\n")[0])
    p.add_argument("--url", default=os.environ.get("EVO_API_URL", DEFAULT_URL))
    p.add_argument("--token-file", help="arquivo .env com EVO_API_ACCESS_TOKEN")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, **kw):
        sp = sub.add_parser(name, **kw)
        sp.set_defaults(fn=fn)
        return sp

    add("whoami", cmd_whoami, help="testa a credencial")
    s = add("models", cmd_models, help="modelos que uma chave enxerga")
    s.add_argument("--key", required=True, help="nome da chave cadastrada")
    s.add_argument("--search")

    add("keys-list", cmd_keys_list, help="lista chaves (sem valores)")
    s = add("keys-upsert", cmd_keys_upsert, help="cria/atualiza uma chave lendo o valor de um .env")
    s.add_argument("--name", required=True)
    s.add_argument("--provider", required=True, help="openai, anthropic, gemini, openrouter, ...")
    s.add_argument("--env-file", help="arquivo .env com a variável (senão usa o ambiente)")
    s.add_argument("--var", required=True, help="nome da variável, ex.: TOKEN_OPENAI_INCON")

    add("agents-list", cmd_agents_list)
    s = add("agents-get", cmd_agents_get)
    s.add_argument("name")
    s = add("agents-apply", cmd_agents_apply, help="cria ou atualiza um agente nativo a partir de JSON")
    s.add_argument("--file", required=True)
    s.add_argument("--prompt-file")
    s.add_argument("--model")
    s.add_argument("--key", help="nome da chave de modelo")

    add("tools-list", cmd_tools_list)
    s = add("tools-webhook", cmd_tools_webhook, help="cria/atualiza uma ferramenta de webhook (POST JSON)")
    s.add_argument("--name", required=True)
    s.add_argument("--target-url", dest="target_url", required=True, help="URL do webhook (ex.: n8n)")
    s.add_argument("--description", default="Envia dados ao webhook.")
    s.add_argument("--field", action="append", default=[], help="campo opcional 'nome:descrição' (modelo preenche)")
    s.add_argument("--required-field", action="append", default=[], help="nome de campo obrigatório")
    s.add_argument("--with-conversation-id", action="store_true", help="inclui conversation_id (do sistema)")
    s.add_argument("--constant", action="append", default=[], help="campo fixo chave=valor")
    s.add_argument("--header", action="append", default=[], help="cabeçalho chave=valor")
    s.add_argument("--attach-to", help="nome do agente que recebe a ferramenta")
    s = add("tools-attach", cmd_tools_attach)
    s.add_argument("--tool", required=True)
    s.add_argument("--agent", required=True)

    add("inboxes", cmd_inboxes, help="lista canais")
    add("bots-list", cmd_bots_list)
    s = add("bots-ensure", cmd_bots_ensure, help="cria/atualiza o bot do CRM para um agente nativo")
    s.add_argument("--agent", required=True)
    s.add_argument("--name")
    s.add_argument("--description")
    s.add_argument("--debounce", type=int, default=5)
    s = add("channels-attach", cmd_channels_attach, help="liga bot ao canal e define quem ele atende")
    s.add_argument("--inbox", required=True)
    s.add_argument("--bot", required=True)
    s.add_argument("--statuses", nargs="+", help="status de conversa atendidos (padrão: pending)")
    s.add_argument("--only-labels", nargs="*", help="só conversas com estas etiquetas (vazio = todas)")
    s.add_argument("--ignore-labels", nargs="*", help="ignora conversas com estas etiquetas")
    s = add("channels-show", cmd_channels_show)
    s.add_argument("--inbox", required=True)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    client = Client(args.url, args.token_file)
    args.fn(client, args)


if __name__ == "__main__":
    main()
