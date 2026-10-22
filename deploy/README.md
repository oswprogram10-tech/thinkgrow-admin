# 관리자 서비스 배포 준비

이 설정은 별도 관리자 Hosting 사이트와 `thinkgrow-admin-api` Cloud Run만 대상으로 한다. 교사 서비스의 기본 Hosting 사이트나 `think-grow-api`에는 배포하지 않는다.

## 현재 준비된 로컬 설정

- `firebase.json`의 Hosting deploy target은 `admin`이다.
- `/api/**`는 `us-central1`의 `thinkgrow-admin-api`로 전달한다.
- 정적 파일 공개 폴더는 `web/dist`다.
- `Dockerfile`은 API를 Python 3.12에서 비루트 사용자로 실행한다.
- `.firebaserc.example`은 구성 예시일 뿐, 실제 Hosting site ID를 등록하지 않는다.
- CI는 테스트와 이미지 빌드만 한다. 운영 배포나 인증 설정을 자동으로 실행하지 않는다.

## 배포 전에 운영자가 해야 할 확인

1. Firebase CLI로 `schoolclassscorecheck`의 Hosting site 목록을 확인하고 관리자용 고유 site ID를 만든다. 기존 교사 사이트 ID를 재사용하지 않는다.
2. `.firebaserc.example`을 기준으로 로컬 `.firebaserc`에 실제 site ID를 매핑한다. 이 파일에는 비밀키를 넣지 않는다.
3. Cloud Run의 서비스명·리전·서비스 계정이 사용 가능하고 기존 서비스와 별도인지 확인한다. 서비스 계정 키 파일은 만들거나 저장소에 올리지 않는다.
4. Cloud Run 환경에는 `APP_ENV=production`, `FIREBASE_PROJECT_ID=schoolclassscorecheck`, HTTPS 관리자 Origin, `COOKIE_SECURE=true`를 지정하고 `MEMBERSHIP_PREVIEW_SECRET`은 Secret Manager에서 주입한다. Auth/Firestore 에뮬레이터 환경변수는 운영에 설정하지 않는다.
5. 서비스 계정에는 관리자 API에 필요한 Firestore 접근만 부여한다. Cloud Run 외부 공개·Hosting 호출 경계는 배포 직전 검토하며, 운영 관리자 API의 애플리케이션 인증은 계속 필수다.
6. 최초 관리자 Firebase Auth UID를 신뢰된 설정 절차로 등록하고 로그인·권한 차단을 확인한다.
7. 합성 데이터 시험·기존 교사 로그인 회귀가 통과한 후에만 관리자 Hosting을 배포한다. 가입 방식 전환은 별도 승인된 운영 단계로 수행한다.

현재 Firebase 재인증이 만료되어 운영 site/service 상태를 확인하지 못했다. 따라서 이 준비 문서는 배포 완료를 뜻하지 않으며, 실제 site ID·Cloud Run 상태를 확인하기 전에는 운영 배포를 실행하면 안 된다.
