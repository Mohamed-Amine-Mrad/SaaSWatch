from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, current_app
from pymongo.errors import PyMongoError

from app.services.search_history_service import (
    save_search_history,
    get_search_history
)

from app.services.logs_service import search_logs

from app.services.cache_service import (
    generate_cache_key,
    get_cached_result,
    cache_result
)

logs_bp = Blueprint("logs", __name__)


@logs_bp.route("/api/v1/logs", methods=["GET"])
def get_logs():
    """
    Search and filter SaaSWatch logs.
    ---
    description: >
      Search Elasticsearch logs using text, severity, service,
      event type, environment and date filters.
      Results are sorted by timestamp in descending order.
      Maximum 50 results per page.
      Repeated queries are cached in Redis for 60 seconds by default.
      Accepted uploads trigger cache invalidation.
      If Redis is unavailable, searches fall back to Elasticsearch.
      Search history is recorded for both cache hits and misses.

    tags:
      - Logs
    parameters:
      - name: source
        in: query
        type: string
        enum: [all, csv, json]
        default: all
      - name: page
        in: query
        type: integer
        default: 1
      - name: per_page
        in: query
        type: integer
        default: 20
        minimum: 1
        maximum: 50
      - name: level
        in: query
        type: string
      - name: service
        in: query
        type: string
      - name: event_type
        in: query
        type: string
      - name: environment
        in: query
        type: string
      - name: q
        in: query
        type: string
      - name: start
        in: query
        type: string
        description: ISO 8601 start date
      - name: end
        in: query
        type: string
        description: ISO 8601 end date
    responses:
      200:
        description: Logs retrieved successfully.
        headers:
          X-Cache:
            type: string
            enum: [HIT, MISS]
            description: >
              HIT indicates a cached response.
              MISS indicates a query executed against Elasticsearch.

      400:
        description: Invalid query parameters.
      503:
        description: Elasticsearch unavailable.
    """
    source = request.args.get("source", "all")

    if source not in ("all", "csv", "json"):
        return jsonify({"error": "Invalid source"}), 400

    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 20))

        if page < 1 or not 1 <= per_page <= 50:
            raise ValueError()

        start = request.args.get("start")
        end = request.args.get("end")

        for date_value in (start, end):
            if date_value:
                datetime.fromisoformat(
                    date_value.replace("Z", "+00:00")
                )

        if start and end:
            start_date = datetime.fromisoformat(
                start.replace("Z", "+00:00")
            )
            end_date = datetime.fromisoformat(
                end.replace("Z", "+00:00")
            )

            if start_date > end_date:
                return jsonify({
                    "error": "Start date must precede end date"
                }), 400

        search_params = {
            "source": source,
            "page": page,
            "per_page": per_page,
            "level": request.args.get("level"),
            "service": request.args.get("service"),
            "event_type": request.args.get("event_type"),
            "environment": request.args.get("environment"),
            "q": request.args.get("q"),
            "start": start,
            "end": end
        }

        cache_key = generate_cache_key(search_params)
        result = get_cached_result(cache_key)

        if result is None:
            result = search_logs(**search_params)
            cache_result(cache_key, result)
            cache_status = "MISS"
        else:
            cache_status = "HIT"

        try:
            save_search_history({
                **search_params,
                "total_results": result["total"]
            })
        except PyMongoError as exc:
            current_app.logger.warning(
                "Search history could not be saved: %s", exc
            )

        return jsonify({
            "status": "success",
            **result
        }), 200, {"X-Cache": cache_status}

    except ValueError:
        return jsonify({
            "error": "Invalid pagination or date parameters"
        }), 400

    except Exception:
        return jsonify({
            "error": "Elasticsearch is unavailable"
        }), 503


@logs_bp.route("/api/v1/search-history", methods=["GET"])
def search_history():
    """
    Retrieve SaaSWatch search history from MongoDB.
    ---
    tags:
      - Search History
    parameters:
      - name: page
        in: query
        type: integer
        default: 1
      - name: per_page
        in: query
        type: integer
        default: 20
        minimum: 1
        maximum: 100
    responses:
      200:
        description: Search history retrieved successfully.
      400:
        description: Invalid pagination parameters.
      503:
        description: MongoDB unavailable.
    """
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 20))

        if page < 1 or not 1 <= per_page <= 100:
            raise ValueError()

        result = get_search_history(
            page=page,
            per_page=per_page
        )

        return jsonify({
            "status": "success",
            **result
        }), 200

    except ValueError:
        return jsonify({
            "error": "Invalid pagination parameters"
        }), 400

    except PyMongoError:
        return jsonify({
            "error": "MongoDB is unavailable"
        }), 503
