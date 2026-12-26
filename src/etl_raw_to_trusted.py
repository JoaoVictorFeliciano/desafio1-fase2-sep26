import argparse
import io
import json
import logging
import os
import tempfile
import boto3
import pandas as pd
from pathlib import Path

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# ETL raw to trusted
# documentos: a partir de metadados.csv (7 colunas)
# chunks: 1 linha por secao (##) dos .md do corpus: status vem de metadados.csv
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
    
    for folder in (doc_path, chunk_path):
        if folder.exists():
            for antigo in folder.rglob("*.parquet"):
                antigo.unlink()
    
    doc_path.mkdir(parents=True, exist_ok=True)
    metadados.to_parquet(doc_path / "documentos.parquet", index=False, engine="pyarrow", compression="snappy")
    chunks.to_parquet(chunk_path, index=False, engine="pyarrow", compression="snappy", partition_cols=["status"])
    
    return doc_path, chunk_path


def _upload_dir_to_s3(local_dir: Path, bucket: str, prefix: str):

    s3 = boto3.client("s3")
    prefix = prefix.strip("/")
    enviados = []

    for arquivo in sorted(local_dir.rglob("*.parquet")):
        rel = arquivo.relative_to(local_dir).as_posix()
        key = f"{prefix}/{rel}" if prefix else rel
        s3.upload_file(str(arquivo), bucket, key)
        enviados.append(f"s3://{bucket}/{key}")

    return enviados


def _limpar_prefixo_s3(bucket: str, prefix: str):

    s3 = boto3.client("s3")
    prefix = prefix.strip("/") + "/"
    paginator = s3.get_paginator("list_objects_v2")
    
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objetos = [{"Key": obj["Key"]} for obj in page.get("Contents", []) if obj["Key"].endswith(".parquet")]
        if objetos:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objetos, "Quiet": True})


def write_s3(metadados: pd.DataFrame, chunks: pd.DataFrame, bucket: str, trusted_prefix: str = "trusted/"):
    
    trusted_prefix = trusted_prefix.strip("/")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        write_local(metadados, chunks, out)
        _limpar_prefixo_s3(bucket, f"{trusted_prefix}/documentos")
        _limpar_prefixo_s3(bucket, f"{trusted_prefix}/chunks")
        doc_keys = _upload_dir_to_s3(out / "documentos", bucket, f"{trusted_prefix}/documentos")
        chunk_keys = _upload_dir_to_s3(out / "chunks", bucket, f"{trusted_prefix}/chunks")

    return doc_keys, chunk_keys


def handler(event, context):
    
    bucket = os.environ.get("BUCKET_NAME", "")
    raw_prefix = os.environ.get("RAW_PREFIX", "raw/")
    trusted_prefix = os.environ.get("TRUSTED_PREFIX", "trusted/")
    
    if raw_prefix and not raw_prefix.endswith("/"):
        raw_prefix += "/"


    logger.info("etl_inicio bucket=%s raw_prefix=%s trusted_prefix=%s", bucket, raw_prefix, trusted_prefix)

    metadados, docs = load_inputs("s3", input_dir=None, bucket=bucket, raw_prefix=raw_prefix)
    chunks = build_chunks(docs)
    doc_keys, chunk_keys = write_s3(metadados, chunks, bucket, trusted_prefix)

    resumo = {
        "status": "ok",
        "documentos": len(metadados),
        "chunks": len(chunks),
        "chunks_vigente": int((chunks["status"] == "vigente").sum()),
        "chunks_revogada": int((chunks["status"] == "revogada").sum()),
        "documentos_s3": doc_keys,
        "chunks_s3": chunk_keys,
    }
    
    logger.info("etl_fim %s", json.dumps(resumo, ensure_ascii=False))

    return {"statusCode": 200, "body": json.dumps(resumo, ensure_ascii=False)}


def main():

    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["local", "s3"], default="local")
    ap.add_argument("--input", default=".", help="diretorio local com metadados.csv e corpus/ (source=local)")
    ap.add_argument("--output", default="./out_trusted", help="diretorio local de saida (source=local)")
    ap.add_argument("--bucket", default=os.environ.get("BUCKET_NAME", ""))
    ap.add_argument("--raw-prefix", default=os.environ.get("RAW_PREFIX", "raw/"))
    ap.add_argument("--trusted-prefix", default=os.environ.get("TRUSTED_PREFIX", "trusted/"))
    args = ap.parse_args()

    raw_prefix = args.raw_prefix if args.raw_prefix.endswith("/") else args.raw_prefix + "/"
    metadados, docs = load_inputs(args.source, Path(args.input), args.bucket, raw_prefix)
    chunks = build_chunks(docs)

    if args.source == "s3":
        if not args.bucket:
            raise ValueError("Defina --bucket (ou BUCKET_NAME) para gravar em trusted/ no S3.")
        doc_keys, chunk_keys = write_s3(metadados, chunks, args.bucket, args.trusted_prefix)
        print("parquet documentos (S3):")
        for k in doc_keys:
            print(f" - {k}")
        print("parquet chunks particionado por status (S3):")
        for k in chunk_keys:
            print(f" - {k}")
    else:
        out = Path(args.output)
        doc_path, chunk_path = write_local(metadados, chunks, out)
        print(f"parquet documentos: {doc_path}")
        print(f"parquet chunks (particionado por status): {chunk_path}")


if __name__ == "__main__":
    main()
