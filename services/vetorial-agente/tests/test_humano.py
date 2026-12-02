

def test_prompt_recebe_saudacao_calculada_pelo_runtime():
    from pathlib import Path
    prompt = (Path(__file__).parent.parent / "vetorial_agent" / "prompts" / "atendimento.md").read_text()
    assert "{{saudacao}}" in prompt
    for exemplo in ("Bom dia", "Boa tarde", "Boa noite"):
        assert exemplo not in prompt  # a regra mora no código, não no texto
