import pandas as pd
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

similaridade_minima = 0.30

# funcao para fazer o load do documento metadados e dos documentos do corpus
def carregar_documentos():
    metadados = pd.read_csv("metadados.csv")
    documentos = []

    for _, linha in metadados.iterrows():
        arquivo = Path("corpus") / linha["arquivo"]
        documentos.append({
            "doc_id": linha["doc_id"],
            "titulo": linha["titulo"],
            "status": linha["status"],
            "texto": arquivo.read_text(encoding="utf-8")
        })

    return metadados, documentos

# funcao pra fazer o chunking dos documentos onde as secoes estao marcadas por ## e dps guarda num dataframe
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

            chunks.append({
                "doc_id": documento["doc_id"],
                "titulo": documento["titulo"],
                "secao": nome_secao,
                "status": documento["status"],
                "texto": texto
            })

    return pd.DataFrame(chunks)

# cria os indices TF-IDF transformando os textos dos chunks em vetores numericos pra fazer a busca por similiaridade
def criar_indices(chunks):
    vectorizer = TfidfVectorizer(lowercase=True)
    matriz = vectorizer.fit_transform(chunks["texto"])
    return vectorizer, matriz

# busca os 3 chunks mais semelhantes com base na pergunta, apenas olhando documentos vigentes
def buscar(pergunta, vectorizer, matriz, chunks, k=3):

    pergunta_vetor = vectorizer.transform([pergunta])
    scores = cosine_similarity(pergunta_vetor, matriz)[0]
    resultados = chunks.copy()
    resultados["score"] = scores
    resultados = resultados[resultados["status"] == "vigente"]

    return resultados.sort_values("score", ascending=False).head(k)

# gera a resposta mostrando o chunk mais evidente ou informa que nao tem informacao quando o score e abaixo do threshold
def responder(pergunta,vectorizer,matriz,chunks):
    resultados = buscar(pergunta,vectorizer, matriz, chunks)

    melhor = resultados.iloc[0]

    if melhor["score"] < similaridade_minima:
        return {
            "pergunta" : pergunta,
            "resposta" : "Nao encontrei essa informacao nas politicas vigentes.",
            "fonte" : "nenhuma",
            "score" : melhor["score"],
            "status" : "nao_encontrado"
        }
    else:
        return {
        "pergunta": pergunta,
        "resposta": melhor["texto"],
        "fonte": (
            f"{melhor['doc_id']} | "
            f"{melhor['titulo']} | "
            f"Secao: {melhor['secao']}"
        ),
        "score": melhor["score"],
        "status": "encontrado"
        }


def formatar_saida(resultado):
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

    perguntas_gabarito = pd.read_csv("perguntas_gabarito.csv")
    for _, linha in perguntas_gabarito.iterrows():
        resultado = responder(linha["pergunta"], vectorizer, matriz, chunks)
        print(linha["pergunta_id"])
        print(formatar_saida(resultado))
        print()


if __name__ == "__main__":
    main()
