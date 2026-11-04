"""
In-memory Firestore mock for unit tests, matching Google Cloud Firestore API subset.
"""
from typing import Any, Dict, List, Optional, Tuple, Callable

class MockDocumentSnapshot:
    def __init__(self, doc_id: str, data: Optional[Dict[str, Any]], ref: Optional["MockDocumentReference"] = None):
        self.id = doc_id
        self._data = data.copy() if data is not None else None
        self.exists = data is not None
        self.reference = ref

    def to_dict(self) -> Optional[Dict[str, Any]]:
        return self._data.copy() if self._data is not None else None


class MockDocumentReference:
    def __init__(self, doc_id: str, collection: "MockCollectionReference"):
        self.id = doc_id
        self.collection = collection

    def get(self, transaction=None) -> MockDocumentSnapshot:
        if self.collection.client:
            self.collection.client.doc_reads += 1
        data = self.collection._docs.get(self.id)
        return MockDocumentSnapshot(self.id, data, self)

    def set(self, data: Dict[str, Any], merge: bool = False) -> None:
        if merge and self.id in self.collection._docs:
            self.collection._docs[self.id].update(data)
        else:
            self.collection._docs[self.id] = data.copy()

    def update(self, data: Dict[str, Any]) -> None:
        if self.id not in self.collection._docs:
            raise KeyError(f"Document {self.id} does not exist.")
        self.collection._docs[self.id].update(data)

    def delete(self) -> None:
        self.collection._docs.pop(self.id, None)


class MockAggregationResult:
    def __init__(self, value: int):
        self.value = value


class MockAggregationQuery:
    def __init__(self, query: "MockQuery"):
        self.query = query

    def get(self):
        matched = 0
        for doc_id, data in self.query.collection._docs.items():
            if self.query._matches(data):
                matched += 1
        return [[MockAggregationResult(matched)]]


class MockQuery:
    def __init__(self, collection: "MockCollectionReference"):
        self.collection = collection
        self._filters: List[Tuple[str, str, Any]] = []
        self._order_by: List[Tuple[str, str]] = []
        self._limit: Optional[int] = None
        self._start_after: Any = None

    def _clone(self) -> "MockQuery":
        q = MockQuery(self.collection)
        q._filters = list(self._filters)
        q._order_by = list(self._order_by)
        q._limit = self._limit
        q._start_after = self._start_after
        return q

    def where(self, field_path: Any = None, op_string: Optional[str] = None, value: Any = None, *, filter: Any = None) -> "MockQuery":
        if filter is not None:
            field_path = getattr(filter, "field_path", None)
            op_string = getattr(filter, "op_string", None)
            value = getattr(filter, "value", None)
        q = self._clone()
        q._filters.append((field_path, op_string, value))
        return q

    def order_by(self, field_path: str, direction: str = "ASCENDING") -> "MockQuery":
        q = self._clone()
        q._order_by.append((field_path, direction.upper()))
        return q

    def limit(self, count: int) -> "MockQuery":
        q = self._clone()
        q._limit = count
        return q

    def start_after(self, snapshot_or_dict_or_id: Any) -> "MockQuery":
        if isinstance(snapshot_or_dict_or_id, str):
            raise TypeError("Firestore start_after requires an ordered cursor mapping or document snapshot")
        if not isinstance(snapshot_or_dict_or_id, (MockDocumentSnapshot, dict)):
            raise TypeError("Unsupported Firestore cursor type")
        q = self._clone()
        q._start_after = snapshot_or_dict_or_id
        return q

    def count(self) -> MockAggregationQuery:
        return MockAggregationQuery(self)

    def _matches(self, data: Dict[str, Any]) -> bool:
        for field, op, val in self._filters:
            doc_val = data.get(field)
            if op == "==":
                if doc_val != val:
                    return False
            elif op == ">=":
                if doc_val is None or doc_val < val:
                    return False
            elif op == "<=":
                if doc_val is None or doc_val > val:
                    return False
            elif op == ">":
                if doc_val is None or doc_val <= val:
                    return False
            elif op == "<":
                if doc_val is None or doc_val >= val:
                    return False
            elif op == "in":
                if doc_val not in val:
                    return False
        return True

    def stream(self, transaction=None):
        results = []
        for doc_id, data in self.collection._docs.items():
            if self._matches(data):
                results.append(MockDocumentSnapshot(doc_id, data, self.collection.document(doc_id)))

        # Sort
        for field, direction in reversed(self._order_by):
            reverse = (direction == "DESCENDING")
            results.sort(
                key=lambda s: s.id if field == "__name__" else (s.to_dict().get(field) or ""),
                reverse=reverse,
            )

        # Handle start_after cursor
        if self._start_after is not None:
            target_id = None
            if isinstance(self._start_after, MockDocumentSnapshot):
                target_id = self._start_after.id
            elif isinstance(self._start_after, dict):
                target_id = (
                    self._start_after.get("__name__")
                    or self._start_after.get("id")
                    or self._start_after.get("doc_id")
                )
                if hasattr(target_id, "id"):
                    target_id = target_id.id
            elif isinstance(self._start_after, str):
                target_id = self._start_after

            start_idx = -1
            for i, snap in enumerate(results):
                if snap.id == target_id:
                    start_idx = i
                    break
            if start_idx != -1:
                results = results[start_idx + 1:]

        if self._limit is not None:
            results = results[:self._limit]

        if self.collection.client:
            self.collection.client.doc_reads += len(results)

        return iter(results)

    def get(self, transaction=None):
        return list(self.stream(transaction=transaction))


class MockCollectionReference(MockQuery):
    def __init__(self, name: str, client: Optional["MockFirestoreClient"] = None):
        super().__init__(self)
        self.name = name
        self.client = client
        self._docs: Dict[str, Dict[str, Any]] = {}

    def document(self, doc_id: str) -> MockDocumentReference:
        return MockDocumentReference(doc_id, self)


class MockTransaction:
    def __init__(self, client: "MockFirestoreClient"):
        self.client = client
        self._staged_writes: List[Callable[[], None]] = []

    def get(self, ref_or_query):
        if hasattr(ref_or_query, "stream"):
            return ref_or_query.stream(transaction=self)
        return ref_or_query.get(transaction=self)

    def set(self, doc_ref: MockDocumentReference, data: Dict[str, Any], merge: bool = False) -> None:
        self._staged_writes.append(lambda: doc_ref.set(data, merge=merge))

    def create(self, doc_ref: MockDocumentReference, data: Dict[str, Any]) -> None:
        def _create() -> None:
            if doc_ref.id in doc_ref.collection._docs:
                raise KeyError(f"Document {doc_ref.id} already exists.")
            doc_ref.set(data)
        self._staged_writes.append(_create)

    def update(self, doc_ref: MockDocumentReference, data: Dict[str, Any]) -> None:
        self._staged_writes.append(lambda: doc_ref.update(data))

    def delete(self, doc_ref: MockDocumentReference) -> None:
        self._staged_writes.append(lambda: doc_ref.delete())

    def commit(self) -> None:
        for write in self._staged_writes:
            write()
        self._staged_writes.clear()


class MockFirestoreClient:
    def __init__(self):
        self.is_mock = True
        self.doc_reads = 0
        self._collections: Dict[str, MockCollectionReference] = {}

    def collection(self, name: str) -> MockCollectionReference:
        if name not in self._collections:
            self._collections[name] = MockCollectionReference(name, client=self)
        return self._collections[name]

    def transaction(self) -> MockTransaction:
        return MockTransaction(self)

    def clear(self):
        self.doc_reads = 0
        self._collections.clear()
