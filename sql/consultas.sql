
-- Q1 (JOIN): chunks vigentes com metadados do documento
SELECT c.doc_id, d.titulo, d.area_responsavel, c.secao
FROM "horizonte-trusted".chunks c
JOIN "horizonte-trusted".documentos d ON c.doc_id = d.doc_id
WHERE c.status = 'vigente'
ORDER BY c.doc_id, c.secao
LIMIT 20;


-- Q2: contagem de chunks por documento e status
SELECT status, doc_id, COUNT(*) AS qtd_chunks
FROM "horizonte-trusted".chunks
GROUP BY status, doc_id
ORDER BY status, doc_id;


-- Q3a - SEM filtro de particao (varre mais dados)
SELECT doc_id, secao, texto
FROM "horizonte-trusted".chunks;


-- Q3b - COM filtro de particao (varre menos dados)
SELECT doc_id, secao, texto
FROM "horizonte-trusted".chunks
WHERE status = 'vigente';

