import base64
import hashlib
import json
from typing import Any, Dict, Optional
from fastapi import HTTPException

def compute_filter_hash(filters: Dict[str, Any]) -> str:
    # Filter out None and empty strings for canonical representation
    clean = {k: v for k, v in filters.items() if v is not None and v != ""}
    serialized = json.dumps(clean, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]

def encode_cursor(sort_field: str, sort_value: Any, last_doc_id: str, filters: Dict[str, Any]) -> str:
    fh = compute_filter_hash(filters)
    payload = {
        "sf": sort_field,
        "sv": sort_value,
        "id": last_doc_id,
        "fh": fh,
    }
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")

def decode_cursor(
    cursor_str: str,
    current_filters: Dict[str, Any],
    expected_sort_field: str,
) -> Dict[str, Any]:
    try:
        if len(cursor_str) > 4096:
            raise ValueError("cursor too long")
        raw = base64.urlsafe_b64decode(cursor_str.encode("utf-8"))
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed cursor pagination token.")

    if (
        not isinstance(data, dict)
        or data.get("sf") != expected_sort_field
        or not isinstance(data.get("id"), str)
        or not data.get("id")
        or "/" in data.get("id", "")
        or "sv" not in data
    ):
        raise HTTPException(status_code=400, detail="Invalid cursor pagination token.")

    sort_value = data["sv"]
    if expected_sort_field == "generation":
        if not isinstance(sort_value, int) or isinstance(sort_value, bool):
            raise HTTPException(status_code=400, detail="Invalid cursor pagination token.")
    elif not isinstance(sort_value, str) or not sort_value:
        raise HTTPException(status_code=400, detail="Invalid cursor pagination token.")

    expected_fh = compute_filter_hash(current_filters)
    if data.get("fh") != expected_fh:
        raise HTTPException(
            status_code=400,
            detail="Cursor pagination token does not match the active filter criteria."
        )

    return data


def apply_cursor(query, cursor_data: Dict[str, Any]):
    """Apply a Firestore cursor using the query's sort value and document ID."""
    return query.start_after({
        cursor_data["sf"]: cursor_data["sv"],
        "__name__": cursor_data["id"],
    })

def get_query_count(query) -> int:
    """
    Retrieves an exact total with Firestore's aggregation API.
    Never downloads all matching documents as a fallback.
    """
    try:
        agg = query.count().get()
        if not agg:
            return 0
        row = agg[0]
        if isinstance(row, list):
            if not row:
                return 0
            row = row[0]
        return int(getattr(row, "value"))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="The total count is temporarily unavailable. Please retry.",
        ) from exc
