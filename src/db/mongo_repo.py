"""MongoDB repository with automatic local JSON document-store fallback.

Stores unstructured/nested documents:
- Full call transcripts
- Extracted structured JSON
- Agent decision logs
- RAG interactions and human escalation metadata
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from src.config import MONGO_DB, MONGO_FALLBACK_PATH, MONGO_URI


class MongoRepo:
    """Document store using real MongoDB when reachable, else local JSON file."""

    def __init__(
        self,
        mongo_uri: str = MONGO_URI,
        db_name: str = MONGO_DB,
        fallback_path: Path = MONGO_FALLBACK_PATH,
    ) -> None:
        self.mongo_uri = mongo_uri
        self.db_name = db_name
        self.fallback_path = fallback_path
        self.backend = "json_fallback"
        self._collection = None
        self._client = None

        if mongo_uri:
            try:
                from pymongo import MongoClient

                client = MongoClient(mongo_uri, serverSelectionTimeoutMS=1500)
                client.admin.command("ping")
                self._client = client
                self._collection = client[db_name]["call_logs"]
                self.backend = "mongodb"
            except Exception:
                self._client = None
                self._collection = None

    def reset(self) -> None:
        """Clear call_logs collection for a clean demo run."""
        if self.backend == "mongodb" and self._collection is not None:
            self._collection.delete_many({})
        else:
            self.fallback_path.parent.mkdir(parents=True, exist_ok=True)
            self.fallback_path.write_text("[]", encoding="utf-8")

    def save_call_log(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """Save a call transcript, extracted JSON, and decision log document."""
        record = {
            **doc,
            "timestamp": doc.get("timestamp") or datetime.now(timezone.utc).isoformat(),
        }
        if self.backend == "mongodb" and self._collection is not None:
            inserted = dict(record)
            self._collection.insert_one(inserted)
            inserted.pop("_id", None)
            return inserted

        docs = self.get_all_logs()
        docs.append(record)
        self.fallback_path.write_text(json.dumps(docs, indent=2, ensure_ascii=False), encoding="utf-8")
        return record

    def get_all_logs(self) -> List[Dict[str, Any]]:
        if self.backend == "mongodb" and self._collection is not None:
            return list(self._collection.find({}, {"_id": 0}))
        if not self.fallback_path.exists():
            return []
        try:
            return json.loads(self.fallback_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def find_human_handoffs(self) -> List[Dict[str, Any]]:
        """Equivalent to MongoDB query: db.call_logs.find({ sent_to_human: true })."""
        if self.backend == "mongodb" and self._collection is not None:
            return list(
                self._collection.find({"sent_to_human": True}, {"_id": 0}).sort(
                    [("human_priority", -1), ("timestamp", -1)]
                )
            )
        docs = [d for d in self.get_all_logs() if d.get("sent_to_human") is True]
        docs.sort(key=lambda d: (0 if d.get("human_priority") == "URGENT" else 1, d.get("timestamp", "")))
        return docs

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
