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
- Perfil/Role IAM criada: `desafio-ingestao-role` (entidade confiavel: servico AWS Lambda; politica anexada: `desafio-ingestao-policy`). Template em `infra/policy-lambda-ingestao.json`, versao preenchida em `infra/policy-lambda-ingestao.pronta.json`.

- Justificativa por permissao: ver infra/policy-lambda-ingestao.justificativa.md

- Teste de acesso negado (IAM > Simulador de politicas, modo Entidade principal):
  - Principal/role: `desafio-ingestao-role`
  - Servico: Amazon S3 | Acao: `s3:PutObject` | Tipo de recurso: Objeto | Recurso: `arn:aws:s3:::horizonte-tech-sep26-780601578270/trusted/teste.txt`
  - Resultado (copiado do console): `negado, detalhes do resultado: negação implícita devido a ausência de correspondência de declarações` (implicit deny: a policy só permite `s3:PutObject` em `controle/*`).


# Parte 1 - Ingestão por evento:



# Parte 2 - Catálogo e consultas:



# Parte 3 - Qualidade e reconciliação:



# Parte 4 - Assistente no Bedrock:



# Parte 5 - Custo e operação:




