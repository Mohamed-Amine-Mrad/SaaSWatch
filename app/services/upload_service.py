import csv
import io
import json
import os
import uuid

from datetime import datetime, timezone

import requests
from pymongo import MongoClient

from app.services.cache_service import invalidate_search_cache


MAX_FILE_SIZE = 5 * 1024 * 1024

CSV_COLUMNS = [
    "timestamp", "level", "service", "environment",
    "host", "source_ip", "method", "endpoint",
    "status_code", "response_time_ms", "message",
    "user_id", "request_id", "event_type",
    "database_operation", "database_name",
    "cpu_usage_percent", "memory_usage_mb",
    "business_action", "business_value", "sql_query",
    "query_duration_ms", "session_id", "session_event",
    "feature_name"
]


def get_mongodb_collection():
    client = MongoClient(
        os.getenv("MONGODB_URL", "mongodb://mongodb:27017"),
        serverSelectionTimeoutMS=3000
    )
    return client, client[
        os.getenv("MONGODB_DATABASE", "saaswatch")
    ]["upload_history"]


def parse_file(content, extension):
    text = content.decode("utf-8-sig")

    if extension == "csv":
        reader = csv.DictReader(io.StringIO(text))

        if not reader.fieldnames:
            raise ValueError("CSV header is missing")

        missing = set(CSV_COLUMNS) - set(reader.fieldnames)
        if missing:
            raise ValueError(
                f"Missing CSV columns: {', '.join(sorted(missing))}"
            )

        return list(reader)

    if extension == "json":
        data = json.loads(text)

        if isinstance(data, dict):
            return [data]

        if isinstance(data, list):
            return data

        raise ValueError("JSON must contain an object or an array")

    if extension == "jsonl":
        records = []

        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                records.append({
                    "_invalid_record": True,
                    "_line": line_number
                })

        return records

    raise ValueError("Unsupported file format")


def validate_record(record):
    if not isinstance(record, dict):
        return False, "Record must be a JSON object"

    if record.get("_invalid_record"):
        return False, "Invalid JSON record"

    if not record.get("timestamp"):
        return False, "Missing timestamp"

    try:
        datetime.fromisoformat(
            str(record["timestamp"]).replace("Z", "+00:00")
        )
    except ValueError:
        return False, "Invalid timestamp"

    return True, None


def process_upload(filename, content, extension):
    if len(content) > MAX_FILE_SIZE:
        raise ValueError("File exceeds the 5 MB limit")

    upload_id = str(uuid.uuid4())

    records = parse_file(content, extension)

    if not records:
        raise ValueError("The uploaded file contains no records")

    logstash_url = os.getenv(
        "LOGSTASH_UPLOAD_URL",
        "http://logstash:8081"
    )

    accepted = 0
    rejected = 0
    errors = []

    for index, record in enumerate(records, 1):
        valid, error = validate_record(record)

        if not valid:
            rejected += 1
            errors.append({
                "record": index,
                "error": error
            })
            continue

        event = {
            **record,
            "ingestion_source": extension
        }

        if isinstance(event.get("host"), str):
            event["source_host"] = event.pop("host")

        try:
            response = requests.post(
                logstash_url,
                json=event,
                timeout=5
            )
            response.raise_for_status()
            accepted += 1

        except requests.RequestException:
            rejected += 1
            errors.append({
                "record": index,
                "error": "Logstash ingestion failed"
            })

    if accepted > 0:
        invalidate_search_cache()

    size_bytes = len(content)

    if accepted == len(records):
        status = "accepted"
    elif accepted == 0:
        status = "rejected"
    else:
        status = "partial"

    client, collection = get_mongodb_collection()

    try:
        collection.insert_one({
            "upload_id": upload_id,
            "filename": filename,
            "format": extension,
            "size_bytes": size_bytes,
            "status": status,
            "total_records": len(records),
            "accepted_records": accepted,
            "rejected_records": rejected,
            "errors": errors[:100],
            "created_at": datetime.now(timezone.utc)
        })
    finally:
        client.close()

    return {
        "upload_id": upload_id,
        "filename": filename,
        "format": extension,
        "size_bytes": size_bytes,
        "status": status,
        "total_records": len(records),
        "accepted_records": accepted,
        "rejected_records": rejected,
        "errors": errors[:100]
    }


def get_upload_history(page=1, per_page=20):
    client, collection = get_mongodb_collection()

    try:
        total = collection.count_documents({})

        documents = list(
            collection.find(
                {},
                {"_id": 0}
            )
            .sort("created_at", -1)
            .skip((page - 1) * per_page)
            .limit(per_page)
        )

        for document in documents:
            if document.get("created_at"):
                document["created_at"] = (
                    document["created_at"].replace(
                        tzinfo=timezone.utc
                    ).isoformat()
                )

        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": (total + per_page - 1) // per_page,
            "uploads": documents
        }
    finally:
        client.close()
