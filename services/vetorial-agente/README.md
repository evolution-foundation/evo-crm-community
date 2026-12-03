# Vetorial agente

Data: 12/11/2026. Etapa: A4, continuação da A12. Autor: Theo, CTO · Codex Sol principal.
Status: candidato corrigido em A4; implantação e ativação bloqueadas até a bateria e os requisitos de agenda/identidade estarem aprovados. Sem implantação do runtime.
Fontes: `../../AGENTS.md`; frente `Vetorial - Evo CRM Agentes/00-plano.md`, `entregas/K1-canal-e-arquitetura.md`, `entregas/C2-canal-anexar.md`; prompts A3 v1.1 (analista P3 v1.0) e convenções comerciais da Vetorial.

Serviço próprio decidido na K1. Recebe a outbox autenticada do CRM e responde com a identidade AgentBot. Nunca usa o roteamento global do bot ou o webhook genérico sem persistência. Requer o PR complementar do CRM.

| Requisito | Implementação |
|---|---|
| Persistência | ACK após commit; eventos únicos; Postgres próprio; operações com chaves estáveis; recuperação por lease |
| Rajada | 20 s desde o último texto; 30 s se último áudio; versão monotônica; rechecagem local e no CRM antes de cada bloco e após cada pausa de digitação |
| Humano | Celular/Evo/atribuição pausam de forma durável. Remover responsável não retoma. Reaplicar `ia-ativa`, com conversa sem responsável, retoma explicitamente |
| Estado visível | Etiquetas `ia-em-atendimento` e `ia-pausada` em conversa e negócio do pipeline configurado; motivo em `custom_attributes.vetorial_ia` |
| Mídia | Download autenticado do anexo da própria conversa; até 20 MiB; 10 anexos/contexto; áudio transcrito, visão e PDF até 40 páginas; falha vira `media_unavailable` |
| Histórico | Paginação com cursor composto, máximo 1000 mensagens; privado excluído do contexto de atendimento; sem threads/Assistants |
| Saída | JSON validado; até 5 blocos de 300 caracteres; digitação 1500 caracteres/min, até 12 s/bloco; emoji único; silêncio cria nota privada e pausa |
| Agenda | Disponibilidade pelo Calendly (conta `ricardohenrique-hfer3`, tipo "Consultar horários" de 40 min com folgas de 10 min configuradas por Ricardo; expediente e conflitos aplicados por ele); evento de 45 min, criação na agenda Google `ricardohenrique@agenciavetorial.com` (Trabalho) após rechecar Calendly + free/busy Google; janela de 14 dias, 45 min, fuso São Paulo, Meet e convite; consulta expira em 10 min; rechecagem antes da mutação; evento vinculado à conversa |
| Analista | 5 min após a última atividade; resumo, campos, etiquetas, sugestão em nota privada. Nunca move SQL nem outras etapas automaticamente |
| Proteções | Caixa fixa, lista vazia nega tudo, equipe bloqueada; 20 saídas/h e 3 ações mutáveis de agenda/h por conversa; até 3 tentativas por versão, inclusive análise |

Decisão A12: usar somente Postgres para claims e locks, inclusive lock da agenda. Substitui o Redis apenas como mecanismo de timer/lock desenhado na K1. Há uma única autoridade durável e nenhum novo consumidor no Redis compartilhado. Serviço roda uma réplica, atualização `stop-first`.

O endpoint CRM deduplica a criação do Message no mesmo commit. O envio ao WhatsApp passa a `sending` em transação anterior ao POST. Uma queda/timeout nessa janela vira `uncertain`, pausa e exige reconciliação. Nunca se promete exactly-once no transporte externo. O lock de canal, igual ao da U8, permite registrar `source_id` antes de seu eco ser classificado como humano.

Campos existentes de origem desconhecida/humana são preservados. O agente só corrige valor que ele próprio havia escrito e que continua igual ao anterior. `false` não é ausência. Pipeline precisa de ID explícito; sem ele, informações permanecem no estado da conversa/nota, sem criar negócios por dedução.

## Controles A4

- `OPENAI_PROJECT` é obrigatório. O adaptador não escolhe um projeto por conta própria. Configurar o projeto aprovado no template.
- `VETORIAL_AGENT_ANALYSIS_ALL=true` em CRM e runtime permite somente análise privada de contatos válidos da caixa fixa, excluindo equipe e bloqueados. Padrão `false` conserva a lista restrita.
- A permissão do analista nunca autoriza `send`, `typing`, ferramentas do atendente ou agenda. `analysis_media` permite apenas ler anexos da própria conversa para análise. Grupos/status não entram na análise.
- Atendimento mantém allowlist explícita; vazia nega todos, mesmo com analista amplo. Não existe valor curinga `*` nem controle de ativação geral de um clique nesta versão. Esse controle continua pendente antes de liberação geral.
- Evals: `--workers 4` paraleliza somente conversas sintéticas independentes; default 1. O serviço de produção continua com uma réplica e processamento sequencial.
- Erros externos registram somente status e códigos de uma lista fixa, sem payload. Resumo sem resposta pública deixa a latência do primeiro bloco vazia, em vez de inventar zero.
- O check de identidade detecta a regressão C26 da A2. Ferramentas obrigatórias são verificadas no atendimento, sem contar o analista posterior. Aprovação automática não substitui revisão editorial.

## Agenda e credencial

`agenda.py` aplica política, autorização, oferta, lock e recibos; `deploy/calendar-gateway.n8n.json` é somente um gateway Google restrito, inativo. OAuth permanece no n8n. Não é um runtime de atendimento.

Decisão de Ricardo (12/11/2026): **disponibilidade vem do Calendly** e **o compromisso é criado pela API do Google Calendar** na agenda `ricardohenrique@agenciavetorial.com` (nome "Trabalho", primária da conta, fuso São Paulo). A agenda antiga "Trabalho | Ag. Vetorial" não existe mais na conta conectada. O gateway já fixa esse calendar ID; a credencial n8n `8plZrE3YozmTzatm` ("Google Calendar account | Ricardo Vetorial") enxerga a agenda com papel `owner` e free/busy sem erro (verificado em 12/11/2026). Falta criar no n8n a credencial Header Auth própria (`X-Vetorial-Calendar-Key`), importar e ativar o gateway. O JSON não contém segredos. Desativar gravação de execuções está configurado no artefato.

Calendly: o runtime chama direto `GET https://api.calendly.com/event_type_available_times` com o PAT da conta `ricardohenrique-hfer3` (página `calendly.com/ricardohenrique-hfer3/meet`; secret `vetorial_agent_calendly`, variável `CALENDLY_TOKEN_FILE`) e o tipo fixo `CALENDLY_EVENT_TYPE` ("Consultar horários", `c6ebc6c3-…`). O Calendly consulta com 40 min e o agente grava 45 min no Google; as folgas de 10 min antes e depois, configuradas no Calendly, cobrem a diferença. A conta `ricardohenrique-agenciavetorial` (token do fluxo n8n antigo) é outra conta e não deve ser usada. Intervalos acima de 7 dias são divididos; qualquer erro HTTP fecha a agenda (`agenda_indisponivel`), sem horário inventado. **User-Agent explícito é obrigatório**: o Cloudflare do Calendly responde 403 ao User-Agent padrão das bibliotecas, foi essa a causa do 403 visto na K1. A consulta não chama o Google; no agendamento o slot precisa continuar no Calendly e livre no free/busy Google, sob o lock. Para o Calendly enxergar o evento criado direto no Google, a agenda Trabalho precisa estar entre as agendas de conflito do Calendly.

O gateway fixa calendário, domínio Google, operações, duração, Meet e `sendUpdates=all`. Não recebe URL/calendar ID do LLM. Datas aceitas: hoje, amanhã, esta/essa semana, próxima semana, próximos dias e intervalo ISO. Pedido não reconhecido retorna erro para esclarecer; não inventa disponibilidade.

Agendamento tem ID estável por conversa, inclusive após timeout. Remarcação faz PATCH, preserva evento; cancelamento só alcança evento próprio, pelo vínculo e e-mail. Não apaga o evento para remarcar. E-mail isolado nunca autoriza acesso cruzado. O lock evita conflitos entre instâncias do agente; alteração manual simultânea no Google continua uma janela externa a reconciliar.

## Validação

```sh
uv venv .venv
uv pip install --python .venv/bin/python -e '.[test]'
.venv/bin/python -m pytest tests -q
# POSTGRES_TEST_URL é opcional; banco deve ser vetorial_agent_a12_test, exclusivamente sintético.
```

Fixtures de mídia em `evals/media` não contêm dados reais. A bateria chama OpenAI e substitui CRM/WhatsApp/agenda por stubs. As transcrições e a comparação dos dois modelos estão na entrega A1 da frente. Falhas editoriais continuam registradas para A2/A3; aprovação automática não equivale à aprovação da Helena.

Capturas inspecionadas: [pipeline](docs/pipeline-estados.png), [conversa pausada](docs/conversa-pausada.png). Frontend local K1, dados sintéticos; não são capturas da implantação desta etapa.

## Candidato para A4

1. Revisar e incorporar os dois PRs; corrigir comportamento em A3 e sincronizar prompts/manifesto. Não ativar com falhas de escopo/agenda pendentes.
2. Revalidar Calendly, gateway Google e telefone pessoal; lista vazia permanece fechada. Selecionar pipeline comercial real. Não adivinhar IDs/telefone.
3. Fazer backup de banco, stacks/compose, env e digests conforme `docs/vetorial-upgrade.md` e SSOT. Portainer continua dono das stacks.
4. Criar banco `vetorial_agente` e roles próprias. Migrar com role DDL antes dos serviços (`python -m vetorial_agent migrate`). Role do runtime recebe somente CONNECT/USAGE/SELECT/INSERT/UPDATE nas suas tabelas; não acessa `evolution_crm`.
5. Migrar CRM aditivamente (`20261112030000`) antes de atualizar web/Sidekiq. Não editar/recriar banco existente.
6. Publicar imagens amd64 imutáveis no GHCR e fixar digests. `deploy/stack.template.yml` é um template deliberadamente incompleto, sem porta pública e sem credenciais reais.
7. CRM: configurar `VETORIAL_AGENT_INBOX_ID`, `VETORIAL_AGENT_PIPELINE_ID`, `VETORIAL_AGENT_BOT_ID`, `VETORIAL_AGENT_URL`, lista e equipe; segredo compartilhado por arquivo Swarm; manter `VETORIAL_AGENT_SEND_ENABLED=false` até homologar. AgentBot serve como identidade, sem vínculo nativo que ative delegação genérica.
8. Runtime: secrets de banco/OpenAI/HMAC/gateway/Calendly, URLs internas, modelo escolhido, mesmo inbox/lista/equipe e `CALENDLY_EVENT_TYPE`. Registrar labels na UI com cores legíveis. Não alterar Evolution/Rabbit/AMH/Typebot/Mautic.
9. Verificar réplicas 1/1, `/ready` 200, CRM/readiness e frontend 200. Só Ricardo inicia teste no seu número. Separar implantação de evento real.

Para assumir: enviar como humano ou atribuir a pessoa. Para devolver: remover responsável e reaplicar `ia-ativa`. Reaplicar significa remover a etiqueta antiga, se houver, e adicioná-la novamente. Agente não retoma ao chegar nova mensagem.

Para interromper/reverter: desabilitar envios no CRM, zerar réplicas do runtime no Portainer e restaurar digests anteriores registrados no backup A4. Preservar tabelas/outbox, conversas, canal e eventos. Não restaurar dump sobre dados novos nem apagar volumes. `sending/uncertain` exige conciliar com `source_id`/eco observado antes de qualquer retomada manual. Nunca mudar `uncertain` para `pending` por rotina.

## Documentação de API usada

- [OpenAI Responses e function calling](https://developers.openai.com/api/docs/guides/function-calling), `store=false` e ferramentas estritas.
- [Modelos](https://developers.openai.com/api/docs/models) e [preços](https://developers.openai.com/api/docs/pricing), consultados em 11/11/2026.
- [Calendar events.insert](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert), `conferenceDataVersion=1` e `sendUpdates=all`.
- [n8n Webhook Header Auth](https://docs.n8n.io/integrations/builtin/credentials/webhook/).

## A7: bateria limitada e áudio Groq

Continuação em branch `codex/evo-agentes-a7-bateria`, sem merge/deploy. Snapshots A6 v1.2 e manifesto sincronizados. A transcrição usa exclusivamente Groq `whisper-large-v3-turbo`, `language=pt`. O limite existente de 20 MiB fica abaixo do corte legado de 23 MB; arquivos maiores seguem recusados, sem ampliar escopo. Chave por `GROQ_API_KEY_FILE`; A9 deve cadastrar o secret `vetorial_agent_groq`, ainda não criado.

Executor: `python -m evals.a7 --output DIRETORIO --phase probe`, depois `--phase sample`; inspecionar a amostra antes de `--phase full --leader MODELO`. Somente Luna/Sol. Medidor persistente inclui analista e mídia, reserva custo antes de cada chamada e soma tokens retornados às tarifas oficiais Standard. Teto US$0,50 OpenAI e US$0,10 Groq. Pendência de uso por falha de transporte impede reinício/retry cego. BudgetStop escapa aos handlers do worker. Não apagar ou zerar o medidor para continuar uma etapa.

`--phase render` gera conversas legíveis sem chamar API nem ler credenciais. Transcrições parciais são preservadas se houver bloqueio. Medição usa relógio real para API e digitação até o primeiro envio no stub; não comprova transporte WhatsApp. Seis resultados da amostra são reaproveitados no lote do líder na mesma versão.

O adaptador admite `OPENAI_ANALYST_MODEL` separado do atendimento; sem a variável, usa o mesmo modelo. A seleção depende da amostra A7. `service_tier=default` fixa as próximas chamadas em Standard. `python -m evals.cost_audit DIRETORIO` recalcula os custos offline com cache padrão de 30 minutos e preserva o acumulado conservador do guarda. Valores projetados para 100 conversas são de conversas sintéticas curtas, com cenário de cache frio separado.

Resultado da amostra A7: Luna 3/6 e Sol 2/6, após conferir todos os requisitos de C13, sem erros de execução. Luna lidera para o lote completo; Sol mantém falha bloqueante de identidade C26. Ambos falham em C13/registro inicial, C05/origem e C07/encerramento. O template aponta Luna para os dois papéis como candidato, sem ativação. Resultado completo e custos ficam em `entregas/A7-bateria-final.md` na frente Evo CRM Agentes; revisão A8 obrigatória.

Reparo técnico A7 `add9aab`: o schema enviado limita cinco blocos de 300 caracteres; saídas rejeitadas são preservadas pelo avaliador sintético. `--resume-after-fix COMMIT` aceita apenas parada técnica conhecida com uso totalmente contabilizado, arquiva a tentativa inconclusiva e preserva todos os gastos. Crédito, teto ou consumo pendente não podem ser liberados por essa opção. Primeiro bloco: digitação limitada a 6s; seguintes: 12s. TCP connect=1s/read=60s e keepalive=60s evitam a espera IPv6 observada no Mac. O lote preserva versões anteriores para auditoria; não comprova SLA em produção.

Completa Luna: 22/30 atendem checks e requisitos, oito falhas comportamentais (C05/C07/C08/C13/C16/C22/C25/C28), sem execução inconclusiva restante; C24 original arquivado. Amostra Sol: 2/6. Não é homologação. A9 usa o telefone pessoal da linha mais recente do Opus no estado canônico, já informado; ativação depende das etapas seguintes.

## A9: correções finais e pré-requisito de agenda

Atendimento v1.3 e analista v1.1 aplicam os textos prescritos pela A8: origem de proposta concorrente, emoji de cortesia, consulta efetiva antes de mencionar disponibilidade, profissão registrada na mesma geração, transferência com mensagem única, dois redirecionamentos concretos, sugestão de e-mail corrigido e próxima ação do analista coerente com o atendimento. Snapshots e manifesto sincronizados. Sem nova bateria paga; testes locais não comprovam melhora editorial.

A8 aprovou Luna para piloto supervisionado, exclusivamente no telefone pessoal registrado em `estado.md`. A reconexão OAuth foi confirmada na A7, mas o calendário Trabalho | Ag. Vetorial retornou `notFound`, sem correspondência na CalendarList. Expediente explícito também continua necessário. Não escolher outra agenda nem inventar janelas por dedução. Registrar a verificação A9 e o estado exato da implantação em `entregas/A9-implantacao.md` na frente operacional. O controle único de ativação geral continua pendente; não usar curinga ou ampliar a lista manualmente.

## A14: controle operacional

`deploy/agent-control.py pilot|all|off` atualiza somente as três stacks do piloto pelo Portainer. `pilot` restringe atendimento e analista a Ricardo; `all` exige decisão posterior dele, preserva exclusões de equipe/contatos bloqueados e a caixa fixa; `off` fecha envio e zera somente o runtime. `VETORIAL_AGENT_ALL_CONTACTS` é false por padrão, sem curinga na lista. O comando não retoma conversas pausadas: retomada continua explícita via `ia-ativa`. Erro parcial deve ser seguido de `off`; as permissões do CRM e runtime precisam coincidir antes de atender. Segredos são carregados em memória e nunca entram em argumentos de subprocessos.

A14 encontrou depois a correção contemporânea do estado: a conta certa é ricardohenrique-hfer3, usando CALENDLY_TOKEN_RICARDO, não o token legado que retornava400. Runtime consultou18 horários reais. Configuração de produção usa secret versionado vetorial_agent_calendly_ricardo_a14 no mesmo target; Google45min permanece. Gateway validado somente em leitura pela A14; o teste externo de Sonnet no estado canônico comprovou conflito/liberação. A primeira reunião pelo atendimento depende do teste iniciado por Ricardo.

## Funis

Cada contato pode estar em um funil de venda. Quem decide é o CRM (`VetorialAgent::Funnel`), por dados; o runtime recebe só o nome (`funil`) e anexa ao prompt do atendimento o roteiro de `vetorial_agent/funis/<nome>.md`. Sem funil, vale o prompt publicado (pessoa que procurou a Vetorial).

Funil novo: uma regra no CRM, um arquivo de roteiro aqui (o que fizemos, para quem, qual é a oferta, como conduzir) e cenários em `evals/veronica.py`. Num cartão, o campo `funil` força um funil ou desliga (`nenhum`).

| Funil | Quem entra | Roteiro |
|---|---|---|
| `amh-social-selling` | Baixou o material AMH e foi qualificado pelas respostas (MQL) | `funis/amh-social-selling.md` |
