# evo-processor-vetorial

Camada sobre `evoapicloud/evo-ai-processor-community` (agentes nativos do Evo). Substitui apenas
`src/services/adk/custom_tools.py`:

- a ferramenta HTTP passa a declarar ao modelo cada parâmetro (`body_params`/`path_params`); antes o ADK
  ignorava `**kwargs` e o modelo nunca via os campos;
- parâmetros opcionais vazios não são enviados (o corpo leva só o que foi obtido);
- `body_params` com `"source": "conversation_id" | "agent_id" | "constant"` são preenchidos pelo sistema
  (o modelo não os vê): é assim que o webhook do lead leva o id da conversa.

Teste (dentro da imagem base): ver `tests/`. Build/deploy: `tools/evo-admin/README.md`, seção "Imagem do processor".
