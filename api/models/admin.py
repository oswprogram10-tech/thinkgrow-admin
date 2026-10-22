from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class AdminProfile(BaseModel):
    uid: str
    email: str
    permissions: List[str]

class SessionCreateRequest(BaseModel):
    id_token: str = Field(..., min_length=10, description="Firebase Auth ID Token")

class SessionResponse(BaseModel):
    admin: AdminProfile
    csrf_token: str

class LogoutResponse(BaseModel):
    success: bool = True

class AdminUserRecord(BaseModel):
    schema_version: int = 1
    uid: str
    email: str
    active: bool
    permissions: List[str]
    revision: int = 1
    created_at: str
    updated_at: str

class AdminSessionRecord(BaseModel):
    schema_version: int = 1
    session_hash: str
    uid: str
    purpose: str = "admin"
    csrf_hash: str
    auth_time: int
    expires_at: str
    revoked: bool = False
    created_at: str
    last_seen_at: str
