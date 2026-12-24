import json
import logging
import os
import urllib.parse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

# Lambda disparada por evento S3 (ObjectCreated) na zona raw/.
# Registra metadados do objeto e garante idempotencia por marcador.

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
CONTROLE_PREFIX = os.environ.get("CONTROLE_PREFIX", "controle/")


def _marker_key(bucket: str, key: str, etag: str) -> str:
    safe_etag = (etag or "noetag").strip('"')
    safe_key = key.replace("/", "__")
    return f"{CONTROLE_PREFIX}{safe_key}__{safe_etag}.json"


def handler(event, context):
    records = event.get("Records", [])
    if not records:
        logger.info("evento_sem_records")
        return {"statusCode": 400, "body": "sem Records"}

    resultados = []
    for record in records:
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        size = record["s3"]["object"].get("size")
        etag = record["s3"]["object"].get("eTag", "")
        event_time = record.get("eventTime")
        processado_em = datetime.now(timezone.utc).isoformat()

        marker_key = _marker_key(bucket, key, etag)

        # Idempotencia: se o marcador ja existe, nao processa de novo.
        try:
            s3.head_object(Bucket=bucket, Key=marker_key)
            logger.info(
                "arquivo_ja_processado bucket=%s key=%s size=%s event_time=%s marker=%s",
                bucket,
                key,
                size,
                event_time,
                marker_key,
            )
            resultados.append({"key": key, "status": "ja_processado"})
            continue
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code")
            
            if code not in ("404", "NoSuchKey", "NotFound", "403", "AccessDenied", "Forbidden"):
                logger.error("erro_ao_verificar_marcador key=%s erro=%s", key, str(e))
                raise

        registro = {
            "bucket": bucket,
            "key": key,
            "size": size,
            "etag": etag,
            "event_time": event_time,
            "processado_em": processado_em,
            "status": "processado",
        }

        # Grava marcador antes/de forma atomica ao registro logico para reprocessamento seguro.
        s3.put_object(
            Bucket=bucket,
            Key=marker_key,
            Body=json.dumps(registro, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json",
        )

        logger.info(
            "arquivo_processado bucket=%s key=%s size=%s event_time=%s processado_em=%s marker=%s",
            bucket,
            key,
            size,
            event_time,
            processado_em,
            marker_key,
        )
        resultados.append({"key": key, "status": "processado"})

    return {"statusCode": 200, "body": json.dumps(resultados, ensure_ascii=False)}
