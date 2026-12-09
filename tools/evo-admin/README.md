# evo-admin — configurar o Evo por código (sem digitar chaves na tela)

CLI de uma só arquivo (`evo_admin.py`, Python 3 padrão) sobre a API que a própria tela do Evo usa
(`https://evo-api.agenciavetorial.com/api/v1`). Serve para agentes de IA e scripts.
**Nunca imprime segredos**: o valor de uma chave sai do `.env` direto para o HTTPS da API.

## Autenticação
Token de acesso pessoal do Evo (`api_access_token`), lido de `EVO_API_ACCESS_TOKEN` no ambiente ou de
`/Users/ricardohenrique/Private/credenciais/Evo/evo.env`. (`EVO_API_BEARER` aceita um JWT de sessão, que expira.)
O token é criado uma vez por quem administra o Evo (API `POST /api/v1/access_tokens` do auth, ou a tela de
tokens) e guardado no `.env` acima. Confira o nome, sem valor: `python3 /Users/ricardohenrique/Private/private_env.py check credenciais/Evo/evo.env`.

```bash
python3 tools/evo-admin/evo_admin.py whoami
```

## Receitas
```bash
E=tools/evo-admin/evo_admin.py

# 1) Chave de modelo (valor lido do .env; não aparece em tela, log ou resposta)
python3 $E keys-upsert --name "OpenAI Incon" --provider openai \
  --env-file /Users/ricardohenrique/Private/credenciais/Incon/openai.env --var TOKEN_OPENAI_INCON
python3 $E keys-list

# 2) Modelos que a chave enxerga (a lista vem do provedor; use --search para achar gpt-6-luna)
python3 $E models --key "OpenAI Incon" --search gpt-6

# 3) Criar/atualizar agente nativo (JSON: name, description, instruction, config...) e trocar modelo/chave
python3 $E agents-apply --file agente.json --prompt-file prompt.md --model openai/gpt-6-luna --key "OpenAI Incon"
python3 $E agents-get "incon___instagram_social_selling"      # chaves ocultas na saída

# 4) Ligar o agente a um canal
python3 $E bots-ensure --agent "incon___instagram_social_selling"       # bot do CRM (provedor evo_ai)
python3 $E inboxes
python3 $E channels-attach --inbox inconvendas --bot "incon___instagram_social_selling" \
  --statuses pending            # quem ele atende: status; --only-labels A B (só com etiqueta); --ignore-labels C
python3 $E channels-show --inbox inconvendas

# 5) Ferramenta de webhook para o agente (o modelo só preenche o que a pessoa informou)
python3 $E tools-webhook --name enviar_lead --target-url "$URL_N8N" \
  --description "Envia o lead ao time comercial quando a pessoa informar WhatsApp ou e-mail." \
  --field "nome:Nome informado" --field "instagram:@ do Instagram" --field "whatsapp:WhatsApp informado" \
  --field "email:E-mail informado" --field "resumo:Resumo curto da conversa" \
  --with-conversation-id --attach-to "incon___instagram_social_selling"
```
Restringir/liberar contatos em canal: use etiquetas (`--only-labels`/`--ignore-labels`) e status; a conversa
só é atendida pelo agente se passar nesses filtros.

## Webhook: como funciona
`tools-webhook` cria uma ferramenta HTTP (POST, JSON) do Evo e a liga ao agente (`config.custom_tool_ids`).
O corpo leva só campos que o modelo preencheu (vazios não são enviados) mais `conversation_id`, preenchido
pelo sistema a partir da sessão. Parâmetros com `"source": "conversation_id" | "agent_id" | "constant"` não
aparecem para o modelo. Isso depende da imagem do processor com a correção em `services/evo-processor-vetorial`
(a imagem oficial ignora os parâmetros da ferramenta — o modelo nunca os via).

## Imagem do processor (correção das ferramentas HTTP)
```bash
docker buildx build --platform linux/amd64 --build-arg VCS_REF=$(git rev-parse --short HEAD) \
  -t ghcr.io/ricardoisus/evo-crm-community/evo-processor-vetorial:vetorial-<sha7> --push services/evo-processor-vetorial
```
Deploy: trocar só a imagem do serviço `05_evo_processor_evo_processor` pelo Portainer (mesmo procedimento do
`agent-control.py`), com backup do compose. **Rollback:** voltar à imagem anterior
`evoapicloud/evo-ai-processor-community@sha256:75b090e811b23afac0846dbd739824272f1543a9d3cc756af9e411adcf846e48`.
Sem migrações: a camada só troca um arquivo Python.

## Testes
```bash
python3 -m unittest tools/evo-admin/test_evo_admin.py
# processor (dentro da imagem base): ver services/evo-processor-vetorial/README.md
```
