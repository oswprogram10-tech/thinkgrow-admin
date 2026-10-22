import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import HTTPException
from api.firebase_init import get_firestore_client

COLLECTION_NAME = "adminOperationRequests"

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def compute_payload_fingerprint(data: Any) -> str:
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

def check_and_reserve_operation(
    transaction,
    admin_uid: str,
    operation: str,
    request_id: Optional[str],
    payload_data: Any,
    db = None,
) -> Optional[str]:
    """
    Checks if an operation request ID was already processed inside a transaction.
    Returns existing result_id if already completed with identical payload fingerprint.
    Raises 409 Conflict if payload fingerprint differs.
    Returns None if request_id has not been processed yet.
    """
    if not request_id:
        return None

    if db is None:
        db = get_firestore_client()

    op_id = f"{operation}_{request_id}"
    doc_ref = db.collection(COLLECTION_NAME).document(op_id)
    snapshot = doc_ref.get(transaction=transaction)

    fingerprint = compute_payload_fingerprint(payload_data)

    if snapshot.exists:
        data = snapshot.to_dict()
        if data.get("fingerprint") != fingerprint:
            raise HTTPException(
                status_code=409,
                detail=f"Operation request_id '{request_id}' was previously submitted with different payload parameters."
            )
        return data.get("result_id")

    return None

def complete_operation_in_transaction(
    transaction,
    admin_uid: str,
    operation: str,
    request_id: Optional[str],
    payload_data: Any,
    result_id: str,
    status: str = "completed",
    db = None,
) -> None:
    if not request_id:
        return

    if db is None:
        db = get_firestore_client()

    op_id = f"{operation}_{request_id}"
    doc_ref = db.collection(COLLECTION_NAME).document(op_id)
    fingerprint = compute_payload_fingerprint(payload_data)
    now = _now_iso()

    record = {
        "schema_version": 1,
        "request_id": request_id,
        "admin_uid": admin_uid,
        "operation": operation,
        "fingerprint": fingerprint,
        "result_id": result_id,
        "status": status,
        "created_at": now,
        "updated_at": now,
    }

    transaction.set(doc_ref, record)
