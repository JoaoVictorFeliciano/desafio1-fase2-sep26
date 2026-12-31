# Saidas / Evidencias (texto)

# Parte 0 - Setup:

- Conta AWS (confirmacao): ID `780601578270`, regiao `us-east-1` (Estados Unidos - Norte da Virginia), perfil `AlunoAdmin` via portal de acesso da turma.

- Bucket: nome=`horizonte-tech-sep26-780601578270` | prefixos= `raw/`, `trusted/`, `refined/`, `controle/` | **Block all public access** marcado.

- Policy IAM (`desafio-ingestao-policy`, texto):
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "MarcadorIdempotencia",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::horizonte-tech-sep26-780601578270/controle/*"
    },
    {
      "Sid": "WriteCloudWatchLogs",
      "Effect": "Allow",
      "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "arn:aws:logs:us-east-1:780601578270:log-group:/aws/lambda/desafio-ingestao:*"
    }
  ]
}
```
- Perfil/Role IAM criada: `desafio-ingestao-role` (entidade confiavel: servico AWS Lambda; politica anexada: `desafio-ingestao-policy`).

- Justificativa por permissao:

Role assumida pela Lambda de ingestao (evento S3 -> Lambda). A funcao usa apenas os metadados do evento S3 (`bucket`, `key`, `size`, `eTag`, `eventTime`) e grava/verifica um marcador de idempotencia em `controle/` com `head_object` e `put_object`.

Valores aplicados nesta execucao: `<BUCKET>` = `horizonte-tech-sep26-780601578270`, `<REGIAO>` = `us-east-1`, `<ID_CONTA>` = `780601578270`, `<NOME_DA_FUNCAO>` = `desafio-ingestao`.

| Permissao | Recurso | Por que e necessaria |
|---|---|---|
| `s3:GetObject` | `arn:aws:s3:::<BUCKET>/controle/*` | `s3:HeadObject` no marcador de idempotencia exige permissao `s3:GetObject`. Verifica se o objeto ja foi processado antes de agir. |
| `s3:PutObject` | `arn:aws:s3:::<BUCKET>/controle/*` | Grava o marcador `controle/<key>__<etag>.json` para que reenvio do mesmo objeto nao duplique o processamento. |
| `logs:CreateLogGroup` | log-group da funcao | Criar o grupo de log na primeira execucao (pode ser omitido se o grupo ja existir). |
| `logs:CreateLogStream` | log-group da funcao | Criar stream por execucao. |
| `logs:PutLogEvents` | log-group da funcao | Registrar nome, tamanho, data/hora e resultado (`arquivo_processado` / `arquivo_ja_processado`). |

- Nao concedido:

- Sem `s3:*` / `*:*`.
- Sem `s3:GetObject` em `raw/*` (a Lambda nao abre o objeto; le somente o evento).
- Sem `s3:ListBucket` (a checagem e feita por `head_object`, nao por listagem).
- Sem acesso a `trusted/`, `refined/` ou `athena-results/`.
- Sem `s3:DeleteObject`, `iam:*`, `bedrock:*`.

- Correcao aplicada:

A versao anterior reunia `s3:PutObject`, `s3:GetObject` e `s3:ListBucket` no mesmo Statement com `Condition: StringLike s3:prefix = controle/*`. O condition key `s3:prefix` so esta presente em chamadas de listagem (`ListBucket`); em `PutObject`/`HeadObject` ele nao existe e a condicao avalia como falso, o que **negaria a gravacao e a leitura do marcador** e quebraria a idempotencia. Como a Lambda nao lista objetos, `s3:ListBucket` e a condicao foram removidos: a restricao agora e feita pelo proprio ARN do recurso (`.../controle/*`).

- Permissoes reduzidas/removidas durante o desafio:

- Removida `s3:GetObject` em `raw/*`: a funcao so precisa dos metadados do evento, nao do conteudo do arquivo.
- Removida `s3:ListBucket` (e a condicao `s3:prefix` associada): substituida por `head_object` no marcador especifico.
- Efeito: menos permissoes, policy mais simples e sem falha de `AccessDenied` no marcador; o teste de acesso negado passa a ter alvos claros (ex.: `s3:PutObject` em `trusted/*` ou `s3:GetObject` em `raw/*`).

- Teste de acesso negado (IAM > Simulador de politicas, modo Entidade principal):
  - Principal/role: `desafio-ingestao-role`
  - Servico: Amazon S3 | Acao: `s3:PutObject` | Tipo de recurso: Objeto | Recurso: `arn:aws:s3:::horizonte-tech-sep26-780601578270/trusted/teste.txt`
  - Resultado (copiado do console): `negado, detalhes do resultado: negação implícita devido a ausência de correspondência de declarações` (implicit deny: a policy só permite `s3:PutObject` em `controle/*`).


# Parte 1 - Ingestão por evento:

- Funcao Lambda: `desafio-ingestao` (Python 3.13, arm64, manipulador `lambda_ingestao.handler`, perfil de execucao `desafio-ingestao-role`, codigo em `src/lambda_ingestao.py`).

- Configuracao do evento S3 -> Lambda: bucket `horizonte-tech-sep26-780601578270`, notificacao `raw-object-created`, prefixo `raw/`, evento `s3:ObjectCreated:*` (Todos os eventos de criacao de objeto), destino Lambda `desafio-ingestao`.
- Objetos enviados em `raw/`: **14** (`metadados.csv`, `perguntas_gabarito.csv` e 12 `.md` em `corpus/`).

- Falha e tratamento (CloudWatch, 1a tentativa):
  - `[ERROR] 2026-12-23T20:18:00.012Z cbb8f4bb-182f-4163-afdc-e08dc51ebfca erro_ao_verificar_marcador key=raw/metadados.csv erro=An error occurred (403) when calling the HeadObject operation: Forbidden`
  - Causa: com `s3:GetObject` em `controle/*` e **sem `s3:ListBucket`** (menor privilegio), o S3 devolve `403 Forbidden` (nao `404`) quando o marcador ainda nao existe. Nenhum marcador foi gravado nessa tentativa.
  - Tratamento: ajuste apenas no codigo da Lambda (`except ClientError` passa a aceitar tambem `403`/`AccessDenied`/`Forbidden` como "marcador inexistente"; se a permissao faltasse de fato, o `put_object` seguinte falharia). **A policy IAM nao foi alterada.**
  - Evidencia de que a correcao funcionou: `controle/` passou a conter **14 JSONs de marcador** `controle/<chave_com_/__>__<etag>.json`.

- Trecho do log apos a correcao (CloudWatch, copiado do console):
  - `[INFO] 2026-12-23T20:41:53.831Z 2426e699-0726-467e-bcd8-6ec1fb2c957b arquivo_processado bucket=horizonte-tech-sep26-780601578270 key=raw/corpus/POL-003_beneficios.md size=809 event_time=2026-12-23T20:41:51.907Z processado_em=2026-12-23T20:41:53.437496+00:00 marker=controle/raw__corpus__POL-003_beneficios.md__408d27c47ead02650082a089ade3f847.json`
  - `[INFO] 2026-12-23T20:41:56.330Z 01146fe5-b576-442d-be69-813bff4ad169 arquivo_processado bucket=horizonte-tech-sep26-780601578270 key=raw/perguntas_gabarito.csv size=1377 event_time=2026-12-23T20:41:55.059Z processado_em=2026-12-23T20:41:56.266156+00:00 marker=controle/raw__perguntas_gabarito.csv__079df3dae36091d4a0fd9b923c63d982.json`

- Reprocessamento (mesmo arquivo 2x, sem duplicar):
  - 1a execucao: arquivo_processado gravou o marcador `controle/raw__metadados.csv__781eb59c9ab2d8d974ed6f71365f1b84.json` (confirmado pelo `head_object` bem-sucedido na 2a execucao).
  - 2a execucao (mesmo objeto reenviado, `Última modificação` atualizada no S3):
  - `[INFO] 2026-12-23T20:56:26.886Z 565d3d44-e9d6-4a50-a063-585297ca84d6 arquivo_ja_processado bucket=horizonte-tech-sep26-780601578270 key=raw/metadados.csv size=1402 event_time=2026-12-23T20:56:25.587Z marker=controle/raw__metadados.csv__781eb59c9ab2d8d974ed6f71365f1b84.json`
  - Mesmo marcador (`...781eb59c9ab2d8d974ed6f71365f1b84.json`), sem novo `put_object` e sem duplicacao.
  

## Parte 2 - Catalogo e consultas

- Crawler: `horizonte-trusted-crawler` (AWS Glue; Include path `s3://horizonte-tech-sep26-780601578270/trusted/`; role `AWSGlueServiceRole-horizonte-trusted`; database `horizonte-trusted`; frequencia On demand; executado uma unica vez, status Succeeded; 2 tabelas criadas).

- Resultados do Athena: `s3://horizonte-tech-sep26-780601578270/athena-results/`.

- Tabelas (nome/esquema/local, conferidos no Glue Data Catalog):
  - `"horizonte-trusted".documentos` (doc_id string, titulo string, area_responsavel string, vigencia_inicio string, versao string, status string, arquivo string) — 12 linhas; Parquet/Snappy em `s3://horizonte-tech-sep26-780601578270/trusted/documentos/` (`documentos.parquet`, 5.386 bytes).
  - `"horizonte-trusted".chunks` (doc_id string, secao string, texto string) + Partition key `status` (string, `Partition (0)`) — 46 linhas (43 `vigente`, 3 `revogada`); Parquet/Snappy em `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=vigente/` (7.612 bytes) e `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=revogada/` (3.208 bytes).
  
  - Origem dos Parquet (ETL na nuvem): gerados por `src/etl_raw_to_trusted.py` a partir de `metadados.csv` + `corpus/*.md` lidos de `s3://horizonte-tech-sep26-780601578270/raw/` e gravados em `trusted/` no S3 pela Lambda `desafio-etl-trusted` (handler `etl_raw_to_trusted.handler`, role `desafio-etl-role`, policy `desafio-etl-trusted-policy`, layer `AWSSDKPandas-Python312`, 512 MB, 120 s, variaveis `BUCKET_NAME/RAW_PREFIX/TRUSTED_PREFIX`). O `status` de `chunks` vem de `metadados.csv` e fica no caminho particionado `status=<valor>/`, nao dentro do arquivo Parquet.

- Execucao do ETL (Lambda, console > Test, evento `{}` / `test_etl`, 2026-12-25T23:38:28Z, RequestId `b964f9f3-510d-44a3-86bc-d88a5a3b00a2`, Succeeded):
  - Retorno: `status=ok`, `documentos=12`, `chunks=46`, `chunks_vigente=43`, `chunks_revogada=3`.
  - Objetos gravados: `s3://horizonte-tech-sep26-780601578270/trusted/documentos/documentos.parquet`, `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=revogada/7d443c6aff3548a19420b442f92dca7e-0.parquet`, `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=vigente/7d443c6aff3548a19420b442f92dca7e-0.parquet`.
  - Log (CloudWatch `/aws/lambda/desafio-etl-trusted`): `etl_inicio bucket=horizonte-tech-sep26-780601578270 raw_prefix=raw/ trusted_prefix=trusted/` ... `etl_fim {"status": "ok", "documentos": 12, "chunks": 46, "chunks_vigente": 43, "chunks_revogada": 3, ...}`.

- Consultas (texto + resultado + dados varridos medidos no console Athena; arquivo `sql/consultas.sql`):

Q1 (JOIN `chunks` x `documentos`, chunks vigentes):
```sql
SELECT c.doc_id, d.titulo, d.area_responsavel, c.secao
FROM "horizonte-trusted".chunks c
JOIN "horizonte-trusted".documentos d ON c.doc_id = d.doc_id
WHERE c.status = 'vigente'
ORDER BY c.doc_id, c.secao
LIMIT 20;
```
Resultado (20 linhas):
```text
doc_id  titulo                                      area_responsavel   secao
FAQ-001 Perguntas Frequentes de Novos Colaboradores Pessoas e Cultura   Como peço reembolso?
FAQ-001 Perguntas Frequentes de Novos Colaboradores Pessoas e Cultura   Posso trabalhar remoto todos os dias?
FAQ-001 Perguntas Frequentes de Novos Colaboradores Pessoas e Cultura   Posso usar ferramentas de inteligência artificial no trabalho?
FAQ-001 Perguntas Frequentes de Novos Colaboradores Pessoas e Cultura   Quando recebo meus acessos?
FAQ-001 Perguntas Frequentes de Novos Colaboradores Pessoas e Cultura   Quando recebo o vale-refeição?
FAQ-001 Perguntas Frequentes de Novos Colaboradores Pessoas e Cultura   Quem é o meu buddy?
POL-001 Política de Onboarding                      Pessoas e Cultura   Objetivo
POL-001 Política de Onboarding                      Pessoas e Cultura   Primeira semana
POL-001 Política de Onboarding                      Pessoas e Cultura   Primeiro mês
POL-002 Política de Férias                          Pessoas e Cultura   Como solicitar
POL-002 Política de Férias                          Pessoas e Cultura   Direito a férias
POL-002 Política de Férias                          Pessoas e Cultura   Fracionamento
POL-002 Política de Férias                          Pessoas e Cultura   Venda de dias
POL-003 Política de Benefícios                      Pessoas e Cultura   Auxílio para trabalho remoto
POL-003 Política de Benefícios                      Pessoas e Cultura   Plano de saúde
POL-003 Política de Benefícios                      Pessoas e Cultura   Vale-refeição
POL-003 Política de Benefícios                      Pessoas e Cultura   Vale-transporte
POL-005 Política de Trabalho Híbrido (versão 2)     Pessoas e Cultura   Auxílio para trabalho remoto
POL-005 Política de Trabalho Híbrido (versão 2)     Pessoas e Cultura   Equipamento
POL-005 Política de Trabalho Híbrido (versão 2)     Pessoas e Cultura   Regra de trabalho remoto
```
Dados varridos: **2,33 KB** (55 linhas de entrada; 20 linhas e 1,89 KB de saida).

Q2 (contagem de chunks por documento e status):
```sql
SELECT status, doc_id, COUNT(*) AS qtd_chunks
FROM "horizonte-trusted".chunks
GROUP BY status, doc_id
ORDER BY status, doc_id;
```
Resultado (12 linhas):
```text
status   doc_id  qtd_chunks
revogada POL-004  3
vigente  FAQ-001  6
vigente  POL-001  3
vigente  POL-002  4
vigente  POL-003  4
vigente  POL-005  3
vigente  POL-006  4
vigente  POL-007  4
vigente  POL-008  4
vigente  POL-009  4
vigente  POL-010  3
vigente  POL-011  4
```
Dados varridos: **0,46 KB** (46 linhas de entrada; 12 linhas e 0,39 KB de saida).

Q3 (mesma consulta com e sem filtro de particao, lendo `texto` para tornar a diferenca mensuravel):

Q3a - SEM filtro de particao:
```sql
SELECT doc_id, secao, texto
FROM "horizonte-trusted".chunks;
```
Resultado: 46 linhas. Dados varridos: **7,68 KB** (46 linhas de entrada; 46 linhas e 7,68 KB de saida).

Q3b - COM filtro de particao:
```sql
SELECT doc_id, secao, texto
FROM "horizonte-trusted".chunks
WHERE status = 'vigente';
```
Resultado: 43 linhas. Dados varridos: **7,26 KB** (43 linhas de entrada; 43 linhas e 7,26 KB de saida).

- Comparacao Q3a x Q3b: **7,68 KB / 46 linhas** sem filtro contra **7,26 KB / 43 linhas** com `status='vigente'` — **0,42 KB e 3 linhas a menos (5,5% menos dados varridos)**, pois o Athena poda a particao `status=revogada/` (3 chunks da POL-004) antes de ler os arquivos.

- Justificativa da particao por status: o padrao de consulta do assistente (Parte 4) filtra `status='vigente'` (POL-004 revogada fica fora do ranking); particionar `chunks` por `status` permite podar `status=revogada/` nessas consultas, mantendo os chunks revogados disponiveis na `trusted` para rastreio. A diferenca absoluta e pequena porque o corpus tem apenas 46 chunks (~16 KB em 3 arquivos Parquet) e o Athena cobra minimo de 10 MB por consulta; o ganho cresce conforme o volume de documentos aumenta.
- Nota de operacao: o database criado no console ficou `horizonte-trusted` (com hifen); no Athena engine version 3 o nome exige aspas duplas (`"horizonte-trusted"`), enquanto crases geram `Queries of this type are not supported`.


# Parte 3 - Qualidade e reconciliação:

- Verificacao no console AWS (Athena, database `"horizonte-trusted"`; consultas em `sql/qualidade_reconciliacao.sql`).

  - Contagem de registros:
  - Evidencia Athena (console): `# qtd_documentos = 12`; `# status revogada = 3`, `status vigente = 43`; `# qtd_chunks_total = 46`.

  - Valores nulos:
  - Evidencia Athena (console): documentos `# nulos_doc_id=0, nulos_titulo=0, nulos_area_responsavel=0, nulos_vigencia_inicio=0, nulos_versao=0, nulos_status=0, nulos_arquivo=0`; chunks `# nulos_doc_id=0, nulos_secao=0, nulos_texto=0, nulos_status=0`.

  - Duplicidade:
  - Evidencia Athena (console): 
  3a (Documentos duplicados por doc_id): `#	doc_id	qtd = 0`
  3b (Chunks duplicados pela chave logica (doc_id, secao, texto, status)): `#	doc_id	secao	status	qtd = 0`.

  - Schema (colunas e tipos):
  - 4a documentos: `# doc_id (string), titulo (string), area_responsavel (string), vigencia_inicio (string), versao (string), status (string), arquivo (string)` (sem particao).
  - 4b chunks: `# doc_id (string), secao (string), texto (string), status (string, Partition (0))`.

- 5) Reconciliacao raw x trusted (origem: 12 documentos e 46 secoes):

| Origem (raw) | Qtd | Destino (trusted) | Qtd | Diferenca | Explicacao |
|---|---:|---|---:|---:|---|
| documentos (`metadados.csv`) | 12 | `trusted/documentos/` (Parquet / tabela `"horizonte-trusted".documentos`) | 12 | 0 | 1 linha por documento, sem filtro nem deduplicacao aplicada. |
| secoes (marcadas por `##` nos `.md`) | 46 | `trusted/chunks/` (Parquet / tabela `"horizonte-trusted".chunks`) | 46 | 0 | 1 chunk por secao `##`; as 3 secoes da POL-004 (revogada) foram mantidas para rastreio e segregadas pela particao `status=revogada/` (43 vigentes + 3 revogadas = 46). |

- Falha/tratamento: nenhuma falha detectada nas 4 verificacoes (contagens batem, 0 nulos, 0 duplicados, schema conforme esperado), tanto na verificacao local quanto na conferencia no Athena/console AWS. Nenhum tratamento corretivo foi necessario; se alguma verificacao falhar em reprocessamento futuro, a falha deve ser registrada aqui com a acao aplicada.

# Parte 4 - Assistente no Bedrock:

- Fonte dos dados: `s3://horizonte-tech-sep26-780601578270/raw/` (`corpus/`, `metadados.csv` e `perguntas_gabarito.csv`), lidos diretamente do S3 pelo script.

- Modelo Bedrock: **Claude Haiku 4.5** — ID do catalogo `anthropic.claude-haiku-4-5-20251001-v1:0`, invocado via perfil de inferencia US `us.anthropic.claude-haiku-4-5-20251001-v1:0` (obrigatorio no `bedrock-runtime` em `us-east-1`), region `us-east-1`. Precos on-demand: US$ 1,10/1M tokens de entrada e US$ 5,50/1M tokens de saida.
  - O Claude Haiku 5.5 (`anthropic.claude-haiku-5-5`) foi testado primeiro e retornou `AccessDeniedException: anthropic.claude-haiku-5-5 is not available for this account`; o 4.5 esta liberado na conta (confirmado apos envio unico do formulario Anthropic de caso de uso via `aws bedrock put-use-case-for-model-access`).
  - Execucao: CloudShell (sessao autenticada da conta do programa, sem chaves de acesso permanentes), com `BUCKET_NAME`, `RAW_PREFIX=raw/` e `AWS_REGION=us-east-1`; stdout em `saida_gerada.txt` (5 campos por pergunta) e em `metricas.txt` (stderr).

- Saida P01-P10 versão extrativa:

P01
PERGUNTA: Com quantos dias de antecedência devo solicitar minhas férias?
RESPOSTA: A solicitação é feita no portal de Pessoas e Cultura com antecedência mínima de 30 dias em relação ao início das férias. O gestor direto aprova ou recusa em até 5 dias úteis.
FONTE: POL-002 | Política de Férias | Secao: Como solicitar
SCORE: 0.41
STATUS: encontrado

P02
PERGUNTA: Quantos dias por semana posso trabalhar de forma remota?
RESPOSTA: O colaborador pode trabalhar de forma remota em até 3 dias por semana. Os dias presenciais obrigatórios são terça-feira e quinta-feira.
FONTE: POL-005 | Política de Trabalho Híbrido (versão 2) | Secao: Regra de trabalho remoto
SCORE: 0.53
STATUS: encontrado

P03
PERGUNTA: Qual é o valor do vale-refeição por dia?
RESPOSTA: O valor do vale-refeição é de 40 reais por dia útil trabalhado. O crédito é feito no primeiro dia útil de cada mês.
FONTE: POL-003 | Política de Benefícios | Secao: Vale-refeição
SCORE: 0.56
STATUS: encontrado

P04
PERGUNTA: Qual é o prazo para enviar uma nota fiscal de reembolso?
RESPOSTA: A nota fiscal deve ser enviada no portal Financeiro em até 15 dias corridos após a data da despesa. Notas enviadas fora do prazo não são reembolsadas.
FONTE: POL-006 | Política de Reembolso de Despesas | Secao: Prazo para envio
SCORE: 0.31
STATUS: encontrado

P05
PERGUNTA: Qual é o tamanho mínimo da senha corporativa?
RESPOSTA: As senhas devem ter no mínimo 12 caracteres, com letras, números e símbolos. A troca de senha é obrigatória a cada 180 dias.
FONTE: POL-009 | Política de Segurança da Informação | Secao: Senhas
SCORE: 0.33
STATUS: encontrado

P06
PERGUNTA: Em quais meses acontece a avaliação de desempenho?
RESPOSTA: A avaliação de desempenho ocorre duas vezes por ano, nos meses de junho e dezembro.
FONTE: POL-007 | Política de Avaliação de Desempenho | Secao: Ciclo
SCORE: 0.50
STATUS: encontrado

P07
PERGUNTA: Em quantos dias devo devolver o notebook após o desligamento?
RESPOSTA: O colaborador deve devolver notebook, monitor, cadeira e crachá em até 5 dias úteis após o último dia de trabalho. A devolução é agendada com o time de TI.
FONTE: POL-008 | Política de Desligamento | Secao: Devolução de equipamentos
SCORE: 0.39
STATUS: encontrado

P08
PERGUNTA: Posso colocar dados de clientes em uma ferramenta de inteligência artificial externa?
RESPOSTA: É proibido inserir dados de clientes, dados pessoais ou código-fonte proprietário em ferramentas de inteligência artificial externas sem aprovação prévia da área de Segurança da Informação. O pedido de aprovação é feito por chamado no portal de TI.
FONTE: POL-009 | Política de Segurança da Informação | Secao: Uso de ferramentas de inteligência artificial externas
SCORE: 0.47
STATUS: encontrado

P09
PERGUNTA: Qual é o orçamento anual de treinamento por colaborador?
RESPOSTA: Cada colaborador tem um orçamento anual de 2000 reais para treinamentos. O saldo não utilizado não é transferido para o ano seguinte.
FONTE: POL-010 | Política de Treinamento e Desenvolvimento | Secao: Orçamento
SCORE: 0.32
STATUS: encontrado

P10
PERGUNTA: Qual é a política de estacionamento da empresa?
RESPOSTA: Nao encontrei essa informacao nas politicas vigentes.
FONTE: nenhuma
SCORE: 0.27
STATUS: nao_encontrado


- Saida P01-P10 versão gerada:

P01
PERGUNTA: Com quantos dias de antecedência devo solicitar minhas férias?
RESPOSTA: Com antecedência mínima de **30 dias** em relação ao início das férias.
FONTE: POL-002 | Política de Férias | Secao: Como solicitar
SCORE: 0.41
STATUS: encontrado

P02
PERGUNTA: Quantos dias por semana posso trabalhar de forma remota?
RESPOSTA: Você pode trabalhar de forma remota em até 3 dias por semana.
FONTE: POL-005 | Política de Trabalho Híbrido (versão 2) | Secao: Regra de trabalho remoto
SCORE: 0.53
STATUS: encontrado

P03
PERGUNTA: Qual é o valor do vale-refeição por dia?
RESPOSTA: O valor do vale-refeição é de **40 reais por dia útil trabalhado**.
FONTE: POL-003 | Política de Benefícios | Secao: Vale-refeição
SCORE: 0.56
STATUS: encontrado

P04
PERGUNTA: Qual é o prazo para enviar uma nota fiscal de reembolso?
RESPOSTA: O prazo para enviar uma nota fiscal de reembolso é de **até 15 dias corridos após a data da despesa**. Notas enviadas fora desse prazo não são reembolsadas.
FONTE: POL-006 | Política de Reembolso de Despesas | Secao: Prazo para envio
SCORE: 0.31
STATUS: encontrado

P05
PERGUNTA: Qual é o tamanho mínimo da senha corporativa?
RESPOSTA: O tamanho mínimo da senha corporativa é **12 caracteres**.
FONTE: POL-009 | Política de Segurança da Informação | Secao: Senhas
SCORE: 0.33
STATUS: encontrado

P06
PERGUNTA: Em quais meses acontece a avaliação de desempenho?
RESPOSTA: A avaliação de desempenho acontece nos meses de **junho e dezembro**.
FONTE: POL-007 | Política de Avaliação de Desempenho | Secao: Ciclo
SCORE: 0.50
STATUS: encontrado

P07
PERGUNTA: Em quantos dias devo devolver o notebook após o desligamento?
RESPOSTA: De acordo com o trecho fornecido, você deve devolver o notebook em até **5 dias úteis** após o último dia de trabalho.
FONTE: POL-008 | Política de Desligamento | Secao: Devolução de equipamentos
SCORE: 0.39
STATUS: encontrado

P08
PERGUNTA: Posso colocar dados de clientes em uma ferramenta de inteligência artificial externa?
RESPOSTA: Não, é proibido inserir dados de clientes em ferramentas de inteligência artificial externas sem aprovação prévia da área de Segurança da Informação.
Se necessário, você deve solicitar aprovação através de um chamado no portal de TI.
FONTE: POL-009 | Política de Segurança da Informação | Secao: Uso de ferramentas de inteligência artificial externas
SCORE: 0.47
STATUS: encontrado

P09
PERGUNTA: Qual é o orçamento anual de treinamento por colaborador?
RESPOSTA: O orçamento anual de treinamento por colaborador é de **2000 reais**.
FONTE: POL-010 | Política de Treinamento e Desenvolvimento | Secao: Orçamento
SCORE: 0.32
STATUS: encontrado

P10
PERGUNTA: Qual é a política de estacionamento da empresa?
RESPOSTA: Nao encontrei essa informacao nas politicas vigentes.
FONTE: nenhuma
SCORE: 0.27
STATUS: nao_encontrado

- Metricas de `metricas.txt` (stderr, modelo `us.anthropic.claude-haiku-4-5-20251001-v1:0`, US$ 1,10/1M entrada e US$ 5,50/1M saida):

  | P | chamou_modelo | latencia (s) | tokens in | tokens out | custo (USD) |
  |---|---|---:|---:|---:|---:|
  | P01 | True | 0.586 | 159 | 26 | 0.00031790 |
  | P02 | True | 0.512 | 141 | 22 | 0.00027610 |
  | P03 | True | 0.513 | 139 | 26 | 0.00029590 |
  | P04 | True | 0.592 | 148 | 54 | 0.00045980 |
  | P05 | True | 0.437 | 143 | 21 | 0.00027280 |
  | P06 | True | 0.486 | 127 | 23 | 0.00026620 |
  | P07 | True | 0.548 | 148 | 36 | 0.00036080 |
  | P08 | True | 0.702 | 174 | 67 | 0.00055990 |
  | P09 | True | 0.479 | 141 | 25 | 0.00029260 |
  | P10 | False | 0.000 | 0 | 0 | 0.00000000 |
  | **Total** | 9 chamadas | 4.855 | 1320 | 300 | **0.003102** |

- Comparativo por pergunta (extrativa = trecho integral recuperado; gerada = resposta do Bedrock a partir do mesmo trecho; `FONTE`/`SCORE`/`STATUS` identicos nas duas versoes):

  | P | status extrativa | score extrativa | status gerada | fiel ao trecho-fonte? | latencia (s) | tokens in/out | custo (USD) | obs |
  |---|---|---:|---|---|---:|---|---:|---|
  | P01 | encontrado | 0.41 | encontrado | Sim | 0.586 | 159/26 | 0.00031790 | Sintetiza "30 dias"; omite portal/gestor (detalhes secundarios do trecho). |
  | P02 | encontrado | 0.53 | encontrado | Sim | 0.512 | 141/22 | 0.00027610 | Mantem "ate 3 dias por semana"; omite dias presenciais obrigatorios. |
  | P03 | encontrado | 0.56 | encontrado | Sim | 0.513 | 139/26 | 0.00029590 | Mantem "40 reais por dia util trabalhado"; omite data de credito. |
  | P04 | encontrado | 0.31 | encontrado | Sim | 0.592 | 148/54 | 0.00045980 | Mantem "ate 15 dias corridos apos a data da despesa" e a consequencia; omite portal Financeiro. Maior custo por ter complementado a negacao. |
  | P05 | encontrado | 0.33 | encontrado | Sim | 0.437 | 143/21 | 0.00027280 | Mantem "12 caracteres"; omite composicao e troca a cada 180 dias. |
  | P06 | encontrado | 0.50 | encontrado | Sim | 0.486 | 127/23 | 0.00026620 | Mantem "junho e dezembro"; omite "duas vezes por ano". |
  | P07 | encontrado | 0.39 | encontrado | Sim | 0.548 | 148/36 | 0.00036080 | Mantem "5 dias uteis apos o ultimo dia de trabalho"; introducao "De acordo com o trecho fornecido" e omite os demais itens/devolucao agendada. |
  | P08 | encontrado | 0.47 | encontrado | Sim | 0.702 | 174/67 | 0.00055990 | Mantem proibicao e aprovacao previa da Seguranca da Informacao; omite "dados pessoais/codigo-fonte". Maior latencia e custo (67 tokens de saida). |
  | P09 | encontrado | 0.32 | encontrado | Sim | 0.479 | 141/25 | 0.00029260 | Mantem "2000 reais"; omite saldo nao transferivel. |
  | P10 | nao_encontrado | 0.27 | nao_encontrado | Sim (sem geracao) | 0.000 | 0/0 | 0.00000000 | Score 0.27 < 0.30: `chamou_modelo=False`, sem chamada ao Bedrock; mesma mensagem `nao_encontrado` e `FONTE: nenhuma` da versao extrativa. |

  - Resumo comparativo: nas 9 perguntas com chamada, latencia media 0.539 s (total 4.855 s), 1320 tokens de entrada + 300 de saida, custo total US$ 0.003102 (~0,31 centavo de dolar). A versao gerada e mais objetiva (respostas curtas), mas omite detalhes secundarios presentes na versao extrativa; nenhuma resposta inventou informacao fora do trecho recuperado e todas as fontes/scores/status foram preservados.

- Confirmacao P10: `STATUS=nao_encontrado`, `FONTE: nenhuma`, `SCORE: 0.27` (< `SIMILARIDADE_MINIMA = 0.30`) na versao gerada, com `METRICA P10 chamou_modelo=False latencia_s=0.000 tokens_in=0 tokens_out=0 custo_usd=0.00000000` — confirmado: **nao chamou o modelo** e manteve a mesma mensagem da versao extrativa (`Nao encontrei essa informacao nas politicas vigentes.`).


# Parte 5 - Custo e operação:

- Premissas + valor (Pricing Calculator): estimativa `estimativa-de-custos` na conta `780601578270`, `US East (N. Virginia)`, `Antes das taxas de desconto`, 27/12/2026, grupo `desafio-1-sep26`, **9 linhas** de uso: **US$ 0,00** exibidos no resumo (soma das fracoes ~ US$ 0,0012/mes). Premissas de **uso real**:

| Servico | Premissa | Linhas / custo parcial |
|---|---|---|
| S3 Standard | `0,001 GB-Mo` (menor valor aceito; ~60 KB reais), `50 GET`, `50 PUT`, auxiliar `dados ja armazenados`; S3 Select desmarcado | 3 linhas ~ US$ 0,00029 |
| Lambda `desafio-ingestao` | arm64, `128 MB`, `15` invocacoes, `1000 ms` -> `1,875 GB-s` + `15 Requests` | 2 linhas ~ US$ 0,00003 |
| Lambda `desafio-etl-trusted` | x86_64, `512 MB`, `2` invocacoes, `5000 ms` -> `5 GB-s` + `2 Requests` (sem `/tmp` extra) | 2 linhas ~ US$ 0,00008 |
| Athena | `16 consultas / 30 dias = 0,53/dia` x `0,01 GB` (minimo de 10 MB por consulta) = `0,00016 TB` | 1 linha ~ US$ 0,00080 |
| CloudWatch Logs | `0,00003 GB` ingeridos (29,57 KB: 25,64 + 2,81 + 1,12 KB), `0 GB` entregue, `Store Logs: Yes` -> `0,0000045 GB-Mo` | 1 linha ~ US$ 0,00002 |

  - **Itens calculados a parte nas premissas** (o formulario do calculator nao permitiu representa-los sem exagerar o uso):
    - **AWS Glue** (`horizonte-trusted-crawler`): 1 execucao *On demand*, 1 DPU; rodou em segundos, mas a AWS cobra **minimo de 10 min** (`0,1667 DPU-h`). O campo `Duration for each crawler †` (em `hr`) **nao aceitou o decimal `0,17`/`0,1667`**, e `1 hr` seria 60 min (6x o faturado), entao o valor foi calculado manualmente: `0,1667 x US$ 0,44/DPU-h ~` **US$ 0,0733/mes**.
    - **Amazon Bedrock** (`us.anthropic.claude-haiku-4-5-20251001-v1:0`): o painel so oferece taxas recorrentes (`requests/minute x hours/day`, multiplicadas por 30 dias), sem campo para 9 chamadas pontuais; **custo medido** em `metricas.txt`: `1320 in x US$ 1,10/1M + 300 out x US$ 5,50/1M =` **US$ 0,003102/mes**.

  - **Total estimado: ~ US$ 0,0777/mes** (US$ 0,0012 do calculator + US$ 0,0733 Glue + US$ 0,003102 Bedrock), sem recursos *always-on*. 

- Localizacao dos logs (conferida no console AWS, regiao `us-east-1`, conta `780601578270`):

  - **Lambda de ingestao (`desafio-ingestao`):** CloudWatch Logs > Grupos de log > `/aws/lambda/desafio-ingestao` (ARN `arn:aws:logs:us-east-1:780601578270:log-group:/aws/lambda/desafio-ingestao:*`; 7 streams; 25,64 KB; retencao `Nunca expirar`). Registra `arquivo_processado`, `arquivo_ja_processado` e o `erro_ao_verificar_marcador`.

  - **Lambda de ETL (`desafio-etl-trusted`):** CloudWatch Logs > Grupos de log > `/aws/lambda/desafio-etl-trusted` (ARN `arn:aws:logs:us-east-1:780601578270:log-group:/aws/lambda/desafio-etl-trusted:*`; 2 streams; 2,81 KB; retencao `Nunca expirar`). Registra `etl_inicio` e `etl_fim` (`documentos=12`, `chunks=46`, RequestId `b964f9f3-510d-44a3-86bc-d88a5a3b00a2`; Parte 2).

  - **Glue crawler (`horizonte-trusted-crawler`):** CloudWatch Logs > Grupos de log > `/aws-glue/crawlers` (ARN `arn:aws:logs:us-east-1:780601578270:log-group:/aws-glue/crawlers:*`; 1 stream de log `horizonte-trusted-crawler`; 1,12 KB; ultimo evento em 2026-12-24 13:31:06 UTC; retencao `Nunca expirar`).

  - **Athena:** Query editor > **Consultas recentes** (16 consultas concluidas, workgroup `primary`, Athena engine version 3), incluindo Q1/Q2/Q3a/Q3b e as verificacoes das Partes 2 e 3; arquivos de resultado em `s3://horizonte-tech-sep26-780601578270/athena-results/` (subpastas `consulta-sem-filtro-de-particao/`, `consulta-com-filtro-de-particao/` e `Unsaved/`).
  
  - **Bedrock:** sem *invocation logging* habilitado na conta; o registro de execucao das chamadas (latencia, tokens, custo e ID do modelo) esta em `metricas.txt` (linhas `METRICA ...` gravadas no `stderr`) e as respostas das 10 perguntas em `saida_gerada.txt` (`stdout`), produzidos ao executar `python3 assistente_bedrock.py` no **CloudShell** (sessao autenticada da conta do programa, `us-east-1`, lendo `corpus/`, `metadados.csv` e `perguntas_gabarito.csv` do S3). Ambos estao transcritos em `saidas.md` > Parte 4.

  - Conteudo literal de `metricas.txt` (stderr da execucao no CloudShell):

```text
METRICA P01 chamou_modelo=True latencia_s=0.586 tokens_in=159 tokens_out=26 custo_usd=0.00031790 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P02 chamou_modelo=True latencia_s=0.512 tokens_in=141 tokens_out=22 custo_usd=0.00027610 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P03 chamou_modelo=True latencia_s=0.513 tokens_in=139 tokens_out=26 custo_usd=0.00029590 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P04 chamou_modelo=True latencia_s=0.592 tokens_in=148 tokens_out=54 custo_usd=0.00045980 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P05 chamou_modelo=True latencia_s=0.437 tokens_in=143 tokens_out=21 custo_usd=0.00027280 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P06 chamou_modelo=True latencia_s=0.486 tokens_in=127 tokens_out=23 custo_usd=0.00026620 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P07 chamou_modelo=True latencia_s=0.548 tokens_in=148 tokens_out=36 custo_usd=0.00036080 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P08 chamou_modelo=True latencia_s=0.702 tokens_in=174 tokens_out=67 custo_usd=0.00055990 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P09 chamou_modelo=True latencia_s=0.479 tokens_in=141 tokens_out=25 custo_usd=0.00029260 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
METRICA P10 chamou_modelo=False latencia_s=0.000 tokens_in=0 tokens_out=0 custo_usd=0.00000000 modelo=us.anthropic.claude-haiku-4-5-20251001-v1:0
```

- Recursos removidos ao final: **nenhum recurso AWS removido**. Nao foram criados recursos *always-on* (sem EC2, RDS, EKS, ELB, CloudFront, dominio ou outros com cobranca ociosa), portanto nao havia nada que precisasse ser desligado para conter custo. Todos os recursos existentes sao cobrados apenas por uso e foram mantidos como evidencia verificavel das Partes 0-4: bucket `horizonte-tech-sep26-780601578270` (`raw/`, `trusted/`, `controle/`, `athena-results/`), Lambdas `desafio-ingestao` e `desafio-etl-trusted` com suas roles/policies e grupos de log, notificacao S3 `raw/` -> Lambda, Glue crawler `horizonte-trusted-crawler` e catalogo `horizonte-trusted`, historico/resultados do Athena, budget e acesso ao modelo `us.anthropic.claude-haiku-4-5-20251001-v1:0` no Bedrock.