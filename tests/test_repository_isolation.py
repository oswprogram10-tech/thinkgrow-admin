import os
from pathlib import Path
import pytest

ADMIN_DIR = Path(__file__).resolve().parents[1]
CODEX_ROOT = ADMIN_DIR.parent
INTEG_DIR = Path(os.environ.get(
    "THINKGROW_PLATFORM_INTEGRATION_DIR",
    str(CODEX_ROOT / "thinkgrow-platform-integration"),
))

def test_integration_checkout_is_separate():
    """Verify project boundaries without requiring a user's other checkout to be clean."""
    admin = ADMIN_DIR.resolve()
    integration = Path(INTEG_DIR).resolve()

    if not integration.exists():
        pytest.skip("The separate platform integration checkout is not present in this CI environment.")
    assert (integration / ".git").exists(), "Integration checkout must remain its own Git repository"
    assert admin != integration
    assert admin not in integration.parents
    assert integration not in admin.parents

def test_no_cross_repository_imports():
    """Verifies that thinkgrow-admin does not import thinkgrow-platform-integration or original paths."""
    forbidden_terms = ["졸업 작품 임시", "thinkgrow-platform-integration"]
    api_dir = ADMIN_DIR / "api"

    for root, _, files in os.walk(str(api_dir)):
        for file in files:
            if file.endswith(".py"):
                path = os.path.join(root, file)
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                    for term in forbidden_terms:
                        assert term not in content, f"Cross-repository reference '{term}' found in {path}"
