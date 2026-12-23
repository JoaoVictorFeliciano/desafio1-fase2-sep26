# Justificativa da policy (menor privilegio)

Role assumida pela Lambda de ingestao (evento S3 -> Lambda). A funcao usa apenas os metadados do evento S3 (`bucket`, `key`, `size`, `eTag`, `eventTime`) e grava/verifica um marcador de idempotencia em `controle/` com `head_object` e `put_object`.

Valores aplicados nesta execucao: `<BUCKET>` = `horizonte-tech-sep26-780601578270`, `<REGIAO>` = `us-east-1`, `<ID_CONTA>` = `780601578270`, `<NOME_DA_FUNCAO>` = `desafio-ingestao` (policy pronta em `infra/policy-lambda-ingestao.pronta.json`, role `desafio-ingestao-role`).

| Permissao | Recurso | Por que e necessaria |
|---|---|---|
| `s3:GetObject` | `arn:aws:s3:::<BUCKET>/controle/*` | `s3:HeadObject` no marcador de idempotencia exige permissao `s3:GetObject`. Verifica se o objeto ja foi processado antes de agir. |
| `s3:PutObject` | `arn:aws:s3:::<BUCKET>/controle/*` | Grava o marcador `controle/<key>__<etag>.json` para que reenvio do mesmo objeto nao duplique o processamento. |
| `logs:CreateLogGroup` | log-group da funcao | Criar o grupo de log na primeira execucao (pode ser omitido se o grupo ja existir). |
| `logs:CreateLogStream` | log-group da funcao | Criar stream por execucao. |
| `logs:PutLogEvents` | log-group da funcao | Registrar nome, tamanho, data/hora e resultado (`arquivo_processado` / `arquivo_ja_processado`). |

## Nao concedido (intencional)
- Sem `s3:*` / `*:*`.
- Sem `s3:GetObject` em `raw/*` (a Lambda nao abre o objeto; le somente o evento).
- Sem `s3:ListBucket` (a checagem e feita por `head_object`, nao por listagem).
- Sem acesso a `trusted/`, `refined/` ou `athena-results/`.
- Sem `s3:DeleteObject`, `iam:*`, `bedrock:*`.

## Correcao aplicada (menor privilegio + funcionamento)
A versao anterior reunia `s3:PutObject`, `s3:GetObject` e `s3:ListBucket` no mesmo Statement com `Condition: StringLike s3:prefix = controle/*`. O condition key `s3:prefix` so esta presente em chamadas de listagem (`ListBucket`); em `PutObject`/`HeadObject` ele nao existe e a condicao avalia como falso, o que **negaria a gravacao e a leitura do marcador** e quebraria a idempotencia. Como a Lambda nao lista objetos, `s3:ListBucket` e a condicao foram removidos: a restricao agora e feita pelo proprio ARN do recurso (`.../controle/*`).

## Permissoes reduzidas/removidas durante o desafio (para reflexao.md)
- Removida `s3:GetObject` em `raw/*`: a funcao so precisa dos metadados do evento, nao do conteudo do arquivo.
- Removida `s3:ListBucket` (e a condicao `s3:prefix` associada): substituida por `head_object` no marcador especifico.
- Efeito: menos permissoes, policy mais simples e sem falha de `AccessDenied` no marcador; o teste de acesso negado passa a ter alvos claros (ex.: `s3:PutObject` em `trusted/*` ou `s3:GetObject` em `raw/*`).

## Teste de acesso negado (Parte 0 - executado)
- Acao tentada (fora da policy): `s3:PutObject` no objeto `arn:aws:s3:::horizonte-tech-sep26-780601578270/trusted/teste.txt`
- Principal/role: `desafio-ingestao-role` (IAM > Simulador de politicas, modo Entidade principal)
- Resultado (copiado do console): `negado, detalhes do resultado: negação implícita devido a ausência de correspondência de declarações` (implicit deny: a policy só concede `s3:GetObject`/`s3:PutObject` em `controle/*`).
