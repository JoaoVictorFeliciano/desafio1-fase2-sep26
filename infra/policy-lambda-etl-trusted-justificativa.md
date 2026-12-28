# Justificativa da policy (menor privilegio) - ETL raw -> trusted

Role assumida pela Lambda de ETL (`desafio-etl-trusted`, handler `etl_raw_to_trusted.handler`). A funcao le `metadados.csv` e os `.md` de `corpus/` em `raw/` (via `GetObject` por chave), monta os DataFrames `documentos` e `chunks`, gera os Parquet e grava em `trusted/`. Antes de gravar, lista e remove Parquets antigos dos prefixos `trusted/documentos/` e `trusted/chunks/` para manter a idempotencia da saida (reexecucao nao duplica linhas).

Valores aplicados: `<BUCKET>` = `horizonte-tech-sep26-780601578270`, `<REGIAO>` = `us-east-1`, `<ID_CONTA>` = `780601578270`, `<NOME_DA_FUNCAO>` = `desafio-etl-trusted` (policy em `infra/policy-lambda-etl-trusted.json`, role `desafio-etl-role`).

| Permissao | Recurso | Por que e necessaria |
|---|---|---|
| `s3:GetObject` | `arn:aws:s3:::<BUCKET>/raw/*` | Ler `raw/metadados.csv` e os arquivos `raw/corpus/*.md` usados para montar `documentos` e `chunks`. |
| `s3:ListBucket` (condicionado a `s3:prefix = trusted/*`) | `arn:aws:s3:::<BUCKET>` | Listar objetos existentes em `trusted/documentos/` e `trusted/chunks/` para localizar Parquets antigos antes da regravacao (idempotencia). A condicao limita a listagem ao prefixo `trusted/*`. |
| `s3:PutObject` | `arn:aws:s3:::<BUCKET>/trusted/*` | Gravar os Parquet gerados em `trusted/documentos/` e `trusted/chunks/status=<valor>/`. |
| `s3:DeleteObject` | `arn:aws:s3:::<BUCKET>/trusted/*` | Remover Parquets antigos dos prefixos de `trusted/` antes de gravar a nova saida, evitando duplicacao em reexecucao. |
| `logs:CreateLogGroup` | log-group da funcao ETL | Criar o grupo de log na primeira execucao (pode ser omitido se o grupo ja existir). |
| `logs:CreateLogStream` | log-group da funcao ETL | Criar stream por execucao. |
| `logs:PutLogEvents` | log-group da funcao ETL | Registrar inicio/fim e resumo do ETL (`etl_inicio` / `etl_fim`). |

## Nao concedido (intencional)

- Sem `s3:*` / `*:*`.
- Sem `s3:PutObject`/`s3:DeleteObject` em `raw/*` (o ETL nao altera a zona raw).
- Sem acesso a `controle/`, `refined/` ou `athena-results/`.
- Sem `s3:ListBucket` amplo (somente condicionado a `trusted/*`).
- Sem `iam:*`, `glue:*`, `athena:*`, `bedrock:*`.

## Separacao de funcoes (menor privilegio)

- `desafio-ingestao-role` (`infra/policy-lambda-ingestao.json`): apenas marcador de idempotencia em `controle/*` + logs da ingestao. Nao acessa `raw/*` nem `trusted/*`.

- `desafio-etl-role` (esta policy): leitura de `raw/*` e escrita/limpeza de `trusted/*` + logs do ETL. Nao acessa `controle/*`.

- Essa separacao evita que a Lambda de ingestao ganhe permissao de escrita em `trusted/` e que a Lambda de ETL ganhe acesso a `controle/`.
