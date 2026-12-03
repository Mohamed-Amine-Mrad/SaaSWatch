import os

from elasticsearch import Elasticsearch


INDEXES = {
    "csv": "saaswatch-csv-logs",
    "json": "saaswatch-json-logs",
    "all": "saaswatch-*-logs"
}


def get_elasticsearch():
    return Elasticsearch(
        os.getenv("ELASTICSEARCH_URL", "http://elasticsearch:9200"),
        request_timeout=10
    )


def search_logs(
    source="all",
    page=1,
    per_page=20,
    level=None,
    service=None,
    event_type=None,
    environment=None,
    q=None,
    start=None,
    end=None
):
    es = get_elasticsearch()

    filters = []

    for field, value in [
        ("level", level),
        ("service", service),
        ("event_type", event_type),
        ("environment", environment)
    ]:
        if value:
            filters.append({"match": {field: value}})

    if start or end:
        date_range = {}
        if start:
            date_range["gte"] = start
        if end:
            date_range["lte"] = end

        filters.append({
            "range": {
                "@timestamp": date_range
            }
        })

    query = {
        "bool": {
            "filter": filters,
            "must": [
                {
                    "multi_match": {
                        "query": q,
                        "fields": [
                            "message",
                            "service",
                            "level",
                            "event_type",
                            "endpoint",
                            "user_id",
                            "host",
                            "request_id"
                        ]
                    }
                }
            ] if q else []
        }
    }

    result = es.search(
        index=INDEXES[source],
        query=query,
        from_=(page - 1) * per_page,
        size=per_page,
        sort=[{"@timestamp": {"order": "desc"}}],
        source_excludes=["event.original"]
    )

    hits = result["hits"]

    return {
        "total": hits["total"]["value"],
        "page": page,
        "per_page": per_page,
        "total_pages": (
            hits["total"]["value"] + per_page - 1
        ) // per_page,
        "logs": [
            {
                "id": hit["_id"],
                "index": hit["_index"],
                **hit["_source"]
            }
            for hit in hits["hits"]
        ]
    }
