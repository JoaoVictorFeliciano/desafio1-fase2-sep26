# Reflexão

1. **Qual decisão técnica você mudaria se fizesse o desafio de novo? Por que?**

- Mudaria a forma do ETL na nuvem: em vez de executar `src/etl_raw_to_trusted.py` em uma Lambda (`desafio-etl-trusted`), usaria um **job Spark do AWS Glue** para ler `metadados.csv` e os `.md` de `raw/` no S3 e gravar os Parquet particionados em `trusted/`, com uma role IAM minima própria para o job. A Lambda funcionou bem para o volume pequeno do desafio (12 documentos/46 chunks, execução rápida e custo praticamente zero), mas um job Spark do Glue ficaria mais aderente ao ecossistema de dados que já usei (Glue Data Catalog/crawler), escalaria melhor se o corpus fosse maior e, principalmente, me permitiria praticar Spark jobs, conteúdo que estou vendo agora na Sprint 3 do estágio; em contrapartida, exigiria configurar job/script/role específicos e teria custo por execução maior que o da Lambda para esse volume pequeno, então para este caso a Lambda foi a escolha mais simples.


2. **Em qual pergunta de perguntas_gabarito.csv a resposta gerada foi pior que a extrativa? O que explica a diferença?**

- P01 ("Com quantos dias de antecedência devo solicitar minhas férias?"). As duas acertaram o dado central (30 dias), mas a versão extrativa devolvia o chunk inteiro e incluia ainda onde solicitar (portal de Pessoas e Cultura) e o prazo de aprovação do gestor (ate 5 dias uteis), enquanto a versão gerada sintetizou so "Com antecedência mínima de 30 dias". A explicação e o proprio trade-off do prompt ancorado: pedi uma resposta curta e objetiva a partir do trecho recuperado, e o modelo fez uma seleção enxuta, descartando detalhes que a versão extrativa preservava por replicar o texto integral.


3. **Qual permissão você removeu ou reduziu durante o desafio? O que mudou?**

- Removi duas permissões da `desafio-ingestao-role` em relação à versão inicial da policy (`saidas.md` > Parte 0): `s3:GetObject` em `raw/*` (a Lambda usa apenas os metadados do evento S3, não abre o conteúdo do arquivo) e `s3:ListBucket` junto com a condição `s3:prefix = controle/*` (a checagem de idempotência é feita por `head_object` no marcador específico, sem listagem; e essa condição só existe em chamadas de listagem, então negaria `GetObject`/`PutObject` no marcador). O que mudou: a policy ficou restrita a `s3:GetObject` e `s3:PutObject` em `controle/*` mais os logs da função. Como consequência de não ter `s3:ListBucket`, o `HeadObject` do marcador inexistente passou a devolver `403 Forbidden` em vez de `404`; recusei ampliar a policy com `s3:*` ou `s3:ListBucket` e corrigi apenas o tratamento do 403 em `src/lambda_ingestao.py` para interpretá-lo como "marcador ausente" (se a permissão faltasse de fato, o `put_object` seguinte falharia). Também criei uma role/policy separada e mínima para o ETL (`desafio-etl-role`, leitura `raw/*` + escrita/limpeza `trusted/*`), sem reaproveitar a role de ingestão. O resultado: a idempotência continuou funcionando (confirmada em `arquivo_ja_processado`), o teste de acesso negado em `trusted/teste.txt` seguiu `Denied` e cada função ficou com o menor conjunto de permissões possível.

