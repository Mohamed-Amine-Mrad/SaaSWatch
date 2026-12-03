import os

from elasticsearch import Elasticsearch


def get_analytics():
    es = Elasticsearch(
        os.getenv("ELASTICSEARCH_URL", "http://elasticsearch:9200"),
        request_timeout=10
    )

    result = es.search(
        index="saaswatch-*-logs",
        size=0,
        track_total_hits=True,
        aggs={
            "severity": {
                "terms": {"field": "level.keyword", "size": 10}
            },
            "services": {
                "terms": {"field": "service.keyword", "size": 10}
            },
            "event_types": {
                "terms": {"field": "event_type.keyword", "size": 10}
            },
            "status_codes": {
                "terms": {"field": "status_code.keyword", "size": 10}
            },
            "response_time": {
                "stats": {"field": "response_time_ms"}
            },
            "cpu_usage": {
                "stats": {"field": "cpu_usage_percent"}
            },
            "memory_usage": {
                "stats": {"field": "memory_usage_mb"}
            }
        }
    )

    aggs = result["aggregations"]

    def buckets(name):
        return [
            {"name": item["key"], "count": item["doc_count"]}
            for item in aggs[name]["buckets"]
        ]

    def statistics(name):
        data = aggs[name]
        return {
            "count": data["count"],
            "average": data["avg"],
            "minimum": data["min"],
            "maximum": data["max"]
        }

    return {
        "total_logs": result["hits"]["total"]["value"],
        "severity_distribution": buckets("severity"),
        "service_distribution": buckets("services"),
        "event_type_distribution": buckets("event_types"),
        "status_code_distribution": buckets("status_codes"),
        "performance": {
            "response_time_ms": statistics("response_time"),
            "cpu_usage_percent": statistics("cpu_usage"),
            "memory_usage_mb": statistics("memory_usage")
        }
    }
