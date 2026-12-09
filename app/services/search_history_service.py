import os

from datetime import datetime, timezone
from pymongo import MongoClient


def get_search_history_collection():
    client = MongoClient(
        os.getenv("MONGODB_URL", "mongodb://mongodb:27017"),
        serverSelectionTimeoutMS=3000
    )

    collection = client[
        os.getenv("MONGODB_DATABASE", "saaswatch")
    ]["search_history"]

    return client, collection


def save_search_history(search_data):
    client, collection = get_search_history_collection()

    try:
        document = {
            **search_data,
            "created_at": datetime.now(timezone.utc)
        }

        collection.insert_one(document)

    finally:
        client.close()


def get_search_history(page=1, per_page=20):
    client, collection = get_search_history_collection()

    try:
        total = collection.count_documents({})

        documents = list(
            collection.find({}, {"_id": 0})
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
            "total_pages": (
                total + per_page - 1
            ) // per_page,
            "searches": documents
        }

    finally:
        client.close()
