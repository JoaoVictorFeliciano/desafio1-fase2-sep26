
-- Parte 3: Qualidade e reconciliacao (Athena, console AWS).

-- 1a. Total de documentos (trusted) - esperado: 12
SELECT COUNT(*) AS qtd_documentos
FROM "horizonte-trusted".documentos;


-- 1b. Chunks por status (trusted) - esperado: revogada=3, vigente=43
SELECT status, COUNT(*) AS qtd_chunks
FROM "horizonte-trusted".chunks
GROUP BY status
ORDER BY status;


-- 1c. Total de chunks (trusted) — esperado: 46
SELECT COUNT(*) AS qtd_chunks_total
FROM "horizonte-trusted".chunks;


-- 2a. Nulos por coluna em documentos - esperado: 0
SELECT
  SUM(CASE WHEN doc_id IS NULL OR doc_id = '' THEN 1 ELSE 0 END) AS nulos_doc_id,
  SUM(CASE WHEN titulo IS NULL OR titulo = '' THEN 1 ELSE 0 END) AS nulos_titulo,
  SUM(CASE WHEN area_responsavel IS NULL OR area_responsavel = '' THEN 1 ELSE 0 END) AS nulos_area_responsavel,
  SUM(CASE WHEN vigencia_inicio IS NULL OR vigencia_inicio = '' THEN 1 ELSE 0 END) AS nulos_vigencia_inicio,
  SUM(CASE WHEN versao IS NULL OR versao = '' THEN 1 ELSE 0 END) AS nulos_versao,
  SUM(CASE WHEN status IS NULL OR status = '' THEN 1 ELSE 0 END) AS nulos_status,
  SUM(CASE WHEN arquivo IS NULL OR arquivo = '' THEN 1 ELSE 0 END) AS nulos_arquivo
FROM "horizonte-trusted".documentos;


-- 2b. Nulos por coluna em chunks - esperado: 0
SELECT
  SUM(CASE WHEN doc_id IS NULL OR doc_id = '' THEN 1 ELSE 0 END) AS nulos_doc_id,
  SUM(CASE WHEN secao IS NULL OR secao = '' THEN 1 ELSE 0 END) AS nulos_secao,
  SUM(CASE WHEN texto IS NULL OR texto = '' THEN 1 ELSE 0 END) AS nulos_texto,
  SUM(CASE WHEN status IS NULL OR status = '' THEN 1 ELSE 0 END) AS nulos_status
FROM "horizonte-trusted".chunks;


-- 3a. Documentos duplicados por doc_id - esperado: 0
SELECT doc_id, COUNT(*) AS qtd
FROM "horizonte-trusted".documentos
GROUP BY doc_id
HAVING COUNT(*) > 1;


-- 3b. Chunks duplicados pela chave logica (doc_id, secao, texto, status) - esperado - 0
SELECT doc_id, secao, status, COUNT(*) AS qtd
FROM "horizonte-trusted".chunks
GROUP BY doc_id, secao, texto, status
HAVING COUNT(*) > 1;

--4a. Schema de documentos.
DESCRIBE "horizonte-trusted".documentos;

--4b. Schema de chunks.
DESCRIBE "horizonte-trusted".chunks; 
