import json

from vetorial_agent import funis
from vetorial_agent.adapters import OpenAI

REPLY = {"status": "completed", "output": [{"type": "message", "content": [{"text": json.dumps(
    {"acao": "responder", "mensagens": ["Oi"], "motivo_interno": "teste"})}]}]}


def test_only_known_funnels_load():
    assert "social selling" in funis.briefing("amh-social-selling")
    for unknown in (None, "", "outro", "../prompts/atendimento"):
        assert funis.briefing(unknown) == ""


def instructions(funil):
    model = OpenAI("k", "m", project="proj_test")
    seen = []
    model.post = lambda path, **kw: seen.append(kw["json"]["instructions"]) or REPLY
    model.run({"messages": [{"role": "user", "content": "Pode sim"}], "funil": funil}, lambda n, a: {})
    return seen[0]


def test_briefing_reaches_the_attendant_only_in_its_funnel():
    assert "social selling AMH" in instructions("amh-social-selling")
    assert "social selling AMH" not in instructions(None)
