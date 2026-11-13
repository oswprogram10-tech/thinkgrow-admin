#!/usr/bin/env python3
"""
신뢰된 환경에서 초기 관리자 명부(adminUsers/{uid})를 지정하는 CLI 운영 도구.

사용 예시:
  python scripts/provision_admin.py --uid "auth-admin-uid-123" --email "admin@example.kr" --permissions "all"
"""

import argparse
import sys
import os

# Add parent directory to path so api modules can be imported
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.config import settings
from api.repositories.admin_users import create_or_update_admin_user

ALL_PERMISSIONS = [
    "schools.read",
    "schools.write",
    "invites.issue",
    "invites.revoke",
    "join_requests.read",
    "join_requests.decide",
    "memberships.read",
    "memberships.link",
    "audit.read",
    "games.review",
    "admin.manage",
]

def parse_args():
    parser = argparse.ArgumentParser(description="생각쑥쑥 관리자 계정 명부(adminUsers) 등록 및 권한 부여 도구")
    parser.add_argument("--uid", required=True, help="Firebase Auth에 이미 존재하는 대상 관리자의 UID")
    parser.add_argument("--email", required=True, help="대상 관리자의 이메일 주소")
    parser.add_argument(
        "--permissions",
        default="all",
        help="부여할 권한 목록 (쉼표 구분 또는 'all'). 기본값: all",
    )
    parser.add_argument(
        "--inactive",
        action="store_true",
        help="계정을 비활성(active=False) 상태로 등록할 경우 지정",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="확인 프롬프트를 건너뛰고 바로 실행",
    )
    return parser.parse_args()

def main():
    args = parse_args()
    uid = args.uid.strip()
    email = args.email.strip()
    active = not args.inactive

    if not uid:
        print("[오류] UID는 비어 있을 수 없습니다.", file=sys.stderr)
        sys.exit(1)

    if args.permissions.strip().lower() == "all":
        perms = ALL_PERMISSIONS
    else:
        perms = [p.strip() for p in args.permissions.split(",") if p.strip()]

    print("=" * 60)
    print("생각쑥쑥 관리자 명부(adminUsers) 등록/갱신")
    print(f"  - 환경: {settings.app_env}")
    print(f"  - Firebase 프로젝트: {settings.firebase_project_id}")
    print(f"  - 대상 UID: {uid}")
    print(f"  - 대상 이메일: {email}")
    print(f"  - 활성화 상태: {active}")
    print(f"  - 부여 권한 ({len(perms)}개): {', '.join(perms)}")
    print("=" * 60)

    if not args.yes:
        confirm = input("위 설정으로 등록하시겠습니까? (y/N): ").strip().lower()
        if confirm != "y":
            print("작업이 취소되었습니다.")
            sys.exit(0)

    record = create_or_update_admin_user(
        uid=uid,
        email=email,
        active=active,
        permissions=perms,
    )

    print("[성공] 관리자 명부가 정상적으로 등록/갱신되었습니다.")
    print(f"  - 문서 ID: adminUsers/{uid}")
    print(f"  - 리비전: {record.get('revision')}")
    print(f"  - 갱신 일시: {record.get('updated_at')}")

if __name__ == "__main__":
    main()
