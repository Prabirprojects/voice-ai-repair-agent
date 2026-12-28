"""LangSmith tracing helpers and local trace artifact exporter.

When LANGSMITH_TRACING=true and LANGSMITH_API_KEY is set in `.env`, LangGraph and
LangChain runs are traced directly to LangSmith Cloud automatically. Regardless of
API key availability, this module also exports clean LangSmith-schema JSON trace
snapshots (`traces/success_trace.json` and `traces/failed_trace.json`) so every run
can be inspected and shared offline.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import LANGSMITH_API_KEY, LANGSMITH_PROJECT, LANGSMITH_TRACING, TRACES_DIR


def configure_langsmith_env() -> bool:
    """Configure LangSmith environment variables if API key is provided."""
    if LANGSMITH_TRACING and LANGSMITH_API_KEY:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGSMITH_API_KEY"] = LANGSMITH_API_KEY
        os.environ["LANGSMITH_PROJECT"] = LANGSMITH_PROJECT
        endpoint = os.getenv("LANGSMITH_ENDPOINT", "").strip()
        if endpoint:
            os.environ["LANGSMITH_ENDPOINT"] = endpoint
            os.environ["LANGCHAIN_ENDPOINT"] = endpoint
        workspace_id = os.getenv("LANGSMITH_WORKSPACE_ID", "").strip()
        if workspace_id:
            os.environ["LANGSMITH_WORKSPACE_ID"] = workspace_id
        return True
    return False


def build_trace_record(
    name: str,
    run_type: str,
    inputs: Dict[str, Any],
    outputs: Optional[Dict[str, Any]],
    child_runs: List[Dict[str, Any]],
    error: Optional[str] = None,
    status: str = "success",
    duration_ms: float = 0.0,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "trace_id": str(uuid.uuid4()),
        "project": LANGSMITH_PROJECT,
        "name": name,
        "run_type": run_type,
        "status": status,
        "error": error,
        "timestamp": now,
        "latency_ms": round(duration_ms, 2),
        "inputs": inputs,
        "outputs": outputs,
        "child_runs": child_runs,
    }


def save_trace_json(trace: Dict[str, Any], filename: str) -> Path:
    path = TRACES_DIR / filename
    path.write_text(json.dumps(trace, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
