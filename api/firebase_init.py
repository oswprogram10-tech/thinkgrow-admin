import os
from typing import Optional
import firebase_admin
from firebase_admin import credentials, firestore
from google.auth.credentials import AnonymousCredentials
from api.config import settings

_custom_db = None

class EmulatorCredential(credentials.Base):
    """Anonymous credentials for demo Firebase emulators. Never requires GCP ADC."""
    def get_credential(self):
        return AnonymousCredentials()

def set_custom_db(client):
    """Allows test fixtures to inject an in-memory or mock DB client."""
    global _custom_db
    _custom_db = client

def get_custom_db():
    global _custom_db
    return _custom_db

def ensure_firebase_initialized() -> firebase_admin.App:
    """
    Idempotent, explicit initialization boundary for Firebase Admin SDK.
    Guarantees initialization before Auth verification or Firestore queries.
    Uses anonymous credentials for demo emulator to prevent ADC fallback failures.
    """
    # Configure emulator host environment variables
    if settings.auth_emulator_host:
        os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = settings.auth_emulator_host
    if settings.firestore_emulator_host:
        os.environ["FIRESTORE_EMULATOR_HOST"] = settings.firestore_emulator_host

    if firebase_admin._apps:
        return firebase_admin.get_app()

    if settings.firebase_project_id.startswith("demo-"):
        # Demo emulator credentials: completely detached from real GCP ADC
        cred = EmulatorCredential()
        app = firebase_admin.initialize_app(
            cred,
            options={"projectId": settings.firebase_project_id},
        )
    else:
        # Production mode: Application Default Credentials
        cred = credentials.ApplicationDefault()
        app = firebase_admin.initialize_app(
            cred,
            options={"projectId": settings.firebase_project_id},
        )
    return app

def get_firestore_client():
    """Returns Firestore client using anonymous credentials in demo mode without ADC."""
    global _custom_db
    if _custom_db is not None:
        return _custom_db

    app = ensure_firebase_initialized()

    if settings.firebase_project_id.startswith("demo-"):
        # Explicit anonymous client prevents DefaultCredentialsError
        return firestore.Client(
            project=settings.firebase_project_id,
            credentials=AnonymousCredentials(),
            database=None if settings.firestore_database_id == "(default)"
            else settings.firestore_database_id,
        )
    if settings.firestore_database_id == "(default)":
        return firestore.client(app=app)
    return firestore.client(app=app, database_id=settings.firestore_database_id)
