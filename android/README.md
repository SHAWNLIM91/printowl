# printowl Android

Android 8.0 이상에서 쓰는 한국어 네이티브 앱입니다. 휴대폰은 기존 Windows 또는 Ubuntu용 printowl 서버에 접속합니다. 프린터를 직접 제어하지 않습니다.

| 1. 데모에서 화면 확인 | 2. 기존 서버 연결 |
| --- | --- |
| <img src="screenshots/print.png" width="256" alt="모의 출력 화면에 노란 화분과 진행률 68%가 보입니다."> | <img src="screenshots/settings.png" width="256" alt="설정의 서버 주소 입력 칸과 연결 확인 후 저장 버튼입니다."> |
| 첫 실행은 네트워크를 사용하지 않습니다. 오른쪽 위 **서버 연결**을 누릅니다. | 휴대폰에서 Tailscale에 접속하고, 맥북과 iPhone에서 쓰는 같은 HTTPS 주소를 넣습니다. **연결 확인 후 저장**을 누릅니다. |

위 그림은 모의 데이터로 렌더링했습니다. 기본 HTTPS 포트와 8443을 지원합니다. 주소는 `https://기기명.네트워크.ts.net` 형태입니다. `/app/` 같은 경로는 빼세요. 프린터 접근 코드는 입력하지 않습니다. 연결 후 위쪽 이름을 누르면 다른 프린터를 선택할 수 있습니다.

## 사용 범위

- **출력**에서 진행률, 온도, 카메라 사진, 감시 결과를 확인합니다. 현재 사진을 누르면 선택 시점의 사진이 열립니다. 경고 당시의 사진은 경고 카드에서 따로 엽니다. 정상 확인은 반복 알림과 해당 사건의 대기 중인 자동 일시정지에 영향을 줄 수 있습니다.
- **대시보드**, **점검**, **작업 기록**에서 서버의 요약, 출력 전 점검 결과, 월별 이력을 읽습니다. 이 화면은 열거나 새로고침할 때 조회합니다.
- **더보기**에서 필라멘트와 정비 기록을 조회하고 등록합니다. 서버 연결 후 실패 사례를 네 장씩 보고 선택한 사진을 확인한 뒤 저장할 수 있습니다. 사진 선택은 Android 시스템 파일 선택기를 사용합니다.
- **설정**에서 저장한 서버 주소를 지우면 데모로 돌아갑니다. 이 앱은 백그라운드 조회나 자체 푸시를 제공하지 않습니다. 잠금 화면 알림에는 별도로 구성한 ntfy 구독 또는 웹앱의 Web Push를 사용합니다. 주소 삭제로 외부 구독은 해제되지 않습니다.

## 개발과 시험

JDK 17과 Android SDK 플랫폼 36, Build Tools 35.0.0을 사용합니다. Android Studio에서 `android` 폴더를 열거나 해당 폴더에서 실행합니다. 최초 빌드와 Robolectric 실행에는 개발용 의존성 다운로드가 필요합니다.

```sh
./gradlew :app:assembleDebug :app:testDebugUnitTest :app:lintDebug
```

Windows에서는 `gradlew.bat`을 사용합니다. 개발용 APK는 `app/build/outputs/apk/debug/app-debug.apk`에 생성됩니다. 앱에 별도 런타임 라이브러리를 포함하지 않습니다. 빌드 도구인 Gradle Wrapper에는 [Gradle 라이선스](gradle/LICENSE)와 [고지](gradle/NOTICE)가 적용됩니다. printowl 소스는 [GPL-3.0-only](../LICENSE)로 제공합니다.

시험은 모의 화면과 합성 API 응답을 사용합니다. `app/src/test/resources/relay.json`은 서버의 `test_ubuntu_mac_and_iphone_read_the_same_relay`에서 얻은 합성 응답입니다. 실기 접속, 잠금 화면 알림 도착, 장시간 사용은 확인하지 않았습니다.
