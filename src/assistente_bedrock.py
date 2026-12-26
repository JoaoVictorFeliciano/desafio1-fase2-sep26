import json
import os
import sys
import time
import boto3
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Configuracão
BUCKET = os.environ.get("BUCKET_NAME", "<NOME_DO_BUCKET>")
RAW_PREFIX = os.environ.get("RAW_PREFIX", "raw/")
REGION = os.environ.get("AWS_REGION", "us-east-1")
MODELO_CATALOGO = "anthropic.claude-haiku-4-5-20251001-v1:0"
MODEL_ID = f"us.{MODELO_CATALOGO}"

# Precos on-demand de Claude Haiku 4.5 em us-east-1, USD por 1M tokens.
PRECO_INPUT_USD_POR_1M = 1.10
PRECO_OUTPUT_USD_POR_1M = 5.50

SIMILARIDADE_MINIMA = 0.30

s3 = boto3.client("s3", region_name=REGION)
bedrock = boto3.client("bedrock-runtime", region_name=REGION)


def _read_s3_text(bucket: str, key: str) -> str:
    obj = s3.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read().decode("utf-8")


def carregar_documentos():
    
    metadados_csv = _read_s3_text(BUCKET, f"{RAW_PREFIX}metadados.csv")
    from io import StringIO

    metadados = pd.read_csv(StringIO(metadados_csv))
    documentos = []
    for _, linha in metadados.iterrows():
        key = f"{RAW_PREFIX}corpus/{linha['arquivo']}"
        texto = _read_s3_text(BUCKET, key)
        documentos.append(
            {
                "doc_id": linha["doc_id"],
                "titulo": linha["titulo"],
                "status": linha["status"],
                "texto": texto,
            }
        )
    return metadados, documentos


def criar_chunks(documentos):
    chunks = []
    for documento in documentos:
        secoes = documento["texto"].split("##")[1:]
        for secao in secoes:
            secao = secao.strip()
            if not secao:
                continue
            linhas = secao.splitlines()
            nome_secao = linhas[0].strip()
            texto = "\n".join(linhas[1:]).strip()
            chunks.append(
                {
                    "doc_id": documento["doc_id"],
                    "titulo": documento["titulo"],
                    "secao": nome_secao,
                    "status": documento["status"],
                    "texto": texto,
                }
            )
    return pd.DataFrame(chunks)


def criar_indices(chunks):
    vectorizer = TfidfVectorizer(lowercase=True)
    matriz = vectorizer.fit_transform(chunks["texto"])
    return vectorizer, matriz


def buscar(pergunta, vectorizer, matriz, chunks, k=3):

    pergunta_vetor = vectorizer.transform([pergunta])
    scores = cosine_similarity(pergunta_vetor, matriz)[0]
    resultados = chunks.copy()
    resultados["score"] = scores
    resultados = resultados[resultados["status"] == "vigente"]
    return resultados.sort_values("score", ascending=False).head(k)


def gerar_resposta_bedrock(pergunta: str, contexto: str) -> dict:
    
    prompt = (
        "Voce e um assistente interno da Horizonte Tech. "
        "Responda APENAS com base no trecho abaixo. "
        "Nao invente informacoes. Se o trecho nao sustentar a resposta, diga que nao encontrou.\n\n"
        f"Trecho (fonte):\n{contexto}\n\n"
        f"Pergunta: {pergunta}\n\nResposta objetiva:"
    )

    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 300,
        "temperature": 0,
        "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
    }

    inicio = time.perf_counter()
    resp = bedrock.invoke_model(modelId=MODEL_ID, body=json.dumps(body))
    payload = json.loads(resp["body"].read())
    latencia_s = time.perf_counter() - inicio
    uso = payload.get("usage", {})
    tokens_in = int(uso.get("input_tokens", 0))
    tokens_out = int(uso.get("output_tokens", 0))
    custo_usd = (tokens_in * PRECO_INPUT_USD_POR_1M + tokens_out * PRECO_OUTPUT_USD_POR_1M) / 1_000_000
    texto = next(
        (bloco["text"] for bloco in payload["content"] if bloco.get("type") == "text"),
        "",
    )

    return {
        "texto": texto.strip(),
        "latencia_s": latencia_s,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "custo_usd": custo_usd,
        "chamou_modelo": True,
    }


def responder(pergunta, vectorizer, matriz, chunks):
    resultados = buscar(pergunta, vectorizer, matriz, chunks)
    melhor = resultados.iloc[0]

    
    if melhor["score"] < SIMILARIDADE_MINIMA:
        return {
            "pergunta": pergunta,
            "resposta": "Nao encontrei essa informacao nas politicas vigentes.",
            "fonte": "nenhuma",
            "score": melhor["score"],
            "status": "nao_encontrado",
            "latencia_s": 0.0,
            "tokens_in": 0,
            "tokens_out": 0,
            "custo_usd": 0.0,
            "chamou_modelo": False,
        }


    fonte = f"{melhor['doc_id']} | {melhor['titulo']} | Secao: {melhor['secao']}"
    geracao = gerar_resposta_bedrock(pergunta, melhor["texto"])
    return {
        "pergunta": pergunta,
        "resposta": geracao["texto"],
        "fonte": fonte,
        "score": melhor["score"],
        "status": "encontrado",
        "latencia_s": geracao["latencia_s"],
        "tokens_in": geracao["tokens_in"],
        "tokens_out": geracao["tokens_out"],
        "custo_usd": geracao["custo_usd"],
        "chamou_modelo": True,
    }


def formatar_saida(resultado: dict) -> str:
    return (
        f"PERGUNTA: {resultado['pergunta']}\n"
        f"RESPOSTA: {resultado['resposta']}\n"
        f"FONTE: {resultado['fonte']}\n"
        f"SCORE: {resultado['score']:.2f}\n"
        f"STATUS: {resultado['status']}"
    )


def main():
    _, documentos = carregar_documentos()
    chunks = criar_chunks(documentos)
    vectorizer, matriz = criar_indices(chunks)

    from io import StringIO

    perguntas_csv = _read_s3_text(BUCKET, f"{RAW_PREFIX}perguntas_gabarito.csv")
    perguntas = pd.read_csv(StringIO(perguntas_csv))

    for _, p in perguntas.iterrows():

        r = responder(p["pergunta"], vectorizer, matriz, chunks)
        
        print(formatar_saida(r))
        print()
        
        print(
            f"METRICA {p['pergunta_id']} chamou_modelo={r['chamou_modelo']} "
            f"latencia_s={r['latencia_s']:.3f} tokens_in={r['tokens_in']} "
            f"tokens_out={r['tokens_out']} custo_usd={r['custo_usd']:.8f} modelo={MODEL_ID}",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
