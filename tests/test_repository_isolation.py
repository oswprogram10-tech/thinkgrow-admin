import os
import subprocess
from pathlib import Path
import pytest

ADMIN_DIR = Path(__file__).resolve().parents[1]
CODEX_ROOT = ADMIN_DIR.parent
ORIGINAL_DIR = Path(os.environ.get(
    "THINKGROW_ORIGINAL_DIR",
    r"C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01",
))
INTEG_DIR = Path(os.environ.get(
    "THINKGROW_PLATFORM_INTEGRATION_DIR",
    str(CODEX_ROOT / "thinkgrow-platform-integration"),
))

def test_original_repo_unmodified_and_preserved():
    """Verifies that original repository working directory is clean of tracked changes and tmp file is preserved."""
    if not ORIGINAL_DIR.exists():
        pytest.skip("The separate original checkout is not present in this CI environment.")

    # Verify tmp file is preserved
    tmp_file = ORIGINAL_DIR / "scripts" / "server_game_lifecycle.tmp.json"
    assert os.path.exists(tmp_file), "scripts/server_game_lifecycle.tmp.json must be preserved in original"

    # Verify no tracked modifications
    res = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(ORIGINAL_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    # The only status line allowed is the untracked tmp file
    lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
    for line in lines:
        assert line == "?? scripts/server_game_lifecycle.tmp.json", f"Unexpected status in original: {line}"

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
