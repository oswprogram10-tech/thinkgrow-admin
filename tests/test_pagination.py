import pytest
from fastapi import HTTPException
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore

from api.repositories.audit import list_audit_events
from api.repositories.invites import list_invites_for_school
from api.repositories.join_requests import list_join_requests
from api.repositories.pagination import apply_cursor, decode_cursor, encode_cursor, get_query_count
from api.repositories.schools import list_schools
from tests.mock_firestore import MockFirestoreClient
from unittest.mock import patch
import importlib


@pytest.mark.parametrize(
    ("sort_field", "sort_value", "direction"),
    [
        ("created_at", "2026-10-22T10:00:00+00:00", "DESCENDING"),
        ("name_key", "학교", "ASCENDING"),
        ("generation", 3, "DESCENDING"),
        ("timestamp", "2026-10-22T10:00:00+00:00", "DESCENDING"),
    ],
)
def test_cursor_serializes_as_valid_firestore_order_values(sort_field, sort_value, direction):
    client = firestore.Client(
        project="demo-thinkgrow-admin",
        credentials=AnonymousCredentials(),
    )
    filters = {"school_id": "sch_test"}
    token = encode_cursor(sort_field, sort_value, "doc-id-long", filters)
    cursor_data = decode_cursor(token, filters, sort_field)

    query = (
        client.collection("cursorTest")
        .order_by(sort_field, direction=direction)
        .order_by("__name__", direction=direction)
    )
    query = apply_cursor(query, cursor_data)

    # Query serialization performs Firestore SDK cursor validation without any network call.
    proto = query._to_protobuf()
    assert len(proto.start_at.values) == 2


def test_cursor_rejects_wrong_sort_field_and_filter_set():
    filters = {"status": "active"}
    token = encode_cursor("created_at", "2026-10-22T10:00:00+00:00", "doc_1", filters)

    with pytest.raises(HTTPException) as wrong_sort:
        decode_cursor(token, filters, "name_key")
    assert wrong_sort.value.status_code == 400

    with pytest.raises(HTTPException) as wrong_filter:
        decode_cursor(token, {"status": "archived"}, "created_at")
    assert wrong_filter.value.status_code == 400

    unsafe_token = encode_cursor("created_at", "2026-10-22T10:00:00+00:00", "nested/doc", filters)
    with pytest.raises(HTTPException) as unsafe_id:
        decode_cursor(unsafe_token, filters, "created_at")
    assert unsafe_id.value.status_code == 400


def _collect_all(fetch, db, kwargs, expected_count):
    items = []
    cursor = None
    for _ in range(10):
        result = fetch(**kwargs, page_size=2, cursor=cursor, db=db)
        page_items = result[0]
        next_cursor = result[-2]
        has_more = result[-1]
        items.extend(page_items)
        if not has_more:
            break
        assert next_cursor
        cursor = next_cursor
    assert len(items) == expected_count
    return items


def test_all_repository_lists_walk_cursor_pages_without_duplicates():
    db = MockFirestoreClient()
    shared_timestamp = "2026-10-22T10:00:00+00:00"

    for index in range(5):
        suffix = f"{index:02d}"
        db.collection("schools").document(f"sch_{suffix}").set({
            "school_id": f"sch_{suffix}",
            "name": f"학교 {suffix}",
            "name_key": f"학교{suffix}",
            "status": "active",
            "created_at": shared_timestamp,
        })
        db.collection("schoolInvites").document(f"inv_{suffix}").set({
            "invite_id": f"inv_{suffix}",
            "school_id": "school_page",
            "generation": 1,
            "status": "active",
        })
        db.collection("teacherJoinRequests").document(f"req_{suffix}").set({
            "request_id": f"req_{suffix}",
            "school_id": "school_page",
            "status": "pending",
            "created_at": shared_timestamp,
        })
        db.collection("adminAuditLogs").document(f"aud_{suffix}").set({
            "event_id": f"aud_{suffix}",
            "timestamp": shared_timestamp,
        })

    schools = _collect_all(list_schools, db, {}, 5)
    invites = _collect_all(list_invites_for_school, db, {"school_id": "school_page"}, 5)
    requests = _collect_all(list_join_requests, db, {"school_id": "school_page"}, 5)
    events = _collect_all(list_audit_events, db, {}, 5)

    for rows, id_field in (
        (schools, "school_id"),
        (invites, "invite_id"),
        (requests, "request_id"),
        (events, "event_id"),
    ):
        ids = [row[id_field] for row in rows]
        assert len(ids) == len(set(ids))
        assert ids == sorted(ids, reverse=True)


@pytest.mark.parametrize("module_name,fetch_name,kwargs", [
    ("schools", "list_schools", {}),
    ("schools", "list_schools", {"status": "active"}),
    ("schools", "list_schools", {"query": "학교"}),
    ("schools", "list_schools", {"status": "active", "query": "학교"}),
    ("invites", "list_invites_for_school", {"school_id": "synthetic"}),
    ("join_requests", "list_join_requests", {}),
    ("join_requests", "list_join_requests", {"school_id": "synthetic", "status": "pending"}),
    ("audit", "list_audit_events", {}),
    ("audit", "list_audit_events", {"action": "schools.create"}),
])
def test_repository_query_matches_firestore_index_document_id_direction(module_name, fetch_name, kwargs):
    """Serialize real SDK queries: mixed DESC/ASC requires an unplanned composite index."""
    module = importlib.import_module("api.repositories." + module_name)
    db = firestore.Client(project="demo-thinkgrow-admin", credentials=AnonymousCredentials())
    captured = []

    class StopBeforeNetwork(Exception):
        pass

    def capture(query):
        captured.append(query._to_protobuf())
        raise StopBeforeNetwork()

    with patch.object(module, "get_query_count", side_effect=capture), pytest.raises(StopBeforeNetwork):
        getattr(module, fetch_name)(db=db, **kwargs)
    orders = captured[0].order_by
    assert orders[-1].field.field_path == "__name__"
    assert orders[-1].direction == orders[-2].direction


def test_count_failure_never_falls_back_to_full_document_download():
    class FailingCount:
        def get(self):
            raise RuntimeError("aggregation unavailable")

    class Query:
        full_get_called = False

        def count(self):
            return FailingCount()

        def get(self):
            self.full_get_called = True
            raise AssertionError("unbounded fallback must not execute")

    query = Query()
    with pytest.raises(HTTPException) as error:
        get_query_count(query)

    assert error.value.status_code == 503
    assert query.full_get_called is False
