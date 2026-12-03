from flask import Blueprint, jsonify

from app.services.analytics_service import get_analytics

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/api/v1/analytics/summary", methods=["GET"])
def analytics_summary():
    """
    Retrieve SaaSWatch log analytics and performance KPIs.
    ---
    tags:
      - Analytics
    responses:
      200:
        description: Analytics retrieved successfully.
      503:
        description: Analytics service unavailable.
    """
    try:
        return jsonify({
            "status": "success",
            "analytics": get_analytics()
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve analytics"
        }), 503
