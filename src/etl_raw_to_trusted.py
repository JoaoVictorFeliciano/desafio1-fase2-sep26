import argparse
import io
import os
from pathlib import Path
import pandas as pd

# ETL raw to trusted
# documentos: a partir de metadados.csv (7 colunas)
# chunks: 1 linha por secao (##) dos .md do corpus; status vem de metadados.csv
# Saida: Parquet chunks particionado por status.


def read_text_local(base: Path, rel: str) -> str:
    return (base / rel).read_text(encoding="utf-8")


def read_text_s3(s3, bucket: str, key: str) -> str:
    obj = s3.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read().decode("utf-8")


def load_inputs(source: str, input_dir: Path, bucket: str, raw_prefix: str):
    s3 = None
    if source == "s3":
        import boto3

        s3 = boto3.client("s3")
        meta_csv = read_text_s3(s3, bucket, f"{raw_prefix}metadados.csv")
    else:
        meta_csv = read_text_local(input_dir, "metadados.csv")

    metadados = pd.read_csv(io.StringIO(meta_csv), dtype=str)
    # garante as 7 colunas esperadas (todas string, compativel com o DDL do Athena e com o crawler do Glue)
    cols = ["doc_id", "titulo", "area_responsavel", "vigencia_inicio", "versao", "status", "arquivo"]
    metadados = metadados[cols].fillna("")

    docs = []
    for _, row in metadados.iterrows():
        rel = f"corpus/{row['arquivo']}"
        texto = read_text_s3(s3, bucket, f"{raw_prefix}{rel}") if source == "s3" else read_text_local(input_dir, rel)
        docs.append({**row.to_dict(), "texto": texto})
    return metadados, docs


def build_chunks(docs: list) -> pd.DataFrame:
    rows = []
    for doc in docs:
        secoes = doc["texto"].split("##")[1:]
        for secao in secoes:
            secao = secao.strip()
            if not secao:
                continue
            linhas = secao.splitlines()
            nome_secao = linhas[0].strip()
            texto = "\n".join(linhas[1:]).strip()
            rows.append(
                {
                    "doc_id": doc["doc_id"],
                    "secao": nome_secao,
                    "texto": texto,
                    "status": doc["status"],  
                }
            )
    return pd.DataFrame(rows, columns=["doc_id", "secao", "texto", "status"])


def write_local(metadados: pd.DataFrame, chunks: pd.DataFrame, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    doc_path = output_dir / "documentos"
    chunk_path = output_dir / "chunks"
    # Limpa arquivos Parquet de execucoes anteriores antes de gravar: to_parquet
    # nao sobrescreve arquivos de particao com nomes differentes, o que duplicaria
    # linhas na carga seguinte (ver falha e tratamento registrada em saidas.md).
    for folder in (doc_path, chunk_path):
        if folder.exists():
            for antigo in folder.rglob("*.parquet"):
                antigo.unlink()
    doc_path.mkdir(parents=True, exist_ok=True)
    metadados.to_parquet(doc_path / "documentos.parquet", index=False, engine="pyarrow", compression="snappy")
    # chunks particionado por status
    chunks.to_parquet(chunk_path, index=False, engine="pyarrow", compression="snappy", partition_cols=["status"])
    return doc_path, chunk_path


def reconciliar(metadados: pd.DataFrame, chunks: pd.DataFrame):
    # Contagens para evidencia de reconciliacao raw x trusted
    print("RECONCILIACAO:")
    print(f"documentos raw (metadados): {len(metadados)}")
    print(f"documentos trusted (linhas): {len(metadados)}")
    print(f"secoes/chunks raw: {len(chunks)}")
    print(f"chunks trusted (linhas): {len(chunks)}")
    print("por status:")
    print(chunks["status"].value_counts().to_string())
    nulos = chunks.isnull().sum()
    dup = chunks.duplicated(subset=["doc_id", "secao", "texto", "status"]).sum()
    print("nulos por coluna (chunks):")
    print(nulos.to_string())
    print(f"duplicados (chunks): {dup}")


def verificar_qualidade(metadados: pd.DataFrame, chunks: pd.DataFrame):

    print("\nCONTAGEM DE REGISTROS:")
    print(f"documentos (trusted): {len(metadados)}")
    print(f"chunks (trusted): {len(chunks)}")
    print("chunks por status:")
    print(chunks["status"].value_counts().to_string())

    
    print("\nVALORES NULOS:")
    print("documentos - nulos por coluna:")
    print(metadados.isnull().sum().to_string())
    print("chunks - nulos por coluna:")
    print(chunks.isnull().sum().to_string())

    # 3) Duplicidade
    print("\nDUPLICIDADE:")
    dup_docs = metadados.duplicated(subset=["doc_id"]).sum()
    dup_chunks = chunks.duplicated(subset=["doc_id", "secao", "texto", "status"]).sum()
    print(f"documentos duplicados (doc_id): {dup_docs}")
    print(f"chunks duplicados (doc_id, secao, texto, status): {dup_chunks}")

    # 4) Schema (colunas e tipos)
    print("\nSCHEMA:")
    print("documentos:")
    print(metadados.dtypes.to_string())
    print("chunks:")
    print(chunks.dtypes.to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["local", "s3"], default="local")
    ap.add_argument("--input", default=".", help="diretorio local com metadados.csv e corpus/ (source=local)")
    ap.add_argument("--output", default="./out_trusted", help="diretorio local de saida (source=local)")
    ap.add_argument("--bucket", default=os.environ.get("BUCKET_NAME", ""))
    ap.add_argument("--raw-prefix", default=os.environ.get("RAW_PREFIX", "raw/"))
    args = ap.parse_args()

    raw_prefix = args.raw_prefix if args.raw_prefix.endswith("/") else args.raw_prefix + "/"
    metadados, docs = load_inputs(args.source, Path(args.input), args.bucket, raw_prefix)
    chunks = build_chunks(docs)

    reconciliar(metadados, chunks)
    verificar_qualidade(metadados, chunks)

    out = Path(args.output)
    doc_path, chunk_path = write_local(metadados, chunks, out)
    print(f"parquet documentos: {doc_path}")
    print(f"parquet chunks (particionado por status): {chunk_path}")


if __name__ == "__main__":
    main()
