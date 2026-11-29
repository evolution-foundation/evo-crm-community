# Observação do tracking nativo da CRA no Portainer

O n8n continua como único emissor de produção. O [runbook do Rails](https://github.com/ricardoisus/evo-ai-crm-community/blob/44b87ec2522adb9fca60ad1e3deb877eebd3663b/docs/whatsapp-tracking-cra.md) descreve as regras, os importadores e o contrato da observação.

| Stacks do Portainer | Revisão integrada | Tag GHCR |
| --- | --- | --- |
| `02_evo_crm` e `03_evo_crm_sidekiq` | [Rails PR 50](https://github.com/ricardoisus/evo-ai-crm-community/pull/50), `44b87ec` | `ghcr.io/ricardoisus/evo-ai-crm-community:vetorial-44b87ec@sha256:b446445c270fd668406ab4e0a49941147cf7f299ecf63f55cda31d8122430db0` |
| `08_evo_frontend` | [Frontend PR 34](https://github.com/ricardoisus/evo-ai-frontend-community/pull/34), `d3ac71f` | `ghcr.io/ricardoisus/evo-ai-frontend-community:vetorial-d3ac71f@sha256:89e9b1810dd83a512460032acfbe4b36a8be2af4c1fe8540db56db2ff0cd3e49` |

As duas foram compiladas das revisões acima para `linux/amd64`. Web, Sidekiq e frontend sobem juntos, na mesma janela: a tela nova depende da API nova.

Imagens anteriores, em uso desde a primeira implantação da observação (29/11/2026) e destino do recuo:

- Rails: `ghcr.io/ricardoisus/evo-ai-crm-community:vetorial-cf92915@sha256:74f6a88a7348f4a9b9c95bda35082363a609ed4389d18586521b3d38463567f2`
- Frontend: `ghcr.io/ricardoisus/evo-ai-frontend-community:vetorial-f94aabb@sha256:fab62737479078a9acf431e7d4ee05ad2a8810754af738623ec36a1b12e21903`

Não use as imagens `vetorial-d6dcf6c` e `vetorial-b4fb10e`: com elas a observação não registra as mensagens da caixa.

As três stacks são gerenciadas no Portainer. Aplique as mudanças sobre o compose retornado pela API de cada stack; o `docker-compose.swarm.yaml` da raiz é um modelo de instalação. Use manifestos GHCR `linux/amd64` fixados por digest. Antes do deploy, salve o compose, as variáveis da stack e o digest em execução em backup restrito e confirme que nenhuma stack mudou desde a leitura usada para preparar a atualização.

## Atualização de uma instalação já em observação

Use esta seção quando as nove migrations já estão aplicadas e as fases 1 e 2 de variáveis já estão no ar. Ela não traz migration, agenda do Sidekiq nem credencial nova. As variáveis existentes não mudam: a entrega continua desligada.

1. Escolha um horário de pouco movimento: a recriação do web pode responder 502 por cerca de um minuto.
2. Faça o backup do banco como no passo 2 de "Primeira instalação" e salve compose, variáveis e digests das três stacks. Sem essa conferência, pare.
3. Confirme que as nove versões listadas em "Primeira instalação" estão em `schema_migrations`. Se faltar alguma, pare.
4. Confira as regras já gravadas. A versão nova recusa salvar (inclusive pausar) uma regra com nome de evento padrão escrito com maiúsculas diferentes. Rode num serviço descartável, somente leitura:

   ```ruby
   standard = %w[Lead LeadSubmitted QualifiedLead]
   wrong = WhatsappTrackingRule.all.select do |rule|
     [rule.draft, rule.published].compact.any? do |config|
       name = config['event_name'].to_s
       standard.any? { |event| event.casecmp?(name) && event != name }
     end
   end
   puts "regras=#{WhatsappTrackingRule.count} grafia_incorreta=#{wrong.size}"
   ```

   Espere `grafia_incorreta=0`. Se for maior, pare e corrija antes.
5. Prepare `WHATSAPP_TRACKING_CRA_IGNORED_PHONES` (web e Sidekiq): os números que o fluxo legado descarta na entrada, separados por vírgula, com código do país e DDD (só os dígitos contam). Tire o valor da configuração do legado; ele não entra em arquivo versionado nem em log.
6. A primeira execução do `whatsapp_tracking_sweep_job` na versão nova já aplica a retenção, mesmo com a entrega desligada: entregas vencidas perdem os dados pessoais (as não enviadas passam a `expired`), e visitantes, eventos de site, candidatos e recibos de entrada fora do prazo são apagados. O recuo de imagem não desfaz isso; só o backup.
7. Atualize o web (imagem Rails nova e a variável do passo 5), espere a saúde, depois o Sidekiq (mesmo digest e mesma variável) e, por último, o frontend.
8. Confira:
   - os três serviços estáveis nos digests novos e `/health`, API e tela respondendo;
   - entrega desligada, listas de entrega e dono de produção vazios, observação só na caixa CRA, as mesmas regras ativas e nenhum envio de produção do Evo;
   - o script do passo 5 de "Configuração e observação" com os mesmos quatro códigos;
   - na tela de tracking: "última correspondência" na visão geral, filtros do histórico por origem, evento e período, e o "Evento Meta" em lista;
   - nos logs, além dos avisos do passo 7 de "Configuração e observação", nenhum `retention_failed`.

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
| `WHATSAPP_TRACKING_CRA_IGNORED_PHONES` (passo 5 da atualização; fora de arquivos versionados) | sim | sim |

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
3. **Estado do site.** Exporte do banco do rastreamento legado com o [SQL somente leitura](https://github.com/ricardoisus/evo-ai-crm-community/blob/44b87ec2522adb9fca60ad1e3deb877eebd3663b/docs/whatsapp-tracking/cra-website.sql). O `-q` é obrigatório: sem ele `BEGIN` e `ROLLBACK` entram no arquivo e a importação falha.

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

Compare com o legado por ID de evento, origem, nome, destino, horário e estágio. O Evo também registra `QualifiedLead` de origem `chat` para anúncio sem clique registrado, caso em que o legado não enviava; separe essas linhas ao comparar. Registre as origens ainda sem amostra. Preserve o destino atual da borda e os consumidores e agendas do n8n. A virada não faz parte deste runbook: depende da conferência de paridade com o legado e segue plano próprio, com autorização e recuo.

## Recuo

**Da atualização.** Restaure pelo backup do Portainer o compose e as variáveis anteriores das três stacks, com as imagens anteriores da tabela inicial (frontend, Sidekiq e web). Não há migration a desfazer, a agenda do Sidekiq é a mesma e a observação continua como antes. Registros já expirados ou apagados pela retenção só voltam pelo backup do banco.

**Da observação.** Limpe `WHATSAPP_TRACKING_OBSERVE_INBOX_IDS` no web e no Sidekiq e desligue `WHATSAPP_TRACKING_CRA_SITE_ENABLED`.

**Para antes do módulo.** Se necessário, restaure imagens e configurações pelo backup anterior à primeira instalação; as migrations são aditivas e as imagens anteriores convivem com elas. Nesse caso a agenda criada pelo módulo continua no Redis e aponta para uma classe que deixa de existir: remova-a com `Sidekiq::Cron::Job.destroy('whatsapp_tracking_sweep_job')` num serviço descartável.

Em qualquer recuo, preserve o banco e os registros para análise.
