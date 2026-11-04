"""Exercise both local service implementations with synthetic in-memory data."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from api.repositories.schools import get_school
from api.routes import school_admin_routes


def test_operator_assigns_and_revokes_real_platform_role(authed_client, monkeypatch):
    platform_root = Path(__file__).resolve().parents[2] / "thinkgrow-platform-integration"
    helper = platform_root / "tests" / "test_school_admin_dashboard.py"
    if not helper.exists():
        pytest.skip("platform repository is not available")
    monkeypatch.syspath_prepend(str(platform_root))
    spec = importlib.util.spec_from_file_location("school_admin_platform_test_support", helper)
    support = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(support)
    db = support.MockFirestore()
    identity = support.make_identity(db)
    provisioner = support.SchoolAdminProvisioningService(identity)
    dashboard = support.SchoolAdminDashboardService(identity)

    def bridge(payload):
        return {"provision": provisioner.provision, "list": provisioner.list_admins,
                "deactivate": provisioner.deactivate}[payload["action"]](payload)
    monkeypatch.setattr(school_admin_routes, "school_admin_request", bridge)
    school_response = authed_client.post("/api/admin/schools", json={"name": "합성 학교", "region": "합성 지역"})
    assert school_response.status_code == 201
    school = school_response.json()["school"]
    base = f"/api/admin/schools/{school['school_id']}/school-admins"
    assigned = authed_client.post(base, json={"name": "합성 관리자", "email": "synthetic@example.invalid"})
    assert assigned.status_code == 200
    admin_id = assigned.json()["admin_id"]
    listed = authed_client.get(base).json()["admins"]
    assert [row["admin_id"] for row in listed] == [admin_id]

    actor = {"id": admin_id, "role": "school_admin", "school_id": school["school_id"]}
    identity.settings = SimpleNamespace(mode="cloud", admin_api_url="https://synthetic.invalid")
    with patch("cloud.school_admin.AdminApplicationBridge") as bridge_class:
        bridge_class.return_value.school_admin_status.side_effect = lambda school_id: {
            "school_id": school_id, "status": get_school(school_id)["status"]}
        assert dashboard.dashboard(actor, 7)["school"]["name"] == "합성 학교"
        archived = authed_client.patch(f"/api/admin/schools/{school['school_id']}",
                                      json={"status": "archived", "expected_revision": school["revision"]})
        assert archived.status_code == 200
        with pytest.raises(support.IdentityError):
            dashboard.dashboard(actor, 7)
        assert authed_client.post(base + f"/{admin_id}/deactivate", json={}).status_code == 200
        with pytest.raises(support.IdentityError):
            dashboard.dashboard(actor, 7)
