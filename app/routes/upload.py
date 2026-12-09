from flask import Blueprint, jsonify, request
from pymongo.errors import PyMongoError

from app.services.upload_service import process_upload, get_upload_history

upload_bp = Blueprint("upload", __name__)


@upload_bp.route("/api/v1/upload", methods=["POST"])
def upload_file():
    """
    Upload CSV, JSON or JSONL log files.
    ---
    tags:
      - Upload
    consumes:
      - multipart/form-data
    parameters:
      - name: file
        in: formData
        type: file
        required: true
        description: CSV, JSON or JSONL file (maximum 5 MB).
    responses:
      200:
        description: Upload processed successfully.
      400:
        description: Invalid file or format.
      500:
        description: Upload processing failed.
      503:
        description: MongoDB unavailable. Records may already have been ingested.
    """
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    uploaded_file = request.files["file"]

    if not uploaded_file.filename:
        return jsonify({"error": "Empty filename"}), 400

    filename = uploaded_file.filename
    extension = filename.rsplit(".", 1)[-1].lower()

    if extension not in ("csv", "json", "jsonl"):
        return jsonify({"error": "Unsupported file format"}), 400

    content = uploaded_file.read()

    if not content:
        return jsonify({"error": "Empty file"}), 400

    try:
        result = process_upload(filename, content, extension)
        return jsonify({
            "status": "success",
            "upload": result
        }), 200

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except PyMongoError:
        return jsonify({
            "error": "MongoDB is unavailable",
            "warning": "Records may already have been ingested. Verify before retrying."
        }), 503

    except Exception:
        return jsonify({
            "error": "Upload processing failed"
        }), 500



@upload_bp.route("/api/v1/uploads", methods=["GET"])
def upload_history():
    """
    Retrieve upload history.
    ---
    tags:
      - Upload
    parameters:
      - name: page
        in: query
        type: integer
        default: 1
      - name: per_page
        in: query
        type: integer
        default: 20
    responses:
      200:
        description: Upload history retrieved.
      400:
        description: Invalid pagination.
      503:
        description: MongoDB unavailable.
    """
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 20))

        if page < 1 or not 1 <= per_page <= 100:
            raise ValueError()

        return jsonify({
            "status": "success",
            **get_upload_history(page, per_page)
        }), 200

    except ValueError:
        return jsonify({"error": "Invalid pagination parameters"}), 400

    except PyMongoError:
        return jsonify({
            "error": "MongoDB is unavailable"
        }), 503
