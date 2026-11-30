# Observação e virada do tracking nativo da CRA no Portainer

Até a seção "Virada" ser executada, o n8n continua como único emissor de produção. O [runbook do Rails](https://github.com/ricardoisus/evo-ai-crm-community/blob/7b7b9fa5e8747a570b35481eaca1bbeb14f0e65c/docs/whatsapp-tracking-cra.md) descreve as regras, os importadores, o contrato da observação, o enriquecimento dos cards e a virada.

| Stacks do Portainer | Revisão integrada | Tag GHCR |
| --- | --- | --- |
| `02_evo_crm` e `03_evo_crm_sidekiq` | [Rails PR 52](https://github.com/ricardoisus/evo-ai-crm-community/pull/52), `7b7b9fa` | `ghcr.io/ricardoisus/evo-ai-crm-community:vetorial-7b7b9fa@sha256:7e81738d111f52776f7f5953401044bcd82a01c5dd955b0d90a83eca75df2d7c` |
| `08_evo_frontend` | [Frontend PR 34](https://github.com/ricardoisus/evo-ai-frontend-community/pull/34), `d3ac71f` (sem mudança) | `ghcr.io/ricardoisus/evo-ai-frontend-community:vetorial-d3ac71f@sha256:89e9b1810dd83a512460032acfbe4b36a8be2af4c1fe8540db56db2ff0cd3e49` |

As duas foram compiladas das revisões acima para `linux/amd64`. A atualização atual troca somente a imagem do Rails (web e Sidekiq, na mesma janela); o frontend permanece.

Imagem anterior do Rails, em uso na observação e destino do recuo:

- `ghcr.io/ricardoisus/evo-ai-crm-community:vetorial-a483cc7@sha256:23e292baa0c7a43ef3b119cd0f396b18800c02a8db9ad3dfeacad75b5a6335bf`

Não use as imagens `vetorial-d6dcf6c` e `vetorial-b4fb10e`: com elas a observação não registra as mensagens da caixa.

As três stacks são gerenciadas no Portainer. Aplique as mudanças sobre o compose retornado pela API de cada stack; o `docker-compose.swarm.yaml` da raiz é um modelo de instalação. Use manifestos GHCR `linux/amd64` fixados por digest. Antes do deploy, salve o compose, as variáveis da stack e o digest em execução em backup restrito e confirme que nenhuma stack mudou desde a leitura usada para preparar a atualização.

## Atualização de uma instalação já em observação

Use esta seção quando as nove migrations já estão aplicadas e as fases 1 e 2 de variáveis já estão no ar. Ela não traz migration, agenda do Sidekiq, variável nem credencial nova: muda só a imagem do Rails. A entrega continua desligada.

1. Escolha um horário de pouco movimento.
2. Faça o backup do banco como no passo 2 de "Primeira instalação" e salve compose, variáveis e digests das três stacks. Sem essa conferência, pare.
3. Confirme que as nove versões listadas em "Primeira instalação" estão em `schema_migrations`. Se faltar alguma, pare.
4. Atualize o web: somente a imagem Rails, mantendo o healthcheck da seção seguinte, que já deve estar na especificação do serviço (se não estiver, inclua-o na mesma mudança do compose). Com `start-first`, a tarefa anterior atende até a nova ficar saudável. Espere a atualização terminar como `completed`; se o Swarm fizer `rollback`, pare e leia os logs da tarefa que falhou.
5. Atualize o Sidekiq para o mesmo digest, mantendo o healthcheck dele desativado como está. O frontend não muda.
6. Confira:
   - web e Sidekiq estáveis no digest novo, o web com o healthcheck na especificação do serviço, `/health/live`, API e tela respondendo;
   - entrega desligada, listas de entrega e dono de produção vazios, observação só na caixa CRA, as mesmas regras ativas e nenhum envio de produção do Evo;
   - o script do passo 5 de "Configuração e observação" com os mesmos quatro códigos;
   - nos logs, além dos avisos do passo 7 de "Configuração e observação", nenhum `retention_failed`.

A versão nova muda apenas a leitura dos sinais de clique e de anúncio da mensagem, para seguir as regras do legado.

## Healthcheck do web

O serviço web (e só ele) precisa deste bloco no compose da stack `02_evo_crm`, no mesmo nível de `image`:

```yaml
    healthcheck:
      test: ["CMD", "wget", "-q", "-T", "5", "-O", "/dev/null", "http://127.0.0.1:3000/health/live"]
      interval: 10s
      timeout: 6s
      retries: 6
      start_period: 5m
```

A imagem não tem `curl`; o `wget` é o do sistema base. `/health/live` só indica que o processo atende; não use `/health/ready`, que faria o Swarm reiniciar o web quando o banco ou o Redis oscilam. O comando foi conferido na imagem fixada acima, com banco e Redis temporários: falha antes de o servidor escutar e passa depois. O `start_period` cobre o `db:prepare` do boot; uma versão com migration longa precisa de revisão desse valor.

O healthcheck é pré-requisito da virada: sem ele, a borda do site receberia erro durante a recriação do web.

## Primeira instalação

Só para um ambiente que ainda não tem o módulo.

1. Escolha um horário de pouco movimento: as chaves estrangeiras para `messages`, `inboxes` e `lead_acquisition_scope_events` pedem um bloqueio breve.
2. Faça o backup do banco do CRM no primário do Postgres, em formato `pg_dump -Fc`, para uma pasta restrita fora do Git. Confira que o comando terminou com sucesso, que o arquivo não está vazio e que `pg_restore --list` o lê. Sem essa conferência, pare.
3. Confirme que estas nove versões ainda não estão em `schema_migrations`: `20261127120000`, `20261127121000`, `20261127122000`, `20261127123000`, `20261127124000`, `20261127125000`, `20261127130000`, `20261128120000` e `20261128130000`.
4. Atualize **somente o web**, já com as variáveis da fase 1 (seção seguinte). Ele está com `RUN_MIGRATIONS=true` e roda `db:prepare` sozinho no boot; não há passo manual de migration. Espere o serviço ficar saudável e confira as nove versões.
5. Só então atualize o Sidekiq (`RUN_MIGRATIONS=false`) para o mesmo digest, também com as variáveis da fase 1. Um Sidekiq novo antes das migrations aceita as mensagens, mas perde a observação delas.
6. Com Rails e Sidekiq saudáveis, atualize o frontend. A tela nova depende da API nova, por isso vem por último. Preserve comandos, redes, rotas, políticas de atualização, configurações e as demais imagens.

## Variáveis

Carregue as credenciais com as referências do runbook do Rails, usando o cofre. Valores e ID da caixa ficam fora do Git. Confira antes que `CRA_ACQUISITION_ENABLED` está `true` nos dois serviços Rails: sem ela as mensagens chegam sem origem. Se não estiver, **pare e peça autorização**, porque ligá-la muda o comportamento de produção (aquisição e cards).

**Fase 1, junto com a troca de imagem.** As tarefas copiam as variáveis do web, então estas precisam existir antes de qualquer tarefa.

| Variável | Web | Sidekiq |
| --- | --- | --- |
| `WHATSAPP_TRACKING_CRA_DEDUP_SECRET` e credenciais Meta dos dois datasets | sim | sim |
| `WHATSAPP_TRACKING_CRA_SITE_TOKEN` | sim | não |
| `WHATSAPP_TRACKING_CRA_AD_READ_TOKEN` | não | sim |
| `WHATSAPP_TRACKING_DELIVERY_ENABLED=false` | sim | sim |
| `WHATSAPP_TRACKING_DELIVERY_INBOX_IDS` e `WHATSAPP_TRACKING_CRA_PRODUCTION_OWNER_INBOX_ID` vazias | sim | sim |
| `WHATSAPP_TRACKING_CRA_IGNORED_PHONES`: números que o fluxo legado descarta na entrada, separados por vírgula, com código do país e DDD; o valor vem da configuração do legado | sim | sim |

**Fase 2, só depois de configurar as regras e importar o estado** (passo 4 de "Configuração e observação").

| Variável | Web | Sidekiq |
| --- | --- | --- |
| `WHATSAPP_TRACKING_OBSERVE_INBOX_IDS` com somente a caixa CRA | sim | sim |
| `WHATSAPP_TRACKING_CRA_SITE_ENABLED=true` e `WHATSAPP_TRACKING_CRA_SITE_MODE=observe` | sim | não |

Não exclua a caixa da CRA durante o rollout.

## Como executar as tarefas

Os serviços Rails não permitem entrar no container. Os comandos `docker` desta página rodam num manager do Swarm. Cada tarefa roda num serviço Swarm descartável, com a mesma imagem por digest, as mesmas variáveis, secrets e rede do web, `RUN_MIGRATIONS=false`, entrypoint vazio e `--restart-condition none`. Leia a saída com `docker service logs` e remova o serviço ao terminar.

Os importadores leem a entrada padrão, que um serviço Swarm não recebe. Entregue o JSON como Docker secret temporário, compactado:

```sh
gzip -c snapshot.json | docker secret create cra-site-snapshot -
```

No serviço descartável, monte com `--secret source=cra-site-snapshot,target=snapshot.gz` e use como comando:

```sh
sh -c 'gunzip -c /run/secrets/snapshot.gz | bundle exec rake whatsapp_tracking:import_cra_website'
```

Scripts Ruby desta página seguem o mesmo caminho: `docker secret create cra-check script.rb`, montagem com `--secret source=cra-check,target=check.rb` e comando `bundle exec rails runner /run/secrets/check.rb`. Remova o serviço e o secret ao terminar.

Remova o serviço, depois o secret (`docker secret rm cra-site-snapshot`) e o arquivo de origem. Um secret aceita até 500 KB; se o arquivo compactado passar disso, pare e redefina o mecanismo. Não coloque o snapshot em variável de ambiente nem em log.

## Configuração e observação

1. **Chave de visitante.** Compare, para um identificador sintético, o valor do legado e o do Evo. No banco do rastreamento legado:

   ```sql
   SELECT cra.key(repeat('a1', 24));
   ```

   No serviço descartável:

   ```ruby
   puts WhatsappTracking::CraSiteIntake.new(secret: ENV.fetch('WHATSAPP_TRACKING_CRA_DEDUP_SECRET')).visitor_key('a1' * 24)
   ```

   Os dois resultados têm 64 caracteres e precisam ser iguais. Se divergirem, não importe o estado do site e reporte. Nunca imprima a chave de deduplicação.
2. **Regras.** Rode `bundle exec rake whatsapp_tracking:configure_cra` com `WHATSAPP_TRACKING_CRA_INBOX_ID`. Sem `WHATSAPP_TRACKING_COMMIT_CONFIGURATION=true` a execução é um ensaio. Confirme a caixa anexada, a regra ativa da CRA e a etapa Pré-Qualificado; repita com o commit e confira os dois destinos e as seis regras publicadas.
3. **Estado do site.** Exporte do banco do rastreamento legado com o [SQL somente leitura](https://github.com/ricardoisus/evo-ai-crm-community/blob/7b7b9fa5e8747a570b35481eaca1bbeb14f0e65c/docs/whatsapp-tracking/cra-website.sql). O `-q` é obrigatório: sem ele `BEGIN` e `ROLLBACK` entram no arquivo e a importação falha.

   ```sh
   umask 077
   psql -qAtX -v ON_ERROR_STOP=1 -d "$BANCO_LEGADO" < cra-website.sql > snapshot.json
   ```

   Importe pelo mecanismo acima. Confira as contagens no ensaio, aplique com `WHATSAPP_TRACKING_COMMIT_WEBSITE=true` e apague o snapshot e o secret.
4. **Ligue a observação** com as variáveis da fase 2.
5. **Endpoint do site.** O endpoint é `POST /webhook/cra-whatsapp-site-v1` na URL pública da API, somente por HTTPS. O script abaixo **grava no banco de produção um visitante sintético e o revoga em seguida**. Rode-o no serviço descartável, com `EVO_API_PUBLIC_URL` apontando para a URL pública da API:

   ```ruby
   require 'json'
   require 'net/http'
   require 'securerandom'

   url = URI.join(ENV.fetch('EVO_API_PUBLIC_URL'), '/webhook/cra-whatsapp-site-v1')
   abort 'use HTTPS' unless url.is_a?(URI::HTTPS)

   visitor = SecureRandom.hex(24)
   base = { version: 1, client: 'cra', visitor_id: visitor }
   batch = base.merge(
     kind: 'site_batch', first_touch: {}, last_touch: {},
     consent: { analytics: true, ads: false, basis: 'explicit', version: WhatsappTracking::CraSiteContract::VERSION,
                at: (Time.now.to_f * 1000).to_i },
     events: [{ event_id: SecureRandom.uuid, type: 'whatsapp_click', path: '/', occurred_at: Time.now.utc.iso8601,
                page_url: "https://#{WhatsappTracking::CraConversion::WEBSITE_HOST}/" }]
   )
   intake = { version: 1, client: 'cra', kind: 'crm_intake', event_id: SecureRandom.uuid,
              page_url: "https://#{WhatsappTracking::CraConversion::WEBSITE_HOST}/",
              contact: { name: 'Teste sintético', phone: '+5511999999999' },
              contact_consent: { accepted: true, version: 'cra-contact-v1', at: Time.now.utc.iso8601 } }
   revoke = base.merge(kind: 'revoke', analytics: false, ads: false, revoked_at: Time.now.utc.iso8601)

   send_payload = lambda do |label, payload|
     headers = { 'Content-Type' => 'application/json', 'X-CRA-Tracking-Token' => ENV.fetch('WHATSAPP_TRACKING_CRA_SITE_TOKEN') }
     headers['X-CRA-Rate-Key'] = SecureRandom.hex(32) unless payload[:kind] == 'revoke'
     puts "#{label}: #{Net::HTTP.post(url, JSON.generate(payload), headers).code}"
   end

   send_payload.call('site_batch', batch)
   send_payload.call('crm_intake', intake)
   send_payload.call('revoke', revoke)
   send_payload.call('site_batch revogado', batch)
   ```

   Resultado esperado: `site_batch: 202`, `crm_intake: 202`, `revoke: 202` e `site_batch revogado: 409`. Nenhum contato ou card é criado. Em `observe`, eventos de site e revogações são gravados, mas `crm_intake` responde 202 **sem gravar nada**: este endpoint nunca pode virar o destino principal nesse modo.
6. **Meta Test Events.** A observação não envia conversões, e uma regra em modo de observação também não. Para validar a CAPI, rode uma única vez, num serviço descartável que receba também `WHATSAPP_TRACKING_META_TEST_CODE`, este script sintético, entregue como descrito em "Como executar as tarefas":

   ```ruby
   code = ENV.fetch('WHATSAPP_TRACKING_META_TEST_CODE')
   abort 'código de teste vazio' if code.strip.empty?
   event = WhatsappTracking::MetaEvent.new(
     event_name: 'Lead', event_id: SecureRandom.hex(32), occurred_at: Time.current,
     attribution: { action_source: 'chat', ads_consent: true, phone: '+5511999999999' }
   ).to_h
   client = WhatsappTracking::MetaClient.new(
     dataset_id: WhatsappTracking::CraConversion::WEBSITE_DATASET,
     token: ENV.fetch('WHATSAPP_TRACKING_META_CRA_SITE_TOKEN')
   )
   puts client.deliver(event, test_code: code).to_json
   ```

   Espere `accepted` e confira o evento na aba Test Events. O dataset de mensagens exige um identificador de clique real e não é testado com dado sintético.
7. **Saúde e isolamento.** Confira os três serviços, que a Vetorial não gera registros, que não há envios de produção do Evo e que os logs do web e do Sidekiq não trazem `event_capture_failed`, `ad_capture_failed`, `site_candidate_capture_failed` nem `site_intake_unavailable`. Repita a leitura dos logs no mesmo dia.

## Origem "site" durante a observação

O destino da borda não muda neste rollout e continua só no legado. Por isso o Evo recebe apenas a foto importada no passo 3: eventos de site e revogações posteriores não chegam. Enquanto não houver um espelho autorizado, a origem **site fica fora da comparação**. Mensagens de visitantes novos não são reconhecidas, e um lead de site pode aparecer como `chat` (chat sem clique registrado). Criar o espelho exige mudança na borda ou no fluxo legado e depende de decisão separada. Antes da virada, o estado precisa ser exportado e importado de novo.

## Comparação com o legado

A aba Histórico mostra ID do evento, origem, regra, etapa e horário. Para comparar em lote, use esta consulta somente leitura no banco do CRM, informando `inbox` e `since` por `psql -v` e entregando o SQL por `-f` ou pela entrada padrão (com `-c` as variáveis não são substituídas). Os horários saem em UTC:

```sql
BEGIN READ ONLY;
SET LOCAL timezone = 'UTC';
SELECT d.event_id, d.event->>'event_name' AS evento,
       CASE d.event->>'action_source' WHEN 'business_messaging' THEN 'ctwa' ELSE d.event->>'action_source' END AS origem,
       d.dataset_id AS destino, to_timestamp((d.event->>'event_time')::bigint) AS horario_evento,
       s.name AS estagio, d.rule_name AS regra, d.created_at AT TIME ZONE 'UTC' AS registrado_em
FROM whatsapp_tracking_deliveries d
LEFT JOIN pipeline_stages s ON s.id = d.stage_id
WHERE d.mode = 'observation' AND d.inbox_id = :'inbox' AND d.created_at >= :'since'
ORDER BY d.created_at;
ROLLBACK;
```

Compare com o legado por ID de evento, origem, nome, destino, horário e estágio. O Evo também registra `QualifiedLead` de origem `chat` para anúncio sem clique registrado, caso em que o legado não enviava; separe essas linhas ao comparar. Registre as origens ainda sem amostra. Até a virada, preserve o destino atual da borda e os consumidores e agendas do n8n. A virada segue a seção própria, com autorização e recuo.

## Virada

Tira o n8n do caminho do tracking inteiro: captura, atribuição, envio à Meta, entrada do site, resolução de anúncios e enriquecimento dos cards. Vale só para a CRA, exige autorização e é executada por quem revisou o plano. Em cada momento há um único emissor. Onde esta seção e a "Virada" do runbook do Rails divergirem na ordem, vale esta: o modo `native` do site é ligado **antes** de a borda mudar, porque em `observe` o formulário recebe 202 sem ser gravado.

### Antes de virar

Todos os itens são obrigatórios; um que falhe impede a virada.

- A atualização acima está implantada, com o healthcheck do web.
- **Validação pelo histórico**, sem entrega: cada item numa transação revertida, com HTTP e filas bloqueados (o único acesso externo permitido é a leitura dos anúncios), cópia restrita dos dados apagada ao fim e saída só com contagens e identificadores truncados. Não é preciso esperar tráfego novo.
  - Extração: as mensagens antigas passam pelo extrator implantado e dão o mesmo clique, anúncio, título, link, visitante e sinais do clique que o legado.
  - Envios: os eventos que o legado enviou são reproduzidos com o mesmo ID, nome, destino, origem, horário (±60 s) e dados de correspondência, sem evento a mais.
  - Cards: a projeção nativa produz os mesmos campos que o card enriquecido pelo legado, e a revisão nativa se aplica a ele sem conflito. Ficam fora da comparação o ID da aquisição, as datas de resolução e a revisão.
  - Cada divergência está explicada por escrito. São aceitas de antemão: origem site sem espelho, `QualifiedLead` de `chat` sem clique (só no Evo) e anúncio renomeado na Meta.
- `QualifiedLead`: o ensaio sintético, revertido, registra os três tipos de origem.
- Saúde: web e Sidekiq nos digests desta página, sem falhas de captura nos logs, nenhum registro da Vetorial.
- Os dois importadores passam em ensaio, sem commit, com contagens iguais às exportadas.
- Regras da caixa ativas e publicadas (`mode=production`, `frequency=contact`).
- Regra que cria os leads do site, conferida pelo ID que vai para `WHATSAPP_TRACKING_CRA_SITE_RULE_ID`. Não há como testar `crm_intake` em `native` sem criar card, e com a regra errada o formulário passa a receber 503 depois que a borda mudar. Num serviço descartável, com o ID no lugar indicado, o script abaixo precisa imprimir `true`:

  ```ruby
  rule = LeadAutomationRule.kept.find_by(id: 'ID_DA_REGRA', active: true, acquisition_scope_key: 'client:cra')
  puts LeadAutomations::CraAcquisition.enabled? && rule&.conditions&.dig('domain', 'enabled') == true
  ```
- Recuo possível: o deployment atual da borda está anotado e os valores atuais do destino e do token da borda estão no cofre e foram conferidos contra o webhook sem gravar nada.

### Execução

Use um horário sem mensagem recebida há pelo menos 15 minutos e sem ninguém movendo cards. Anote a hora (UTC) de cada passo. Antes de começar, confirme acesso estável ao servidor, inclusive para o recuo; sem ele, não inicie.

1. **Backups**, restritos e fora do Git: `pg_dump -Fc` do CRM e do rastreamento legado (conferidos com `pg_restore --list`), compose e variáveis das três stacks, os fluxos da CRA no n8n, a tabela `cra.control` e o ID do deployment da borda.
2. **Ensaio dos importadores**, sem commit.
3. **Web.** Ainda em `observe`, rode o script do passo 5 de "Configuração e observação" (nunca em `native`: ele criaria contato e card). Depois defina `WHATSAPP_TRACKING_CRA_SITE_MODE=native` e `WHATSAPP_TRACKING_CRA_SITE_RULE_ID`. A entrega continua desligada.
4. **Trava do legado.** Antes, drene `cra.crm_outbox` até não haver `pending`, `retry` nem `leased`, e confira que `cra.meta_outbox` não tem `pending`, `retry`, `leased` ou `uncertain`: espere o n8n enviar os pendentes e os leases terminarem; um `uncertain` não é reenviado, segue importado como incerto. Espere 2 minutos sem aquisição nova. Então grave `false` em `meta_enabled`, `crm_enabled` e `resolver_enabled` de `cra.control`, anote a hora da trava e confira que nada ficou `leased`.
5. **Borda.** Aponte o destino para `POST /webhook/cra-whatsapp-site-v1` da API do Evo, com o token do endpoint, e publique o mesmo commit do site, com um único deploy (há plano de hospedagem que só volta ao deployment imediatamente anterior). Confira que um evento chega ao Evo, que nada novo entra no legado e que a fila do site está vazia.
6. **Importe com commit**, de uma exportação feita agora: estado do site (`WHATSAPP_TRACKING_COMMIT_WEBSITE=true`) e depois recibos (`WHATSAPP_TRACKING_COMMIT_RECEIPTS=true`). Confira as contagens e apague arquivos e secrets. Só então ligue a entrega, no Sidekiq e depois no web: `WHATSAPP_TRACKING_DELIVERY_ENABLED=true`, com `WHATSAPP_TRACKING_DELIVERY_INBOX_IDS` e `WHATSAPP_TRACKING_CRA_PRODUCTION_OWNER_INBOX_ID` contendo somente a caixa CRA, a variável de observação mantida. As resoluções de anúncio ligadas durante a observação passam a ser projetadas nos cards.
7. **Intervalo entre a trava e a entrega.**
   - Cada linha `pending` do `cra.meta_outbox` criada depois da trava precisa de entrega `production` no Evo com o mesmo ID. A de mensagem que faltar é recapturada pelo caminho normal (`WhatsappTracking::Capture.message(mensagem, reconciling: true)`, idempotente); um `QualifiedLead` faltante não se reconstrói assim e é registrado.
   - Confira também as entregas do Evo ainda em `observation` criadas entre a borda e a entrega ligada, sem linha no legado. Antes de agir, confirme por ID que o legado não o tem como `sent` nem `uncertain`. A que veio de mensagem recebida é recapturada com o mesmo `Capture.message(mensagem, reconciling: true)`: a identidade da entrega inclui o modo, então isso cria a linha `production` com o mesmo ID; confira que ela apareceu. As demais não vêm de mensagem e são registradas.
   - Formulário recebido pelo legado depois da trava fica parado em `cra.crm_outbox` (`kind='form_intake'`). Se houver, com a borda já no Evo, reabra somente `crm_enabled` até a fila esvaziar e feche de novo.

### Verificação

- **Um só emissor:** nenhum `sent` no `cra.meta_outbox` depois da trava; cada linha criada ali depois dela corresponde, por ID, a uma entrega do Evo; nenhum ID aceito pelo Evo que o legado já tivesse enviado.
- **Meta:** o primeiro `LeadSubmitted` e o primeiro `Lead` têm recibo `accepted`. `rejected` ou `configuration_error` é motivo de recuo.
- **Cards:** um card novo de anúncio mostra campanha, dispositivo, app, atraso e formato preenchidos pelo Evo; um formulário do site cria o card uma única vez.
- **Saúde:** serviços, filas e logs logo depois, em 1 hora e no dia seguinte.
- Sem tráfego na hora, registre "virada executada, entrega não verificada" e conclua a verificação quando houver. Não declare sucesso antes.

### Desativação no n8n

Faça o backup dos fluxos antes e registre o que foi desativado e quando. Não espere a janela de sete dias do legado.

1. Conferidos os envios e a entrada do site: desative inteiro o fluxo de resolução de anúncios e enriquecimento; no fluxo de ingestão, desabilite os nós de agenda `CAPI CRA` e `QualifiedLead CRA`; desative os fluxos da entrada do site e da fila do site, com a fila vazia e a borda no Evo.
2. O nó `Rabbit CRA` fica como sombra até toda a verificação passar com tráfego real. Então desligue primeiro a publicação RabbitMQ da instância CRA na Evolution, espere a fila esvaziar e só depois desabilite o nó.
3. Fica apenas `Manutenção CRA`, que aplica a retenção ao arquivo legado. Preserve o banco, as filas e o histórico. Nenhum fluxo de outro cliente é tocado.

## Recuo

**Da atualização.** Restaure pelo backup do Portainer o compose anterior do web e do Sidekiq, com a imagem anterior. Não há migration a desfazer e a observação continua como antes. O healthcheck funciona também na imagem anterior e pode ser mantido; se ele for a causa da falha, restaure o compose sem ele. Registros já expirados ou apagados pela retenção só voltam pelo backup do banco.

**Da virada.** Acione com envio duplicado, entrega `rejected` ou `configuration_error`, erro 5xx no endpoint do site, card deixando de ser criado, falhas de captura ou intervalo que não se reconcilia. O recuo é sempre completo: voltar só a borda com o Evo emitindo faria o Evo deixar de ver as revogações. Na ordem:

1. Evo: `WHATSAPP_TRACKING_DELIVERY_ENABLED=false` e listas e dono vazios, no Sidekiq e no web. Espere até não haver entrega `sending` (a abandonada vira `uncertain`).
2. Marque no `cra.meta_outbox` do legado, por ID, o que o Evo tratou, **antes** de reativar nós ou travas: `accepted` vira `sent`, `uncertain` continua `uncertain`, `rejected` vira `dead`. Nunca deixe `pending` um ID aceito. Para marcar, as linhas precisam existir:
   - Agenda `CAPI CRA` ainda ligada: com `meta_enabled=false` ela continua criando linhas sem enviar. Espere 2 minutos para alcançar as aquisições.
   - Agenda já desligada: o legado não enfileira sozinho. Com `meta_enabled=false`, rode no banco do rastreamento legado `SELECT cra.enqueue_meta('production');` até retornar 0 (são até 20 aquisições por chamada).
   - `QualifiedLead` não é coberto por `enqueue_meta`. Antes de religar o nó `QualifiedLead CRA`, leia `SELECT cra.pre_qualified();` no banco do CRM e entregue o JSON a `SELECT cra.enqueue_qualified(:'itens'::jsonb, 'production');` no banco do rastreamento legado (variável `itens` do `psql`, com o SQL pela entrada padrão). Só entram os últimos 7 dias, um por contato, e só cards com ID de aquisição do legado.
   - Depois, confira ID por ID: retorno 0 não garante que todo ID tenha linha. Um ID tratado pelo Evo sem linha, havendo a aquisição correspondente, é inserido já encerrado (`sent` ou `uncertain`), com `payload='{}'`, exceto `LeadSubmitted`, que exige o `ctwa_clid` no payload. A chave única é aquisição e nome do evento. Sem aquisição, registre. Ensaie esse SQL em transação revertida antes.
3. Entregas `production` do Evo ainda não concluídas: marque como `cancelled`.
4. Copie para o legado as revogações que o Evo recebeu (`cra.revocations` e o visitante), antes de religá-lo.
5. Volte a borda ao deployment anotado e restaure o destino e o token do n8n para os próximos deploys; depois de um rollback, o provedor pode deixar de promover deploys novos até ele ser desfeito. No web, `WHATSAPP_TRACKING_CRA_SITE_MODE=observe` e remova `WHATSAPP_TRACKING_CRA_SITE_RULE_ID`. Conte e registre os eventos de site que só o Evo recebeu.
6. Reative pelo backup os fluxos e nós desativados, religue a publicação RabbitMQ da instância, se tiver sido desligada, e restaure `crm_enabled`, `resolver_enabled` e, por último, `meta_enabled`. Confira um ciclo de envio.
7. O legado não qualifica cards que receberam o ID de aquisição nativo; registre quais são. Antes de tentar de novo, reimporte o estado do site e os recibos.

**Da observação.** Limpe `WHATSAPP_TRACKING_OBSERVE_INBOX_IDS` no web e no Sidekiq e desligue `WHATSAPP_TRACKING_CRA_SITE_ENABLED`.

**Para antes do módulo.** Se necessário, restaure imagens e configurações pelo backup anterior à primeira instalação; as migrations são aditivas e as imagens anteriores convivem com elas. Nesse caso a agenda criada pelo módulo continua no Redis e aponta para uma classe que deixa de existir: remova-a com `Sidekiq::Cron::Job.destroy('whatsapp_tracking_sweep_job')` num serviço descartável.

Em qualquer recuo, preserve o banco e os registros para análise.
