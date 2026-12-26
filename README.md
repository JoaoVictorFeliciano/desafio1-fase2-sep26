# Desafio 1 - Do dado ao assistente na nuvem (SEP26)


# Decisões: 

- **Base local:** reaproveitei o assistente do Bootcamp (`src/assistente_local.py`, TF-IDF + cosseno), mantendo `buscar()`, threshold `0.30`, filtro de `status == vigente` (POL-004 revogada fora do ranking) e saida de 5 campos.

- **Parte 0 - Setup:** usei somente a conta individual do programa (`780601578270`) na regiao `us-east-1`, com perfil `AlunoAdmin`. Criei o bucket `horizonte-tech-sep26-780601578270` com `raw/`, `trusted/`, `refined/` e `controle/` (marcadores de idempotencia), com Block all public access, e a policy minima `desafio-ingestao-policy` para a role `desafio-ingestao-role` (apenas `controle/*` e logs da Lambda), validada com teste de acesso negado em `trusted/teste.txt`.

- **Parte 1 - Ingestao por evento:** configurei `s3:ObjectCreated:*` em `raw/` para disparar `src/lambda_ingestao.py`, que registra nome, tamanho e data/hora no CloudWatch. Garanti idempotencia com marcador por objeto+etag em `controle/` (reenvio nao reprocessa) e corrigi o tratamento do `403 Forbidden` no `HeadObject` no codigo, sem ampliar a policy minima.

- **Parte 2 - Catalogo e consultas:** criei `src/etl_raw_to_trusted.py` para montar `documentos` (7 colunas) e `chunks` (1 linha por secao `##`, com `status` de `metadados.csv`) em Parquet, particionando `chunks` por `status` (`vigente`/`revogada`). Executei o ETL na nuvem pela Lambda `desafio-etl-trusted` (`handler`: `etl_raw_to_trusted.handler`, role `desafio-etl-role`, policy `desafio-etl-trusted-policy`, layer `AWSSDKPandas-Python312`), lendo `raw/` no S3 e gravando os Parquet em `trusted/` no S3. Registrei as tabelas no Glue Data Catalog com o crawler `horizonte-trusted-crawler` (On demand, uma unica execucao) no database `horizonte-trusted`, optando por crawler em vez das DDLs para nao repetir execucoes cobradas. No Athena (`sql/consultas.sql`), executei Q1 (JOIN), Q2 (contagem) e Q3 com e sem `status='vigente'` lendo `texto`, para medir o podamento de `status=revogada/` (7,68 KB vs 7,26 KB) conforme o padrao de consulta do assistente.

- **Parte 3 - Qualidade e reconciliacao:** validei as 4 verificacoes (contagem de registros, nulos por coluna, duplicidade por chave logica e schema de colunas/tipos) em `documentos` e `chunks`, com conferencia no Athena (console AWS) sobre as tabelas em `trusted/` (geradas pelo ETL na nuvem, Parte 2). Fiz a reconciliacao raw x trusted comparando a origem real (12 documentos em `metadados.csv` e 46 secoes marcadas por `##` nos `.md`) com os Parquet da `trusted`, registrando diferenca zero e explicando que as 3 secoes da POL-004 (revogada) permanecem para rastreio, segregadas pela particao `status`.




# Custo estimado:





# Como usei IA:

- **Parte 0:** Pedi a IA o rascunho da policy IAM minima e o passo a passo no console. Validei cada permissao contra `src/lambda_ingestao.py`, mantendo so `controle/*` e logs da funçao, e confirmei no Policy Simulator o acesso negado em `trusted/teste.txt`; evidencia registrada em `saidas.md`.

- **Parte 1:** Com dicas da IA sobre o funcionamento de uma Lambda e como estruturar uma dentro do console AWS, implementei a Lambda (evento S3 + idempotencia) e configurei a notificacao no console. Ao investigar o `403 Forbidden` no `HeadObject` (sem `s3:ListBucket`, o S3 devolve 403 em vez de 404 para marcador inexistente), corrigi so o tratamento no codigo, mantendo a policy minima. Confirmei `arquivo_processado` e `arquivo_ja_processado` no CloudWatch; evidencia em `saidas.md`.

- **Parte 2:** Com ajuda da IA para me guiar dentro do console AWS e para estruturar o ETL raw/ -> trusted/, implementei `src/etl_raw_to_trusted.py` para gerar `documentos` (7 colunas) e `chunks` (1 linha por secao, `status` do `metadados.csv`, particionado por `status`) em Parquet. Em vez de subir manualmente, executei o ETL na nuvem com a Lambda `desafio-etl-trusted` (leitura de `raw/` e gravacao em `trusted/` no S3). Optei pelo crawler do Glue (On demand, uma unica execucao) e conferi `status` como Partition key no Data Catalog. Validei as consultas no Athena: ajustei o nome real do database e, quando Q3a e Q3b mediram o mesmo valor por pushdown do Parquet, revisei a consulta para ler `texto` e medir o podamento de `status=revogada/`. Evidencia em `saidas.md`.

- **Parte 3:** Com dicas da IA para ajudar a entender melhor as verificações de qualidade, estruturei as 4 verificacoes exigidas (contagem, nulos, duplicidade e schema) e a tabela de reconciliacao raw x trusted. Validei com as consultas no Athena (console AWS) sobre os Parquet em `trusted/` (gerados pelo ETL na nuvem) e registrei a evidencia em `saidas.md` (`sql/ qualidade_reconciliacao.sql`), confirmando 12 documentos, 46 chunks (43 vigentes + 3 revogados), 0 nulos, 0 duplicados e schema conforme esperado.
