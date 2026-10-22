from api.auth.security import (
    constant_time_compare,
    derive_csrf_token,
    generate_secure_token,
    hash_token,
    is_origin_allowed,
)

def test_hash_token():
    h1 = hash_token("secret-test-token")
    h2 = hash_token("secret-test-token")
    assert h1 == h2
    assert len(h1) == 64
    assert h1 != hash_token("other-token")

def test_generate_secure_token():
    t1 = generate_secure_token(32)
    t2 = generate_secure_token(32)
    assert t1 != t2
    assert len(t1) >= 40

def test_derive_csrf_token():
    # R03: Same session token must deterministically derive identical CSRF token across tabs
    session_token = "session-secret-xyz-1234567890"
    csrf1 = derive_csrf_token(session_token)
    csrf2 = derive_csrf_token(session_token)
    assert csrf1 == csrf2
    assert len(csrf1) == 64

    # Different session tokens derive different CSRF tokens
    other_csrf = derive_csrf_token("different-session-token")
    assert csrf1 != other_csrf

def test_constant_time_compare():
    assert constant_time_compare("abc", "abc") is True
    assert constant_time_compare("abc", "abd") is False

def test_is_origin_allowed():
    allowed = ["http://localhost:5173", "https://admin.thinkgrow.app"]

    assert is_origin_allowed("http://localhost:5173", allowed) is True
    assert is_origin_allowed("http://localhost:5173/", allowed) is True
    assert is_origin_allowed("https://admin.thinkgrow.app", allowed) is True

    # Blocked origins
    assert is_origin_allowed("http://attacker.com", allowed) is False
    assert is_origin_allowed("http://localhost:3000", allowed) is False
    assert is_origin_allowed(None, allowed) is False
    assert is_origin_allowed("", allowed) is False
