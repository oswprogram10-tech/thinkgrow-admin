from api.firebase_init import get_firestore_client, set_custom_db

def get_firestore_db():
    return get_firestore_client()

def run_in_transaction(db, callback):
    """
    Executes a callback within a Firestore transaction.
    Supports both real Google Cloud Firestore and MockFirestoreClient.
    """
    if getattr(db, "is_mock", False):
        txn = db.transaction()
        res = callback(txn)
        txn.commit()
        return res
    else:
        from google.cloud import firestore
        txn = db.transaction()

        @firestore.transactional
        def _exec(transaction):
            return callback(transaction)

        return _exec(txn)
