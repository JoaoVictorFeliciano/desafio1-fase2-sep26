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

- Justificativa por permissao: ver infra/policy-lambda-ingestao.justificativa.md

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
  - Nota de operacao: o CloudWatch "Ver logs no CloudWatch" abria um fluxo antigo; a linha acima foi localizada com **Pesquisar todos os fluxos** + filtro `arquivo_ja_processado` (últimas 24 h).



## Parte 2 - Catalogo e consultas

- Crawler: `horizonte-trusted-crawler` (AWS Glue; Include path `s3://horizonte-tech-sep26-780601578270/trusted/`; role `AWSGlueServiceRole-horizonte-trusted`; database `horizonte-trusted`; frequencia On demand; executado uma unica vez, status Succeeded; 2 tabelas criadas).
- Resultados do Athena: `s3://horizonte-tech-sep26-780601578270/athena-results/` (workgroup `primary`, Athena engine version 3).
- Tabelas (nome/esquema/local, conferidos no Glue Data Catalog):
  - `"horizonte-trusted".documentos` (doc_id string, titulo string, area_responsavel string, vigencia_inicio string, versao string, status string, arquivo string) — 12 linhas; Parquet/Snappy em `s3://horizonte-tech-sep26-780601578270/trusted/documentos/` (`documentos.parquet`, 5.386 bytes).
  - `"horizonte-trusted".chunks` (doc_id string, secao string, texto string) + Partition key `status` (string, `Partition (0)`) — 46 linhas (43 `vigente`, 3 `revogada`); Parquet/Snappy em `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=vigente/` (7.612 bytes) e `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=revogada/` (3.208 bytes).
  - Origem dos Parquet (ETL na nuvem): gerados por `src/etl_raw_to_trusted.py` a partir de `metadados.csv` + `corpus/*.md` lidos de `s3://horizonte-tech-sep26-780601578270/raw/` e gravados em `trusted/` no S3 pela Lambda `desafio-etl-trusted` (handler `etl_raw_to_trusted.handler`, role `desafio-etl-role`, policy `desafio-etl-trusted-policy`, layer `AWSSDKPandas-Python312`, 512 MB, 120 s, variaveis `BUCKET_NAME/RAW_PREFIX/TRUSTED_PREFIX`). O `status` de `chunks` vem de `metadados.csv` e fica no caminho particionado `status=<valor>/`, nao dentro do arquivo Parquet.
- Execucao do ETL (Lambda, console > Test, evento `{}` / `test_etl`, 2026-12-25T23:38:28Z, RequestId `b964f9f3-510d-44a3-86bc-d88a5a3b00a2`, Succeeded):
  - Retorno: `status=ok`, `documentos=12`, `chunks=46`, `chunks_vigente=43`, `chunks_revogada=3`.
  - Objetos gravados: `s3://horizonte-tech-sep26-780601578270/trusted/documentos/documentos.parquet`, `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=revogada/7d443c6aff3548a19420b442f92dca7e-0.parquet`, `s3://horizonte-tech-sep26-780601578270/trusted/chunks/status=vigente/7d443c6aff3548a19420b442f92dca7e-0.parquet`.
  - Log (CloudWatch `/aws/lambda/desafio-etl-trusted`): `etl_inicio bucket=horizonte-tech-sep26-780601578270 raw_prefix=raw/ trusted_prefix=trusted/` ... `etl_fim {"status": "ok", "documentos": 12, "chunks": 46, "chunks_vigente": 43, "chunks_revogada": 3, ...}`.
- Consultas (texto + resultado + dados varridos medidos no console Athena; arquivo `sql/003_consultas.sql`):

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



# Parte 5 - Custo e operação:




