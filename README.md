# Desafio 1 - Do dado ao assistente na nuvem (SEP26)


# Decisões: 





# Custo estimado:





# Como usei IA:

- **Parte 0:** Pedi a IA o rascunho da policy IAM minima (ja preenchida) e o passo a passo no console. Validei cada permissao contra `src/lambda_ingestao.py`, mantendo so `controle/*` e logs da funçao, e confirmei no Policy Simulator o acesso negado em `trusted/teste.txt`; evidencia registrada em `saidas.md`.

- **Parte 1:** Com dicas da IA, implementei a Lambda (evento S3 + idempotencia) e configurei a notificacao no console. Ao investigar o `403 Forbidden` no `HeadObject` (sem `s3:ListBucket`, o S3 devolve 403 em vez de 404 para marcador inexistente), corrigi so o tratamento no codigo, mantendo a policy minima. Confirmei `arquivo_processado` e `arquivo_ja_processado` no CloudWatch; evidencia em `saidas.md`.


