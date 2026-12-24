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


# Parte 2 - Catálogo e consultas:



# Parte 3 - Qualidade e reconciliação:



# Parte 4 - Assistente no Bedrock:



# Parte 5 - Custo e operação:




