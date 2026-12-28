# Marvelous Designer 매뉴얼 글 단위 대조

Marvelous Designer(이하 MD) 공식 매뉴얼의 글 609개를 한 줄씩 velvet과 맞대어 본 표다. 계획서 3.4-1의 계약 문서다. 기준을 낮추거나 표에서 항목을 빼는 것은 사용자만 한다.

- 작성일: 2026-12-27
- MD 쪽 근거: 매뉴얼 Help Center API(`marvelousdesigner-hc.zendesk.com/api/v2/help_center/en-us`, category 51985515993625)에서 2026-12-27에 받은 36개 섹션, 글 609개의 본문 전부. 가장 늦은 수정일은 2026-12-21이다.
- 버전: 매뉴얼은 MD 2026.2까지 반영돼 있고, 설치본은 Personal 2026.1.237이다. 기준은 설치본 + 작성일의 매뉴얼이다. 2026.2에서 처음 나온 기능은 아래 [2026.2 글](#20262-글)에 모았다.
- 단계 배정: 1~5단계와 "후" 배정은 2026-12-27에 사용자가 이 문서대로 확정했다. ⚑ 제외 제안과 2026.2 기준은 아직 정하지 않았다.
- velvet 쪽 근거: `houdini/viewer_states/garment_pattern_edit.py`, `garment_sew_pick.py`, `garment_shape_drag.py`, `houdini/python3.13libs/garment_tools.py`, `garment_link.py`, `garment_gizmo.py`, `garment_shape.py`를 2026-12-27에 읽어 확인했다. 실측 수치는 계획서와 research 기록의 [실측]·[실측 GUI]에서 옮겼다.
- Houdini 쪽 근거: Houdini 22.0 오프라인 도움말을 2026-12-27에 검색해 확인한 것은 `[문서 페이지]`로 적었다. 확인하지 않은 Houdini 대응은 `[미검증]`이다.

## 표기

| 열 | 값 | 뜻 |
|---|---|---|
| 구분 | 의상 고유 | 옷 제작 도구로서 velvet이 직접 맞춰야 한다(계획서 3.2) |
| | 범용 | 창·설정·장면·재질·스크립트·렌더 같은 일반 기능. Houdini 기능으로 갈음할 수 있다 |
| | 결과만 맞춤 | 리토폴로지·UV·모듈·아바타 편집·애니메이션. 조작은 달라도 결과가 맞으면 된다 |
| | 제외 | 계획서 3.1에서 뺀 글(AI Studio, 설치, 문제 해결, 새 기능 소개) |
| 단계 | 1~5 | 사다리 단계: 1 티셔츠, 2 셔츠, 3 주름 스커트, 4 후디와 바지, 5 출력(리토폴로지·UV·스킨 웨이트·FBX·Unity) |
| | 후 | 사다리를 마친 뒤 |
| | — | 할 일이 없거나 제외 |
| 상태 | 만듦 | MD와 같은 조작으로 만들었다 |
| | 일부 | 기본 조작만 있고 일부가 없다 |
| | 다름 | 결과는 낼 수 있지만 조작이 MD와 다르다 |
| | 없음 | 아직 없다 |
| | 제외 | 범위 밖 |
| 표시 | ⚑ | 제외(또는 단계)를 제안하는 줄. 사용자가 정한다 |

공통 주의: 키 입력과 우클릭 메뉴는 합성 이벤트와 cua-driver 후면 입력으로만 시험했다. 실제 키보드·마우스로 확인한 것이 아니다. 속도 수치는 GPU가 7~8% 사용 중일 때 쟀다.

## 요약

상태별:

| 상태 | 개수 |
|---|---|
| 만듦 | 145 |
| 일부 | 46 |
| 다름 | 7 |
| 없음 | 321 |
| 제외 | 90 |
| 합계 | 609 |

구분 × 단계 (개수):

| 구분 | 1 | 2 | 3 | 4 | 5 | 후 | — | 합계 |
|---|---|---|---|---|---|---|---|---|
| 의상 고유 | 47 | 168 | 15 | 28 | 21 | 77 | 19 | 375 |
| 범용 | 13 | 0 | 0 | 2 | 5 | 35 | 42 | 97 |
| 결과만 맞춤 | 1 | 0 | 0 | 1 | 25 | 43 | 16 | 86 |
| 제외 | 0 | 0 | 0 | 0 | 0 | 0 | 51 | 51 |

단계별 상태 (의상 고유 + 범용 + 결과만 맞춤):

| 단계 | 만듦 | 일부 | 다름 | 없음 | 제외 |
|---|---|---|---|---|---|
| 1 | 46 | 15 | 0 | 0 | 0 |
| 2 | 64 | 6 | 0 | 98 | 0 |
| 3 | 0 | 0 | 0 | 15 | 0 |
| 4 | 0 | 1 | 0 | 30 | 0 |
| 5 | 2 | 6 | 0 | 43 | 0 |
| 후 | 3 | 15 | 3 | 134 | 0 |
| — | 30 | 3 | 4 | 1 | 39 |

## 섹션 목록

- [0. Installation & Requirements](#0-installation--requirements) (30)
- [1. Troubleshooting](#1-troubleshooting) (7)
- [2. Setting](#2-setting) (24)
- [3. New Features](#3-new-features) (8)
- [4. Window](#4-window) (16)
- [5. 2D Pattern Window Environment](#5-2d-pattern-window-environment) (12)
- [6. 3D Window Environment](#6-3d-window-environment) (28)
- [7. Open / Save](#7-open--save) (16)
- [8. Import / Export](#8-import--export) (22)
- [9. Avatar](#9-avatar) (31)
- [10. Measure](#10-measure) (16)
- [11. Trim](#11-trim) (11)
- [12. Scene and Props](#12-scene-and-props) (1)
- [13. 2D Pattern Shape](#13-2d-pattern-shape) (17)
- [14. Edit 2D Pattern](#14-edit-2d-pattern) (51)
- [15. Edit 3D Garment](#15-edit-3d-garment) (24)
- [16. Garment Properties](#16-garment-properties) (9)
- [17. Arrangement](#17-arrangement) (19)
- [18. Sewing](#18-sewing) (26)
- [19. Fabric](#19-fabric) (34)
- [20. Material](#20-material) (13)
- [21. Graphic](#21-graphic) (11)
- [22. Select Mesh/Pin](#22-select-meshpin) (8)
- [23. Tack](#23-tack) (8)
- [24. 3D Lines](#24-3d-lines) (11)
- [25. Topstitch](#25-topstitch) (33)
- [26. Puckering](#26-puckering) (2)
- [27. Button](#27-button) (54)
- [28. Zipper](#28-zipper) (11)
- [29. Piping/Binding](#29-pipingbinding) (6)
- [30. Retopology](#30-retopology) (6)
- [31. Animation](#31-animation) (18)
- [32. UV Editor](#32-uv-editor) (6)
- [33. Modular](#33-modular) (12)
- [34. Script](#34-script) (2)
- [35. AI Studio](#35-ai-studio) (6)

## 0. Installation & Requirements

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Marvelous Designer User Guide (2024)](https://support.marvelousdesigner.com/hc/en-us/articles/47358161151129-Marvelous-Designer-User-Guide-2024) | 2024년판 사용자 가이드 PDF 내려받기 링크 | 제외 | — | 제외 |  |
| [Requesting Network Software License activation - First Time installation](https://support.marvelousdesigner.com/hc/en-us/articles/51987415945241-Requesting-Network-Software-License-activation-First-Time-installation) | 네트워크 소프트웨어 라이선스 첫 활성화(C2V/V2C) | 제외 | — | 제외 |  |
| [Setup Guide for Marvelous Designer on Linux](https://support.marvelousdesigner.com/hc/en-us/articles/50922660869401-Setup-Guide-for-Marvelous-Designer-on-Linux) | Linux(Rocky 9.5) 설치·실행 | 제외 | — | 제외 |  |
| [Update Marvelous Designer in the Background](https://support.marvelousdesigner.com/hc/en-us/articles/63783269222937-Update-Marvelous-Designer-in-the-Background) | 백그라운드 업데이트 내려받기·적용 | 제외 | — | 제외 |  |
| [System Requirements (December 2026)](https://support.marvelousdesigner.com/hc/en-us/articles/47358219834649-System-Requirements-December-2026) | 시스템 요구 사양(2026.2는 Vulkan, 2026.1은 OpenGL) | 제외 | — | 제외 |  |
| [Proxy Server Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358234193561-Proxy-Server-Setting) | 프록시 서버 환경 변수 | 제외 | — | 제외 |  |
| [Corporate Firewall Setup and Allowlisting Marvelous Designer Endpoints](https://support.marvelousdesigner.com/hc/en-us/articles/47358261416345-Corporate-Firewall-Setup-and-Allowlisting-Marvelous-Designer-Endpoints) | 방화벽 허용 목록 | 제외 | — | 제외 |  |
| [Creating a C2V File to Update a Software License Key](https://support.marvelousdesigner.com/hc/en-us/articles/47358290236953-Creating-a-C2V-File-to-Update-a-Software-License-Key) | 라이선스 갱신용 C2V 만들기 | 제외 | — | 제외 |  |
| [Rehost Software License Key to another environment](https://support.marvelousdesigner.com/hc/en-us/articles/47358269749785-Rehost-Software-License-Key-to-another-environment) | 소프트웨어 라이선스 키 옮기기 | 제외 | — | 제외 |  |
| [Activate a Network Offline License for the First Time (macOS)](https://support.marvelousdesigner.com/hc/en-us/articles/47358326503577-Activate-a-Network-Offline-License-for-the-First-Time-macOS) | macOS 네트워크 오프라인 라이선스 첫 활성화 | 제외 | — | 제외 |  |
| [Activate a Network Offline License for the First Time (Linux)](https://support.marvelousdesigner.com/hc/en-us/articles/47358314041881-Activate-a-Network-Offline-License-for-the-First-Time-Linux) | Linux 네트워크 오프라인 라이선스 첫 활성화 | 제외 | — | 제외 |  |
| [Initial setup/options when first-launching the software](https://support.marvelousdesigner.com/hc/en-us/articles/47358346523289-Initial-setup-options-when-first-launching-the-software) | 첫 실행 로그인 창 옵션(단위, 언어, 뷰 조작 프리셋, 그래픽 옵션) | 제외 | — | 제외 |  |
| [Activate an Additional Network Offline License on the Same Server (Windows)](https://support.marvelousdesigner.com/hc/en-us/articles/47358346786585-Activate-an-Additional-Network-Offline-License-on-the-Same-Server-Windows) | 같은 서버에 네트워크 라이선스 추가 | 제외 | — | 제외 |  |
| [Windows - Marvelous Designer / Hardware Authentication Version Installation](https://support.marvelousdesigner.com/hc/en-us/articles/47358400070297-Windows-Marvelous-Designer-Hardware-Authentication-Version-Installation) | Windows 하드웨어 인증판 설치 | 제외 | — | 제외 |  |
| [Mac OS X - Marvelous Designer / Online Authentication Version Installation](https://support.marvelousdesigner.com/hc/en-us/articles/47358385153689-Mac-OS-X-Marvelous-Designer-Online-Authentication-Version-Installation) | macOS 온라인 인증판 설치 | 제외 | — | 제외 |  |
| [Mac OS X - Marvelous Designer / Hardware Authentication Version Installation](https://support.marvelousdesigner.com/hc/en-us/articles/47358408313113-Mac-OS-X-Marvelous-Designer-Hardware-Authentication-Version-Installation) | macOS 하드웨어 인증판 설치 | 제외 | — | 제외 |  |
| [Network Offline License Setup Guide](https://support.marvelousdesigner.com/hc/en-us/articles/47358402300697-Network-Offline-License-Setup-Guide) | 네트워크 오프라인 라이선스 설정 안내 | 제외 | — | 제외 |  |
| [Allowing remote access for Network offline license](https://support.marvelousdesigner.com/hc/en-us/articles/47358372821273-Allowing-remote-access-for-Network-offline-license) | 네트워크 라이선스 원격 접근 허용 | 제외 | — | 제외 |  |
| [Guide for Installing Network Offline Version in the Same Network Environment](https://support.marvelousdesigner.com/hc/en-us/articles/47358424085913-Guide-for-Installing-Network-Offline-Version-in-the-Same-Network-Environment) | 같은 네트워크에서 네트워크판 설치 | 제외 | — | 제외 |  |
| [GoZ for Marvelous Designer](https://support.marvelousdesigner.com/hc/en-us/articles/47358410612377-GoZ-for-Marvelous-Designer) | GoZ: ZBrush와 직접 주고받기(옷·아바타·부자재 내보내기, ZBrush 메시 가져오기) | 제외 | — | 제외 | 설치 섹션 글이라 3.1에 따라 제외. Houdini에는 GoZ 대응이 없다 |
| [Windows - Certificate Authentication Issues After Installation](https://support.marvelousdesigner.com/hc/en-us/articles/47358389250841-Windows-Certificate-Authentication-Issues-After-Installation) | Windows 인증서 문제 | 제외 | — | 제외 |  |
| [Mac - Certificate Authentication Issues After Installation](https://support.marvelousdesigner.com/hc/en-us/articles/47358440232729-Mac-Certificate-Authentication-Issues-After-Installation) | macOS 인증서 문제 | 제외 | — | 제외 |  |
| [Apply a V2C file for Software License Key](https://support.marvelousdesigner.com/hc/en-us/articles/47358418345625-Apply-a-V2C-file-for-Software-License-Key) | V2C 파일 적용 | 제외 | — | 제외 |  |
| [Updating a Network Software License](https://support.marvelousdesigner.com/hc/en-us/articles/47358456989593-Updating-a-Network-Software-License) | 네트워크 라이선스 갱신 | 제외 | — | 제외 |  |
| [Create .HW File and Register .LCN File](https://support.marvelousdesigner.com/hc/en-us/articles/47358427341465-Create-HW-File-and-Register-LCN-File) | .HW/.LCN 오프라인 인증(MD 5~9) | 제외 | — | 제외 |  |
| [Updating a Dongle License Key](https://support.marvelousdesigner.com/hc/en-us/articles/47358413513369-Updating-a-Dongle-License-Key) | 동글 라이선스 갱신 | 제외 | — | 제외 |  |
| [Guide for Installing Network Offline Version on the Internet Environment](https://support.marvelousdesigner.com/hc/en-us/articles/47358458287641-Guide-for-Installing-Network-Offline-Version-on-the-Internet-Environment) | 인터넷 환경에서 네트워크판 설치 | 제외 | — | 제외 |  |
| [Troubleshoot TLS 1.2 Connection Issues](https://support.marvelousdesigner.com/hc/en-us/articles/47358432503321-Troubleshoot-TLS-1-2-Connection-Issues) | TLS 1.2 연결 문제 | 제외 | — | 제외 |  |
| [How to uninstall Marvelous Designer completely](https://support.marvelousdesigner.com/hc/en-us/articles/47358421032473-How-to-uninstall-Marvelous-Designer-completely) | 완전 제거 | 제외 | — | 제외 |  |
| [Marvelous Designer Silent Install (No GUI Installation)](https://support.marvelousdesigner.com/hc/en-us/articles/47358459553817-Marvelous-Designer-Silent-Install-No-GUI-Installation) | 무인 설치 | 제외 | — | 제외 |  |

## 1. Troubleshooting

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [How to Solve "Error Code 400" Login Failure](https://support.marvelousdesigner.com/hc/en-us/articles/47358147738265-How-to-Solve-Error-Code-400-Login-Failure) | 로그인 오류 400 | 제외 | — | 제외 |  |
| [Graphics Card Problems and Troubleshooting](https://support.marvelousdesigner.com/hc/en-us/articles/47358166752793-Graphics-Card-Problems-and-Troubleshooting) | 그래픽 카드 문제 | 제외 | — | 제외 |  |
| [How to Fix the Error using Intel Graphics Card](https://support.marvelousdesigner.com/hc/en-us/articles/47358214837529-How-to-Fix-the-Error-using-Intel-Graphics-Card) | Intel 그래픽 오류 | 제외 | — | 제외 |  |
| [Troubleshooting issues that may arise while running the program](https://support.marvelousdesigner.com/hc/en-us/articles/47358213387161-Troubleshooting-issues-that-may-arise-while-running-the-program) | 실행 중 문제(HASP, 인증 서버) | 제외 | — | 제외 |  |
| [Troubleshooting "MSVCP100.dll was not found" Error Message.](https://support.marvelousdesigner.com/hc/en-us/articles/47358221811865-Troubleshooting-MSVCP100-dll-was-not-found-Error-Message) | MSVCP100.dll 오류 | 제외 | — | 제외 |  |
| [HASP Error Message](https://support.marvelousdesigner.com/hc/en-us/articles/47358275106585-HASP-Error-Message) | HASP 오류 코드 | 제외 | — | 제외 |  |
| [Troubleshooting with HASP Driver Errors](https://support.marvelousdesigner.com/hc/en-us/articles/47358254274585-Troubleshooting-with-HASP-Driver-Errors) | HASP 드라이버 오류 | 제외 | — | 제외 |  |

## 2. Setting

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [3D View Navigator (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65137781880217-3D-View-Navigator-ver-2026-2) | (2026.2) 3D 창 오른쪽 위 축 위젯: 축 클릭으로 시점 맞춤, 기본 시점, 원근/직교 전환 | 범용 | 후 | 없음 | Houdini 뷰포트의 같은 기능 여부 확인 필요 [미검증] |
| [Customize Toolbar](https://support.marvelousdesigner.com/hc/en-us/articles/59782795610393-Customize-Toolbar) | (2026.1) 2D·3D 도구 모음의 도구 묶기, 순서, 프리셋, Tab으로 묶음 안 도구 순환 | 범용 | 후 | 다름 | velvet 도구는 도구 모음이 아니라 스테이트 안의 키와 우클릭 메뉴다. Houdini 셸프는 사용자가 바꿀 수 있다 |
| [Edit Render Properties (3D Window) (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000344452505-Edit-Render-Properties-3D-Window-ver-2026-2) | (2026.2) 3D 창 렌더 속성: 투명 물체 그리기, 배경, 3D 격자, 조명, .3rp 저장 | 범용 | 후 | 만듦 | Houdini 뷰포트 Display Options(배경, 격자, 조명, 투명도) [미검증] |
| [Global Search](https://support.marvelousdesigner.com/hc/en-us/articles/59783042379673-Global-Search) | (2026.1) 기능 이름으로 찾아 바로 실행하는 전역 검색 | 범용 | 후 | 없음 | [미검증] |
| [Shortcuts / Hotkeys 2025.0](https://support.marvelousdesigner.com/hc/en-us/articles/47358120094361-Shortcuts-Hotkeys-2025-0) | 단축키 설정과 전체 단축키 목록 보기 | 범용 | 후 | 일부 | Houdini 단축키 설정 창이 있다 [문서 basics/hotkeys]. velvet 스테이트 키는 코드에 고정돼 있어 거기서 바꿀 수 없다 |
| [User Interface (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358169509273-User-Interface-Above-ver4-2-0) | 단위(inch/cm/mm), 도구 모음 위치, 선·강조 색, 글꼴 크기, 해상도 배율 | 범용 | 후 | 일부 | 길이 표시는 mm 고정. 선 색은 코드 상수(`LINES`, `GUIDES`). 단위 선택이 없다 |
| [Set Language (Above ver 7.1.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358207865881-Set-Language-Above-ver-7-1-1) | UI 언어 선택 | 범용 | — | 다름 | velvet은 MD 영문 UI 명칭만 쓴다(계획서 1장 원칙 3) |
| [Preferences (Above ver. 11)](https://support.marvelousdesigner.com/hc/en-us/articles/47358217381785-Preferences-Above-ver-11) | 환경 설정 창의 목차(그래픽, 뷰 조작, 단축키, UI, 3D, 2D, 기타, 스냅, 카메라, 시뮬레이션, 기본 파일) | 범용 | 후 | 일부 | 각 항목은 해당 글의 줄에서 다룬다 |
| [Set Default Files (Above ver. 4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358260608793-Set-Default-Files-Above-ver-4-2-0) | 시작 시 여는 기본 프로젝트, 기본 물성(PSP), 텍스처 경로, 시뮬레이션 속성 파일, 자동 저장 간격·개수·보존 기간 | 범용 | 후 | 일부 | Houdini 자동 저장(Preferences) [미검증]. 원단 물성 파일이 없어서 기본 물성 지정도 없다 |
| [Set Graphic Options](https://support.marvelousdesigner.com/hc/en-us/articles/47358263791769-Set-Graphic-Options) | 안티에일리어싱, 노멀 맵 섞는 방식, 투명 품질, 텍스처 최대 해상도·압축 | 범용 | 후 | 만듦 | Houdini 뷰포트 Display Options의 같은 항목 [미검증] |
| [Set View Control (Above ver. 8)](https://support.marvelousdesigner.com/hc/en-us/articles/47358287009049-Set-View-Control-Above-ver-8) | 뷰 조작 프리셋(Maya, 3ds Max 등), 이동·확대·회전 키 조합, 축 고정 키, Smart Panning, Auto Focus, 태블릿 펜·멀티터치 | 범용 | — | 일부 | 축 고정 키는 Shift로 MD 기본과 같다. 뷰 조작은 Houdini 방식(Space는 Houdini 뷰 키, 계획서 3.2 예외). Smart Panning이 없다 |
| [Zoom In/Out, Rotation](https://support.marvelousdesigner.com/hc/en-us/articles/47358315717017-Zoom-In-Out-Rotation) | 휠 확대, 가운데 버튼 이동, 오른쪽 버튼 회전, +/- 확대 | 범용 | — | 만듦 | Houdini 뷰 조작으로 같은 결과(키는 다르다) |
| [3D Garment View Controls](https://support.marvelousdesigner.com/hc/en-us/articles/47358318224025-3D-Garment-View-Controls) | 3D 창 우클릭 메뉴와 숫자 키로 정면·뒤·옆·위 시점, F로 선택 확대 | 범용 | — | 만듦 | Houdini 뷰 메뉴와 단축키 [미검증] |
| [2D Pattern View Controls](https://support.marvelousdesigner.com/hc/en-us/articles/47358313649177-2D-Pattern-View-Controls) | 2D 창 선택 패턴 확대(F), 전체 보기, 그리는 동안 화면이 포인터를 따라가는 Smart Panning | 범용 | 후 | 일부 | 2D 창이 Houdini 직교 뷰라서 확대·전체 보기는 Houdini 기능 [미검증]. Smart Panning이 없다 |
| [Custom View](https://support.marvelousdesigner.com/hc/en-us/articles/47358348786969-Custom-View) | 현재 3D 시점 저장·불러오기·이름 바꾸기, 표시 상태 함께 저장(2026.1) | 범용 | 후 | 만듦 | Houdini 카메라·뷰 저장 [미검증] |
| [Unified Gizmo](https://support.marvelousdesigner.com/hc/en-us/articles/47358373750041-Unified-Gizmo) | Select/Move로 패턴을 고르면 이동·회전 통합 기즈모가 뜬다 | 범용 | 1 | 만듦 | Garment Sim의 Select/Move in Viewport(3D 도구, 시뮬레이션이 꺼져 있을 때): 패널을 클릭하면(Shift로 여럿) 고른 패널의 bbox 가운데에 통합 기즈모가 뜬다. 축 화살표 3개, 평면 사각형 3개, 회전 고리 3개를 화면 공간에서 집고(8 px) 끈다. 화살표는 그 축으로만, 사각형은 그 평면에서, 고리는 그 축 둘레로 돌린다(오차 1e-7 m 안). 결과는 Garment Arrange의 Direct Positioning 줄로 저장되고 Kept Shape(Garment Sim의 드레이핑된 모양)도 같은 강체 변환을 받는다. 두 변경은 한 번의 실행 취소로 되돌아간다. 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [Divided Gizmo](https://support.marvelousdesigner.com/hc/en-us/articles/47358375424153-Divided-Gizmo) | Q/W/E로 선택·이동·회전 기즈모 분리(W가 핀에서 P로 옮겨짐) | 범용 | 1 | 만듦 | 같은 도구에서 Q(선택: 기즈모 없음, 끌어도 안 움직임), W(이동: 화살표·사각형만), E(회전: 고리만)가 분리 기즈모로 바꾼다. Garment Sim의 Gizmo 폴더 `gizmomode`(Unified/Divided)·`gizmotool`(Select/Move/Rotate) 파라미터와 우클릭 메뉴에도 있다. 설정 변경은 실행 취소 단계가 되지 않는다. 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [Gizmo Axis Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358376798873-Gizmo-Axis-Setting) | 기즈모 축: 화면, 지역, 월드 좌표 | 범용 | 1 | 만듦 | `gizmoaxis` 파라미터와 우클릭 메뉴의 Local/World/Screen. World는 X·Y·Z, Local은 패널의 패턴 x·y와 바깥 방향(드레이핑된 모양에서), Screen은 화면의 오른쪽·위·깊이다(카메라 yaw 30°에서 오른쪽 [0.866, 0, −0.5]). 실제 이동·회전 축이 그 설정을 따른다(Local x 화살표와 Screen x 화살표를 끌어 그 방향으로만 움직였다). 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [Modify Gizmo Scale](https://support.marvelousdesigner.com/hc/en-us/articles/47358369471769-Modify-Gizmo-Scale) | 기즈모 크기 키우기·줄이기·초기화 | 범용 | 1 | 만듦 | `+` 키우기(1.25배), `-` 줄이기, `=` 초기화(0.2~5배), 우클릭 메뉴 Gizmo Bigger/Smaller/Reset, `gizmoscale` 파라미터. 그려지는 크기(1배 100 px, 1.25배에서 화살표 끝 0.125 m)와 집는 범위가 함께 바뀐다(1배에서 안 잡히던 곳이 1.25배에서 X 화살표로 잡히고 끌린다). 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [2D (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358401080473-2D-Above-ver4-2-0) | 2D 설정: 새 패턴의 기본 Particle Distance, Cut 때 2D 패턴 자동 벌리기 | 범용 | 1 | 일부 | Garment Mesh의 Edge Length가 Particle Distance다. 기본값은 Houdini의 영구 기본값 저장 [미검증]. 내부 선 Cut의 간격은 패턴 도구 메뉴 Internal Lines ▶ Cut Gap...이다(Garment Cut 노드는 지웠다) |
| [3D (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358402111769-3D-Above-ver4-2-0) | 3D 설정: 기본 메시(삼각형/사각형), 배치 모양(곡면/평면), 배치 포인트 크기, Fold Arrangement 각도 연동, 기즈모 종류 | 범용 | 1 | 일부 | 메시는 삼각형만이다. 배치 포인트는 Garment Avatar에 있고 곡면/평면은 Garment Arrange의 Flat으로 고른다. 배치 포인트 크기는 Garment Avatar의 Arrangement Point Size(기본 1)다: 3D 창(VIEW)의 배치 포인트 구가 12 mm × 크기가 되고(실측 크기 1 / 2에서 반지름 0.0120 / 0.0239 m), 배치 도구와 아바타 도구의 점과 집기 반경도 따라 커진다(크기 2.5에서 22.5 / 17.5 px; `tests/test_ui_hud.py`). Fold Arrangement 각도 연동, 기즈모 종류 설정이 없다 |
| [Other (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358409175577-Other-Above-ver4-2-0) | 기타 설정: CONNECT 폴더, 메타데이터, Modular 설정, 텍스처 열 프로그램, LiveSync, 대화상자·창 배치 초기화 | 범용 | 후 | 없음 | CONNECT·LiveSync는 MD 온라인 서비스다 ⚑ |
| [CLOSET (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358394561689-CLOSET-Above-ver4-2-0) | CLO-SET 로그인 정보 | 범용 | 후 | 없음 | MD 온라인 서비스 ⚑ |
| [Set Shortcuts (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358395237529-Set-Shortcuts-Above-ver4-2-0) | 단축키 검색·지정·초기화 | 범용 | 후 | 일부 | Houdini 단축키 설정 [문서 basics/hotkeys]. velvet 스테이트 키는 거기서 바꿀 수 없다 |

## 3. New Features

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Marvelous Designer 2025.0/ 2025.1/ 2025.2 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/47358120307353-Marvelous-Designer-2025-0-2025-1-2025-2-New-Feature-List) | 2025.0~2025.2 신기능 목록 | 제외 | — | 제외 |  |
| [Marvelous Designer 2026.0 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/55837641308313-Marvelous-Designer-2026-0-New-Feature-List) | 2026.0 신기능 목록 | 제외 | — | 제외 |  |
| [Marvelous Designer 2026.1 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/59743730927129-Marvelous-Designer-2026-1-New-Feature-List) | 2026.1 신기능 목록 | 제외 | — | 제외 |  |
| [Marvelous Designer 2026.2 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/64933695115929-Marvelous-Designer-2026-2-New-Feature-List) | 2026.2 신기능 목록 | 제외 | — | 제외 | 설치본 2026.1.237에 없는 기능 목록이기도 하다(맺음말 참고) |
| [Marvelous Designer 2024.0/2024.1/2024.2 New Feature Lists](https://support.marvelousdesigner.com/hc/en-us/articles/47358170563481-Marvelous-Designer-2024-0-2024-1-2024-2-New-Feature-Lists) | 2024.0~2024.2 신기능 목록 | 제외 | — | 제외 |  |
| [Marvelous Designer 12/ 12.1/ 12.2 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/47358241113625-Marvelous-Designer-12-12-1-12-2-New-Feature-List) | 12~12.2 신기능 목록 | 제외 | — | 제외 |  |
| [Marvelous Designer 11 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/47358258177817-Marvelous-Designer-11-New-Feature-List) | 11 신기능 목록 | 제외 | — | 제외 |  |
| [Marvelous Designer 10 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/47358356324505-Marvelous-Designer-10-New-Feature-List) | 10 신기능 목록 | 제외 | — | 제외 |  |

## 4. Window

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Custom UI Layout (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358157097881-Custom-UI-Layout-ver-2025-0) | 창 배치 저장·불러오기(.uix) | 범용 | — | 만듦 | Houdini Desktop(창 배치) 저장: Desktop > Save Current [문서 ref/windows/mainprefs]. 셸프 Garment Chain이 2D·3D 두 화면 작업 공간을 만든다 |
| [Scene Browser (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358141610393-Scene-Browser-2025-0) | Object Browser Scene 탭: 패턴, 재봉, 3D 형태, 재질, 장면, 카메라·조명·바람, 시뮬레이션 속성 목록과 이름 바꾸기 | 범용 | 후 | 일부 | 패턴·재봉은 Garment Pattern·Garment Sew 노드 파라미터와 Geometry Spreadsheet로 본다. 패널 이름은 고칠 수 있지만 재봉 이름은 없다 |
| [UI Changes (Ver 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358126161177-UI-Changes-Ver-2025-0) | 2025.0 UI 변경 목록(메뉴, 라이브러리, 이름 바뀐 표시 항목) | 범용 | — | 만듦 | 변경 안내 글. 기능은 각 글의 줄에서 다룬다 |
| [New Library Window (2025)](https://support.marvelousdesigner.com/hc/en-us/articles/47358127622809-New-Library-Window-2025) | 새 Library 창: MD 기본 에셋과 CONNECT 에셋 탐색, 내 라이브러리 | 범용 | — | 제외 | MD 내장 콘텐츠와 CONNECT(계획서 3.1 제외). 내 폴더 탐색은 Houdini 파일 브라우저로 된다 |
| [Object Browser (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358171722265-Object-Browser-Ver-2025-0) | Object Browser(2025.0): Scene, Fabric, Graphic, Fastener, Topstitch, Puckering, Trim 탭. 위아래 키로 항목 선택 | 범용 | 후 | 일부 | velvet에는 원단·부자재 스타일 목록이 없다. 장면 목록은 Houdini Network·Scene Graph 창으로 본다 |
| [UI Changes (Above ver. 11)](https://support.marvelousdesigner.com/hc/en-us/articles/47358183889817-UI-Changes-Above-ver-11) | 창 모드 전환, 창 복제, 기본 배치 초기화, 작업 창 최대 4개, Alt+W 전체 화면, 도구 모음 위치 | 범용 | — | 만듦 | Houdini 패널·탭·분할로 같은 결과 [미검증] |
| [Window Layout](https://support.marvelousdesigner.com/hc/en-us/articles/47358199995801-Window-Layout) | 2D·3D 나란히, 3D만, 2D만 보기 버튼 | 범용 | — | 만듦 | Houdini 창 분할과 최대화(Ctrl+B) [미검증]. Garment Chain이 두 화면 배치를 만든다 |
| [Menu](https://support.marvelousdesigner.com/hc/en-us/articles/47358240361625-Menu) | 주 메뉴와 창별 우클릭 메뉴(3D 배경·아바타·패턴, 2D 배경·패턴·선/점·재봉·토폴로지·텍스처·톱스티치) | 범용 | 1 | 일부 | 2D 패턴·재봉 스테이트와 3D 창(Select/Move 도구)에 우클릭 메뉴가 있다. 3D 메뉴: Properties..., Select All with Same Property, Display(Show Garment/Avatar/Arrangement Points/Sewing Lines/Statistics, 3D Surface), 아바타 위에서는 아바타 메뉴만 뜬다(아래 Avatar Right-Click 줄). 2D 메뉴에도 Display·Properties...·Select All with Same Property를 넣었다. Garment Sew 메뉴는 항목 이름 `check`가 Houdini 메뉴 스크립트의 예약어라 GUI에서 메뉴 전체가 구문 오류로 만들어지지 않던 것을 GUI 실행으로 찾아 고쳤다(`checklength`). 선/점, 토폴로지, 텍스처, 톱스티치 메뉴는 없다 |
| [Library Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358253334169-Library-Window) | Library(Legacy): 자주 쓰는 폴더 등록, 끌어다 열기, 검색 | 범용 | — | 만듦 | Houdini 파일 브라우저의 즐겨찾기로 같은 결과 [미검증] |
| [History Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358269290393-History-Window) | History 창: 작업 기록으로 되돌리기, 3D State 저장·불러오기 | 범용 | 후 | 일부 | Houdini Undo History는 있다. 드레이핑 형태를 이름 붙여 저장하는 3D State는 없다(Garment Sim의 Kept Shape 하나뿐) |
| [Object Browser](https://support.marvelousdesigner.com/hc/en-us/articles/47358294806169-Object-Browser) | Object Browser(구판): Scene, Fabric, Button, Buttonhole, Topstitch 탭, 여러 항목 합치기 | 범용 | 후 | 일부 | 위 Object Browser 줄과 같다 |
| [Property Editor](https://support.marvelousdesigner.com/hc/en-us/articles/47358318005913-Property-Editor) | Property Editor: 패턴, 내부 도형, 재봉, 스티치, 원단, 단추, 아바타, 시뮬레이션, 바람, 2D 창 속성. 같은 속성 패턴 모두 선택 | 범용 | 1 | 일부 | 노드 파라미터 창이 Property Editor 역할이고, 2D 패턴·재봉·3D 도구 우클릭 메뉴의 Properties...가 고른 것의 속성 창을 띄운다: 패널(이름, Fabric, Particle Distance, Collision Thickness, Linked, 3D에서는 Flip·Flat·배치 포인트도)은 여러 개를 한 번에 고치고(값이 다르면 빈칸, Fabric List에 없는 천은 거부, 실행 취소 1단계), 재봉은 두 변 길이와 차이(mm)·방향을 보여 주고 Reverse를 고친다. Select All with Same Property: 패널은 Same Fabric / Particle Distance / Collision Thickness, 재봉은 Same Direction / Same Length Check(`tests/test_ui_hud.py props`). 창은 고정 패널이 아니라 대화 상자이고, 내부 도형·스티치·단추·바람·2D 창 속성 창은 없다 |
| [Active Tool Hotkey Reference Window (Ver. 12 - 2024.2)](https://support.marvelousdesigner.com/hc/en-us/articles/47358326346521-Active-Tool-Hotkey-Reference-Window-Ver-12-2024-2) | 현재 도구의 단축키를 보여 주는 창 | 범용 | 후 | 없음 | 스테이트가 상태 표시줄에 도구 안내 문장을 띄우는 것뿐이다 |
| [Connect Store (ver.11-2024.2)](https://support.marvelousdesigner.com/hc/en-us/articles/47358320627865-Connect-Store-ver-11-2024-2) | CONNECT 스토어 구매·내려받기 | 범용 | 후 | 없음 | MD 온라인 서비스(계획서 3.1의 MD 내장 콘텐츠와 같은 이유) ⚑ |
| [[Mode] SCULPT](https://support.marvelousdesigner.com/hc/en-us/articles/47358335421593--Mode-SCULPT) | Sculpt 모드: Wrinkle(시뮬레이션 주름), Release, Sculpt, Smooth, Grab, Stamp, Pinch 브러시, Shift+Q 패턴 숨기기 | 범용 | 후 | 일부 | Houdini Sculpt SOP로 Sculpt·Smooth·Grab류는 된다 [미검증]. 시뮬레이션으로 주름을 만드는 Wrinkle·Release는 없다 |
| [Mode](https://support.marvelousdesigner.com/hc/en-us/articles/47358375599769-Mode) | Simulation, Animation, Modular, UV Editor, Sculpt 모드 전환 | 범용 | — | 만듦 | 모드 안내 글. 각 모드는 해당 섹션 줄에서 다룬다 |

## 5. 2D Pattern Window Environment

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [2D Snapshot (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358119414937-2D-Snapshot-2025-0) | 2D 패턴을 1:1 크기 이미지로 저장(용지 프리셋, 해상도, 선·이름·길이·결 방향 표시 선택) | 범용 | 후 | 없음 |  |
| [2D Window Display Icons  (Ver. 5.1.4 and above)](https://support.marvelousdesigner.com/hc/en-us/articles/47358205499033-2D-Window-Display-Icons-Ver-5-1-4-and-above) | 2D 창 표시 아이콘: 재봉·톱스티치·퍼커링·3D 펜·대칭선 표시, 패턴 이름·레이어·선 길이·결 방향·2D 치수·자·안내선 표시, 표면 표시 방식(텍스처·단색·반투명·투명·와이어·뒷면·무작위 색), 잠금 | 의상 고유 | 1 | 일부 | Garment Pattern의 Display 폴더와 2D 패턴 도구 우클릭 Display 메뉴: Show Sewing Lines(재봉마다 색, 두 변을 잇는 점선), Show Line Lengths, Show Pattern Names, Show Grainline(패턴 y 방향 화살표), Show Symmetry / Link Lines(연결 패널 외곽선), 2D Surface Solid / Translucent / Wireframe / Random Color(`tests/test_ui_hud.py display2d`; GUI 실행 화면에서 패턴 이름·재봉 색 확인, `research/garment_probes/zl_workspace_gui_0_pattern.png`). 아이콘 막대가 아니라 메뉴·파라미터이고, 톱스티치·퍼커링·3D 펜·레이어·2D 치수·자·안내선 표시, 텍스처·투명·뒷면 표면, 잠금이 없다 |
| [Show 2D Measurements (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358141416985-Show-2D-Measurements-ver-2025-0) | (2025.0) 내부 도형 도구로 그릴 때 패턴 외곽까지의 거리 점선 표시, 내부 선·도형별 To Center/To Outline 치수 | 의상 고유 | 2 | 만듦 | Garment Pattern Display의 Show 2D Measurements(메뉴 Display에도 있음)를 켜면 내부 도형 도구(Internal Polygon/Line·Rectangle·Ellipse·Dart)가 포인터에서 패널 외곽 좌·우·위·아래까지 보라 점선과 mm 값을 그린다. 내부 선·도형을 고르고 Properties...(또는 Internal Lines ▶ 2D Measurements...)에서 To Outline·To Center의 L R U D, 고른 내부 점의 To Center를 켜면 그 치수가 늘 보인다(`meas`·`pmeas`로 저장, 패널을 고쳐도 다시 잰다). 시험: test_internals 1·3절 |
| [2D Pattern Window Ruler (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358193902873-2D-Pattern-Window-Ruler-Ver-2024-1) | 2D 창 자(단위, 원점), 자에서 끌어 만드는 안내선, 안내선 스냅·잠금·간격 복제 | 의상 고유 | 후 | 없음 |  |
| [2D Environment setting: Fix Grid Display](https://support.marvelousdesigner.com/hc/en-us/articles/47358226342297-2D-Environment-setting-Fix-Grid-Display) | 2D 격자 간격을 확대 배율과 무관하게 고정 | 의상 고유 | 1 | 만듦 | Garment Pattern의 Fix Grid Display(`fixgrid`, 패턴 도구 우클릭 2D Environment 메뉴에도 있다): 패턴 도구가 Grid Spacing(`gridsize`) 간격의 격자를 직접 그린다(10칸마다 진한 선). 간격은 확대 배율과 무관한 물리 간격이고, 그리는 동안 Houdini 자체 정사영 격자는 `GeometryViewportSettings.setDisplayOrthoGrid(False)`로 숨겼다가 끄거나 나갈 때 되돌린다. 화면 한쪽에 1500줄이 넘게 될 만큼 축소하면 그리지 않는다. 두 확대 배율에서 간격이 같음은 test_pattern.py가 상태 이벤트 모의로 확인했다. 열린 Houdini에서 그려진 모습과 휠 확대 뒤 갱신은 아직 보지 않았다 |
| [2D Environment setting: Snap to Pattern](https://support.marvelousdesigner.com/hc/en-us/articles/47358250182681-2D-Environment-setting-Snap-to-Pattern) | Snap to Pattern: 내부 도형·재봉선이 가까운 점·선에 붙는다 | 의상 고유 | 1 | 만듦 | Garment Pattern의 Snap to Pattern(`snappattern`, 패턴 도구와 재봉 도구의 우클릭 메뉴에도 있다): 그리는 점(H), 사각형 모서리(S), 끄는 점(Z·V)과 패널(A, 잡은 점 기준)이 반경 10픽셀 안의 다른 점(코너·곡선점·선분 중점)에, 없으면 선 위 가장 가까운 곳에 붙는다. 움직이는 점 자신과 그 점에 닿은 선분은 제외, 붙을 곳은 분홍 고리로 보인다. 재봉 도구(N)에서는 고르는 변의 끝·중점·선 위 점에 붙어(두 변이 만나는 코너는 포인터 아래 변), 끝에 붙으면 노치가 정확히 그 끝으로 간다. velvet 재봉은 변 전체라 구간 끝점 대신 변의 어느 끝인지를 정한다. 내부 도형은 2단계(Internal Polygon/Line 줄). 키·클릭은 열린 Houdini에서 아직 해 보지 않았다(논리와 이벤트 모의는 test_pattern.py) |
| [2D Environment setting: Snap to Grid](https://support.marvelousdesigner.com/hc/en-us/articles/47358253117849-2D-Environment-setting-Snap-to-Grid) | Snap to Grid와 격자 간격 | 의상 고유 | 1 | 만듦 | Garment Pattern의 Snap to Grid와 Grid Spacing(기본 10 mm, MD 기본값은 확인하지 않음): 그리는 점, 사각형 모서리, 끄는 점(잡은 점이 격자에 붙고 나머지는 따라감). 키·클릭은 열린 Houdini에서 아직 해 보지 않았다(논리는 test_pattern.py) |
| [2D Environment setting: Move with Arrow Keys](https://support.marvelousdesigner.com/hc/en-us/articles/47358306474393-2D-Environment-setting-Move-with-Arrow-Keys) | 화살표 키로 패턴·점·선 이동, 한 번에 움직일 거리 설정 | 의상 고유 | 1 | 만듦 | 패턴 도구에서 화살표 키로 고른 패널(A)·점(Z, V)을 Arrow Key Step(기본 1 mm, MD 기본값은 확인하지 않음)만큼, Shift는 10배 움직인다. 키 이름 UpArrow·Shift+UpArrow는 Houdini 22 sidefx_curve.py의 단축키 이름을 따랐다. 키·클릭은 열린 Houdini에서 아직 해 보지 않았다(논리는 test_pattern.py) |
| [2D Environment setting: Smart Guide](https://support.marvelousdesigner.com/hc/en-us/articles/47358294741017-2D-Environment-setting-Smart-Guide) | Smart Guide: 주변 점에 맞춰 안내선이 뜨고 붙는다 | 의상 고유 | 1 | 만듦 | Garment Pattern의 Smart Guide(`smartguide`, 우클릭 2D Environment 메뉴에도 있다): 그리는 점·사각형 모서리, 끄는 점, 옮기는 패널(모든 점과 중심)의 X 또는 Y가 다른 점·패널 중심(그리는 중인 다각형의 점 포함)과 6픽셀 안이면 그 값에 맞춰 붙고, 기준점에서 붙은 점까지 수직·수평 점선 안내선이 그려진다. Snap to Pattern이 붙인 점에는 적용하지 않고, Snap to Grid 뒤에 맞춘다. 키·클릭은 열린 Houdini에서 아직 해 보지 않았다(논리와 이벤트 모의는 test_pattern.py) |
| [Lock](https://support.marvelousdesigner.com/hc/en-us/articles/47358357822489-Lock) | 모든 패턴·선택 패턴·모든 내부 선 잠금과 풀기 | 의상 고유 | 2 | 만듦 | 메뉴 Lock ▶ Lock All Patterns / Unlock All Patterns / Lock Pattern(고른 패널) / Lock All Internal Lines / Unlock All Internal Lines. 잠긴 외곽선·내부 선은 회색으로 그려지고 고르기·옮기기·지우기·자르기에서 빠진다(Lock All Patterns 상태에서는 내부 선만, Lock All Internal Lines 상태에서는 외곽선만 골라진다). 잠금은 노드의 `pattern` 데이터에 저장된다. 시험: test_internals 2·3절 |
| [Zoom Extents All (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358329328537-Zoom-Extents-All-2D) | 2D 창에서 모든 패턴이 보이게 화면 맞춤 | 의상 고유 | — | 만듦 | 2D 창이 Houdini 뷰라서 Home(H)이 같은 결과 [미검증]. 우클릭 메뉴 항목은 없다 |
| [Show 2D Measurements](https://support.marvelousdesigner.com/hc/en-us/articles/47358346063641-Show-2D-Measurements) | (구판) 2D 치수 표시 켜고 끄기, Property Editor의 To Center/To Outline | 의상 고유 | 2 | 만듦 | Show 2D Measurements 켜고 끄기는 Garment Pattern의 Display 파라미터와 메뉴 Display 토글이다. To Center/To Outline은 내부 선·도형을 고른 Properties...(MD의 Property Editor ▶ 2D Measurements)에서 L R U D 글자로 켠다. 위 2D 치수 줄과 같은 코드 |

## 6. 3D Window Environment

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Cross Section View (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000195262873-Cross-Section-View-ver-2026-2) | (2026.2) 단면 보기: 자르는 면을 기즈모·수치로 놓고 한쪽 숨기기, 단면 채우기, 스냅샷에 반영 | 범용 | 후 | 없음 | Houdini Clip SOP나 뷰포트 클립 평면으로 될 수 있다 [미검증] |
| [Garment Fit Properties (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358145163033-Garment-Fit-Properties-ver-2025-0) | Garment Fit 속성: Stress·Strain·Pressure 맵의 범위, 단위(kPa, gf/cm², mmHg, %), 색, 표시 방식(그라데이션/구간, 메시/면/점) | 의상 고유 | 4 | 없음 | 솔버에서 응력·변형률을 꺼내 오지 않는다 |
| [Isolate Selection](https://support.marvelousdesigner.com/hc/en-us/articles/55689610452889-Isolate-Selection) | (2026.0) Shift+I로 선택한 것만 3D 창에 보이기 | 범용 | — | 만듦 | Houdini 뷰포트 숨기기·템플릿 표시로 같은 결과 [미검증] |
| [Viewport Camera](https://support.marvelousdesigner.com/hc/en-us/articles/59790915241241-Viewport-Camera) | (2026.1) FBX·glTF 카메라 가져오기·내보내기, 주 카메라 지정, 카메라 삭제 | 범용 | 5 | 없음 | Houdini 카메라 노드와 FBX 입출력은 있다 [미검증]. velvet 출력 경로(5단계)에 카메라 포함 여부가 정해지지 않았다 |
| [[Fit Maps] Strain Map](https://support.marvelousdesigner.com/hc/en-us/articles/56518392287513--Fit-Maps-Strain-Map) | Strain 맵(Alt+7): Global/Fabric 기준, 원단별 늘어남 한계, 점을 눌러 방향·실제 늘어남·힘 보기 | 의상 고유 | 4 | 없음 |  |
| [Quick Pinch /Advanced Pinch with Soft Selection](https://support.marvelousdesigner.com/hc/en-us/articles/47358163705369-Quick-Pinch-Advanced-Pinch-with-Soft-Selection) | 시뮬레이션 중 Quick Pinch(Q, 한 점 끌기)와 Advanced Pinch(감쇠 모양·거리·세기, 표면/직선 거리, 선택 패턴만) | 의상 고유 | 1 | 만듦 | Garment Sim의 Pinch 폴더: `pinchmode`(Quick: 누른 곳에 가장 가까운 한 점, Advanced), `grabradius`, `falloff`(smooth/linear/bell/constant), `pinchstrength`(0~1), `pinchdist`(Along the Surface: 메시 모서리와 재봉선을 따라가는 Dijkstra 거리 / Straight), `pinchselectedonly`(고른 패널, 없으면 누른 패널만). 우클릭 메뉴에서도 Quick/Advanced를 바꾼다. 솔버 프로토콜(garment_link.py)이 점마다 목표와 가중치를 받아 가중치 1은 운동학적으로, 1 미만은 가중치×1e4 N/m 스프링으로 끈다. 실제 메시+솔버 검증(test_sew_gizmo.py, 맨몸 대역 위 티셔츠, 5 cm 들기 45프레임): Straight는 15 cm 안 뒷판 86점을 함께 들어 0.0500 m, Surface는 뒷판을 안 잡아 0.0082 m; 옆 재봉선에서 Surface는 뒷판 38점까지 잡고, Selected Panels Only는 앞판 42점만 잡아 뒷판 먼 쪽이 0.0366 m(잡을 때 0.0500); 세기 0.4는 0.0200 m; smooth 감쇠에서 가중치 0.25~0.45 점은 0.0174 m(constant 0.0500); Quick은 한 점이 0.0500 m. 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [3D Window Display Icons](https://support.marvelousdesigner.com/hc/en-us/articles/47358200025497-3D-Window-Display-Icons) | 3D 창 표시 아이콘: Quality·Schematic 렌더, 옷·재봉선·내부 선·그래픽·3D 펜·실·핀·세분·치수·토폴로지 표시, 부자재 표시, 아바타·배치 포인트·관절·치수 표시, 표면 방식(Alt+1~6), 와이어, 핏 맵, 조명·바람·그림자·격자·통계 | 범용 | 1 | 일부 | Garment Sim의 Display 폴더와 3D 도구 우클릭 Display 메뉴: Show Garment, Show Avatar, Show Arrangement Points(Arrangement Point Size 크기의 구), Show Sewing Lines(꿰맨 점 쌍마다 선; 티셔츠 62쌍 62선, 시뮬레이션 중에는 솔버 프레임마다 지금의 옷에서 다시 그림), Show Statistics, 3D Surface Solid / Wireframe / Translucent(옷 정점 Alpha 0.35, 아바타는 제 값). 옷 오브젝트의 VIEW 노드가 표시 플래그를, OUT이 렌더 플래그를 가져 렌더·출력은 옷만이다(`tests/test_ui_hud.py display3d`). 아이콘 막대가 아니라 메뉴·파라미터이고, Quality·Schematic 렌더, 내부 선·그래픽·핀·치수·관절·핏 맵 표시, 바람·그림자 표시가 없다. 격자·조명은 Houdini 뷰포트 표시로 된다 [미검증] |
| [Schematic Render (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358149166233-Schematic-Render-Ver-2025-0) | (2025.0) Schematic Render: 옷을 도식화 선화처럼 그리기(실루엣·재봉선·내부 선·톱스티치 선 두께와 색) | 범용 | 후 | 없음 |  |
| [Adjust Avatar Joints](https://support.marvelousdesigner.com/hc/en-us/articles/47358215209881-Adjust-Avatar-Joints) | 아바타 관절 표시(Shift+X), 관절 크기, 관절 이름, Property Editor에서 관절 위치·회전 수치 입력과 키 | 범용 | 4 | 없음 | 아바타는 메시 입력뿐이고 관절을 쓰지 않는다 |
| [Show Statistics (ver. 12.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358241042329-Show-Statistics-ver-12-1) | (12.1) 통계 표시: 점·변·삼각형 수, 패턴·재봉 수, 시뮬레이션 FPS와 단계별 시간 | 범용 | 1 | 만듦 | Garment Sim의 Show Statistics(기본 꺼짐)와 3D 도구 우클릭 Display 메뉴 토글이 뷰포트 정보 패널(`scene_viewer.hudInfo`)에 점·변·삼각형·패턴·재봉 수, 시뮬레이션 FPS(최근 2초 프레임), 솔버 스텝 시간(ms, garment_link 헤더), 솔버 상태를 0.25초마다 보여 준다. 실측(티셔츠 아닌 기본 두 패널): 점 1209, 변 3469, 삼각형 2262, 패턴 2, 재봉 4가 지오메트리에서 센 값과 같고, 시뮬레이션 중 57.7 frames/s, 스텝 11.49 ms(중앙값 11.50, 상한 60 frames/s; `tests/test_ui_hud.py stats`). Garment Chain / Workspace가 3D 창을 Select/Move 도구로 열어 MD처럼 3D 창에서 바로 켤 수 있다(GUI 실행으로 확인). 정보 패널은 Python 뷰어 스테이트 기능이라 다른 도구일 때는 보이지 않는다 |
| [Show/Hide Bond/Skive](https://support.marvelousdesigner.com/hc/en-us/articles/47358235854873-Show-Hide-Bond-Skive) | 3D 창 Bond/Skive 표시 켜고 끄기 | 의상 고유 | 후 | 없음 | Bond는 있다(Garment Mesh에 반투명 주황으로 늘 보임). 표시를 켜고 끄는 단추와 Skive는 없다 |
| [3D Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358233197593-3D-Window) | 3D 창 안내(시뮬레이션과 아바타 애니메이션을 하는 3D 영역) | 범용 | — | 만듦 | Garment Chain이 만드는 옷 뷰 |
| [Show Mesh](https://support.marvelousdesigner.com/hc/en-us/articles/47358238674841-Show-Mesh) | 2D·3D 창에서 옷 메시 구조 보기 | 범용 | — | 만듦 | Houdini 와이어프레임 표시로 된다 |
| [2D Environment setting: 2D Background image](https://support.marvelousdesigner.com/hc/en-us/articles/47358340840601-2D-Environment-setting-2D-Background-image) | 2D 창 배경 이미지 넣기(크기, 회전, 불투명도, 패턴 숨기기), 끌어 넣기 | 의상 고유 | 후 | 없음 | Houdini 뷰포트 배경 이미지(hou.GeometryViewportBackground) [문서 hom/hou/GeometryViewportBackground] |
| [Garment Fit Maps](https://support.marvelousdesigner.com/hc/en-us/articles/47358286228505-Garment-Fit-Maps) | Garment Fit 맵 4종(Stress, Strain, Fit, 압력점) | 의상 고유 | 4 | 없음 |  |
| [Show 3D Grid](https://support.marvelousdesigner.com/hc/en-us/articles/47358294714521-Show-3D-Grid) | 3D 격자 켜고 끄기 | 범용 | — | 만듦 | Houdini 뷰포트 격자 [미검증] |
| [Show 3D Shadow](https://support.marvelousdesigner.com/hc/en-us/articles/47358310999449-Show-3D-Shadow) | 아바타 그림자 켜고 끄기 | 범용 | — | 만듦 | Houdini 뷰포트 그림자 [미검증] |
| [Show / Hide 3D Color (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358311619225-Show-Hide-3D-Color-Ver-2024-1) | (2024.1) Freeze·Solidify·Strengthen·Layer·Subdivide 상태 색 켜고 끄기 | 의상 고유 | 4 | 없음 | 해당 상태들이 없다 |
| [Show 3D Garment Window Size](https://support.marvelousdesigner.com/hc/en-us/articles/47358321769497-Show-3D-Garment-Window-Size) | 3D 창 크기(픽셀) 표시(F9) | 범용 | — | 만듦 | Houdini 뷰포트 해상도 표시 [미검증] |
| [Skive](https://support.marvelousdesigner.com/hc/en-us/articles/47358373312921-Skive) | Skive: 패턴·내부 도형을 깎은 것처럼 무르게(0~100%) | 의상 고유 | 후 | 없음 |  |
| [Show Simulation Speed (Below ver.12.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358346474905-Show-Simulation-Speed-Below-ver-12-1) | (12.1 이전) 시뮬레이션 FPS 표시 | 범용 | 1 | 만듦 | 위 Show Statistics의 Simulation Speed(frames/s)와 Step Time(ms) 줄이다(실측 57.7 frames/s, 11.49 ms) |
| [Show Camera](https://support.marvelousdesigner.com/hc/en-us/articles/47358363334681-Show-Camera) | FBX로 가져온 카메라 표시 | 범용 | 5 | 없음 |  |
| [Camera Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358382562713-Camera-Setting) | 기본 카메라 속성: 화각, Spherical/Absolute 방향, 근·원 클립 | 범용 | — | 만듦 | Houdini 뷰 카메라 설정 [미검증] |
| [Wind Controller Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358383927065-Wind-Controller-Setting) | 바람 컨트롤러: 켜기, Spherical/Planar, 세기, 감쇠, 주기, 난류, 기즈모로 방향 | 의상 고유 | 4 | 없음 | 솔버에 바람이 없다 |
| [Wind Controller Setting (Above ver. 2024.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358369726233-Wind-Controller-Setting-Above-ver-2024-0) | (2024.0) 바람 여러 개, 무한 범위, 위치·회전 애니메이션 키 | 의상 고유 | 4 | 없음 |  |
| [Ground Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358402072985-Ground-Setting) | 바닥 충돌 켜고 끄기, 바닥 높이 | 의상 고유 | 1 | 만듦 | Garment Sim의 Ground(켜기, 기본 켬)와 Ground Height. 천은 바닥 위 Skin Offset에 놓인다(test_drape.py ground: 2.5 mm, Skin Offset 3 mm) |
| [Complete Nonlinear Simulation](https://support.marvelousdesigner.com/hc/en-us/articles/47358403695129-Complete-Nonlinear-Simulation) | Complete(Nonlinear) 시뮬레이션: 늘어남을 비선형으로 더 정확하게 | 의상 고유 | 후 | 없음 | Newton Style3D 모델의 비선형 옵션 여부 확인 필요 |
| [Zoom Extents All (3D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358424644121-Zoom-Extents-All-3D) | 3D 창에서 모든 패턴이 보이게 화면 맞춤 | 범용 | — | 만듦 | Houdini Home(H) [미검증] |

## 7. Open / Save

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Marvelous Designer File Format](https://support.marvelousdesigner.com/hc/en-us/articles/47358169252633-Marvelous-Designer-File-Format) | MD 파일 형식 목록: .zpac(옷), .zprj(프로젝트), .avt/.avte(아바타), .pos, .mtn, .zfab, .psp, .sst, .btn, .bth, .arr, .pan, .mea, .cmp, .cmt, .smp | 범용 | 후 | 일부 | velvet 작업은 .hip에 저장된다. .zprj 읽기는 계획서 3.1에 따라 만든다(아직 없음). MD 형식 쓰기는 제외 |
| [Project File (*.ZPrj) Open/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358219651225-Project-File-ZPrj-Open-Save) | .zprj 열기(불러올 대상 선택: 옷, 아바타, 3D State, 시점, 장면, 표시 설정)·저장·새 프로젝트, 2 GB 넘는 파일 압축 | 범용 | 후 | 일부 | 저장·새 장면은 Houdini .hip로 된다. .zprj 열기가 없다(패턴 윤곽·내부 선·재봉·3D 배치·원단 물성을 읽어 노드 체인으로 만드는 것이 목표). .zprj 쓰기는 제외 |
| [Project File (*.Zprj) Add](https://support.marvelousdesigner.com/hc/en-us/articles/47358236280985-Project-File-Zprj-Add) | .zprj의 옷·아바타를 현재 장면에 추가(X·Y·Z 위치 지정) | 범용 | 후 | 없음 | .zprj 읽기가 없다. 다른 .hip의 노드는 Houdini File > Merge로 가져온다 |
| [Project with Meta Data (*.ZPrj)/ Garment with Meta Data (*.zpac)](https://support.marvelousdesigner.com/hc/en-us/articles/47358266324377-Project-with-Meta-Data-ZPrj-Garment-with-Meta-Data-zpac) | 메타데이터(XML: 폴리곤·삼각형·점 수, 텍스처 수 등)와 턴테이블 이미지를 함께 저장 | 범용 | 후 | 없음 |  |
| [3D Garment (*.zpac) Open/Add/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358279381529-3D-Garment-zpac-Open-Add-Save) | .zpac 옷 열기·추가·저장, 선택한 옷만 저장(2025.1), 새 옷 | 범용 | 후 | 없음 | .zpac 읽기는 .zprj 읽기와 같은 파서로 만든다(없음). 쓰기는 제외 |
| [3D Garment (*.zpac) Add](https://support.marvelousdesigner.com/hc/en-us/articles/47358294683161-3D-Garment-zpac-Add) | .zpac 옷을 현재 옷에 추가(위치 지정) | 범용 | 후 | 없음 | 위와 같다 |
| [3D Garment Surface Textures - Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358310908441-3D-Garment-Surface-Textures-Save) | 옷에 쓰인 텍스처를 폴더로 저장(원래 크기/잘라서) | 범용 | 후 | 없음 | 텍스처가 없다 |
| [Avatar (*.avt) Open/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358320191897-Avatar-avt-Open-Save) | .avt 아바타 열기·저장(모델, 포즈, 모션, 액세서리, 바운딩 볼륨, 배치 포인트) | 결과만 맞춤 | 후 | 다름 | 아바타는 Houdini가 읽는 메시를 노드 입력으로 넣는다. .avt 읽기는 계획에 없다 ⚑ |
| [Avatar (*.avt) Add](https://support.marvelousdesigner.com/hc/en-us/articles/47358359735961-Avatar-avt-Add) | 아바타 추가: 여러 아바타, 갑옷·어깨 패드 같은 단단한 물체를 함께 쓰기 | 결과만 맞춤 | 4 | 일부 | 몸 입력에 여러 메시를 Merge하면 하나의 충돌체가 된다 [미검증]. 팔 없는 타원체로만 시험했다 |
| [Pose (*.pos) Open/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358350508697-Pose-pos-Open-Save) | 포즈(.pos) 열기·저장: 옷을 시뮬레이션하며 30프레임에 걸쳐 새 포즈로, 손 포즈만, 애니메이션 키로 남기기 | 결과만 맞춤 | 후 | 없음 | 아바타 포즈 변경과 그 사이 옷 시뮬레이션이 없다 |
| [Motion (*.mtn) Open/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358363172249-Motion-mtn-Open-Save) | 모션(.mtn) 열기·저장: 관절 회전/위치 적용, 시작 위치로 이동, T포즈에서 넘어가는 전환 애니메이션 | 결과만 맞춤 | 후 | 없음 |  |
| [Trim (*.trm) Open/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358353673753-Trim-trm-Open-Save) | Trim(.trm) 열기·저장: OBJ를 부자재로 저장하고 원래 위치/가운데로 불러오기 | 의상 고유 | 후 | 없음 |  |
| [3D Snapshot](https://support.marvelousdesigner.com/hc/en-us/articles/47358354219033-3D-Snapshot) | 3D 창 스냅샷(F10): 크기·해상도·투명 배경, 여러 시점을 한 장에 | 범용 | — | 만듦 | Houdini Flipbook·Render로 같은 결과 [미검증] |
| [Save User Setting as Configuration File](https://support.marvelousdesigner.com/hc/en-us/articles/47358379603609-Save-User-Setting-as-Configuration-File) | 사용자 설정을 파일로 저장·불러오기 | 범용 | — | 만듦 | Houdini 환경 설정 파일(houdini.env, 프리퍼런스 폴더) [미검증] |
| [3D Garment Information (ver4.1.0 and Above)](https://support.marvelousdesigner.com/hc/en-us/articles/47358392447001-3D-Garment-Information-ver4-1-0-and-Above) | 옷 정보(코드, 이름, 설명, 가격, 원단, 사이즈, 색, 분류, 메모) 쓰기·보기 | 범용 | 후 | 없음 |  |
| [Open Auto Save File (.Zpac or .Zprj)](https://support.marvelousdesigner.com/hc/en-us/articles/47358409002265-Open-Auto-Save-File-Zpac-or-Zprj) | 비정상 종료 후 자동 저장 파일 열기 | 범용 | — | 만듦 | Houdini 자동 저장·크래시 복구 파일 [미검증] |

## 8. Import / Export

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Import and Export Preset](https://support.marvelousdesigner.com/hc/en-us/articles/48920133557145-Import-and-Export-Preset) | (2025.1) 가져오기·내보내기 설정을 프리셋(JSON)으로 저장·공유 | 범용 | 5 | 만듦 | Houdini 노드 프리셋(Save Preset)으로 ROP·File 노드 설정을 저장한다 [미검증] |
| [VRM File](https://support.marvelousdesigner.com/hc/en-us/articles/55686146760089-VRM-File) | (2026.0) VRM 아바타 가져오기·내보내기(glTF 2.0 기반, 휴머노이드 뼈대) | 결과만 맞춤 | 5 | 없음 | 목적지가 VRChat이라 관련이 크다. Houdini 22 도움말을 "VRM"으로 찾으면 결과가 없다(내장 VRM 입출력 없음으로 본다) [문서 검색] |
| [glTG 2.0 (glTF/GLB) File (ver 2026.0)](https://support.marvelousdesigner.com/hc/en-us/articles/55686813557913-glTG-2-0-glTF-GLB-File-ver-2026-0) | (2026.0) glTF/GLB 가져오기(아바타·트림, 배치 포인트 자동 생성)·내보내기(단일/여러 물체, 두께, 통합 UV, 조명, 옷·관절·캐시 애니메이션, 키 굽기) | 결과만 맞춤 | 5 | 없음 | Houdini에 glTF SOP·ROP, KineFX glTF Character Import / ROP glTF Character Output(스킨 캐릭터)이 있다 [문서 io/gltf, nodes/sop/kinefx--rop_gltfcharacteroutput]. velvet 출력 경로에 넣을지는 5단계에서 정한다 |
| [Compatible File Format](https://support.marvelousdesigner.com/hc/en-us/articles/47358199862553-Compatible-File-Format) | 지원 형식 표: FBX, OBJ, Alembic, COLLADA, USD, USDZ, 캐시(mc/pc2/mdd), LXO, PNG, 텍스처, Substance | 결과만 맞춤 | 5 | 일부 | 아바타 입력은 Houdini가 읽는 형식이면 된다. 옷 출력은 SOP 출력 하나뿐이고 형식별 내보내기 설정이 없다 |
| [3D File (OBJ) Import/Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358223288601-3D-File-OBJ-Import-Export) | OBJ 가져오기(아바타·트림·옷·모프 타깃, UV로 2D 패턴 만들기, 축 변환, 바닥 맞춤)·내보내기(선택, 단일/여러 물체, 재봉 용접/분리, 두께, 통합 UV, 텍스처, 내부 선, 메타데이터) | 결과만 맞춤 | 5 | 일부 | OBJ 아바타는 File SOP로 몸 입력에 넣을 수 있다 [미검증]. 메시를 옷으로 가져오기, UV에서 패턴 만들기, 모프 타깃, 옷 쪽 내보내기 설정이 없다 |
| [3D File (FBX) Import/Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358232885017-3D-File-FBX-Import-Export) | FBX 가져오기(아바타·트림·장면, 카메라, 관절·캐시 애니메이션, 배치 포인트·피팅 수트 자동 생성)·내보내기(아바타 리그 포함, 재봉 용접, 두께, 통합 UV, 관절·옷 애니메이션, 재질 이름) | 결과만 맞춤 | 5 | 없음 | 계획서 3.1: Unity에 임포트해 아바타에 입혀지면 닫힌다. ROP FBX Output은 있지만 velvet 출력 준비(용접, UV, 스킨 웨이트)가 없다 |
| [FILE: Export Joint Keyframe Animation with FBX](https://support.marvelousdesigner.com/hc/en-us/articles/47358220563737-FILE-Export-Joint-Keyframe-Animation-with-FBX) | FBX로 옷과 아바타 관절 애니메이션을 함께 내보내기(매 프레임 키) | 결과만 맞춤 | 5 | 없음 |  |
| [3D File (Alembic) Import/Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358253053081-3D-File-Alembic-Import-Export) | Alembic 가져오기·내보내기(HDF5/Ogawa, 용접, 두께, 근접 점 합치기, 아바타 포함, 현재 프레임만, Strain·Stress 정점 색) | 결과만 맞춤 | 5 | 없음 | Houdini Alembic ROP로 메시 캐시는 나간다 [미검증]. 옷 쪽 옵션과 응력 색이 없다 |
| [3D File (LXO) Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358306254233-3D-File-LXO-Export) | Modo용 LXO 내보내기 | 결과만 맞춤 | 후 | 없음 | Houdini 22 도움말에 LXO 출력이 없다(검색 결과 없음) ⚑ |
| [3D File (COLLADA) Import](https://support.marvelousdesigner.com/hc/en-us/articles/47358302910361-3D-File-COLLADA-Import) | OpenCOLLADA 가져오기(아바타·장면, 리그·스킨·애니메이션) | 결과만 맞춤 | 후 | 없음 | Houdini는 COLLADA 1.4.0 가져오기 명령(colladaimport)만 문서에 있다 [문서 commands/colladaimport]. 리그·스킨이 들어오는지는 확인하지 않았다 [미검증] |
| [Merge Vertex by Proximity at Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358323609369-Merge-Vertex-by-Proximity-at-Export) | 내보낼 때 재봉과 무관하게 가까운 점 합치기(합쳐질 점 빨강/파랑 미리보기) | 결과만 맞춤 | 5 | 없음 | Houdini Fuse SOP로 같은 결과 [미검증]. 미리보기 색은 없다 |
| [3D File (USD) Import/Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358305803673-3D-File-USD-Import-Export) | USD 가져오기·내보내기(용접, 두께, 통합 UV, 텍스처 크기, 이음매 채우기, 애니메이션 범위) | 결과만 맞춤 | 5 | 없음 | 계획서 3.1에 USD 출력이 들어 있다. Houdini Solaris로 나갈 수 있지만 velvet 출력 준비가 없다 |
| [USD file Compatibility (ver. 12.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358343098777-USD-file-Compatibility-ver-12-1) | (12.1) USD 호환: 아바타·트림·장면으로 가져오기, 프림 경로, 재질, 옷 시뮬레이션 데이터, 관절·캐시 애니메이션, USD Layer 창(작성 레이어, USDZ) | 결과만 맞춤 | 5 | 없음 | Houdini Solaris가 USD 레이어를 다룬다 [미검증] |
| [USD Export: Garment Simulation Data Option (2024.0.173)](https://support.marvelousdesigner.com/hc/en-us/articles/47358334956953-USD-Export-Garment-Simulation-Data-Option-2024-0-173) | (2024.0) USD에 Unreal Panel Cloth용 옷 시뮬레이션 데이터 포함 | 결과만 맞춤 | 후 | 없음 | 목적지(VRChat)와 관계가 적다 ⚑ |
| [Omniverse Connector](https://support.marvelousdesigner.com/hc/en-us/articles/47358361874329-Omniverse-Connector) | Omniverse Connector: Nucleus 서버 연결, 라이브 세션 참가, USD 레이어로 주고받기 | 결과만 맞춤 | 후 | 없음 | 외부 서비스 연동 ⚑ |
| [Animation Import](https://support.marvelousdesigner.com/hc/en-us/articles/47358364600601-Animation-Import) | 아바타 캐시 애니메이션 가져오기(.mc, .mcx, PC2, MDD), FPS, 시작 위치, 전환 애니메이션 | 결과만 맞춤 | 후 | 없음 | Houdini MDD SOP가 MDD 캐시를 읽는다 [문서 nodes/sop/mdd]. PC2·.mc는 도움말 검색에 없다. 움직이는 아바타에 옷 시뮬레이션이 따라가는 것은 없다 |
| [Cache Animation Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358355178393-Cache-Animation-Export) | 옷 캐시 애니메이션 내보내기(.mc, .mcx, PC2, MDD)와 용접·두께·UV 옵션 | 결과만 맞춤 | 5 | 없음 |  |
| [OBJ Sequence Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358384957209-OBJ-Sequence-Export) | 애니메이션을 프레임마다 OBJ로 내보내기(프레임 구간, 뼈 정보 JSON) | 결과만 맞춤 | 5 | 없음 | Houdini ROP Geometry로 프레임별 파일은 된다 [미검증]. 옷 애니메이션 녹화가 없다 |
| [Automatically Create Fitting Suit at Import](https://support.marvelousdesigner.com/hc/en-us/articles/47358401201433-Automatically-Create-Fitting-Suit-at-Import) | 두 팔 두 다리 아바타를 가져올 때 피팅 수트 자동 생성 | 결과만 맞춤 | 후 | 없음 |  |
| [File Sharing via CLO-SET (Above ver. 10)](https://support.marvelousdesigner.com/hc/en-us/articles/47358393385241-File-Sharing-via-CLO-SET-Above-ver-10) | CLO-SET에 프로젝트·옷·아바타 올려 공유 | 결과만 맞춤 | 후 | 없음 | MD 온라인 서비스 ⚑ |
| [Sansar Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358387837337-Sansar-Export) | Sansar(.samd) 내보내기 | 결과만 맞춤 | 후 | 없음 | 종료된 플랫폼용 형식 ⚑ |
| [GoZ for Mac](https://support.marvelousdesigner.com/hc/en-us/articles/47358395785625-GoZ-for-Mac) | GoZ for Mac(지원 중단 안내): ZBrush와 직접 주고받기, 내보내기·가져오기 설정 | 결과만 맞춤 | 후 | 없음 | macOS용 글이다 ⚑ |

## 9. Avatar

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Avatar IK Joint Mapping (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358133151385-Avatar-IK-Joint-Mapping-2025-0) | (2025.0) IK 관절 매핑: 필수·선택 관절, 자동 매핑(Daz, Mixamo, CC, MetaHuman), 대칭 매핑, T포즈 지정, .iks 저장 | 결과만 맞춤 | 후 | 없음 | Houdini KineFX(Map Points 등)로 같은 결과 [미검증]. velvet은 관절을 쓰지 않는다 |
| [Blend Shape Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/55654243482649-Blend-Shape-Avatar) | (2026.0) 블렌드 셰이프 아바타: 변형 파라미터 0~100 조절, 즐겨찾기, 키 애니메이션(2026.1), FBX·glTF·Alembic·USD 입출력 | 결과만 맞춤 | 후 | 없음 | VRChat 아바타는 블렌드 셰이프를 쓴다. Houdini에서 셰이프를 적용한 몸을 입력하면 된다 [미검증]. 셰이프를 바꾸는 동안 옷이 따라가는 것은 시험하지 않았다 |
| [Create Blend Shape (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000787487513-Create-Blend-Shape-ver-2026-2) | (2026.2) 같은 토폴로지 아바타 둘의 차이로 블렌드 셰이프 만들기, 관절 동기화, 적용·삭제·이름 바꾸기 | 결과만 맞춤 | 후 | 없음 | Houdini Blend Shapes SOP, KineFX Character Blend Shapes Add로 같은 결과 [문서 nodes/sop/blendshapes, nodes/sop/kinefx--characterblendshapesadd] |
| [MetaHuman Control Rig (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993030138393-MetaHuman-Control-Rig-ver-2026-2) | (2026.2) MetaHuman DNA 아바타의 몸 FK/IK와 얼굴 컨트롤 리그 | 결과만 맞춤 | — | 제외 | MetaHuman DNA 전용 기능 ⚑ |
| [MetaHuman DNA Importer](https://support.marvelousdesigner.com/hc/en-us/articles/51752244831897-MetaHuman-DNA-Importer) | MetaHuman DNA(.dna) 몸·머리 가져오기 | 결과만 맞춤 | — | 제외 | 목적지가 VRChat이라 관계가 적다 ⚑ |
| [Auto Convert to Motion (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358158495129-Auto-Convert-to-Motion-Ver-2025-0) | (2025.0) 외부 FBX 모션을 MD 기본 아바타용 모션으로 변환 | 결과만 맞춤 | — | 제외 | MD 기본 아바타 전용(계획서 3.1 MD 내장 콘텐츠) |
| [Avatar Editor (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358128221337-Avatar-Editor-ver-2025-0) | Avatar Editor: 체형 치수(실측 스캔 기반), 측정 테이프, 바운딩 볼륨·배치 포인트 편집, 피팅 수트, IK 관절 탭 | 결과만 맞춤 | 1 | 일부 | 체형 데이터는 제외(계획서 3.1). 바운딩 볼륨과 배치 포인트는 Garment Avatar의 파라미터로 편집한다(Fit to Avatar, 추가·삭제·이름·위치). 관절 탭, 측정 테이프, 피팅 수트가 없다. 측정은 Measure 섹션 줄에서 다룬다 |
| [Register Accessory: Hair/Shoes/Glasses/Earring/Hat .zacs (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358145246361-Register-Accessory-Hair-Shoes-Glasses-Earring-Hat-zacs-Ver-2025-0) | (2025.0) 머리카락·신발·안경·귀걸이·모자 메시를 액세서리(.zacs)로 등록, 리그 있는 액세서리(2026.0) | 결과만 맞춤 | 후 | 없음 | 아바타 쪽 충돌 물체는 몸 입력에 함께 넣으면 된다 [미검증] |
| [Avatar: Register Pose/Motion](https://support.marvelousdesigner.com/hc/en-us/articles/47358136418073-Avatar-Register-Pose-Motion) | FBX 애니메이션을 MD 템플릿 아바타용 포즈·모션으로 등록 | 결과만 맞춤 | — | 제외 | MD 기본 아바타 전용 |
| [Default Avatar Download Link](https://support.marvelousdesigner.com/hc/en-us/articles/47358177625881-Default-Avatar-Download-Link) | MD 기본 아바타 FBX 내려받기 링크 | 결과만 맞춤 | — | 제외 | MD 내장 콘텐츠 |
| [[Library] 18 Default MetaHuman Body Types Supported (ver 2024.0.173)](https://support.marvelousdesigner.com/hc/en-us/articles/47358187017113--Library-18-Default-MetaHuman-Body-Types-Supported-ver-2024-0-173) | 라이브러리의 MetaHuman 체형 18종(.avte) | 결과만 맞춤 | — | 제외 | MD 내장 콘텐츠 |
| [Auto Convert to Avatar (Ver. 2024.0 and above)](https://support.marvelousdesigner.com/hc/en-us/articles/47358210639897-Auto-Convert-to-Avatar-Ver-2024-0-and-above) | 외부 아바타를 MD 기본 아바타 형식(뼈대, 피부 스타일, 치수 편집 가능)으로 자동 변환 | 결과만 맞춤 | — | 제외 | MD 기본 아바타 체형·뼈대 데이터에 기댄다(계획서 3.1) |
| [[Size Editor] Adjust Avatar Size (ver. 10)](https://support.marvelousdesigner.com/hc/en-us/articles/47358221206297--Size-Editor-Adjust-Avatar-Size-ver-10) | Size Editor: 키·폭과 세부 치수로 실측 스캔 기반 체형 만들기 | 결과만 맞춤 | — | 제외 | 계획서 3.1에서 Avatar Size Editor 체형 데이터를 뺐다 |
| [Avatar Properties](https://support.marvelousdesigner.com/hc/en-us/articles/47358263976729-Avatar-Properties) | 아바타 속성: 피부 스타일, 눈 방향, Skin Offset, 정지·운동 마찰, 소프트 바디, 메시 세분, 재질, 점 수 | 의상 고유 | 1 | 일부 | Garment Sim의 Skin Offset, Avatar Static Friction·Avatar Kinetic Friction(따로, 몸과 바닥), Avatar-Cloth Collision 켜고 끄기가 있다(tests/test_sim_fabric.py). 피부 스타일, 눈 방향, 소프트 바디, 메시 세분, 재질이 없다 |
| [Avatar - Smooth and Division (ver.4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358298797849-Avatar-Smooth-and-Division-ver-4-2-0) | 아바타 표면 세분(1~3단계) | 의상 고유 | 후 | 없음 | Houdini Subdivide SOP를 몸 입력 앞에 두면 같은 결과 [미검증] |
| [[Property] Scale Avatars](https://support.marvelousdesigner.com/hc/en-us/articles/47358293035289--Property-Scale-Avatars) | OBJ·FBX 아바타를 기즈모나 수치로 크기 조절 | 범용 | — | 만듦 | 몸 입력 앞의 Transform SOP로 된다 |
| [Avatar Skin Offset Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358339835929-Avatar-Skin-Offset-Setting) | Skin Offset(몸과 옷 사이 거리, 기본 3 mm, 0~100) | 의상 고유 | 1 | 만듦 | Garment Sim의 Skin Offset(기본 3 mm, 0~100 mm). 접촉이 부드러워 천이 오프셋 안으로 조금 들어간다: 3 mm일 때 가장 가까운 점 0.8 mm(타원체)·2.0 mm(아바타), 12 mm일 때 11 mm(test_drape.py) |
| [Avatar Friction Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358326952601-Avatar-Friction-Setting) | 아바타 정지·운동 마찰 계수 | 의상 고유 | 1 | 만듦 | Garment Sim의 Avatar Static Friction·Avatar Kinetic Friction(기본 0.45, 0~2; 몸과 바닥). Newton 1.8의 몸-입자 마찰은 계수 하나(sqrt(soft_contact_mu × shape mu))에 서브스텝 안 미끄러짐에만 걸리므로, 접촉 커널(garment_contact.body_contact)을 고쳐 미끄러짐 속도에 따라 정지 → 운동 계수로 바꾸고(Stribeck 0.01 m/s), 첫 반복에서는 당기는 힘(관성 포함)으로 붙음/미끄러짐을 정하고, 직전 서브스텝에 미끄러지던 점은 그 속도 반대로 운동 마찰을 받는다. 천의 Friction과 sqrt(천 × 아바타)로 섞는다. 실측(20 cm 천): 20°에서 정지 0.52/운동 0.30(tan 20 = 0.36)이 0.2 mm 움직이고 31프레임에 멈추고, 0.30/0.30은 1.5 s에 0.390 m 미끄러진다. 35°에서 운동 마찰 0.30 대 0.67의 미끄러진 거리 비 1.82(쿨롱 1.77), 정지 0.52 < tan 35는 떨어져 나가 운동 마찰만큼 미끄러진다(0.6823 m 대 0.6827 m). MD 기본값은 확인하지 않았다(0.45는 Newton 예제 값) |
| [Avatar Materials](https://support.marvelousdesigner.com/hc/en-us/articles/47358328615705-Avatar-Materials) | 아바타 색, 텍스처, 스펙큘러, 발광, 불투명도 | 범용 | — | 만듦 | 몸 메시의 재질은 Houdini 재질로 준다 |
| [Avatar Right-Click Pop-Up Menu](https://support.marvelousdesigner.com/hc/en-us/articles/47358360352153-Avatar-Right-Click-Pop-Up-Menu) | 아바타 우클릭 메뉴: 모든 면 선택, 아바타와 옷 함께 선택(2026.2), 삭제, 가운데·바닥으로 이동, 관절 초기화, 굽 높이, 비활성화, 숨기기, 텍스처 새로 고침, USD 레이어 내보내기 | 범용 | 1 | 일부 | 3D 도구에서 아바타 위 우클릭은 아바타 메뉴만 띄운다(옷 위에서는 옷 메뉴): Hide/Show Avatar(Garment Sim Show Avatar), Deactivate/Activate Avatar Collision(Avatar-Cloth Collision), Move Avatar to Ground(가장 낮은 피부 점이 Ground Height에, 실측 -0.00000 m), Move Avatar to Center(경계 상자 중심이 Y축에, 0.00000 / 0.00000), Reset Avatar Transform(Garment Avatar의 Avatar Translate 0). 각각 실행 취소 1단계다(`tests/test_ui_hud.py avatar`, 피부만). 모든 면 선택, 아바타와 옷 함께 선택, 삭제, 관절 초기화, 굽 높이, 텍스처 새로 고침, USD 레이어 내보내기가 없다 |
| [Avatar/ Joints Right-Click Menu](https://support.marvelousdesigner.com/hc/en-us/articles/47358347146649-Avatar-Joints-Right-Click-Menu) | 아바타·관절 우클릭 메뉴: 위와 같은 항목에 관절 숨기기·전부 보이기 | 범용 | 1 | 일부 | 위 줄과 같다. 관절이 없다 |
| [Delete Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/47358377489305-Delete-Avatar) | 아바타 하나 삭제(실행 취소 가능) | 범용 | — | 만듦 | 몸 입력 노드를 지우거나 끊는다 |
| [Deactivate/Activate Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/47358400540697-Deactivate-Activate-Avatar) | 아바타 비활성화: 시뮬레이션이 아바타를 무시 | 의상 고유 | 4 | 없음 |  |
| [Move Avatars & Garments to Default Position](https://support.marvelousdesigner.com/hc/en-us/articles/47358401537945-Move-Avatars-Garments-to-Default-Position) | 아바타와 옷을 원점으로 | 범용 | — | 만듦 | Transform SOP로 된다 |
| [Adjust Avatar Location](https://support.marvelousdesigner.com/hc/en-us/articles/47358402406425-Adjust-Avatar-Location) | 골반 관절을 끌어 아바타 위치 옮기기 | 범용 | — | 만듦 | 몸 입력 앞의 Transform SOP로 된다 |
| [Select All Faces (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358387242265-Select-All-Faces-Above-ver4-2-0) | 아바타의 모든 면 선택 | 범용 | — | 만듦 | Houdini 선택 도구로 된다 |
| [Adjust Avatar Pose](https://support.marvelousdesigner.com/hc/en-us/articles/47358435037081-Adjust-Avatar-Pose) | 관절 FK 회전과 대칭, IK(전신/부분, 회전·이동 고정)로 아바타 포즈 잡기 | 결과만 맞춤 | 후 | 없음 | Houdini KineFX로 포즈를 잡은 몸을 입력할 수 있다 [미검증]. 포즈를 바꾸는 동안 옷이 따라가는 것은 없다 |
| [Morph Target with AVT Files](https://support.marvelousdesigner.com/hc/en-us/articles/47358431264537-Morph-Target-with-AVT-Files) | .avt를 모프 타깃으로 불러 포즈·체형 바꾸기 | 결과만 맞춤 | 후 | 없음 |  |
| [Change Pose by OBJ Morphing](https://support.marvelousdesigner.com/hc/en-us/articles/47358451017369-Change-Pose-by-OBJ-Morphing) | OBJ 모핑으로 포즈 바꾸기(프레임 수에 걸쳐 바뀌며 옷 시뮬레이션) | 결과만 맞춤 | 후 | 없음 | 몸 입력이 시간에 따라 바뀔 때 솔버가 따라가는지 시험하지 않았다 |
| [Change Pose by Collada's Joint Information](https://support.marvelousdesigner.com/hc/en-us/articles/47358445646489-Change-Pose-by-Collada-s-Joint-Information) | COLLADA 관절 정보로 포즈 바꾸기(.pos 저장 후 T포즈 아바타에 적용) | 결과만 맞춤 | 후 | 없음 |  |
| [Play Motion](https://support.marvelousdesigner.com/hc/en-us/articles/47358474847897-Play-Motion) | 포즈·모션 재생과 일시 정지(Play Motion) | 결과만 맞춤 | 후 | 없음 |  |

## 10. Measure

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Avatar Measure (above ver 10)](https://support.marvelousdesigner.com/hc/en-us/articles/47358154578585-Avatar-Measure-above-ver-10) | 아바타 둘레·길이·높이 측정(기본/표면 둘레, 기본/표면/직선 길이, 높이), Shift 수직·수평·45°, 패턴 선을 측정 테이프에 붙이기, 우클릭 삭제·대칭 복제·길이 표시 | 의상 고유 | 2 | 없음 | 몸 위의 측정 도구가 없다. 패턴 치수는 bbox() 참조로 몸을 따른다(다름, 실측) |
| [Create 3D Garment Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358215823257-Create-3D-Garment-Measure) | 3D 의상 직선·둘레 측정 만들기(Shift로 수직) | 의상 고유 | 2 | 없음 |  |
| [Edit 3D Garment Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358256302617-Edit-3D-Garment-Measure) | 3D 의상 측정 편집: 이름, 길이, 끝 사각형 폭, 원 지름 | 의상 고유 | 2 | 없음 |  |
| [Circumference Avatar Tape  (ver. 5.1.4)](https://support.marvelousdesigner.com/hc/en-us/articles/47358245043225-Circumference-Avatar-Tape-ver-5-1-4) | (5.1.4) 아바타 둘레 테이프: 클릭 세 번으로 둘레 기준선 | 의상 고유 | 2 | 없음 |  |
| [Linear Avatar Tape  (ver. 5.1.4)](https://support.marvelousdesigner.com/hc/en-us/articles/47358281835673-Linear-Avatar-Tape-ver-5-1-4) | (5.1.4) 아바타 직선 테이프: 클릭, 더블클릭으로 끝, Shift 안내선 | 의상 고유 | 2 | 없음 |  |
| [Delete Avatar Tape  (ver. 5.1.4)](https://support.marvelousdesigner.com/hc/en-us/articles/47358298422553-Delete-Avatar-Tape-ver-5-1-4) | (5.1.4) 아바타 테이프 선택(노랑) 후 Delete로 삭제 | 의상 고유 | 2 | 없음 |  |
| [AVATAR CREATING MEASUREMENT: Basic/Surface Circumference Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358339770905-AVATAR-CREATING-MEASUREMENT-Basic-Surface-Circumference-Measurement) | 아바타 기본/표면 둘레 측정: 두 점 클릭 후 마우스로 각도 정하고 클릭(보라색 임시선) | 의상 고유 | 2 | 없음 |  |
| [AVATAR CREATING MEASUREMENT: Height Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358356629785-AVATAR-CREATING-MEASUREMENT-Height-Measurement) | 아바타 높이 측정: 점 클릭, 바닥 사각형(연두)과 초록 선 | 의상 고유 | 2 | 없음 |  |
| [AVATAR CREATING MEASUREMENT: Basic/Surface Tape Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358321062041-AVATAR-CREATING-MEASUREMENT-Basic-Surface-Tape-Measurement) | 아바타 기본/표면 길이 측정: 여러 점 클릭, 더블클릭으로 끝 | 의상 고유 | 2 | 없음 |  |
| [AVATAR CREATING MEASUREMENT: Edit Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358335488537-AVATAR-CREATING-MEASUREMENT-Edit-Measurement) | Avatar Editor 측정 탭: 이름, 기본 길이, 종류, 표면 길이, 정보, 표시 | 의상 고유 | 2 | 없음 |  |
| [AVATAR MEASUREMENT SETTING: Open/Save Tape Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358374612889-AVATAR-MEASUREMENT-SETTING-Open-Save-Tape-Measure) | 측정 테이프를 .mea로 저장·열기 | 의상 고유 | 후 | 없음 | MD 전용 파일 형식. 읽기만 대상이 될 수 있다 ⚑ |
| [AVATAR MEASUREMENT SETTING: Rearrange Tape Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358338077209-AVATAR-MEASUREMENT-SETTING-Rearrange-Tape-Measure) | 아바타 크기에 맞춰 측정 테이프 다시 배치(Fit to Avatar) | 의상 고유 | 후 | 없음 |  |
| [AVATAR MEASUREMENT SETTING: Delete Tape Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358339438489-AVATAR-MEASUREMENT-SETTING-Delete-Tape-Measure) | Avatar Editor에서 측정 테이프 삭제 | 의상 고유 | 2 | 없음 |  |
| [AVATAR MEASUREMENT SETTING: Show/Hide Individual Tape Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358384439961-AVATAR-MEASUREMENT-SETTING-Show-Hide-Individual-Tape-Measure) | 측정 테이프 하나씩 보이기·숨기기(체크 상자) | 의상 고유 | 2 | 없음 |  |
| [AVATAR MEASUREMENT SETTING: Show/Hide All Tape Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358371020953-AVATAR-MEASUREMENT-SETTING-Show-Hide-All-Tape-Measure) | 측정 테이프 전부 보이기·숨기기(Display 메뉴) | 의상 고유 | 2 | 없음 |  |
| [AVATAR MEASUREMENT SETTING: Change Tape Measure Type](https://support.marvelousdesigner.com/hc/en-us/articles/47358372079769-AVATAR-MEASUREMENT-SETTING-Change-Tape-Measure-Type) | 측정 테이프 종류를 기본/표면으로 바꾸기 | 의상 고유 | 2 | 없음 |  |

## 11. Trim

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Hook & Loop  (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65019228314777-Hook-Loop-ver-2026-2) | (2026.2) 벨크로(Hook & Loop): 2D에서 테이프·모양 만들기(드래그, 클릭 대화상자, Shift 45°), 붙일 영역 지정, 시뮬레이션이 붙임, 활성·강도, 스타일, 모양 등록, USD 내보내기 | 의상 고유 | 후 | 없음 | 설치본 2026.1에 없다 |
| [OBJ TRIM: Simulation Status](https://support.marvelousdesigner.com/hc/en-us/articles/48955485213209-OBJ-TRIM-Simulation-Status) | (2025.0) 3D 부자재 시뮬레이션 상태: 고정(Freeze), 활성(중력), 비활성(충돌 안 함), 상태 색 | 의상 고유 | 2 | 없음 | 3D 부자재(단단한 물체)를 옷에 붙이는 기능이 없다 |
| [Trim Style Window (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358155635481-Trim-Style-Window-2025-0) | (2025.0) Object Browser 부자재 스타일: .trm/.obj/.fbx/.zip 추가, 복사, 할당, 3D 창에 끌어 놓고 붙이기 | 의상 고유 | 2 | 없음 |  |
| [Trims](https://support.marvelousdesigner.com/hc/en-us/articles/47358146261913-Trims) | 부자재: 옷 표면에 붙이기(Glue), 택으로 여러 점에 붙이기, 삭제, 크기 기즈모·수치, 강성(2024.2), 우클릭 메뉴(복사·대칭 붙여넣기·고정/활성/비활성·떼기·그룹·숨기기·USD 레이어), 애니메이션 기록 | 의상 고유 | 2 | 없음 |  |
| [Trim Style Window (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358161655705-Trim-Style-Window-Ver-2024-1) | (2024.1) 부자재 스타일 창: 추가, 복사, 할당, 안 쓰는 스타일 지우기 | 의상 고유 | 2 | 없음 |  |
| [Trim Properties (ver. 2024.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358187139609-Trim-Properties-ver-2024-0) | (2024.0) 부자재 속성: 이름, Skin Offset, 정지·운동 마찰, 축별 크기, 무게, 충돌·충돌 두께, 재질, 폴리곤 줄이기 | 의상 고유 | 2 | 없음 |  |
| [OBJ Trim Properties](https://support.marvelousdesigner.com/hc/en-us/articles/47358224060953-OBJ-Trim-Properties) | OBJ 부자재 속성: 이름, 크기, 무게(시뮬레이션 반영), 충돌·두께, 재질, 폴리곤 줄이기(2024.1) | 의상 고유 | 2 | 없음 |  |
| [Copy/Paste](https://support.marvelousdesigner.com/hc/en-us/articles/47358271173017-Copy-Paste) | 패턴·내부선 복사·붙여넣기(Ctrl+C/V): 커서를 따라오는 복제본, Shift 수직·수평·45°, 우클릭으로 간격·개수·위치 입력, 프로그램 사이 복사 | 의상 고유 | 2 | 없음 | 뷰어 스테이트에 복사·붙여넣기가 없다. Houdini 노드 복사는 패턴 하나 단위로 되지 않는다 [미검증] |
| [OBJ TRIM: Transform OBJ Trims](https://support.marvelousdesigner.com/hc/en-us/articles/47358265255833-OBJ-TRIM-Transform-OBJ-Trims) | OBJ 부자재 크기 바꾸기: 크기 기즈모 축·가운데 사각형, 속성 수치와 비율 유지 | 의상 고유 | 2 | 없음 |  |
| [OBJ TRIM: Glue OBJ Trim](https://support.marvelousdesigner.com/hc/en-us/articles/47358285834137-OBJ-TRIM-Glue-OBJ-Trim) | OBJ를 부자재로 가져와 옷에 붙이기(Glue), Esc 취소, 함께 시뮬레이션, 우클릭 삭제 | 의상 고유 | 2 | 없음 |  |
| [OBJ TRIM: Set OBJ Trim Weight](https://support.marvelousdesigner.com/hc/en-us/articles/47358293814937-OBJ-TRIM-Set-OBJ-Trim-Weight) | OBJ 부자재 무게를 시뮬레이션에 반영 | 의상 고유 | 2 | 없음 |  |

## 12. Scene and Props

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Scene and Props Properties (ver.2024.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358290160921-Scene-and-Props-Properties-ver-2024-0) | (2024.0) Scene and Props 속성: 모델 종류, 충돌 켜기, 충돌 두께 0~100, 재질, 메시 종류, 점 수 | 범용 | 4 | 없음 | 솔버 충돌 물체는 몸 입력 하나뿐이다. 소품을 따로 충돌 물체로 넣는 입력과 두께 값이 없다 |

## 13. 2D Pattern Shape

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Pleats](https://support.marvelousdesigner.com/hc/en-us/articles/51752931944857-Pleats) | Pleats: 외곽선 위 기준선 두 점, 넣을 쪽 클릭, 대화상자(종류 Knife/Box/Accordion, 개수, 깊이, 간격, 방향, 접는 각), 바느질된 선이면 자동 재봉 | 의상 고유 | 3 | 없음 | 없다. Planar Pleat는 평평한 메시로만 시험했다 |
| [Polygon](https://support.marvelousdesigner.com/hc/en-us/articles/47358178952345-Polygon) | Polygon(H): 클릭, Ctrl 곡선점, Shift 수직·수평·45°, Delete로 마지막 점 취소, Esc/Ctrl+Z 전체 취소, 시작점 클릭으로 닫기, 우클릭 길이 입력과 대칭 만들기(Local/X/Y) | 의상 고유 | 1 | 만듦 | 클릭, Ctrl 곡선점, Shift, Del, Esc, 시작점으로 닫기, 선마다 mm 길이 표시가 있다. 그리는 중 우클릭 메뉴 Length / Mirror Creation...이 Create Polygon 창(`hou.ui.readMultiInput`: Length mm, Mirror Creation off/local/x/y)을 연다. Length는 마지막 점에서 포인터 쪽으로 그 길이에 다음 점을 놓는다. Mirror Creation은 그리는 동안 거울 쪽을 초록 점선으로 함께 보여 주고, 시작점을 다시 누르면 두 쪽이 한 패널로 닫힌다(축 위의 점은 한 번만, 곡선점과 베지어 손잡이도 거울로). 축은 velvet 해석이다: Local은 시작점과 마지막 점을 잇는 선, X-Axis는 시작점을 지나는 수평선, Y-Axis는 시작점을 지나는 수직선. 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Rectangle](https://support.marvelousdesigner.com/hc/en-us/articles/47358203451673-Rectangle) | Rectangle(S): 드래그, Shift 정사각형, Ctrl 중심에서, 클릭하면 폭·높이(비율 연결) 대화상자 | 의상 고유 | 1 | 만듦 | 드래그, Shift 정사각형, Ctrl 중심에서가 있다. 드래그 없이 클릭하면 Create Rectangle 창(Width mm, Height mm, Lock Ratio on/off, 직전 값이 기본)이 열리고, 클릭한 곳이 사각형의 왼쪽 아래 모서리가 된다(놓는 기준점은 매뉴얼에 없어 velvet이 정했다). Lock Ratio가 켜져 있으면 바꾼 쪽 값이 보이던 비율대로 다른 쪽을 정한다. 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Ellipse](https://support.marvelousdesigner.com/hc/en-us/articles/47358225947545-Ellipse) | Ellipse: 드래그(Shift 원, Ctrl 중심), 클릭하면 지름·반지름·둘레 입력 | 의상 고유 | 후 | 없음 | 사다리의 옷에 꼭 필요하지 않다 |
| [Spiral](https://support.marvelousdesigner.com/hc/en-us/articles/47358247409817-Spiral) | Spiral: 반지름, 안·밖 길이, 끝 폭, 간격, 방향으로 나선 패턴 | 의상 고유 | 후 | 없음 |  |
| [Trace](https://support.marvelousdesigner.com/hc/en-us/articles/47358289149465-Trace) | Trace: 기준선·내부선을 골라 패턴, 내부 모양, 내부선으로 바꾸기(반 대칭 유지) | 의상 고유 | 2 | 일부 | Internal Lines ▶ Trace as a Pattern(제자리에 새 패널, 안에 든 내부 선·기준선 포함, Garment Arrange 자리 유지) / Trace as an Internal Shape(교차점에서 잘라 한 도형으로) / Trace as Internal Lines/Shapes(그대로, 기준선은 내부 선으로). 고른 내부 선·기준선을 쓴다. 반 대칭 패턴의 대칭 관계 유지와 외곽선을 골라 Trace하는 것은 없다(velvet에 반 대칭 패턴이 없다) |
| [Internal Polygon/Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358276422297-Internal-Polygon-Line) | Internal Polygon/Line: 패턴 안 클릭으로 내부선·내부 다각형, Ctrl 곡선, Shift 45°, 우클릭 길이·대칭·외곽까지 거리 입력, 더블클릭으로 끝 | 의상 고유 | 2 | 일부 | 도구 G Internal Polygon/Line: 패널 안 클릭으로 시작, Ctrl 곡선점, Shift 수평·수직·45°, 첫 점 클릭으로 닫힌 내부 도형, 더블클릭이나 Enter로 열린 내부 선, Del로 마지막 점 취소, Esc 취소. 그리는 중 우클릭 메뉴 Length / Mirror Creation...이 Create Internal Polygon/Line 창을 연다: Length(포인터 쪽으로 다음 점), Mirror Creation(Local / X-Axis / Y-Axis; 대칭 반쪽까지 닫힌 도형), Position(그린 것에서 외곽 좌·우·위·아래까지 mm, 바꾸면 옮김). 내부 선은 메시의 구속 변이 되고(삼각형이 선을 따라 갈림) 외곽 변처럼 번호가 있어 재봉할 수 있다. 시작점 없이 우클릭 창 값만으로 도형을 만드는 방식(2.5.0)은 없다 |
| [Internal Rectangle Tool](https://support.marvelousdesigner.com/hc/en-us/articles/47358286525209-Internal-Rectangle-Tool) | Internal Rectangle: 패턴 안 드래그(Shift·Ctrl), 클릭하면 폭·높이·외곽/중심 기준 위치 입력 | 의상 고유 | 2 | 만듦 | 도구 Internal Rectangle: 패널 안 드래그(Shift 정사각형, Ctrl 중심에서), 클릭하면 Create Internal Rectangle 창(Width·Height mm, Position Outline/Center와 Left·Right·Top·Bottom mm; 값을 바꾸면 그 거리로 옮김). 패널 밖에서는 만들지 않는다 |
| [Internal Ellipse](https://support.marvelousdesigner.com/hc/en-us/articles/47358322923161-Internal-Ellipse) | Internal Ellipse: 패턴 안 드래그(Shift 원, Ctrl 중심), 클릭하면 지름·반지름·둘레·위치 입력 | 의상 고유 | 2 | 만듦 | 도구 Internal Ellipse: 패널 안 드래그(Shift 원, Ctrl 중심에서), 클릭하면 창(Diameter Width·Height, Radius, Circumference mm, Position Outline/Center와 Left·Right·Top·Bottom). 네 베지어 호로 저장된다 |
| [Dart](https://support.marvelousdesigner.com/hc/en-us/articles/47358304858265-Dart) | Dart(내부 다트): 패턴 안 드래그, 클릭하면 좌·우 폭, 위·아래 높이, 외곽/중심 기준 위치 입력 | 의상 고유 | 2 | 만듦 | 도구 Dart: 패널 안 드래그, 클릭하면 Create Dart 창(Width Left·Right, Height Up·Down mm, Position Outline/Center와 Left·Right·Top·Bottom). 다트는 마름모 구멍으로 만들어지고 위·아래 다리 두 쌍이 바로 Garment Sew에 재봉된다(같은 실행 취소 1단계). 솔버 시험(test_internals 4절): 시작 옷 앞판의 50 mm 다트가 드레이핑 후 0.02 mm로 닫힘, 재봉 간격 0, 늘어남 1.30 이하 |
| [Segment Darts](https://support.marvelousdesigner.com/hc/en-us/articles/47358357640345-Segment-Darts) | Segment Darts: Edit Pattern 우클릭 Add Dart, 총 폭, 다리 폭, 끝 각도, 길이, 접는 방향, 다트 다듬기, 다트 캡, 선 길이 유지, 끝점을 끌어 길이 바꾸기, Convert Dart to Outline. 대화상자 열린 채 확대·이동(2026.2) | 의상 고유 | 2 | 만듦 | Edit Pattern(Z)에서 외곽 선분 우클릭 Segment Darts ▶ Add Dart... / Edit Dart... / Convert Dart to Outline. 창: Total Width, Arm Width, Angle, Length, Leg Length(바꾼 칸이 나머지를 정함), Flip Side, Fold To(start/end), Blending, Cap, Keep Line Length(off/start/end). 다리 두 개는 바로 재봉되고, Cap은 기준선으로 남는다. 끝점을 끌면 다리 길이의 호(초록 점선)에 붙고, 호에서 떨어지면 길이가 바뀐다. Convert Dart to Outline은 다트 정보만 놓아 다리가 보통 외곽 선분이 된다(점과 재봉은 남음). 솔버 시험: 밑단 세그먼트 다트(50 mm)가 0.00 mm로 닫힘. 창은 모달이라 열린 채 확대·이동(2026.2)은 안 된다 |
| [Create AI Bezier Curve](https://support.marvelousdesigner.com/hc/en-us/articles/47358334390809-Create-AI-Bezier-Curve) | Polygon/Internal Polygon에서 클릭-드래그로 베지어 손잡이 곡선(일러스트레이터 방식), 마지막 점 클릭으로 꺾기, Delete/Backspace 마지막 점 취소 | 의상 고유 | 1 | 만듦 | Polygon(H)에서 누른 채 끌면 그 점에 대칭 베지어 손잡이가 생기고(Shift: 45° 단위), 마지막 점을 다시 클릭하면 나가는 손잡이가 없어져 다음 선이 꺾이며(누른 채 끌면 나가는 손잡이만 새로), 첫 점에서 끌면 그 점의 손잡이를 만들며 닫는다. Delete/Backspace는 마지막 점을 취소한다. 손잡이는 Garment Pattern 데이터의 점 속성 hin/hout(점 기준 오프셋)이고 그 사이 구간은 3차 베지어로 샘플링된다. 손잡이 없는 패턴(곡선점 포함)은 전과 같은 선을 낸다(test_chain.py 기준 메시 일치). Internal Polygon/Line(G)은 Ctrl 곡선점만 있고 누른 채 끌어 베지어 손잡이를 만드는 것은 없다. 키·클릭은 열린 Houdini에서 아직 해 보지 않았다(논리와 이벤트 모의는 test_pattern.py) |
| [Create Smooth Curve](https://support.marvelousdesigner.com/hc/en-us/articles/47358352313881-Create-Smooth-Curve) | Smooth Curve: 두 점으로 기준선, 쪽 고르기, 기준선을 끌어 매끄러운 곡선으로 바꾸기, 범위 안 곡률 조절(2025.0, D 키, 우클릭 거리, Ctrl 곡선점 추가), 겹친 선 메뉴(2026.0), Enter 끝 | 의상 고유 | 2 | 일부 | Smooth Curve 도구와 따로 Create Smooth Curve 도구(메뉴 Pattern Edits ▶ Create Smooth Curve로도 켬). 점이나 선분을 클릭해 시작(선분이면 그 자리에 점 추가), 같은 외곽선·내부 선 위에서 끝을 클릭하면 기준선(파란 점선)이 생기고, 닫힌 외곽선이면 바꿀 쪽을 클릭해 고른다(주황 강조, 열린 선은 한쪽뿐). 기준선을 끌면 그 쪽이 기준선 위 매끄러운 곡선 하나가 되고 사이 점이 빠진다(빠진 선분의 재봉선은 같은 실행 취소 단계에서 지워짐). 범위 안 점·선분을 끌면 이웃 점이 거리 비례로 따라오고 D 키를 누르고 있으면 그 점만 움직인다. 우클릭 Moving Distance...로 마지막 드래그를 입력 거리로 다시, Ctrl+클릭은 곡선점, Delete는 한 단계 되돌리기, Enter는 끝, Esc는 전체 취소. 없는 것: 겹친 선 메뉴(2026.0). 시험: test_pattern_ops_sew 1·2절 |
| [Create Multiple Patterns or Internal Shapes and Input Intervals](https://support.marvelousdesigner.com/hc/en-us/articles/47358375200153-Create-Multiple-Patterns-or-Internal-Shapes-and-Input-Intervals) | 사각형·타원·내부 사각형·내부 타원을 클릭 대화상자에서 개수·간격·각도로 여러 개 만들기 | 의상 고유 | 후 | 없음 |  |
| [Fold/Sew Pleats](https://support.marvelousdesigner.com/hc/en-us/articles/47358364299033-Fold-Sew-Pleats) | Pleats Fold(접는 선 각도 표시: 노랑 바깥, 하늘 안), Pleats Sewing(주름 세 선분마다 재봉) | 의상 고유 | 3 | 없음 |  |
| [Slash & Spread](https://support.marvelousdesigner.com/hc/en-us/articles/47358405908633-Slash-Spread) | Slash & Spread: 자를 선(외곽선 두 점 또는 내부선), 돌릴 쪽, 드래그로 벌리기, 우클릭 거리·각도 입력, 양쪽 벌리기, 외곽선 다듬기 | 의상 고유 | 3 | 없음 | 플레어 스커트에 쓰인다 |
| [Create 2D Measurements](https://support.marvelousdesigner.com/hc/en-us/articles/47358466150041-Create-2D-Measurements) | 2D Measurements: 내부 모양·내부선·내부점에서 패턴 외곽까지 거리(외곽/중심 기준) 표시 | 의상 고유 | 2 | 만듦 | 내부 도형·선을 고르고 Properties... 또는 Internal Lines ▶ 2D Measurements...: To Outline(도형 가장자리에서) / To Center(중심에서) L R U D, 고른 내부 점(곡선점 포함)의 To Center. 보라 점선과 mm로 그린다. 위 2D 치수 줄 참고 |

## 14. Edit 2D Pattern

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Group Internal Lines and Shapes](https://support.marvelousdesigner.com/hc/en-us/articles/48977895500825-Group-Internal-Lines-and-Shapes) | (2025.1) 내부선·내부 모양 묶기(Ctrl+G)·풀기(Ctrl+Delete), 대칭 패턴 양쪽 반영, 복사·자르기·합치기에도 유지 | 의상 고유 | 후 | 없음 | 내부 선·도형은 있지만(2A) 묶기가 없다 |
| [Internal Line Variable Fold Angle](https://support.marvelousdesigner.com/hc/en-us/articles/59783425428121-Internal-Line-Variable-Fold-Angle) | (2026.1) 내부선 접는 각을 한쪽 끝에서 다른 끝으로 줄여 가기(Uniform/Variable, 방향 바꾸기) | 의상 고유 | 후 | 없음 | 접는 각 자체가 없다(Sewing 섹션 Fold 줄) |
| [Repeat Last Action (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65138842723865-Repeat-Last-Action-ver-2026-2) | (2026.2) 마지막 명령 다시 실행(Shift+R), 기억하는 명령과 무시하는 명령 | 범용 | 후 | 없음 | 설치본 2026.1에 없다. Houdini에 같은 기능이 있는지 확인하지 않았다 [미검증] |
| [Select/Move/Transform Pattern](https://support.marvelousdesigner.com/hc/en-us/articles/47358185711257-Select-Move-Transform-Pattern) | Transform Pattern(A): 클릭 선택(노랑), Shift 여러 개, 박스 선택(Ctrl+드래그 2024.0), 드래그·화살표 이동, Shift/Ctrl 수직·수평·대각, 우클릭/F1 거리 입력, 박스 손잡이 크기, 회전점 회전, 피벗 더블클릭 | 의상 고유 | 1 | 일부 | 클릭 선택(노랑), Shift 여러 개, 빈 곳 드래그 박스(안에 다 든 패널), Ctrl+드래그 박스(닿는 패널 모두, 패널 위에서 시작해도), 드래그 이동(Shift 수직·수평·45°), 화살표 키(Shift 10배), F1과 우클릭 Move by Distance...(Distance mm는 마지막 이동 방향, 끄는 중이면 끄는 방향; X·Y mm), 삭제가 있다. 고른 패널을 둘러싼 박스에 크기 손잡이 8개(모서리·변, 반대쪽 기준, Shift 비율 유지), 박스 위 회전 손잡이(가운데 기준, Shift 15° 단위), 가운데 피벗(더블클릭으로 켜면 주황, 끌어 옮기고 크기·회전이 그 점 기준)이 있다. 없는 것: 이동 중 Ctrl로 기울기 방향 이동(매뉴얼이 어느 기울기인지 정하지 않았고, Ctrl+드래그는 박스 선택에 썼다). 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Stamp to Stacked Patterns (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65120173008281-Stamp-to-Stacked-Patterns-ver-2026-2) | (2026.2) 구멍·내부 모양을 겹친 패턴 전부에 찍기(2D/3D 배치 기준) | 의상 고유 | — | 제외 | 신발·가죽 제품용. 설치본에 없다 ⚑ |
| [Select/Move Point/Segment](https://support.marvelousdesigner.com/hc/en-us/articles/47358216311193-Select-Move-Point-Segment) | Edit Pattern(Z): 점·선분 클릭 선택(겹치면 메뉴), Shift 여러 개, 박스 선택, 드래그·화살표 이동, Shift/Ctrl 방향 고정, 우클릭/F1 이동 거리·X·Y 입력 | 의상 고유 | 1 | 일부 | 점·선분 클릭 선택, Shift 여러 개, 빈 곳 드래그 박스(안에 든 점과 두 끝이 다 든 선분, Shift 더하기), 드래그 이동(Shift 직선), 화살표 키(Shift 10배), F1과 우클릭 Move by Distance...(끄는 중 F1이면 그 이동을 되돌리고 끄는 방향으로 입력한 거리만큼; X·Y mm), 점 삭제, 선분 길이 표시가 있다. 포인터 밑에 점·선분이 여럿 겹치면 같은 곳을 다시 누를 때마다 다음 것을 고르고, 우클릭 Select Overlapping...이 목록(`hou.ui.selectFromList`)을 연다(MD는 클릭하면 바로 팝업). 없는 것: 이동 중 Ctrl로 기울기 방향 이동(매뉴얼이 정하지 않음). 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Transform Point/Segment](https://support.marvelousdesigner.com/hc/en-us/articles/47358256808857-Transform-Point-Segment) | Transform Point/Segment: 고른 점·선분을 박스로 이동·크기·회전 | 의상 고유 | 2 | 만듦 | Edit Pattern(Z)에서 점·선분을 둘 이상 고르면 그 둘레에 변환 상자가 생기고 크기 핸들(Shift 비율 유지)과 회전 핸들로 고른 점만 바꾼다(실행 취소 1단계). 시험: test_pattern_ops_sew 2절 |
| [Polygon Lasso Selection](https://support.marvelousdesigner.com/hc/en-us/articles/47358260273177-Polygon-Lasso-Selection) | 다각형 올가미 선택: 더블클릭 후 클릭으로 둘러 패턴·선·재봉선·스티치·단추 고르기 | 의상 고유 | 2 | 만듦 | Transform Pattern(A)·Edit Pattern(Z)·Edit Sewing(B)에서 빈 곳을 더블클릭하면 그 자리를 첫 꼭짓점으로 다각형 올가미가 시작된다(우클릭 Polygon Lasso Selection으로도). 클릭으로 꼭짓점, 첫 점 클릭이나 Enter로 닫으면 패턴(A)·점과 양끝이 안에 든 선분(Z)·반쪽이 안에 든 재봉선(B, 숨긴 재봉선 제외)이 골라지고 Shift는 더하기, Esc는 취소. 스티치·단추는 velvet에 아직 그 대상이 없어 고를 것이 없다. 시험: test_pattern_ops_sew 1·2·3절 |
| [Invert Selection](https://support.marvelousdesigner.com/hc/en-us/articles/47358289338393-Invert-Selection) | 선택 반전(우클릭, Edit 메뉴) | 의상 고유 | 2 | 만듦 | 우클릭 Invert Selection: Transform Pattern은 패널, Edit Pattern은 점·선분, Edit Sewing은 재봉선을 뒤집어 고른다(잠긴 것 제외). 시험: test_pattern_ops_sew 2·3절 |
| [Add Pattern Thickness](https://support.marvelousdesigner.com/hc/en-us/articles/47358238232985-Add-Pattern-Thickness) | 패턴 두께 표현: 추가 두께, 돌출 방향(양쪽/앞/뒤), 앞·뒤·솔기 면, 옆면 곡률·분할, UV 펼치기, 메시 방식(삼각/쿼드 최적/쿼드 격자), 면·점 수 | 의상 고유 | 5 | 없음 | 두께를 내보낼지는 Unity 쪽 요구에 달렸다. 없다 |
| [Delete](https://support.marvelousdesigner.com/hc/en-us/articles/47358279215129-Delete) | Delete: 우클릭 메뉴로 점·선·내부 모양·패턴 지우기 | 의상 고유 | 1 | 만듦 | Transform Pattern에서 패널, Edit Pattern에서 점과 선분을 Delete 키나 우클릭 메뉴 Delete로 지운다. 우클릭은 포인터 밑의 점·선분·패널을 먼저 고른다. 선분을 지우면 두 끝이 그 가운데의 코너 하나로 합쳐지고(끝 코너의 id를 남겨 다음 선분의 재봉 참조를 지킴) 패널은 닫힌 채 남는다. 점이 3개보다 적어질 삼각형은 지우지 않고 남긴 수를 알린다. 내부 모양은 velvet에 아직 없다(2단계 Internal 줄). 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [2D Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358246789529-2D-Window) | 2D 창: 패턴 그리기, 재봉선, 텍스처 편집을 하는 2D 공간 | 의상 고유 | 1 | 일부 | Garment Chain(작업 공간 켬)과 Garment Workspace 셸프 도구가 Scene View 하나를 좌우로 나눠, 왼쪽을 패턴 오브젝트에 고정한 Front 직교 뷰(재봉 도구 garment_sew_pick 켬, Network Editor도 패턴 네트워크)로, 오른쪽을 옷 오브젝트에 고정한 Perspective 뷰(Select/Move 도구 garment_shape_drag, VIEW 표시)로 만든다. GUI Houdini에서 실제로 실행해 확인했다(`research/garment_probes/zl_workspace_gui.py`: 두 뷰 분할 0.5, 각자 고정, 뷰 종류·도구·표시 노드, 10초 뒤 드레이핑 298프레임; 뷰포트 화면 `zl_workspace_gui_0_pattern.png`, `_1_garment.png`). 이 실행에서 Garment Sew 우클릭 메뉴가 메뉴 스크립트 구문 오류로 만들어지지 않던 것과 Show Sewing Lines가 시뮬레이션을 따라가지 않던 것을 찾아 고쳤다. 2D 창은 Houdini 뷰포트(직교 Front)이고 MD처럼 전용 2D 창이 아니다. 텍스처 편집은 없다 |
| [Clone as Pattern/Internal Shape](https://support.marvelousdesigner.com/hc/en-us/articles/47358332785689-Clone-as-Pattern-Internal-Shape) | Clone as Pattern(내부 모양을 패턴으로, 재봉 포함 12.2) / Clone as Internal Shape | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Clone as Pattern / Clone as Pattern (With Sewing) / Clone as Internal Shape: 복제가 포인터를 따라오고 클릭하면 놓인다. With Sewing은 새 패널의 변을 원래 내부 도형의 변에 재봉한다. Clone as Internal Shape는 고른 패널 외곽을 클릭한 패널의 내부 도형으로 놓는다 |
| [Offset Pattern Outline](https://support.marvelousdesigner.com/hc/en-us/articles/47358359572121-Offset-Pattern-Outline) | Offset Pattern Outline: 외곽선 늘이기·줄이기, 거리, 개수, 원래 자리에 내부선, 옆 선분 방식, 모서리 방식 | 의상 고유 | 2 | 만듦 | Pattern Edits ▶ Offset Pattern Outline...: Direction(Extend/Retract), Distance(mm), Number of Offsets(전체 거리를 알림), Create Internal Line(원래 외곽선 자리에 내부 선), Side Segment Type(Perpendicular/Extend Side Segments/Mirror), Corner(Default/Right Angled/Unfilled). Retract는 MD처럼 거리만 받는다. Edit Pattern에서 외곽 선분을 고르면 그 선분만 옮기고 옆 선분을 Side Segment Type대로 잇는다(옮긴 선분은 id를 지킴). 외곽선이 뒤집히는 거리는 거부한다. 시험: test_pattern_ops_sew 1·2절 |
| [Smooth Curve](https://support.marvelousdesigner.com/hc/en-us/articles/47358322811161-Smooth-Curve) | Smooth Curve(모서리 둥글리기): 모서리·곡선 선분 드래그, 우클릭 길이·곡률 입력 | 의상 고유 | 2 | 만듦 | Smooth Curve 도구: 외곽 모서리를 누르고 끌면 그 거리만큼 양쪽 선분을 따라 둥글리고(D 키: 드래그가 곡률), 둥근 선분을 끌면 원래 모서리에서 잰 길이로 다시 둥글린다(양끝 id 유지). 클릭이나 메뉴 Smooth Curve (Round Corner by Length)...는 Length·Curvature 창. 곡률 55.23 %는 원호(중간점 오차 0.3 mm 이내). 시험: test_pattern_ops_sew 1·2절 |
| [Optimize Curve Points](https://support.marvelousdesigner.com/hc/en-us/articles/47358361247385-Optimize-Curve-Points) | 곡선점 줄이기: 비율(%) 대화상자, 전체 또는 고른 선분 | 의상 고유 | 후 | 없음 |  |
| [Linked Editing](https://support.marvelousdesigner.com/hc/en-us/articles/47358366174233-Linked-Editing) | Linked Editing: 대칭(재봉 포함)·대칭·인스턴스로 복제해 함께 편집, 기존 짝에 적용, 해제 | 의상 고유 | 1 | 만듦 | Transform Pattern 우클릭 메뉴: Clone Pattern with Linked Editing ▶ Symmetric Pattern (with Sewing) / Symmetric Pattern / Instance Pattern(복제가 포인터를 따라오고 클릭하면 놓인다, 대칭 복제의 이름은 _l↔_r), Apply Linked Editing ▶ 같은 세 가지(고른 두 패널이 거울상·같은 모양인지 2% 안에서 확인하고, 아니면 거절), Remove Linked Editing. 링크는 Garment Pattern의 `link`·`linkto`·`linkkind` 속성에 저장된다. 한쪽의 점·곡선점·베지어 손잡이 이동, 점 추가·삭제, 선분 삭제, Split Line, Change Length가 저장될 때 짝 패널도 점 하나하나 다시 만들어진다(대칭은 거울로, 인스턴스는 그대로, 짝의 자리·방향은 유지). 패널을 통째로 옮기거나 돌리는 것은 따라가지 않는다. with Sewing은 복제·적용할 때 Garment Sew의 재봉을 거울 쪽에 복사하고, 재봉 도구(N)로 한쪽에 재봉을 더하거나 지우면 거울 쪽 재봉도 함께 더하고 지운다. 링크된 패널은 연한 파란 선으로 표시된다. Clone as Symmetric은 이제 Mirror SOP가 아니라 이 메뉴로 한다. 없는 것: Instance Pattern을 놓을 때 우클릭 Paste 창(간격·개수, '후' 단계 Create Multiple Patterns 줄과 같은 기능). 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Layer Clone](https://support.marvelousdesigner.com/hc/en-us/articles/47358338558745-Layer-Clone) | Layer Clone(Over/Under): 3D 상태 그대로 겹 복제하고 외곽·내부선을 서로 재봉 | 의상 고유 | 4 | 없음 |  |
| [Merge Symmetric Patterns](https://support.marvelousdesigner.com/hc/en-us/articles/47358369267481-Merge-Symmetric-Patterns) | 대칭 패턴 둘을 하나로 합치기(Merge) | 의상 고유 | 2 | 만듦 | Pattern Edits ▶ Merge Symmetric Patterns: Linked Editing 대칭 패널의 맞닿는 선분 하나를 고르면 두 반쪽이 한 패널이 되고 이음선은 기준선, 링크는 풀린다. 선분 위에 점이 있으면 거부한다. 시험: test_pattern_ops_sew 1·2절 |
| [Order](https://support.marvelousdesigner.com/hc/en-us/articles/47358400916761-Order) | 패턴·내부선 앞뒤 순서(앞으로, 맨 앞, 뒤로, 맨 뒤) | 의상 고유 | 후 | 없음 |  |
| [Rotate](https://support.marvelousdesigner.com/hc/en-us/articles/47358401906969-Rotate) | 회전: 박스 회전점 드래그, 우클릭 각도 입력, 시계·반시계 45°/90°, 선을 X·Y축에 맞추기, 다른 선에 평행 | 의상 고유 | 2 | 만듦 | 변환 상자의 회전 핸들 드래그(Shift 15°), Rotate...(각도 입력), 45°·90° CW/CCW, Align to X/Y Axis(메뉴 뒤 맞출 선 클릭), Parallel To(메뉴 뒤 기준선 클릭: 빨강으로 표시, 이어 돌릴 쪽 선 클릭). 고른 것이 내부 도형·선뿐이면 그것만 돈다. 시험: test_pattern_ops_sew 1·2절 |
| [Flip Horizontally/Vertically](https://support.marvelousdesigner.com/hc/en-us/articles/47358393347225-Flip-Horizontally-Vertically) | 2D 패턴 좌우·상하 뒤집기 | 의상 고유 | 2 | 만듦 | Pattern Edits ▶ Flip Horizontally/Vertically: 고른 패널을 상자 중심(고른 기준선이 있으면 그 선)으로 뒤집고 외곽선을 반시계로 다시 저장, 그 변의 재봉선이 따라간다(변 id 대응, Reverse 토글). 내부 도형·선만 골랐으면 그것만 뒤집는다. 시험: test_pattern_ops_sew 1·2절 |
| [Match 2D Pattern Measurements](https://support.marvelousdesigner.com/hc/en-us/articles/47358409839001-Match-2D-Pattern-Measurements) | Match Up: 두 패턴 선분을 시작·가운데·끝 기준으로 맞대기, 점끼리 맞대기, 선분 길이 맞추기(2024.0) | 의상 고유 | 2 | 만듦 | Match Up ▶ To Start/To Center/To End: 두 패턴의 선분 둘을 고르고 한쪽에서 우클릭하면 다른 패턴이 그 선분에 맞춰 옮겨진다(하나만 골랐으면 메뉴 뒤 목표 클릭). Point to Point: 점 둘을 고르면 우클릭한 점에 맞춘다. Match Measurement... 창: Match to(1/2), Direction(end/start/both), Measurement(mm, 기준 길이 표시·입력). 시험: test_pattern_ops_sew 1·2절 |
| [Align](https://support.marvelousdesigner.com/hc/en-us/articles/47358424845081-Align) | 패턴·내부 모양 정렬(왼쪽·가운데·오른쪽·위·중간·아래) | 의상 고유 | 후 | 없음 |  |
| [Flip Horizontally/Vertically](https://support.marvelousdesigner.com/hc/en-us/articles/47358424603161-Flip-Horizontally-Vertically) | 3D 창에서 패턴 좌우·상하 뒤집기(Y·X축 180°) | 의상 고유 | 1 | 만듦 | 배치 도구(Garment Arrange의 Arrange in Viewport, 상태 `garment_arrange_pick`)에서 패널을 고르고(Shift+클릭으로 여럿) 우클릭 메뉴 Flip Horizontally/Flip Vertically 또는 H/V 키를 누르면 패널이 자기 세로축(패턴 y)/가로축(패턴 x)에 대해, 패턴 bbox 중심이 놓인 자리를 지나며 180° 돈다. 거울상이 아닌 강체 회전이라(변 길이 그대로, 행렬식 +1) 겉면이 반대로 향하고 패턴 좌표·삼각형·재봉 점 쌍은 그대로다. 두 번 누르면 원래대로, 둘 다 켜면 겉면 축 180°. Garment Arrange 줄의 Flip Horizontally/Vertically에 저장되고, 시뮬레이션된 옷(실행 중 솔버, 멈춘 옷의 Kept Shape)은 드레이핑된 모양 그대로 돈다(`garment_shape.flip_panels`). 배치 포인트에 다시 놓으면 꺼진다. MD 매뉴얼에 이 메뉴의 단축키가 없어 H/V는 velvet 것이다. MD가 패턴 자기 축으로 도는지 월드 축으로 도는지는 MD를 조작해 보지 않았다 [미검증]. 논리와 스테이트 처리 함수(만든 마우스·키·메뉴 이벤트)는 test_arrange.py로 확인했고, 열린 Houdini의 실제 키와 우클릭 메뉴는 아직 해 보지 않았다 |
| [Distribute](https://support.marvelousdesigner.com/hc/en-us/articles/47358389046553-Distribute) | 패턴·내부선 가로·세로 간격 맞춰 나누기 | 의상 고유 | 후 | 없음 |  |
| [Delete All Overlapping Points](https://support.marvelousdesigner.com/hc/en-us/articles/47358418210457-Delete-All-Overlapping-Points) | 겹친 점 모두 지우기(자른 뒤 너무 가까운 점) | 의상 고유 | 후 | 없음 |  |
| [Convert to Hole/Internal Shape](https://support.marvelousdesigner.com/hc/en-us/articles/47358440603161-Convert-to-Hole-Internal-Shape) | 내부 모양을 구멍으로, 구멍을 내부 모양으로 바꾸기 | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Convert to Hole / Convert to Internal Shape(닫힌 내부 도형). 구멍은 Garment Mesh에서 삼각형이 빠지고(VEX_HOLES) 구멍 가장자리 변은 재봉할 수 있다 |
| [Add Point/Split Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358427280153-Add-Point-Split-Line) | Add Point/Split Line(X): 클릭으로 점 추가, 우클릭 Split Line(두 선 길이·비율, 길이 간격, 개수, 방향, 균등 나누기), 여러 선분 함께 | 의상 고유 | 1 | 만듦 | 클릭 점 추가(베지어 선분은 모양 유지)가 있다. 선분을 우클릭하면(X·Z) 그 선분이 골라지고 메뉴 Split Line...이 Split Line 창을 연다: Line 1·Line 2(mm, 우클릭한 곳 기준), Ratio of Line 1(%) 중 바꾼 칸으로 Split into Two Lines, Segment Length와 Number of Segments(0: 들어가는 만큼)로 Split by Length, Number of Segments로 Uniform Split, Direction(start/end/center). Z에서 고른 이웃 선분 여러 개는 한 선으로 나눈다. 곡선(Catmull-Rom) 선분은 베지어 손잡이로 바꿔 모양을 지킨 채 나눈다. center는 velvet 해석: 조각을 가운데에 두고 남는 길이를 양 끝이 나눠 가진다. 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Add Point to Intersection](https://support.marvelousdesigner.com/hc/en-us/articles/47358457784729-Add-Point-to-Intersection) | 교차점에 점 추가(우클릭 to Intersection / to Intersection (Selected)) | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Add Point ▶ to Intersection(고른 선분이 패널의 다른 선과 만나는 곳) / to Intersection (Selected)(고른 선분끼리만). 고른 선분 위에만 점이 생긴다(베지어 선분은 모양 유지) |
| [Change Length](https://support.marvelousdesigner.com/hc/en-us/articles/47358428215961-Change-Length) | Change Length: 선분 우클릭, 길이 입력과 고정 위치, 미리보기, 곡선점 고정(MD10) | 의상 고유 | 1 | 만듦 | 선분을 우클릭하면(Z) 그 선분이 골라지고 메뉴 Change Length...가 길이(mm)와 Lock Curve Points(on/off) 창을 연다(단추 Keep Start / Keep Middle / Keep End / Cancel이 고정 위치). 입력하면 바뀐 외곽선을 초록 점선으로 먼저 그리고 OK / Change / Cancel을 묻는다(OK 적용, Change 다시 입력, Cancel 원래대로). Lock Curve Points가 꺼져 있으면 곡선은 고정점 기준으로 비례해 늘고 줄며, 켜면 곡선점은 그대로 두고 끝 코너만 선 방향으로 움직여 길이를 맞춘다(이분법). 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Add Perpendicular Internal Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358458722457-Add-Perpendicular-Internal-Line) | 수직 내부선 추가: 점·선분 우클릭, X/Y/Local 각도, 길이, 외곽까지 늘이기, 반대 선분, 뒤집기 | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Add Perpendicular Internal Line...: 고른 점에서(Angle From X / Y / Local, Angle, Length, Extend to Outline, Opposite Segment, Reverse Direction) 또는 우클릭한 선분의 그 자리에서. 외곽 점·내부 점 모두 |
| [Offset as Internal Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358442871705-Offset-as-Internal-Line) | Offset as Internal Line: 개수, 거리(전체/선분별 2025.0), 기준 선, 방향, 양쪽, 외곽·내부선까지 늘이기, 두 외곽선 사이 곡선 따라 만들기 | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Offset as Internal Line...: Number of Lines, Distance(한 값: 모두 같은 간격, 쉼표로 여러 값: 선마다 따로), Offset From(previous/selected), Reverse Direction, Both Sides, Extend To(outline/internal). 외곽 전체를 고르면 닫힌 도형, 베지어 선분은 곡선점으로 모양을 따른다. Offset as Internal Line along Curved...: 고른 두 선(Shift로 이어진 여러 선분, 내부 선끼리도) 사이를 가로지르는 선을 Number of Offsets, Offset, Distance to Segment Edge, Reverse Direction, Opposite Segment, Straight Line, Perpendicular Direction으로 만든다(곡선은 양옆 외곽을 쿤스 보간으로 따름) |
| [Cut/ Cut & Sew](https://support.marvelousdesigner.com/hc/en-us/articles/47358433146393-Cut-Cut-Sew) | Cut / Cut & Sew: 내부선·내부 모양 우클릭으로 패턴 나누기, Cut & Sew는 나뉜 사이를 재봉, Trace 도구로 기준선 따라 | 의상 고유 | 2 | 만듦 | Edit Pattern(Z)·Transform Pattern(A)에서 내부 선·도형을 고르고 Internal Lines ▶ Cut / Cut & Sew(Cut Gap...으로 간격). 열린 선(외곽에서 외곽까지, 꺾인 선 포함)은 패널을 둘로, 닫힌 도형은 안쪽을 새 패널로 자르고 구멍을 남긴다. 원래 점 번호와 재봉은 조각을 따라가고, 새 조각은 Garment Arrange 자리를 유지한다. Cut & Sew는 자른 변끼리 재봉한다(실행 취소 1단계). 수치 선으로 자르던 Garment Cut 노드는 지웠다(2026-12-28). 솔버 시험: 뒷판을 Cut & Sew한 옷은 자른 곳이 0.01 mm로 닫히고, Cut만 한 옷은 재봉되지 않는다 |
| [Merge](https://support.marvelousdesigner.com/hc/en-us/articles/47358449042329-Merge) | Merge: 두 패턴 외곽선을 골라 하나로 합치기(원래 선은 기준선으로), 재봉선 우클릭 Merge | 의상 고유 | 2 | 만듦 | 두 패턴의 외곽 선분을 골라 Pattern Edits ▶ Merge, 또는 재봉 도구에서 재봉선 우클릭 Merge: 두 패널이 그 선을 따라 하나가 되고(떨어져 있으면 B를 옮겨 맞춤) 이음선은 기준선, 이음선의 재봉선은 지워지고 나머지는 패널 이름을 바꿔 남는다. 시험: test_pattern_ops_sew 1·2·3절 |
| [Unfold](https://support.marvelousdesigner.com/hc/en-us/articles/47358434063001-Unfold) | Unfold: 고른 선분을 축으로 반쪽 패턴을 펼쳐 하나로 | 의상 고유 | 2 | 만듦 | Pattern Edits ▶ Unfold: 고른 곧은 외곽 선분을 축으로 반쪽을 펼쳐 한 패널(그 선분과 재봉선은 사라짐). 닫힌 내부 도형의 곧은 선분이면 그 도형을 펼친다. 곡선 선분은 거부. 시험: test_pattern_ops_sew 1·2절 |
| [Unfold Symmetric Editing (with Sewing) (ver5.1.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358430239513-Unfold-Symmetric-Editing-with-Sewing-ver5-1-0) | (5.1.0) Unfold Symmetric Editing (with Sewing): 가운데 선 기준 대칭 편집, 연결 편집 해제 | 의상 고유 | 2 | 만듦 | Unfold Symmetric Editing (with Sewing): 펼친 두 반쪽이 거울로 묶여 한쪽 점을 옮기면 거울 점이 따라오고, 한쪽 재봉선은 다른 반쪽에 거울 재봉선이 생긴다. Remove Linked Editing으로 푼다. 시험: test_pattern_ops_sew 1·2절 |
| [Roll Up (ver. 12.2)](https://support.marvelousdesigner.com/hc/en-us/articles/47358444385689-Roll-Up-ver-12-2) | (12.2) Roll Up: 소매·바지 끝 선분을 1~3번, 10~200 mm씩 걷어 올리기, 3D 미리보기 초록 원 | 의상 고유 | 후 | 없음 |  |
| [Divide Internal Lines](https://support.marvelousdesigner.com/hc/en-us/articles/47358434772121-Divide-Internal-Lines) | 내부점·내부선 나누기(내부 모양에서 떼어 내기) | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Divide Internal Lines: 고른 내부 점에서 선을 나누거나(닫힌 도형은 그 점에서 열림) 고른 선분을 원래 선·도형에서 떼어 따로 선으로 만든다(닫힌 도형은 나머지가 열린 선으로) |
| [Extend/Trim & Add Point to Pattern Outline or Internal Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358445056025-Extend-Trim-Add-Point-to-Pattern-Outline-or-Internal-Line) | (MD10) 내부선을 외곽선·다른 내부선까지 늘이거나 자르고 점 추가 | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Extend/Trim & Add Point ▶ to Pattern Outline / to Internal Line: 고른 열린 끝점이 마지막 선분 방향으로 외곽선이나 가장 가까운 내부 선까지 늘어나거나 줄고, 닿은 선에 점이 생긴다 |
| [Replace as Pattern Outline](https://support.marvelousdesigner.com/hc/en-us/articles/47358473910937-Replace-as-Pattern-Outline) | 내부선으로 외곽선 바꾸기(원래 외곽선은 참조선으로) | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Replace as Pattern Outline: 양 끝이 외곽선에 닿은 내부 선과 외곽 선분 하나를 고르면, 그 선분이 든 쪽 외곽이 내부 선으로 바뀌고 원래 외곽은 기준선(참조선)으로 남는다 |
| [Align Points](https://support.marvelousdesigner.com/hc/en-us/articles/47358474236697-Align-Points) | 여러 점 정렬(왼쪽·가운데·오른쪽·위·중간·아래·점의 X/Y) | 의상 고유 | 후 | 없음 |  |
| [Edit AI Bezier Curve](https://support.marvelousdesigner.com/hc/en-us/articles/47358445584537-Edit-AI-Bezier-Curve) | AI 베지어 손잡이 편집: 손잡이 끝 드래그, Alt 한쪽만, Ctrl 각도 유지, Alt+드래그로 점을 베지어로, 손잡이 삭제 | 의상 고유 | 후 | 일부 | Edit Curvature(C)에서 손잡이 끝을 끌어 곡률을 바꾼다(Shift: 45° 단위, 두 손잡이가 일직선이던 점은 반대쪽이 따라 돈다). Alt 한쪽만, Ctrl 각도 유지, Alt+드래그 변환, 손잡이 삭제 메뉴는 없다(Delete All Curve Points가 선분의 손잡이를 지운다) |
| [Edit Curvature](https://support.marvelousdesigner.com/hc/en-us/articles/47358445809305-Edit-Curvature) | Edit Curvature(C): 직선을 끌면 양 끝에 베지어 손잡이가 생기며 휜다, 곡선을 끌어 곡률 바꾸기 | 의상 고유 | 1 | 만듦 | 선분(직선·곡선)을 누르고 끌면 곡선점을 넣지 않고 그 구간 양 끝 점(직선이면 두 코너)에 베지어 손잡이가 생기거나 바뀌어, 누른 곳이 포인터를 따라간다(Inkscape식 가중). 이 도구에서는 점 표시 대신 손잡이 선과 끝이 보이고, 손잡이 끝을 끌어 미세 조정한다. 굽힌 선분은 선택되어 Change Length(손잡이도 같은 비율), Delete All Curve Points(손잡이 제거), Add Point(모양 유지 분할), Garment Mesh·Garment Sew가 그대로 동작함을 test_pattern.py가 확인했다. 키·클릭은 열린 Houdini에서 아직 해 보지 않았다 |
| [Edit Curve Point](https://support.marvelousdesigner.com/hc/en-us/articles/47358435895065-Edit-Curve-Point) | Edit Curve Point(V): 선분 클릭으로 곡선점 추가, 우클릭 나누기(두 선 길이·비율, 길이, 균등), 드래그·화살표 이동, 우클릭 거리·X·Y 입력, 여러 점 함께 이동 | 의상 고유 | 1 | 만듦 | 선분 클릭으로 곡선점 추가, 드래그 이동이 있다. Shift+클릭과 빈 곳 박스로 곡선점 여러 개를 골라 함께 끌고, 화살표 키(Shift 10배)와 F1·우클릭 Move by Distance...(Distance·X·Y mm)로 옮긴다. 선분 우클릭 Split Line...이 곡선점으로 나눈다(두 선 길이·비율, 길이 간격·개수·방향 start/end/center, 균등; 선분은 한 선분으로 남는다). 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Delete Curve Point](https://support.marvelousdesigner.com/hc/en-us/articles/47358465615385-Delete-Curve-Point) | 곡선점 지우기: 우클릭 Delete 또는 Delete 키, 선분 우클릭 Delete All Curve Points | 의상 고유 | 1 | 만듦 | Edit Curve Point(V)에서 곡선점을 우클릭하면 그 점이 골라지고 메뉴 Delete나 Del 키로 지운다. Edit Pattern(Z)에서 선분을 바로 우클릭하면 그 선분이 골라지고 메뉴 Delete All Curve Points가 곡선점과 베지어 손잡이를 지워 곧게 한다. 키·클릭·우클릭 메뉴·대화상자는 열린 Houdini GUI에서 아직 해 보지 않았다(논리와 합성 마우스·키 이벤트, 대화상자 대역은 test_pattern.py) |
| [Convert: Curve Points & Segment Points](https://support.marvelousdesigner.com/hc/en-us/articles/47358462704665-Convert-Curve-Points-Segment-Points) | 고른 점을 곡선점↔선분점으로 바꾸기(곡선 유지 / 바꾸기만 2024.2) | 의상 고유 | 후 | 없음 |  |
| [Convert to Curve Point (AI Bezier Curve)](https://support.marvelousdesigner.com/hc/en-us/articles/47358446373017-Convert-to-Curve-Point-AI-Bezier-Curve) | AI 베지어 곡선을 자유 곡선점으로 바꾸기(곡률 유지) | 의상 고유 | 후 | 없음 |  |
| [Merge Points on Internal Lines](https://support.marvelousdesigner.com/hc/en-us/articles/47358466030745-Merge-Points-on-Internal-Lines) | 내부선 열린 점 합치기: 겹친 점 잇기, 한 점으로, 평균으로, 연장해 교차점에서 합치기 | 의상 고유 | 2 | 만듦 | Internal Lines ▶ Merge Points on Internal Lines ▶ Join Overlapping Points / Merge to Point(우클릭한 점으로) / Merge to Average / Intersect & Merge(두 끝을 기울기대로 늘이거나 줄여 만나는 곳에서): 내부 선의 두 열린 끝을 잇는다(한 선의 두 끝이면 닫힌 도형) |
| [Steam](https://support.marvelousdesigner.com/hc/en-us/articles/47358436596633-Steam) | Steam: 브러시로 천 일부 줄이기·늘이기(추가/제거 2026.0, 줄어듦, 크기, 단단함), 우클릭 지우기 | 의상 고유 | 후 | 없음 |  |
| [Trace as / Convert to Internal Shape](https://support.marvelousdesigner.com/hc/en-us/articles/47358466227225-Trace-as-Convert-to-Internal-Shape) | 3D 창 Edit Line에서 기준선·내부선을 내부 모양으로 따라 그리기·바꾸기 | 의상 고유 | 2 | 만듦 | 3D 도구(Garment Sim Select/Move) 우클릭 3D Edit Line: 옷 위 내부 선·기준선 근처를 클릭(Shift 여럿)해 고르고 Trace as an Internal Shape / Internal Lines, Convert to Internal Shape / Hole을 패턴 도구와 같은 편집으로 한다(구멍은 메시에서 잘려 나감). 시험: test_pattern_ops_sew 4절 |

## 15. Edit 3D Garment

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Brush Pinching](https://support.marvelousdesigner.com/hc/en-us/articles/59781111736345-Brush-Pinching) | (2026.1) Brush Pinching: 시뮬레이션 중 브러시 획을 따라 표면 집어 당기기(크기, 초점 반경, Lazy Distance, 세기, 안으로 밀기, 평균 반경) | 의상 고유 | 후 | 없음 |  |
| [Convert Pattern to: Trim, Accessory](https://support.marvelousdesigner.com/hc/en-us/articles/51753492522265-Convert-Pattern-to-Trim-Accessory) | 3D 패턴 우클릭 Convert ▶ 부자재(Trim) / 아바타 액세서리(.zacs) | 의상 고유 | 후 | 없음 |  |
| [Embossing (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64996963747225-Embossing-ver-2026-2) | (2026.2) Embossing: 닫힌 내부 모양을 메시에서 올리거나 들이기(방향, 면, 깊이, 경사 폭, 단면 C/S, 곡률, 해상도) | 의상 고유 | — | 제외 | 설치본 2026.1에 없다 ⚑ |
| [Fray (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64992856524185-Fray-ver-2026-2) | (2026.2) Fray: 외곽선·내부선 구간에 올 풀린 실(Fuzz, Loose Weft, Exposed) 기르기, 속성 탭, .zfray 프리셋, USD 내보내기 | 의상 고유 | — | 제외 | 설치본에 없다. 실 가닥은 VRChat 메시로 쓰기 어렵다 ⚑ |
| [Knot (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64992408103833-Knot-ver-2026-2) | (2026.2) Knot: 아바타 위에 매듭 곡선을 그리고 패턴을 배정해 묶기(조임, 미끄럼·비틀림 손잡이), .knot 저장 | 의상 고유 | — | 제외 | 설치본에 없다 ⚑ |
| [Lacing](https://support.marvelousdesigner.com/hc/en-us/articles/55655183639193-Lacing) | (2026.0) Lacing: 구멍을 차례로 클릭해 끈 경로, 끈 패턴 자동 생성, 방향 뒤집기·곡률(2026.1) | 의상 고유 | 후 | 없음 |  |
| [Pattern Archive](https://support.marvelousdesigner.com/hc/en-us/articles/55690089563417-Pattern-Archive) | 패턴 보관(Archive): 3D에서 숨기고 2D는 점선 외곽만 | 의상 고유 | 후 | 없음 |  |
| [Pinching Simulation Override](https://support.marvelousdesigner.com/hc/en-us/articles/59782132043289-Pinching-Simulation-Override) | (2026.1) Pinching Simulation Override: 집는 동안 시뮬레이션 속성 덮어쓰기, 휴지 형상 갱신·되돌리기 | 의상 고유 | 후 | 없음 |  |
| [Sculpt (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358157142297-Sculpt-Ver-2025-0) | (2025.0) Sculpt: 주름·풀기·조각·평탄·잡기·스탬프·집기 브러시, 세기·크기·초점·간격·깊이·알파·반전, 임시 재질, Shift+Q 패턴 보이기 | 의상 고유 | 후 | 없음 |  |
| [Seamline Rip](https://support.marvelousdesigner.com/hc/en-us/articles/59816167297433-Seamline-Rip) | (2026.1) Seamline Rip: 재봉선 구간을 찢어지게(저항), 올 풀림 표현, 되살리기 | 의상 고유 | — | 제외 | 찢어진 옷은 목적과 거리가 멀다 ⚑ |
| [Simulation Properties](https://support.marvelousdesigner.com/hc/en-us/articles/47358125463321-Simulation-Properties) | 시뮬레이션 속성: 프리셋(Normal/Animation/Fitting), Time Step, 프레임당 횟수, CG 종료 조건, 자기 충돌 횟수, 공기 저항, 중력(-9800), CPU 수, 비선형, 바닥·아바타·자기 충돌 검출, 교차 해결, 레이어 충돌 | 의상 고유 | 1 | 일부 | Garment Sim의 Simulation Properties 폴더: Preset(Normal / Animation (Stable) / Fitting (Accurate Fabric), 고르면 아래 값을 채움), Time Step(기본 1/60 s), Simulations Per Frame(서브스텝), Nonlinear Iterations, CG Iterations, Nonlinear Simulation, Air Damping, Gravity, Ground, Avatar-Cloth Collision, Cloth Against Cloth, Skin Offset. 바뀐 값이 솔버 프로세스의 'solver ready' 줄에 그대로 나온다. 실측: Air Damping 4가 자유 낙하를 예측 0.6089 m에 대해 0.6112 m로 줄인다. 프리셋 값은 MD 수치가 아니라 같은 방향(Animation은 서브스텝 20과 감쇠, Fitting은 반복 10·CG 20)으로 정했다. CG 종료 조건(오차), 자기 충돌 횟수, CPU 수, 교차 해결, 레이어 충돌이 없다 |
| [Select/Move (3D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358168697497-Select-Move-3D) | Select/Move(3D): 시뮬레이션 중 드래그하면 옷이 자연스럽게 따라오고, 시뮬레이션이 꺼져 있으면 패턴 배치 모드로 패턴째 이동 | 의상 고유 | 1 | 만듦 | Garment Sim의 Select/Move in Viewport와 Drag Cloth in Viewport는 같은 3D 도구다. 시뮬레이션 중(Space 또는 메뉴로 켜고 끈다) 드래그하면 Pinch 설정대로 옷을 끈다(5,777점에서 50 fps, 지연 중앙값 37 ms [실측 GUI], 이전 끌기). 시뮬레이션이 꺼져 있으면 패널을 클릭해 고르고 기즈모로 패턴째 옮기며, 결과가 Garment Arrange의 Direct Positioning과 Kept Shape에 함께 들어간다(한 번의 실행 취소). 시뮬레이션한 적 없는 옷은 배치만 바뀐다. 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [Copy/Paste Patterns (3D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358196143513-Copy-Paste-Patterns-3D) | 3D 창 패턴 복사·붙여넣기(Ctrl+C/V), 대칭 붙여넣기(Ctrl+R), 번호 자동 부여 | 의상 고유 | 2 | 만듦 | Garment Sim 3D 도구(Select/Move)에서 고른 패널을 Ctrl+C로 복사하고 Ctrl+V로 붙인다(우클릭 Edit 3D 메뉴 Copy / Paste / Paste Symmetrically도). 이름은 번호가 붙고(front1, front2) 점·내부 모양 id는 새로 받으며 테이프·결은 따라간다. 패턴은 모든 패널 오른쪽에 놓이고, 3D는 복사한 시뮬레이션 모양 그대로 Paste Offset(기본 X 50 mm) 옆에 놓이며 Garment Arrange에 Direct Positioning 줄이 생긴다. Ctrl+R은 외곽선을 거꾸로 돌려(반시계 유지) 거울 패턴을 만들고, 3D는 아바타 상자 가운데 X 평면에 거울한다. 실측: 붙인 모양의 오차 5.9e-8 m, 거울 5.95e-8 m. 시험: test_fold_bond_fabric edit3d절 |
| [Fold Arrangement](https://support.marvelousdesigner.com/hc/en-us/articles/47358260153881-Fold-Arrangement) | Fold Arrangement: 내부선을 골라 접기 기즈모로 접기(대칭이면 함께, 시뮬레이션 뒤에도) | 의상 고유 | 2 | 만듦 | 3D 도구 Fold Arrangement 모드(Edit 3D 메뉴): 내부선을 클릭해 고르고 위로 끌면 선을 축으로 작은 쪽이 픽셀당 0.5° 접힌다(끄는 동안 미리보기). 놓으면 메시가 접히고 그 접힘이 선의 Fold Angle이 된다. 대칭 패턴의 짝 선도 함께 접히고(Symmetric 편집 링크), 시뮬레이션 뒤에는 남긴 모양 위에서 접는다. 메뉴 실행은 Fold Arrangement Angle만큼. 실측: 120 px 끌어 211.2° → 151.2°(저장 151.2°), 대칭 짝 90°/90°와 거울 오차 2 mm 아래, GPU 시뮬레이션으로 접힌 92°를 30° 펴서 122°. 시험: test_fold_bond_fabric edit3d·sym·fold절 |
| [Simulation](https://support.marvelousdesigner.com/hc/en-us/articles/47358232630937-Simulation) | Simulate: 중력으로 아바타 위에 드레이프, 켜면 Select/Move로 바뀜, 프리셋 Normal/Animation/Fitting, CPU/GPU, 대칭 집기 Ctrl+Q(2026.2), 즉시 멈춤(2025.2) | 의상 고유 | 1 | 일부 | Garment Sim이 Newton Style3D 별도 프로세스로 돈다. 켜고 끄기는 Enter·버튼·메뉴다(Space는 Houdini 보기 키라 다름). 솔기 클릭에서 닫힘까지 0.33 s(1,209점). 프리셋 Normal/Animation/Fitting은 Simulation Properties의 Preset이다. 대칭 집기: Garment Sim의 Symmetric Pinch(Ctrl+Q, 우클릭 메뉴)가 Linked Editing으로 대칭 연결된 패널의 거울 위치를 같은 세기로 함께 잡고 거울로 끈다(실측: 왼소매를 누르면 5 + 4점, 끌기 (0.03, 0.02) → 오른쪽 (−0.03, 0.02, −0.0003); 솔버에서 4 cm 들기에 무게 1 점이 목표에서 0.0000 m, 두 소매가 2.0 cm·2.4 cm 들림; tests/test_sew_gizmo.py). 열린 Houdini GUI에서 실제 키보드로는 해 보지 않았다. CPU/GPU 선택이 없다 |
| [Deactivate(Pattern & Sewing)/Activate](https://support.marvelousdesigner.com/hc/en-us/articles/47358273409945-Deactivate-Pattern-Sewing-Activate) | Deactivate (Pattern & Sewing)/Activate: 패턴과 연결 재봉선을 시뮬레이션에서 빼기(다른 패턴이 통과) | 의상 고유 | 4 | 없음 |  |
| [Deactivate (Pattern Only)/Activate](https://support.marvelousdesigner.com/hc/en-us/articles/47358262829849-Deactivate-Pattern-Only-Activate) | Deactivate (Pattern Only)/Activate: 패턴만 빼기 | 의상 고유 | 4 | 없음 |  |
| [Strengthen / Unstrengthen](https://support.marvelousdesigner.com/hc/en-us/articles/47358253657497-Strengthen-Unstrengthen) | Strengthen/Unstrengthen(Ctrl+H): 일시적으로 단단하게 해 접는 각을 깔끔하게(주황 표시) | 의상 고유 | 2 | 만듦 | Ctrl+H(Edit 3D 메뉴, 2D 메뉴도)로 고른 패널을 Strengthen / Unstrengthen 전환한다. Garment Mesh에서 주황으로 보이고, 솔버에서 그 삼각형의 늘어남·전단·굽힘이 10배다. GPU 실측(부드러운 정사각형을 상자에 걸침): 변형률 0.0134 → 0.0005, 가장 낮은 점 0.059 → 0.128 m(덜 처짐). 시험: test_fold_bond_fabric edit3d·stiff절 |
| [Freeze/Unfreeze](https://support.marvelousdesigner.com/hc/en-us/articles/47358315135897-Freeze-Unfreeze) | Freeze/Unfreeze: 패턴을 단단한 물체처럼 고정, 충돌은 유지(안쪽 옷을 얼리고 겉옷 드레이프) | 의상 고유 | 4 | 없음 |  |
| [Solidify](https://support.marvelousdesigner.com/hc/en-us/articles/47358310357529-Solidify) | Solidify: 패턴 단위로 드레이프 모양 유지, 세기 속성 | 의상 고유 | 4 | 없음 |  |
| [Press](https://support.marvelousdesigner.com/hc/en-us/articles/47358342363929-Press) | Press: 두 겹 가장자리를 눌러 납작하게(재봉선을 Turned 종류로) | 의상 고유 | 2 | 만듦 | 3D 도구 Press 모드(Edit 3D 메뉴): 재봉된 가장자리를 클릭하면 그 재봉선이 Turned가 되고 Pressed가 켜진다(다시 클릭하면 Pressed만 꺼짐, Garment Sew의 Pressed 파라미터와 같다). Pressed 재봉선은 360°로 당기는 접힘 스프링이 Turned의 4배이고, 재봉선에서 3 cm 안 삼각형의 굽힘이 20배라 다린 것처럼 납작하게 남는다. GPU 실측(받침 위 패널 밑으로 Turned된 10 cm 시접, 자기 무게로 처짐, 정지): 3 cm 지점 접힘 Turned 252.7° → Pressed 332.4°(360° 평평), 8 cm 지점 201.6° → 292.2°. 시험: test_fold_bond_fabric edit3d·press절 |
| [Flip Normal](https://support.marvelousdesigner.com/hc/en-us/articles/47358334132633-Flip-Normal) | Flip Normal: 패턴 천의 겉·안 뒤집기(접는 각도 함께) | 의상 고유 | 2 | 만듦 | Edit 3D 메뉴·2D 메뉴 Flip Normal: 고른 패널의 겉과 안을 바꾼다. Garment Mesh 삼각형 감김이 뒤집히고(reverse SOP), 그 패널 내부선의 Fold Angle과 그 위 재봉선의 접는 각이 360 − a가 되며(120 → 240, 90 → 270) 솔버 힌지의 앞면도 바뀐다. 다시 하면 돌아온다. GPU 실측: Fold Angle 90으로 접히던 선이 뒤집은 뒤 새 앞면에서 268.3°(같은 쪽으로 접힘). 시험: test_fold_bond_fabric edit3d·fold절 |
| [Auto Fitting](https://support.marvelousdesigner.com/hc/en-us/articles/47358335130649-Auto-Fitting) | Auto Fitting: 아바타에 Fitting Suit를 만들어 옷 크기를 자동으로 맞추기, Re-Drape 3D Arrangement(2025.0), Fitting Suit 보기 | 결과만 맞춤 | — | 제외 | MD 기본 아바타의 Fitting Suit 데이터에 기댄다. 다른 아바타로 옮기는 결과는 bbox() 참조로 패턴이 몸을 따르는 방식이 다르게 낸다(실측) |
| [Quadrangular / Triangular Mesh](https://support.marvelousdesigner.com/hc/en-us/articles/47358367597081-Quadrangular-Triangular-Mesh) | 3D 옷을 사각형/삼각형 메시로 바꾸기(Triangle, Quad Optimized, Quad Grid 2025.0) | 결과만 맞춤 | 5 | 일부 | 패널은 Planar Patch 삼각형 메시다(Edge Length). 사각형 메시가 없다. 출력 메시는 5단계 리토폴로지에서 정한다 |

## 16. Garment Properties

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Elastic](https://support.marvelousdesigner.com/hc/en-us/articles/47358239485593-Elastic) | Elastic: 외곽·내부선에 고무줄(켜기, 세기, 비율 최대 200%, 길이, 전체 길이) | 의상 고유 | 3 | 없음 |  |
| [Seam Taping](https://support.marvelousdesigner.com/hc/en-us/articles/47358218656921-Seam-Taping) | Seam Taping: 선분을 보강해 처지지 않게(클릭·드래그, 방향 화살표 2024.2), 늘이기(없음/외곽까지/다른 테이프까지), 물성 프리셋 | 의상 고유 | 2 | 일부 | 3D 도구 Seam Taping 모드(Edit 3D 메뉴, 2D 메뉴 Seam Taping도): 외곽 선분이나 내부선을 클릭하면 전체, 선을 따라 끌면 끈 구간만 테이프가 붙는다. Garment Sim의 Taping Stretch(Weak ×3, Normal ×10, Strong ×30), Bending(None ×1, Weak ×2, Normal ×5, Strong ×10), Width(기본 1 cm), Extension(None, To Outline, To Tape)으로 선 둘레 삼각형을 보강한다. 2024.2의 방향 화살표는 없다. GPU 실측(상자에 걸친 정사각형 가운데 선): 선 자체 늘어남 0.0281 → Normal 0.0157, Strong 0.0071. 시험: test_fold_bond_fabric edit3d·fabric·stiff절 |
| [Curved Side Geometry](https://support.marvelousdesigner.com/hc/en-us/articles/47358249618329-Curved-Side-Geometry) | Curved Side Geometry: 두꺼운 표시에서 가장자리 곡률(최대 두께의 50%) | 의상 고유 | 5 | 없음 |  |
| [Particle Distance Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358268602777-Particle-Distance-Setting) | Particle Distance: 패턴별 메시 크기(0.8~700 mm), 작업 중 20 mm, 완성 뒤 5 mm 이하 | 의상 고유 | 1 | 만듦 | Garment Pattern의 Panel Simulation Properties: Panel을 고르고 Particle Distance(0.0008~0.7 m로 제한, 0이면 Garment Sew의 Edge Length를 물려받음)를 넣는다. 값은 패널마다 저장되고 Garment Mesh가 패널마다 그 간격으로 메시를 만든다. 간격이 다른 패널 사이의 재봉은 촘촘한 쪽에 맞춘다. 실측(시작 옷 앞판 15 mm, 뒤판 30 mm, Edge Length 30 mm): 패턴 변 길이 중앙값 앞 12.5 mm, 뒤 24.8 mm, 재봉 점 쌍 108개, 솔버에서 865프레임에 멈추고 재봉 간격 0.0000 m, 몸 안 0점, 늘어남 1.31(tests/test_sim_fabric.py panels) |
| [Use Layer (Drape Additional Garment)](https://support.marvelousdesigner.com/hc/en-us/articles/47358288780441-Use-Layer-Drape-Additional-Garment) | Layer: 패턴 겹 번호로 안팎 순서 정해 드레이프(파란 외곽), 2D 창 겹 번호·색 표시(2024.1) | 의상 고유 | 4 | 없음 |  |
| [Shrink Pattern](https://support.marvelousdesigner.com/hc/en-us/articles/47358324821785-Shrink-Pattern) | Shrinkage Weft/Warp: 2D는 그대로 두고 3D 패턴을 가로·세로로 줄이거나 늘이기 | 의상 고유 | 4 | 없음 |  |
| [Express Air Pressure](https://support.marvelousdesigner.com/hc/en-us/articles/47358312998809-Express-Air-Pressure) | Pressure: 패딩·쿠션·풍선처럼 공기압 | 의상 고유 | 후 | 없음 |  |
| [Bond](https://support.marvelousdesigner.com/hc/en-us/articles/47358358998809-Bond) | Bond: 패턴·내부 모양에 심지 붙이기(프리셋 6종, 물성 Detail, 반투명 주황) | 의상 고유 | 2 | 만듦 | Edit 3D 메뉴 Bond(고른 패널 전체)와 Bond Shape(고른 닫힌 내부 모양 안), 2D 메뉴 Bond...(프리셋과 늘어남·굽힘 배수, 더하는 밀도를 직접 입력). Bond Preset 6종: Cotton, Silk, Linen, Canvas, Leather, Stiff. Garment Mesh에 반투명 주황으로 보인다. GPU 실측(정사각형 절반에 Canvas): 붙인 절반의 변형률 0.0134 → 0.0010, 나머지 절반 0.0129 → 0.0086. 시험: test_fold_bond_fabric edit3d·fabric·stiff절 |
| [Fold Pattern](https://support.marvelousdesigner.com/hc/en-us/articles/47358354961049-Fold-Pattern) | Fold: 내부선 접는 각(0~360°, 180° 평평), 접는 세기 0~20, 접힘 렌더링 부드럽게/날카롭게 | 의상 고유 | 2 | 만듦 | 내부선마다 Fold Angle 0~360°(180° 평평), Fold Strength 0~20, Fold Rendering Smooth / Sharp(Sharp면 Garment Sim 정점 노멀이 선에서 갈라짐). 3D 도구 Fold Properties와 2D 메뉴에서 정한다. 솔버는 선 위 메시 모서리마다 힌지(세기 × FOLD_UNIT)로 접는다. GPU 실측(중력 0, 세기 10): 90 → 91.6°, 45 → 47.1°. 시험: test_fold_bond_fabric edit3d·fold절 |

## 17. Arrangement

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Move/Rotate Pattern with Gizmo](https://support.marvelousdesigner.com/hc/en-us/articles/47358192192665-Move-Rotate-Pattern-with-Gizmo) | 기즈모로 패턴·물체·관절 이동·회전(시뮬레이션 꺼짐), 통합/분리 기즈모(Q/W/E), 축 화살표·노란 사각형·회전 고리 | 의상 고유 | 1 | 만듦 | 3D 창(Select/Move in Viewport, 시뮬레이션 꺼짐)에서 패널을 골라 통합/분리 기즈모(Q/W/E)의 축 화살표·평면 사각형·회전 고리로 옮기고 돌린다. 패턴만 대상이다(물체·관절 기즈모는 이 단계 범위 밖). 축 이동, 평면 이동, Z 고리 90° 회전이 배치와 드레이핑된 모양 모두에서 1e-7 m 안으로 맞았고 Direct Positioning이 돌아간 패널 축을 지닌다. 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [Move with Arrow Keys (3D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358216100121-Move-with-Arrow-Keys-3D) | 3D 창 화살표 키로 패턴·부자재 이동(Ctrl+위아래는 Z), 이동 간격 설정 | 의상 고유 | 2 | 만듦 | 3D 도구에서 고른 패널을 ←/→ X, ↑/↓ Y, Ctrl+↑/↓ Z로 Arrow Key Step(기본 5 mm)씩, Shift는 10배 옮긴다. 다른 패널은 그대로다. 부자재는 velvet에 아직 없다. 실측: 5 mm, 50 mm, −5 mm 그대로. 시험: test_fold_bond_fabric edit3d절 |
| [Direct Positioning](https://support.marvelousdesigner.com/hc/en-us/articles/47358256542361-Direct-Positioning) | Direct Positioning: 고른 패턴·OBJ가 커서를 따라 옷·아바타 표면에 붙고 클릭으로 놓기, Shift 회전 고정 | 의상 고유 | 1 | 만듦 | 배치 도구에서 패널을 고르고 D 또는 우클릭 메뉴 Direct Positioning: 커서 밑 아바타 피부(Garment Avatar 출력 1)나 옷(다른 패널: 시뮬레이션된 옷, 없으면 배치 결과)을 광선으로 찾아, 패널의 지금 모양이 그 점에서 표면 법선 방향으로 Positioning Offset(기본 0.03 m) 떨어져 겉면이 법선을, 패턴 y가 위를 향하게 미리보기(하늘색)로 따라오고 클릭하면 놓인다. Shift를 누르는 동안은 회전이 지금 그대로이고 위치만 따라간다. Esc 취소. Garment Arrange 줄의 Direct Positioning(Position, Normal, Up)에 저장된다(모양은 배치 포인트가 있으면 감긴 모양, 없으면 2D 모양을 강체로 옮김). 시뮬레이션된 옷은 드레이핑된 모양을 그대로 옮긴다(`garment_shape.position_panel`). OBJ(소품)는 velvet에 아직 없어 패턴만 놓는다. MD의 화면 표시(미리보기 모양, 오프셋 값)는 MD를 조작해 보지 않았다 [미검증]. 논리와 스테이트 처리 함수는 test_arrange.py(허벅지 위, 뒤에서 Shift, 등판 위, 드레이핑된 패널)로 확인했고, 열린 Houdini에서 실제 마우스로는 아직 해 보지 않았다 |
| [Arrange Pattern with Arrangement Points/Flip Wrap Direction](https://support.marvelousdesigner.com/hc/en-us/articles/47358262924185-Arrange-Pattern-with-Arrangement-Points-Flip-Wrap-Direction) | 배치 포인트(Arrangement Points)로 패턴 배치: 아바타 둘레 바운딩 볼륨 곡면을 따라, 미리보기, 대칭 배치, 감는 방향 뒤집기 | 의상 고유 | 1 | 만듦 | Garment Arrange가 패널을 배치 포인트에 놓고 볼륨을 따라 감는다(패널 bbox 중심이 포인트, 호 길이 유지, Flip Wrap Direction, Flat, Shift). 뷰포트 도구(Arrange in Viewport, 상태 `garment_arrange_pick`): 패널 클릭, 포인트 위에서 미리보기와 이름, 포인트 클릭으로 배치, 이름의 _l/_r로 반대쪽 패널을 반대쪽 포인트에 함께 배치, F로 감는 방향 뒤집기. 배치 논리는 test_arrange.py로 확인했고 클릭은 열린 Houdini에서 아직 해 보지 않았다 |
| [Arrangement Property Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358278939417-Arrangement-Property-Setting) | 배치 속성: 포인트 이름, 평면/곡면, X·Y 위치, 오프셋, 방향 | 의상 고유 | 1 | 만듦 | Garment Avatar의 배치 포인트마다 이름, 볼륨, 각도·높이(X·Y), 오프셋, Flat(평면/곡면), Flip(감는 방향)이 있다. Garment Arrange의 패널 줄은 Flat·Flip이 기본으로 From Point(포인트를 따름)이고 Off/On으로 패널마다 덮어쓴다. Flat이면 패널이 포인트의 접평면에 놓인다(tests/test_arrange.py). 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다 |
| [Open/Save Arrangement Point](https://support.marvelousdesigner.com/hc/en-us/articles/47358280634905-Open-Save-Arrangement-Point) | 배치 포인트 .arr 저장·열기 | 의상 고유 | 후 | 없음 | MD 전용 파일 형식 ⚑ |
| [Add Arrangement Point](https://support.marvelousdesigner.com/hc/en-us/articles/47358324263705-Add-Arrangement-Point) | 배치 포인트 추가: 이름, 바운딩 볼륨, X·Y, 오프셋, 감는 방향, _R/_L 이름으로 대칭 | 의상 고유 | 1 | 만듦 | Garment Avatar의 Arrangement Points 줄(또는 garment_arrange.add_point)로 이름, 볼륨, 각도, 높이, 오프셋, Flat, Flip을 넣는다. Fit to Avatar가 기본 포인트(몸 3단, 목, 팔, 다리 2단 × 앞뒤좌우)를 만든다. _R/_L 이름: mirror_point가 반대쪽 볼륨(이름의 _L↔_R, 없으면 같은 볼륨)에 각도를 뒤집어 대칭 포인트를 만들고, Sync Symmetric Points (Left to Right) 버튼이 모든 _L 포인트의 _R 짝을 맞춘다(실측 17개). 아바타 위 클릭으로 포인트를 찍는 방식은 아니다 |
| [Delete Arrangement Point](https://support.marvelousdesigner.com/hc/en-us/articles/47358326805785-Delete-Arrangement-Point) | 배치 포인트 삭제 | 의상 고유 | 1 | 만듦 | Arrangement Points 줄을 지운다 |
| [Open/Save Bounding Volume](https://support.marvelousdesigner.com/hc/en-us/articles/47358328549913-Open-Save-Bounding-Volume) | 바운딩 볼륨 .pan 저장·열기 | 의상 고유 | 후 | 없음 | MD 전용 파일 형식 ⚑ |
| [Rearrange Bounding Volume: Fit to Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/47358360672025-Rearrange-Bounding-Volume-Fit-to-Avatar) | 바운딩 볼륨을 아바타 관절에 다시 맞추기(Fit to Avatar) | 의상 고유 | 1 | 만듦 | Fit to Avatar 버튼: 볼륨마다 축 옆에 있는 가장 가까운 피부 점(손·머리·발 제외)으로 중심과 타원 반지름을 맞추고 99.5 %를 감싸게 키운다. 관절은 FBX 스켈레톤 이름(Unity 휴머노이드, VRM)에서 찾는다 |
| [Add Bounding Voulme](https://support.marvelousdesigner.com/hc/en-us/articles/47358365447705-Add-Bounding-Voulme) | 바운딩 볼륨 추가: 시작·끝 관절, 원기둥/상자, 높이, X·Y 길이, 모서리, 손발 | 의상 고유 | 1 | 만듦 | Bounding Volumes 줄: 시작·끝 관절, 양 끝 연장, 중심, 반지름 2개, Shape(Cylinder 타원 / Box (Round Corner)), Roundness(0~1, 모서리 반지름 = Roundness × 짧은 반지름). 가이드 고리와 패널 감싸기가 둥근 상자 단면을 정확히 따른다(실측: 가이드 고리의 단면 SDF 오차 8.7e-9 m, 감싼 패널 점 1.3e-8 m, 둘레 호 길이 오차 2.5e-5 m). Fit to Avatar는 Box일 때 허리 피부 점 196/196을 안에 담는 크기로 맞춘다. 손발: 손가락 끝(가운데 손가락의 손에서 가장 먼 관절)·발가락 관절을 찾아 기본 볼륨에 Hand_L/R(hand → fingers), Foot_L/R(foot → toe)을 두고, 이미 있는 장면에는 Add Hand and Foot Volumes 버튼으로 넣는다(있으면 그대로). Shinano 알몸 피부(`SKIN`)에서 Fit to Avatar: 손 0.159 m, 반지름 0.021 / 0.051 m, 곁 피부 점 99.5 % 안; 발 0.272 m, 0.036 / 0.047 m, 97.5 % 안; 팔 볼륨은 손 볼륨 유무와 거의 같다(0.0579 / 0.0391 대 0.0571 / 0.0388 m). 손발마다 배치 포인트 4개(`tests/test_ui_hud.py avatar`) |
| [Reset Bounding Volumes (ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358375835417-Reset-Bounding-Volumes-ver4-2-0) | (4.2.0) 바운딩 볼륨 처음 자리로 되돌리기 | 의상 고유 | 후 | 없음 |  |
| [Delete Bounding Voulme](https://support.marvelousdesigner.com/hc/en-us/articles/47358354350873-Delete-Bounding-Voulme) | 바운딩 볼륨 삭제(딸린 배치 포인트도 지워짐), Delete 키 | 의상 고유 | 1 | 만듦 | Garment Avatar의 Delete Bounding Volume 버튼(고른 볼륨 `selvolume`)과 뷰어 스테이트(Garment Avatar Edit)의 클릭 선택 + Delete/Backspace 키, 우클릭 메뉴가 볼륨과 그 위의 배치 포인트를 함께 지운다(실측: 볼륨 1개와 포인트 5개, 실행 취소 1단계로 되돌아옴; 지운 포인트를 쓰던 Garment Arrange 줄은 경고를 낸다). 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(합성 마우스·키 이벤트로는 tests/test_arrange.py) |
| [Reset 2D Arrangement](https://support.marvelousdesigner.com/hc/en-us/articles/47358384849177-Reset-2D-Arrangement) | Reset 2D Arrangement: 3D 패턴을 2D 창 배치 그대로 펼치기(선택/전체) | 의상 고유 | 1 | 만듦 | 배치 도구 우클릭 메뉴 Reset 2D Arrangement (Selected)/(All), Garment Arrange의 Reset 2D Arrangement (All) 버튼: 고른 패널(또는 전체)의 배치 줄을 지워 2D 창 그대로(Garment Arrange 입력 = Garment Mesh 출력의 패턴 좌표) 놓는다. 시뮬레이션된 옷의 그 패널도 그 자리로 간다(실행 중이면 솔버에 바로 속도 0으로, 멈췄으면 Kept Shape를 고침, 실행 취소 한 번). 2D 자리는 옷 오브젝트의 z = 0 평면이라 아바타와 겹칠 수 있다. MD가 3D 창의 어느 깊이에 2D 배치를 펼치는지는 MD를 조작해 보지 않았다 [미검증]. 논리와 메뉴 처리는 test_arrange.py로 확인했고 열린 Houdini의 실제 메뉴는 아직 해 보지 않았다 |
| [Reset 3D Arrangement](https://support.marvelousdesigner.com/hc/en-us/articles/47358385785881-Reset-3D-Arrangement) | Reset 3D Arrangement: 시뮬레이션 전 배치로 되돌리기(선택/전체) | 의상 고유 | 1 | 만듦 | 배치 도구 우클릭 메뉴 Reset 3D Arrangement (Selected)/(All), Garment Arrange와 Garment Sim의 Reset 3D Arrangement (All) 버튼: 시뮬레이션된 옷의 고른 패널(또는 전체)을 Garment Arrange가 놓는 자리(시뮬레이션 전 배치)로 되돌린다. 실행 중이면 솔버에 요청(`<prefix>_reset<k>.npz`, ctl[5])을 보내 다음 프레임에 그 점들을 옮기고 속도를 0으로 하며, 재봉은 그 자리에서 다시 닫히고 중력은 재봉이 닫힐 때까지 기다린다(시작할 때와 같다). 멈춘 옷은 Kept Shape를 고친다(실행 취소 한 번). 실측(test_drape.py): 드레이핑된 티셔츠에서 다시 띄운 솔버에 왼소매(75점, 최대 0.093 m 떨어진 배치 자리)를 되돌리자 한 프레임 뒤 배치 자리에서 0.0533 m(재봉이 초당 4 m로 닫히는 한 프레임 거리 안). 프레임당 0.0542 m 움직이던 옷 전체(711점)를 드레이핑 모양으로 되돌리자 한 프레임 뒤 0.0000 m(속도 0; 속도를 두면 이 검사가 실패하는지 따로 확인), 그 뒤 33프레임에 멈춤, 재봉 간격 0, 몸 안 점 0. Houdini 쪽 요청 내용(점 번호, 배치 자리)은 test_chain.py, 메뉴와 멈춘 옷은 test_arrange.py로 확인했고, 열린 Houdini의 실제 메뉴는 아직 해 보지 않았다 |
| [Symmetrical 3D State (ver. 2024.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358392697369-Symmetrical-3D-State-ver-2024-0) | (2024.0) Symmetric Arrangement: 한쪽 패턴의 시뮬레이션 모양을 대칭 패턴에 그대로 | 의상 고유 | 2 | 만듦 | Edit 3D 메뉴 Symmetrical 3D State: 고른 패널의 시뮬레이션 모양을 대칭 짝 패널(Symmetric 편집 링크)에 아바타 대칭면 거울로 옮긴다. 실측: L만 45°로 접은 뒤 R이 45.0°, 거울 오차 2 mm 아래. 시험: test_fold_bond_fabric sym절 |
| [Smart Arrangement](https://support.marvelousdesigner.com/hc/en-us/articles/47358423599257-Smart-Arrangement) | Smart Arrangement: 새로 재봉한 패턴을 드레이프된 패턴의 재봉 자리에 맞춰 놓기 | 의상 고유 | 2 | 만듦 | Garment Sim의 Smart Arrangement를 켜면 3D 재봉(3D Segment Sewing) 뒤 새로 재봉한 패널을 짝 패널의 재봉 자리에 이어 놓는다. Edit 3D 메뉴 Smart Arrangement는 커서 아래 패널에 바로 한다. 실측: 재봉선의 가장 넓은 틈 331 → 2.6 mm. 시험: test_fold_bond_fabric edit3d절 |
| [Reverse Arrangement Horizontally/Vertically](https://support.marvelousdesigner.com/hc/en-us/articles/47358425472921-Reverse-Arrangement-Horizontally-Vertically) | 배치 포인트로 놓은 패턴을 곡률 유지한 채 좌우·상하 뒤집기 | 의상 고유 | 후 | 없음 |  |
| [Superimpose](https://support.marvelousdesigner.com/hc/en-us/articles/47358389619481-Superimpose) | Superimpose(Over/Under/Side): 재봉된 새 패턴을 짝 패턴 위·아래·옆에 겹쳐 놓기(안감, 칼라, 커프스) | 의상 고유 | 2 | 만듦 | Edit 3D 메뉴 Superimpose Over / Under / Side: 재봉된 패널을 짝 패널의 재봉 자리에 맞춰 바깥·안쪽(Superimpose Offset 기본 10 mm)이나 옆에 놓는다. 실측: Over 10.4 mm, Under −9.5 mm. GPU 드레이프(Shinano 맨몸, 1단계 티셔츠 앞판의 복사본을 목둘레에 재봉해 앞판 위에 Over, Cloth Against Cloth): 275~344프레임에 정지, 재봉선 0.01 mm, 몸 안 점 0, 덧판이 3.0~3.1 mm(두 겹 두께) 바깥, 꿰뚫음 0. 시험: test_fold_bond_fabric edit3d·drape절 |

## 18. Sewing

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Seamline Property (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358171818521-Seamline-Property-ver-2025-0) | (2025.0) 재봉선 속성: .ssp 프리셋, 이름, Turned 켜기/끄기, 접는 세기·각도, 장력(Ease/Stretch, 세기, 비율), 서브레이어, 스티치·퍼커링 설정, 3D 재봉선 노멀 맵 | 의상 고유 | 2 | 일부 | Edit Sewing에서 재봉선 Properties...: Name, Turned(켜면 접는 각·세기 잠김), Fold Angle·Strength, Tension(Ease/Stretch)·Strength·Ratio, Sublayer(none/back/front), Sublayer Reverse Direction(재봉선 두 쪽 바꿈), Reverse. 우클릭 Save/Open Sewing Style...로 속성 묶음을 JSON 파일로 저장·적용. 값은 Garment Sew의 seamprops로 솔버에 가고 GPU에서 실측했다(접기·Turned·장력·서브레이어는 L562·L563 줄). 없는 것: MD .ssp 형식 자체(JSON으로 대신), 스티치·퍼커링 설정과 3D 재봉선 노멀 맵(스티치·렌더 기능). 시험: test_pattern_ops_sew 3·5절 |
| [Auto Sewing (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358149073305-Auto-Sewing-Ver-2025-0) | (2025.0) Auto Sewing: MD 기본 아바타의 배치 포인트에 놓인 패턴을 상의·바지·스커트 규칙으로 자동 재봉 | 의상 고유 | — | 제외 | MD 기본 바운딩 볼륨·배치 포인트에서만 동작한다(계획서 3.1 MD 내장 콘텐츠) ⚑ |
| [Segment Sewing (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358199517209-Segment-Sewing-2D) | Segment Sewing(N): 선분 클릭으로 첫 반쪽, 마우스로 노치 방향 맞추고 클릭으로 둘째 반쪽, 노치가 엇갈리면 꼬인 재봉, 길이 차이 파랑(1인치 넘으면 빨강) | 의상 고유 | 1 | 만듦 | 흰 외곽, 노치(끝에서 1/5), 점선, "차이 (첫째/둘째)" mm, 파랑/빨강, 엇갈린 점선을 MD 2026.1 실측과 맞췄다(md_observed.out). 패턴 외곽선 선분만 되고 내부선은 없다. 선분 하나에 재봉 하나다(계획서 5.3) |
| [Free Sewing (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358239854361-Free-Sewing-2D) | Free Sewing(M): 외곽·내부선 위 임의 구간을 클릭-드래그-클릭으로 재봉, 파란 길이 안내점, 우클릭 길이 입력 | 의상 고유 | 2 | 만듦 | 재봉 도구 Free Sewing(M): 외곽·내부 선 위 시작과 끝을 클릭해 구간(모서리를 넘어 짧은 쪽으로), 두 번째 쪽은 첫 쪽 길이의 파란 안내점이 보이고 포인터가 8픽셀 안이면 안내점에 붙는다. 포인터 옆에 길이 차(파랑, 1인치 넘으면 빨강), 우클릭 Free Sewing Length...로 길이 입력. 구간은 rangea/rangeb로 정확히 재봉된다. GPU 실측(시작 옷 옆선 위 70 %): 쌍은 y 180~600 mm에만 15쌍, 가장 넓은 틈 0.00 mm, 꿰매지 않은 아래 옆선 점은 16.7 mm 떨어진 채. 시험: test_pattern_ops_sew 3·5절 |
| [1:N Segment Sewing (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358225900825-1-N-Segment-Sewing-2D) | 1:N Segment Sewing: 한 선분에 여러 선분을 Shift로 이어 재봉(1쪽 균등 분할), Delete 마지막 취소, Esc 전체 취소 | 의상 고유 | 2 | 만듦 | Segment Sewing(N): 선분 하나를 클릭하고 Shift를 누른 채 N개를 클릭, Shift를 떼면(또는 Enter) 재봉된다. 1쪽은 N등분된다(길이 비례 아님). Delete는 마지막 선택 취소, Esc는 전체 취소, 재봉된 곳은 빨강으로 거부. GPU 실측(시작 옷 뒷판 옆선을 250/350 mm로 나눠 앞판 옆선 N등분): 59쌍 가장 넓은 틈 0.05 mm. 시험: test_pattern_ops_sew 3·5절 |
| [1:N Free Sewing (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358236137113-1-N-Free-Sewing-2D) | 1:N Free Sewing: 자유 재봉으로 1:N | 의상 고유 | 2 | 만듦 | Free Sewing(M)에서 Shift를 누른 채 구간 여럿을 이어 고르고 Shift를 떼면 그 쪽이 끝난다. 두 쪽은 길이 비례로 잘려 구간마다 재봉선이 생긴다(Delete 마지막 취소, Esc 전체 취소). 시험: test_pattern_ops_sew 3절 |
| [M:N Segment Sewing (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358238742553-M-N-Segment-Sewing-2D) | M:N Segment Sewing: M 선분 Enter, N 선분 Enter로 묶어 재봉(N을 M 비율로 분할) | 의상 고유 | 3 | 없음 | 주름 스커트 허리 재봉에 쓰인다 |
| [M:N Free Sewing (2D)](https://support.marvelousdesigner.com/hc/en-us/articles/47358268690585-M-N-Free-Sewing-2D) | M:N Free Sewing | 의상 고유 | 3 | 없음 |  |
| [3D Segment Sewing (VER4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358302592409-3D-Segment-Sewing-VER4-2-0) | (4.2.0) 3D 창 Segment Sewing: 재봉 가능한 선분 굵게, 2D·3D에 함께 표시 | 의상 고유 | 2 | 만듦 | 3D 도구 우클릭 3D Segment Sewing(N): 재봉 가능한 변(재봉 없는 변, 기준선 제외)을 옷 위에 굵게 그리고, 옷 위 변 근처 두 번 클릭으로 재봉한다(패턴 위치로 찾아 Garment Sew에 2D와 같은 재봉선; 2D 재봉 도구·3D 재봉선에 함께 보임). Shift로 M:N(Shift 떼기·Enter로 쪽 끝, 1쪽은 N등분). 시험: test_pattern_ops_sew 4절 |
| [3D Free Sewing (VER4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358340372377-3D-Free-Sewing-VER4-2-0) | (4.2.0) 3D 창 Free Sewing | 의상 고유 | 후 | 없음 |  |
| [3D 1:N Segment Sewing (VER4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358342639385-3D-1-N-Segment-Sewing-VER4-2-0) | (4.2.0) 3D 창 1:N Segment Sewing | 의상 고유 | 후 | 없음 |  |
| [3D 1:N Free Sewing (VER4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358348450329-3D-1-N-Free-Sewing-VER4-2-0) | (4.2.0) 3D 창 1:N Free Sewing | 의상 고유 | 후 | 없음 |  |
| [3D M:N Segment Sewing (VER4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358330855193-3D-M-N-Segment-Sewing-VER4-2-0) | (4.2.0) 3D 창 M:N Segment Sewing | 의상 고유 | 후 | 없음 |  |
| [3D M:N Free Sewing (VER4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358365935385-3D-M-N-Free-Sewing-VER4-2-0) | (4.2.0) 3D 창 M:N Free Sewing | 의상 고유 | 후 | 없음 |  |
| [Check Sewing Length](https://support.marvelousdesigner.com/hc/en-us/articles/47358338510873-Check-Sewing-Length) | Check Sewing Length: 두 반쪽 길이 차이가 5 mm 넘는 재봉선을 굵은 빨강으로 | 의상 고유 | 1 | 만듦 | 우클릭 메뉴 켜고 끄기, 5 mm 기준, 굵은 빨강 |
| [Select/Move Sewing Lines](https://support.marvelousdesigner.com/hc/en-us/articles/47358369218841-Select-Move-Sewing-Lines) | Select/Move Sewing Lines(B): 클릭 선택(짝 점선), 겹치면 메뉴, 박스 선택, 드래그로 재봉선 위치 옮기기 | 의상 고유 | 1 | 만듦 | Garment Sew의 Edit Sewing(B): 클릭 선택(두 반쪽 노랑, 점선), Shift+클릭 추가·빼기, 빈 곳에서 끌면 박스 선택(Shift로 추가), 같은 곳에 겹친 재봉선은 클릭할 때마다 다음 것으로 돌고 우클릭 Select Overlapping Sewing...이 목록을 띄운다. 고른 반쪽을 끌어 다른 빈 선분에 놓으면 그 반쪽이 옮겨지고 다른 반쪽·방향·노치 끝은 그대로다; Linked Editing with Sewing의 거울 재봉선도 거울 선분으로 따라 옮겨진다(한 번의 실행 취소). 이미 재봉된 선분에는 놓이지 않는다(Edge taken). Ctrl+B와 Del은 고른 재봉선 전부에 적용된다. Garment Mesh가 새 선분을 재봉한다. 열린 Houdini GUI에서 실제 마우스·키보드로는 아직 해 보지 않았다(뷰어 스테이트 등록은 hython에서 hou.NotAvailable이라 헤드리스로 확인할 수 없다; 논리와 합성 마우스·키 이벤트, 뷰어·드로어블 대역은 tests/test_sew_gizmo.py) |
| [Select All Sewn Patterns (ver. 12.2)](https://support.marvelousdesigner.com/hc/en-us/articles/47358400286489-Select-All-Sewn-Patterns-ver-12-2) | (12.2) 재봉으로 이어진 패턴 모두 선택(더블클릭, Ctrl+Alt+A) | 의상 고유 | 후 | 없음 |  |
| [Edit Sewing Line Length](https://support.marvelousdesigner.com/hc/en-us/articles/47358392328857-Edit-Sewing-Line-Length) | 재봉선 끝점을 끌어 길이 바꾸기, 우클릭 이동 거리·전체 길이 입력 | 의상 고유 | 2 | 만듦 | Edit Sewing(B)에서 고른 재봉선의 끝점을 끌면 그 변을 따라 길이가 바뀌고(다른 재봉 구간 앞에서 멈춤) 우클릭 Sewing Line Length... 창의 Distance Moved·Total Length로 입력한다. 시험: test_pattern_ops_sew 3절 |
| [Reverse Sewing](https://support.marvelousdesigner.com/hc/en-us/articles/47358393261593-Reverse-Sewing) | Reverse Sewing(Ctrl+B): 재봉선 노치 방향 뒤집기 | 의상 고유 | 1 | 만듦 | Ctrl+B와 우클릭 메뉴 Reverse Sewing. 둘째 반쪽 노치가 반대 끝으로 간다(Seams의 Reverse 파름) |
| [Delete Sewing](https://support.marvelousdesigner.com/hc/en-us/articles/47358415954073-Delete-Sewing) | Delete Sewing: 우클릭 메뉴 또는 Delete 키 | 의상 고유 | 1 | 만듦 | Del과 우클릭 메뉴 Delete Sewing |
| [Add Point to Pattern on Start/End](https://support.marvelousdesigner.com/hc/en-us/articles/47358410450073-Add-Point-to-Pattern-on-Start-End) | 재봉선 시작·끝 자리에 패턴 외곽 점 추가(우클릭) | 의상 고유 | 후 | 없음 | 재봉이 선분 전체라 생길 일이 없다 |
| [Sewing Line Type](https://support.marvelousdesigner.com/hc/en-us/articles/47358411103001-Sewing-Line-Type) | 재봉선 종류 Turned: 두 겹을 납작하고 깔끔하게 | 의상 고유 | 2 | 만듦 | 재봉선 Properties의 Turned: 솔버가 두 겹을 뒤로 완전히 접는다. GPU 실측(무중력 두 패널): 346.7°(평평 180°). 시험: test_pattern_ops_sew 3·5절 |
| [Fold Seam Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358411649305-Fold-Seam-Line) | 재봉선 접는 각(0~360°)과 접는 세기, Turned이면 바꿀 수 없음 | 의상 고유 | 2 | 만듦 | Fold Angle(0~360°)·Fold Strength가 솔버의 접힘 힌지로 간다. Turned이면 접는 값은 바뀌지 않는다. GPU 실측(세기 100): 목표 0°→13.3°, 90°→95.3°, 180°→180.0°. 시험: test_pattern_ops_sew 3·5절 |
| [Activate/Deactivate Sewing Lines](https://support.marvelousdesigner.com/hc/en-us/articles/47358440567833-Activate-Deactivate-Sewing-Lines) | 재봉선 활성·비활성(드레이프 뒤에 꿰매기, 흰색 표시) | 의상 고유 | 4 | 없음 |  |
| [Show/Hide Sewing](https://support.marvelousdesigner.com/hc/en-us/articles/47358441068953-Show-Hide-Sewing) | 재봉선 숨기기(선택)·전부 보이기 | 의상 고유 | 2 | 만듦 | Edit Sewing 우클릭 Hide Sewing(고른 재봉선)·Show All Sewing: 숨긴 재봉선은 그대로 꿰매지지만 2D·3D 재봉선 그림과 고르기·올가미에서 빠진다. 시험: test_pattern_ops_sew 3·4절 |
| [3D Seamline](https://support.marvelousdesigner.com/hc/en-us/articles/47358397937945-3D-Seamline) | 3D 재봉선 노멀 맵 세기·두께(렌더링) | 범용 | 후 | 없음 | 렌더링은 Houdini 재질로 같은 결과를 낼 수 있다 [미검증] |

## 19. Fabric

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Express Cartoon](https://support.marvelousdesigner.com/hc/en-us/articles/55654577679129-Express-Cartoon) | (2026.0) Express Cartoon: 재질 종류 Toon(MToon 대응: 기본색, 불투명, 그림자 색·경계·이동, 발광, MatCap, 림 라이트, 외곽선 모드·폭) | 의상 고유 | 5 | 없음 | VRChat 아바타가 흔히 쓰는 MToon/lilToon 계열과 이어진다. 재질은 Unity 쪽에서 정하는 편이 맞을 수 있다 [미검증] |
| [Print on Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/49132239080857-Print-on-Fabric) | Print on Fabric: 천에 이미지 반복 인쇄(면, 반복 방식 Block/Half Drop/Brick/Diamond/Stripe, 간격, 이동, 천 PBR 맵 함께 2025.1, 크기·각도, .prt) | 의상 고유 | 5 | 없음 |  |
| [Fabric Style Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358171878297-Fabric-Style-Window) | Object Browser 천 탭: 추가, 복사, 패턴에 끌어 놓기·할당, Unified Map/Texture Repeat 전환, 인쇄 추가, 폴더 묶기(2025.0) | 의상 고유 | 2 | 일부 | Garment Sim의 Fabric List가 천 탭이다: Add, Copy, Delete(쓰는 천은 거부)와 Delete Unused Fabrics, Rename, Reset, 패널에 할당(Garment Pattern의 패널 Fabric, 3D 도구 Apply Fabric / Apply to New Fabric). Unified Map / Texture Repeat는 Garment Pattern의 Texture 파라미터다. 인쇄 추가와 폴더 묶기(2025.0)는 없다. 시험: test_fold_bond_fabric fabric절 |
| [Fabric List Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358185096089-Fabric-List-Window) | Default_Fabric 기본 천: 고친 값은 다시 열 때까지 유지, 우클릭으로 초기화 | 의상 고유 | 1 | 만듦 | Default Fabric이 Garment Sim의 Default Fabric 폴더 파라미터다: Density(g/m², 기본 300), Stretch-Weft/Warp(100), Shear(10), Bending-Weft/Warp(2e-5/1e-5), Friction(0.45), Collision Thickness(1.5 mm). 고친 값은 장면에 저장되고, Reset Default Fabric 버튼이 천 값만 기본값으로 되돌린다(실행 취소 1단계). 값이 솔버에 도달하고 결과를 바꾼다(60 cm 천을 20 cm 상자에: 늘어남 기본 1.129, Stretch 8에서 1.611, 밀도 1200에서 1.341; Bending 100배에서 가장 낮은 점 0.103 → 0.151 m; Friction 1.0은 20° 경사에서 멈추고 0.05는 0.868 m 미끄러짐). Fabric List: Garment Sim의 Fabric List 폴더(이름과 같은 값들, Add Fabric / 줄마다 Reset·Delete; 지우면 그 천의 패널은 Default_Fabric으로)이고, Garment Pattern의 패널 Fabric 메뉴와 Properties...로 패널마다 천을 준다. 솔버는 삼각형·변·점마다 그 천의 값(늘어남·전단·굽힘, 질량, 마찰, 두께)을 쓴다. 실측(`tests/test_sim_fabric.py list`): 한 옷의 앞판 Stiff·뒤판 Stretchy를 한 솔버에서 95% 늘어남 1.002 / 1.256, 바꿔 주면 1.250 / 1.002, 둘 다 정지·재봉 간격 0.0000; 20° 경사에서 Grippy 0.0002 m, Slick 0.8686 m. 천 목록은 창이 아니라 파라미터이고, 천 프리셋 라이브러리·텍스처·복제는 없다 |
| [Create Additional Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358215423641-Create-Additional-Fabric) | 천 추가(Add, .zfab/.xtex 끌어 놓기, 기존 천 위에 놓으면 교체) | 의상 고유 | 2 | 만듦 | Fabric List의 Add: Default_Fabric 값으로 Fabric_1, Fabric_2 …를 만든다. .zfab/.xtex 끌어 놓기는 MD 전용 파일이라 넣지 않았다(Open/Save Fabric 줄과 같은 판단). 시험: test_fold_bond_fabric fabric절 |
| [Copy Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358211988889-Copy-Fabric) | 천 복사 | 의상 고유 | 2 | 만듦 | Fabric List 행의 Copy: 같은 값의 '이름_copy'. 시험: test_fold_bond_fabric fabric절 |
| [Delete Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358259239705-Delete-Fabric) | 천 삭제(쓰이지 않는 천만, Delete 키) | 의상 고유 | 2 | 만듦 | Fabric List 행의 Delete: 패널이 쓰는 천은 거부하고 쓰는 패널을 알린다. Delete Unused Fabrics는 안 쓰는 천을 모두 지운다(Default_Fabric은 남음). 시험: test_fold_bond_fabric fabric절 |
| [Reset Fabric Property](https://support.marvelousdesigner.com/hc/en-us/articles/47358265133337-Reset-Fabric-Property) | 천 속성을 기본으로 되돌리기 | 의상 고유 | 2 | 만듦 | Fabric List 행의 Reset: 값을 기본으로 되돌리고 이름은 둔다. 시험: test_fold_bond_fabric fabric절 |
| [Open/Save Fabric File](https://support.marvelousdesigner.com/hc/en-us/articles/47358267968153-Open-Save-Fabric-File) | 천 .zfab 저장·열기 | 의상 고유 | 후 | 없음 | MD 전용 파일 쓰기는 범위 밖(계획서 3.1), 읽기는 후 ⚑ |
| [Apply Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358270418329-Apply-Fabric) | 패턴에 천 적용: 속성 창 메뉴, 선택 패턴에 할당, 새 천으로 할당, 폴더·라이브러리·천 탭에서 끌어 놓기 | 의상 고유 | 2 | 만듦 | Garment Pattern 패널의 Fabric으로 할당하고, 3D 도구 Edit 3D 메뉴 Apply Fabric(목록에서 골라 선택 패널에)과 Apply to New Fabric(그 패널 천을 복사한 새 천을 할당)도 있다. Garment Mesh의 점 속성 fabric으로 솔버까지 간다. 끌어 놓기는 Houdini 파라미터 창에 없다. 시험: test_fold_bond_fabric fabric절 |
| [Preview Fabric Information](https://support.marvelousdesigner.com/hc/en-us/articles/47358332106905-Preview-Fabric-Information) | 라이브러리 창에서 .zfab 정보 미리보기 | 의상 고유 | — | 제외 | MD 라이브러리 UI |
| [Rename Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358328868761-Rename-Fabric) | 천 이름 바꾸기 | 의상 고유 | 2 | 만듦 | Fabric List 행의 Rename(대화상자): 그 천을 쓰는 패널의 Fabric도 새 이름으로 바뀐다. 시험: test_fold_bond_fabric fabric절 |
| [Fabric Front/Back/Side Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358373247257-Fabric-Front-Back-Side-Setting) | 패턴 앞·뒤·옆면 재질 따로(앞뒤 바꾸기 2026.0) | 의상 고유 | 5 | 없음 | 렌더링은 Houdini 재질로 같은 결과를 낼 수 있다 [미검증] |
| [Set Fabric Textures](https://support.marvelousdesigner.com/hc/en-us/articles/47358364198425-Set-Fabric-Textures) | 천 텍스처(PBR): 반복/Unified Map, 재질 종류, 기본색·색 바꾸기, 텍스처, 노멀 맵(자동/수동), 변위 맵, 색 조합, 불투명·알파 맵, 거칠기, 반사, 금속성, Substance(.sbsar) | 의상 고유 | 5 | 없음 | 없다(옛 표 천 텍스처 없음). Unity 출력 재질과 함께 5단계에서 정한다 |
| [Apply Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358377731865-Apply-Texture) | 텍스처 적용: 이미지 끌어 놓기, 속성 창 열기, PBR 맵 생성기(2024.1), 다른 앱으로 열기(2025.0) | 의상 고유 | 5 | 없음 |  |
| [Fabric Texture Normal Map](https://support.marvelousdesigner.com/hc/en-us/articles/47358370288281-Fabric-Texture-Normal-Map) | 천 노멀 맵: 세기 -10~10, 이미지 열기 | 의상 고유 | 5 | 없음 |  |
| [Opacity Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358386621337-Opacity-Setting) | 천 불투명도(0이면 안 보이고 선택도 안 됨) | 의상 고유 | 5 | 없음 |  |
| [Edit Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358423478169-Edit-Texture) | Edit Texture: 패턴별 텍스처 이동·크기·회전, 결(grainline) 회전, 고른 선에 결 평행, 우클릭 값 입력 | 의상 고유 | 2 | 만듦 | Garment Pattern의 Texture & Grainline(패널별 텍스처 이동·크기·회전, Grainline 각), 2D 메뉴 Edit Texture & Grainline...(값 입력)과 Align Grainline Parallel to Segment(고른 선분에 결 평행). Garment Mesh uv에 반영되고, 솔버의 weft / warp 축이 결 각만큼 돈다. GPU 실측(weft 4 / warp 4000 N/m 띠를 상자에 걸침): 결 0°는 늘어남 0.0001, 90°는 0.0723(약한 weft로 걸림). 시험: test_fold_bond_fabric fabric·grain절 |
| [Edit Texture Size (Property Editor)](https://support.marvelousdesigner.com/hc/en-us/articles/47358394862873-Edit-Texture-Size-Property-Editor) | 속성 창에서 텍스처 각도·폭·높이·비율 고정 | 의상 고유 | 5 | 없음 |  |
| [Refresh Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358395426713-Refresh-Texture) | 텍스처 새로 고침(같은 이름 파일을 고친 뒤 바로 반영) | 범용 | — | 다름 | Houdini 재질의 텍스처 다시 읽기로 된다 [미검증] |
| [Delete Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358411522201-Delete-Texture) | Edit Texture 우클릭으로 텍스처 지우기 | 의상 고유 | 5 | 없음 |  |
| [Show/Hide Texture  (Marvelous Designer 10 or earlier only )](https://support.marvelousdesigner.com/hc/en-us/articles/47358426726553-Show-Hide-Texture-Marvelous-Designer-10-or-earlier-only) | (MD10 이하) 2D 텍스처 보이기·숨기기 | 의상 고유 | — | 제외 | 현재 버전에 없는 기능 |
| [FABRIC PHYSICAL PROPERTIES: Physical Property Preset](https://support.marvelousdesigner.com/hc/en-us/articles/47358440962713-FABRIC-PHYSICAL-PROPERTIES-Physical-Property-Preset) | 물성 프리셋(미리 맞춘 천 종류) | 의상 고유 | — | 제외 | MD 내장 콘텐츠(계획서 3.1 원단 프리셋 라이브러리) |
| [FABRIC PHYSICAL PROPERTIES: Physical Property Detail Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358427696025-FABRIC-PHYSICAL-PROPERTIES-Physical-Property-Detail-Setting) | 물성 세부 설정: 슬라이더 0~99 또는 실제 값, 묶음 편집(Grouped/Individual) | 의상 고유 | 2 | 만듦 | Garment Sim의 물성마다 Detail 0~99 슬라이더와 실제 값이 서로 따라간다(늘어남·굽힘·밀도는 로그, Buckling·Friction은 선형). Detail Grouped면 Weft / Warp를 함께, Individual이면 하나만 바꾼다. 시험: test_fold_bond_fabric fabric절 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Stretch-Weft/Warp, Shear](https://support.marvelousdesigner.com/hc/en-us/articles/47358420149017-FABRIC-PHYSICAL-PROPERTIES-Adjust-Stretch-Weft-Warp-Shear) | 늘어남(Weft/Warp)과 전단(Shear) 세기 | 의상 고유 | 2 | 만듦 | Stretch-Weft / Warp, Shear(N/m): Default Fabric과 Fabric List 행마다 있고 Style3D tri_aniso_ke로 솔버에 간다(솔버의 fabrics 줄로 확인). MD 값과 단위 대응은 확인하지 않았다 [미검증]. GPU 실측: weft 4 / warp 4000 띠의 늘어남이 결 방향에 따라 0.0723 / 0.0001. 시험: test_fold_bond_fabric fabric·grain절 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Bending-Weft/Warp](https://support.marvelousdesigner.com/hc/en-us/articles/47358432358809-FABRIC-PHYSICAL-PROPERTIES-Adjust-Bending-Weft-Warp) | 굽힘 세기(Weft/Warp 따로) | 의상 고유 | 2 | 만듦 | Bending-Weft / Warp: edge_aniso_ke로 솔버에 간다(fabrics 줄). GPU 실측(상자에 걸친 정사각형): 굽힘 2e-3 / 1e-3은 가장 낮은 점 0.151 m, 1e-4 / 5e-5는 0.120 m. MD 단위 대응 [미검증]. 시험: test_fold_bond_fabric fabric·buckle절 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Buckling Ratio](https://support.marvelousdesigner.com/hc/en-us/articles/47358420908313-FABRIC-PHYSICAL-PROPERTIES-Adjust-Buckling-Ratio) | Buckling Ratio(0~100%, 높을수록 잘 꺾임) | 의상 고유 | 2 | 만듦 | Buckling Ratio 0~100 %: 모서리의 굽힘 곡률이 (1 − Ratio/100) × 20 /m(Ratio 0+에서 반지름 5 cm)를 넘으면 꺾인다. 각이 아니라 곡률이라 메시 크기에 매이지 않는다. 0은 끔. GPU 실측(굽힘 2e-3 정사각형을 상자에 걸침): Ratio 0은 0.151 m로 없을 때와 같고, Ratio 90 / Stiffness 5 %는 0.127 m로 꺾여 내려간다(부드러운 천 0.120 m). 시험: test_fold_bond_fabric fabric·buckle절 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Buckling Stiffness](https://support.marvelousdesigner.com/hc/en-us/articles/47358443144985-FABRIC-PHYSICAL-PROPERTIES-Adjust-Buckling-Stiffness) | Buckling Stiffness(굽힘 세기의 몇 %로 모서리가 접히는지) | 의상 고유 | 2 | 만듦 | Buckling Stiffness %: 꺾인 뒤 남는 굽힘 세기. 솔버는 굽힘의 (100 − Stiffness) %를 꺾임 곡률에서 포화시켜 그 너머는 Stiffness %만 남긴다(솔버 줄 'buckling edges (stiffness [20.0] %, curvature [12.0] /m)'). GPU 실측은 Buckling Ratio 줄과 같다. 시험: test_fold_bond_fabric fabric·buckle절 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Internal Damping](https://support.marvelousdesigner.com/hc/en-us/articles/47358433418905-FABRIC-PHYSICAL-PROPERTIES-Adjust-Internal-Damping) | 내부 감쇠(움직이는 옷이 튀는 속도) | 의상 고유 | 후 | 없음 | 애니메이션에서 의미가 크다 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Density/Weight (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358460243737-FABRIC-PHYSICAL-PROPERTIES-Adjust-Density-Weight-Ver-2024-1) | (2024.1) 무게(gsm) | 의상 고유 | 2 | 만듦 | Density(10~1000 g/m²): Default Fabric과 Fabric List 행마다 점 질량으로 솔버에 간다(fabrics 줄 'density 333 g/m2'). Bond 프리셋은 밀도를 더한다. 시험: test_fold_bond_fabric fabric·press절 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Friction Coefficient](https://support.marvelousdesigner.com/hc/en-us/articles/47358444242457-FABRIC-PHYSICAL-PROPERTIES-Adjust-Friction-Coefficient) | 천 마찰 계수(옷끼리) | 의상 고유 | 2 | 만듦 | 천의 Friction이 천끼리 접촉의 마찰 계수이기도 하다(두 천은 sqrt(a × b)로 섞음, garment_contact의 vf / ee 접촉에 정지·운동 마찰). 몸·바닥은 sqrt(천 × 아바타). GPU 실측(20° 경사의 30 cm 천 위 15 cm 천): Friction 0.05(섞인 0.22 < tan 20° 0.36)는 20프레임에 64 mm 미끄러짐(해석 72 mm), 0.8(섞인 0.89)은 0.0 mm로 붙어 있고 솔버가 30프레임에 정지(떨림 없음). 시험: test_fold_bond_fabric friction절 |
| [FABRIC PHYSICAL PROPERTIES: Open/Save Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358434392857-FABRIC-PHYSICAL-PROPERTIES-Open-Save-Fabric) | 물성 .psp 저장·열기 | 의상 고유 | — | 제외 | MD 전용 파일 ⚑ |
| [FABRIC PHYSICAL PROPERTIES: Adjust Collision Thickness](https://support.marvelousdesigner.com/hc/en-us/articles/47358430412441-FABRIC-PHYSICAL-PROPERTIES-Adjust-Collision-Thickness) | 충돌 두께(기본 한쪽 1.5 mm, 합 3 mm), 2026.1에서 렌더 두께 방향과 맞춤 | 의상 고유 | 1 | 만듦 | Garment Sim의 Collision Thickness(한쪽, 기본 1.5 mm)와 Garment Pattern의 패널별 Collision Thickness(0이면 Garment Sim 값을 물려받음)가 점마다 솔버에 가고, 천끼리의 접촉 두께는 두 쪽의 합이다. 실측: 두 천이 1.5 + 1.5 mm에서 3.0 mm, 1.5 + 4 mm에서 5.5 mm 떨어져 멈춘다(tests/test_sim_fabric.py layers). 렌더 두께 방향(2026.1)은 없다 |
| [FABRIC PHYSICAL PROPERTIES: Adjust Rendering Thickness](https://support.marvelousdesigner.com/hc/en-us/articles/47358450148761-FABRIC-PHYSICAL-PROPERTIES-Adjust-Rendering-Thickness) | 렌더 두께(기본 0.5 mm, 천 단위·패턴 단위) | 의상 고유 | 5 | 없음 |  |

## 20. Material

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Denim Wet Wash Effect](https://support.marvelousdesigner.com/hc/en-us/articles/48920020621849-Denim-Wet-Wash-Effect) | (2025.1) 데님 워싱 효과: 재질 종류 Denim, 워시 맵, 세기, 혼합, 흡수, 시간, 퍼커링 마모 | 범용 | — | 제외 | VRChat 출력에 불필요한 렌더링 효과 ⚑ |
| [Import All PBR Maps Once (ver 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358119536665-Import-All-PBR-Maps-Once-ver-2025-0) | (2025.0) 기본색 맵을 넣으면 같은 폴더의 PBR 맵을 이름 규칙(_normal, _ROUGH 등)으로 함께 가져오기, 끌어 놓기(2026.2) | 범용 | 5 | 일부 | Houdini 재질에서 맵을 하나씩 지정하면 같은 결과다. 이름 규칙으로 한꺼번에 넣는 기능이 Houdini에 있는지 확인하지 않았다 [미검증] |
| [PBR Map Generator (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358164759193-PBR-Map-Generator-Ver-2024-1) | (2024.1) 기본색 맵에서 변위·불투명·거칠기·금속성 맵 자동 생성 | 범용 | 후 | 없음 | Houdini COP으로 만들 수 있다 [미검증] |
| [Apply Substance SBSAR Materials to Trims, Buttons, and Avatars](https://support.marvelousdesigner.com/hc/en-us/articles/47358170767897-Apply-Substance-SBSAR-Materials-to-Trims-Buttons-and-Avatars) | Substance(.sbsar) 재질을 부자재·단추·아바타에 적용 | 범용 | — | 제외 | Substance 연동은 VRChat 출력에 필요 없다 ⚑ |
| [Default Color Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358231844249-Default-Color-Setting) | 기본 색 지정(색상 창, 스포이트, 팔레트 저장) | 범용 | — | 만듦 | Houdini Color Editor(색 휠, 스포이트, 팔레트) [문서 ref/windows/coloreditor] |
| [[Beta] Fur Rendering in 3D Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358127687193--Beta-Fur-Rendering-in-3D-Window) | [베타] 털(Fur Strand): 멜라닌, 광택, 그라데이션, 길이·두께·굽힘·밀도, 맵, 클러스터, 중력, 컬, 변화, USD 내보내기 | 범용 | — | 제외 | VRChat 아바타 의상 범위 밖. Houdini Groom이 같은 결과를 낸다 [미검증] ⚑ |
| [Eyedropper](https://support.marvelousdesigner.com/hc/en-us/articles/47358272577049-Eyedropper) | 스포이트: 화면 어디서나 색 추출, Esc로 끝 | 범용 | — | 만듦 | Houdini Color Editor의 Pick color from screen 스포이트 [문서 ref/windows/coloreditor] |
| [Add Color Swatch](https://support.marvelousdesigner.com/hc/en-us/articles/47358275430297-Add-Color-Swatch) | 사용자 팔레트에 색 견본 추가 | 범용 | — | 만듦 | Houdini Color Editor 팔레트에 견본을 끌어 넣는다 [문서 ref/windows/coloreditor] |
| [Edit Color Swatch](https://support.marvelousdesigner.com/hc/en-us/articles/47358291104409-Edit-Color-Swatch) | 색 견본 이름 바꾸기·순서·팔레트 초기화 | 범용 | — | 만듦 | Houdini 팔레트 견본 순서 바꾸기·우클릭 이름 바꾸기·삭제, 저장·되돌리기 [문서 ref/windows/coloreditor] |
| [Color Palette](https://support.marvelousdesigner.com/hc/en-us/articles/47358288401177-Color-Palette) | Illustrator·Photoshop 팔레트 가져오기, 자체 팔레트 | 범용 | — | 일부 | Houdini 팔레트 만들기·복제는 된다. Illustrator·Photoshop 팔레트 가져오기는 문서에 없다 [문서 ref/windows/coloreditor] |
| [Palette Library](https://support.marvelousdesigner.com/hc/en-us/articles/47358304575641-Palette-Library) | 팔레트 라이브러리: .aco/.aso 불러오기, 표시 방식, 복사, 색 검색(11) | 범용 | — | 일부 | Houdini 팔레트 검색·표시 크기·이름 표시는 된다. .aco/.aso 불러오기는 문서에 없다 [문서 ref/windows/coloreditor] |
| [Open/Save Color Palette File](https://support.marvelousdesigner.com/hc/en-us/articles/47358357154201-Open-Save-Color-Palette-File) | 팔레트 파일 .ace/.ase 열기, .aco 저장 | 범용 | — | 없음 | Houdini Color Editor 문서에 .ace/.ase/.aco 입출력이 없다 [문서 ref/windows/coloreditor] |
| [Desaturation](https://support.marvelousdesigner.com/hc/en-us/articles/47358385730457-Desaturation) | Desaturation: 텍스처 무늬는 두고 색 바꾸기(그림자 세기·밝기) | 범용 | 5 | 만듦 | Houdini 재질의 텍스처 색 보정으로 같은 결과 [미검증] |

## 21. Graphic

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Graphic Style Window (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358125500825-Graphic-Style-Window-2025-0) | (2025.0) Object Browser 그래픽 탭: 이미지 추가·끌어 놓기, 복사, 할당, 고른 그래픽 이미지 바꾸기 | 의상 고유 | 후 | 없음 | 그래픽(패턴 위 로고·프린트)이 없다 |
| [Group Graphics (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65208009457433-Group-Graphics-ver-2026-2) | (2026.2) 그래픽 묶기: 하위 레이어, 함께 이동·회전·크기, 잠금, 순서 | 의상 고유 | — | 제외 | 설치본에 없다 ⚑ |
| [Graphic Style Properties (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358146871065-Graphic-Style-Properties-Ver-2025-0) | (2025.0) 그래픽 스타일 속성: 면, 반복, 재봉선 넘어 배치, Fur Trimmer(2026.0), PBR 재질 맵, 크기; 개별 속성(허용 오차, 회전, Z 오프셋, 2D 측정), 우클릭(삭제, 복사, 순서, 회전, 반복, 원래 크기, 뒤집기, 위치 잠금 2026.1, 확대) | 의상 고유 | 후 | 없음 |  |
| [Apply Graphic Image](https://support.marvelousdesigner.com/hc/en-us/articles/47358239678745-Apply-Graphic-Image) | Graphic(2D/3D Pattern): 이미지를 골라 패턴 클릭, 폭·높이·외곽/중심 기준 위치 입력, AI/PDF 대지 선택 | 의상 고유 | 후 | 없음 |  |
| [Copy/Duplicate Graphic Image](https://support.marvelousdesigner.com/hc/en-us/articles/47358219170073-Copy-Duplicate-Graphic-Image) | 그래픽 복사·붙여넣기(Ctrl+C/V), 대칭 패턴에 복제 | 의상 고유 | 후 | 없음 |  |
| [Delete Graphic Image](https://support.marvelousdesigner.com/hc/en-us/articles/47358249904537-Delete-Graphic-Image) | 그래픽 삭제(우클릭) | 의상 고유 | 후 | 없음 |  |
| [Transform Graphic](https://support.marvelousdesigner.com/hc/en-us/articles/47358282759193-Transform-Graphic) | Transform Graphic: 클릭·Shift·박스 선택, 드래그·화살표 이동, Shift 45°, 우클릭/F1 거리 입력, 2D 크기 기즈모 | 의상 고유 | 후 | 없음 |  |
| [Edit Graphic Size (Property Editor)](https://support.marvelousdesigner.com/hc/en-us/articles/47358288909337-Edit-Graphic-Size-Property-Editor) | 속성 창에서 그래픽 이름, 분류(자수·로고·프린트·워싱), 재질, 면, 재봉선 넘기, 반복, 회전·크기·Z 오프셋 | 의상 고유 | 후 | 없음 |  |
| [Graphic Configuration](https://support.marvelousdesigner.com/hc/en-us/articles/47358340283033-Graphic-Configuration) | 그래픽 반복(X축, Y축, 패턴 전체, 원래대로) | 의상 고유 | 후 | 없음 |  |
| [Create 2D Graphic Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358313096473-Create-2D-Graphic-Measurement) | 그래픽 위치를 패턴 외곽까지 2D 측정으로 보기 | 의상 고유 | 후 | 없음 |  |
| [Apply Normal Map To Graphic Image](https://support.marvelousdesigner.com/hc/en-us/articles/47358344070937-Apply-Normal-Map-To-Graphic-Image) | 그래픽 노멀 맵 세기 -10~10 | 의상 고유 | 후 | 없음 |  |

## 22. Select Mesh/Pin

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Mask Mesh (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001284654105-Mask-Mesh-ver-2026-2) | (2026.2) Mask Mesh: 옷 면을 브러시·박스·올가미로 숨기기(내보내기에서 빠짐, 시뮬레이션에는 영향 없음) | 의상 고유 | — | 제외 | 설치본에 없다 ⚑ |
| [Pins](https://support.marvelousdesigner.com/hc/en-us/articles/47358146159769-Pins) | Pins: 점·박스·올가미로 핀, W+클릭, 선분·패턴·내부선 더블클릭, 핀 끌기·기즈모, 삭제, 대칭 복제(2024.2), 아바타에 붙이기·떼기 | 의상 고유 | 4 | 없음 | 없다(옛 표). 시뮬레이션 중 드래그는 Grab Radius(기본 0.03 m) 안의 점을 잡지만 놓으면 풀린다 |
| [Select Mesh (Brush) (Above ver. 9)](https://support.marvelousdesigner.com/hc/en-us/articles/47782692703257-Select-Mesh-Brush-Above-ver-9) | (9 이상) Select Mesh (Brush): 세기·크기·초점 브러시 선택, Shift/Ctrl 추가·빼기, 우클릭 Subdivide·부분 Freeze·부분 Solidify | 의상 고유 | 4 | 없음 | 없다(옛 표 Select Mesh brush 없음) |
| [Select Mesh](https://support.marvelousdesigner.com/hc/en-us/articles/47358420587289-Select-Mesh) | Select Mesh (Box/Lasso): 메시 점 선택(초록), 끌기·기즈모 이동, 선분·패턴·내부선 더블클릭 | 의상 고유 | 4 | 없음 |  |
| [Roll Up Selected Area](https://support.marvelousdesigner.com/hc/en-us/articles/47358443536537-Roll-Up-Selected-Area) | 고른 영역을 가로·세로로 말아 올리기 | 의상 고유 | 후 | 없음 |  |
| [Create Pin](https://support.marvelousdesigner.com/hc/en-us/articles/47358422800537-Create-Pin) | Create Pin: Pin (Box/Lasso), W+클릭, 더블클릭으로 선분·패턴·내부선 핀 | 의상 고유 | 4 | 없음 | 위 Pins 줄과 같은 내용 |
| [Delete Pin](https://support.marvelousdesigner.com/hc/en-us/articles/47358434963609-Delete-Pin) | Delete Pin: 우클릭 선택·전체 삭제, W+클릭 | 의상 고유 | 4 | 없음 |  |
| [Attach Pin to/Detach Pin from Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/47358452805913-Attach-Pin-to-Detach-Pin-from-Avatar) | 핀을 가장 가까운 아바타 부분에 붙이기·떼기(애니메이션 때 미끄러짐 방지) | 의상 고유 | 4 | 없음 | 없다(옛 표) |

## 23. Tack

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Line Tack (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65210815944985-Line-Tack-ver-2026-2) | (2026.2) Line Tack 도구(패턴·아바타·부자재 사이 선 택, 앵커 점, Ctrl 곡선, 우클릭 삭제·뒤집기·점 추가) | 의상 고유 | — | 제외 | 설치본에 없다(같은 기능의 옛 Line Tack은 아래 줄) ⚑ |
| [Tack](https://support.marvelousdesigner.com/hc/en-us/articles/47358185301017-Tack) | Tack: 드레이프된 옷의 두 점을 이어 고정, 2D에서도 만들고 고치기 | 의상 고유 | 4 | 없음 |  |
| [Copy/Paste Tack](https://support.marvelousdesigner.com/hc/en-us/articles/47358209262361-Copy-Paste-Tack) | 택 복사·붙여넣기·대칭 붙여넣기, 대칭 패턴에 복제 | 의상 고유 | 4 | 없음 |  |
| [Edit/Delete Tack](https://support.marvelousdesigner.com/hc/en-us/articles/47358242158105-Edit-Delete-Tack) | 택 끝점 끌어 위치·간격 바꾸기, Delete·우클릭 삭제 | 의상 고유 | 4 | 없음 |  |
| [Tack on Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/47358249329305-Tack-on-Avatar) | Tack on Avatar: 옷의 한 점을 아바타 한 점에 고정 | 의상 고유 | 4 | 없음 |  |
| [Line Tack on Garment](https://support.marvelousdesigner.com/hc/en-us/articles/47358252467993-Line-Tack-on-Garment) | (MD7) 옷 위에 선·모양 두 개를 더블클릭으로 그려 서로 붙이기, Shift 중심선 안내, Ctrl 곡선, Delete/Esc 취소 | 의상 고유 | 4 | 없음 |  |
| [Edit Line Tack](https://support.marvelousdesigner.com/hc/en-us/articles/47358255439129-Edit-Line-Tack) | (MD7) Line Tack 편집: 점 이동·삭제, 선 뒤집기, 선 사이 실 길이 | 의상 고유 | 4 | 없음 |  |
| [Line Tack on Avatar](https://support.marvelousdesigner.com/hc/en-us/articles/47358294114969-Line-Tack-on-Avatar) | (MD7) Line Tack on Avatar: 옷 선과 아바타 선을 붙이기 | 의상 고유 | 4 | 없음 |  |

## 24. 3D Lines

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [3D Pencil (Avatar)](https://support.marvelousdesigner.com/hc/en-us/articles/55654873005081-3D-Pencil-Avatar) | (2026.0) 3D Pencil (Avatar): 앞·뒤 고정 시점에서 아바타 위에 스케치, 지우개, 대칭, 변환 안내(Detailed/Rough 2026.2), 3D Pen으로 변환 | 의상 고유 | 후 | 없음 |  |
| [Styleline Editing](https://support.marvelousdesigner.com/hc/en-us/articles/47358182919065-Styleline-Editing) | Styleline Editing: 3D 창에서 스타일 선 편집·크기·이동·그리기, 2D 패턴이 바로 따라 바뀜 | 의상 고유 | 후 | 없음 |  |
| [Line (3D Pattern) / 3D Pen (Garment)](https://support.marvelousdesigner.com/hc/en-us/articles/47358203039257-Line-3D-Pattern-3D-Pen-Garment) | 3D Pen (Garment): 3D 옷 위에 선·모양 그리기(Ctrl 곡선, 더블클릭 끝), 2D 패턴에 기준선으로 | 의상 고유 | 후 | 없음 |  |
| [Edit Line (3D Pattern) / Edit 3D Pen (Garment)](https://support.marvelousdesigner.com/hc/en-us/articles/47358212337305-Edit-Line-3D-Pattern-Edit-3D-Pen-Garment) | Edit 3D Pen (Garment): 선분 선택, 끝점 끌기, 우클릭·Delete 삭제 | 의상 고유 | 후 | 없음 |  |
| [Edit Line (3D Pattern) Right-Click Pop-Up Menu](https://support.marvelousdesigner.com/hc/en-us/articles/47358229195801-Edit-Line-3D-Pattern-Right-Click-Pop-Up-Menu) | 3D Pen 선 우클릭: 삭제, 점·곡선점 추가, Cut, Cut & Sew, 대칭 Cut, 내부 모양으로 따라 그리기·바꾸기 | 의상 고유 | 후 | 없음 | 3D 선으로 자르기는 없다. 자르기는 Garment Cut 노드뿐이다 |
| [Create Line (Avatar) / 3D Pen (Avatar)](https://support.marvelousdesigner.com/hc/en-us/articles/47358252183833-Create-Line-Avatar-3D-Pen-Avatar) | 3D Pen (Avatar): 아바타 위에 선·모양, 대칭 그리기, P로 공간/아바타 위 전환(2025.1), Ctrl 곡선, Delete·Esc 취소 | 의상 고유 | 후 | 없음 |  |
| [Edit Line (Avatar) / Edit 3D Pen (Avatar)](https://support.marvelousdesigner.com/hc/en-us/articles/47358278594713-Edit-Line-Avatar-Edit-3D-Pen-Avatar) | Edit 3D Pen (Avatar): 선택·이동·삭제, Shift 여러 개, Ctrl+A, 여러 점 기즈모(2026.2) | 의상 고유 | 후 | 없음 |  |
| [Add Point or Curve Point to Line (Avatar)](https://support.marvelousdesigner.com/hc/en-us/articles/47358293962777-Add-Point-or-Curve-Point-to-Line-Avatar) | 아바타 선에 점·곡선점 추가(우클릭) | 의상 고유 | 후 | 없음 |  |
| [Flatten](https://support.marvelousdesigner.com/hc/en-us/articles/47358340247193-Flatten) | Flatten: 아바타 위 닫힌 모양을 패턴으로 펼치기(Enter 따로, Shift+Enter 합쳐서), 이웃 패턴 자동 재봉 | 의상 고유 | 후 | 없음 |  |
| [Flattening as Straight Line](https://support.marvelousdesigner.com/hc/en-us/articles/47358319689881-Flattening-as-Straight-Line) | 아바타 선을 직선으로 펼치기(앞·뒤 중심선) | 의상 고유 | 후 | 없음 |  |
| [Show Line (Avatar)](https://support.marvelousdesigner.com/hc/en-us/articles/47358329003417-Show-Line-Avatar) | 아바타 선 보이기·숨기기 | 의상 고유 | 후 | 없음 |  |

## 25. Topstitch

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Register Topstitch (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358155220249-Register-Topstitch-2025-0) | (2025.0) OBJ 스티치 등록(Y축 면, 원점 접점, mm, 꼭짓점 1000개 이하), 텍스처 스티치 등록(.sst 5장 이름 규칙) | 의상 고유 | 후 | 없음 | 스티치가 없다 |
| [Topstitch Style Window (ver. 2025)](https://support.marvelousdesigner.com/hc/en-us/articles/47358111815705-Topstitch-Style-Window-ver-2025) | (2025.0) Object Browser 스티치 탭: 추가·끌어 놓기, 복사, 할당, 새 스타일 할당(J 도구) | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Polygon Optimization (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358112803225-TOPSTITCH-STYLE-PROPERTIES-Polygon-Optimization-Ver-2025-0) | (2025.0) OBJ 스티치 폴리곤 수 최적화 | 의상 고유 | 2 | 없음 | 게임 출력에서 폴리곤 수가 중요하다 |
| [Topstitch Style Property Editor (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358128286617-Topstitch-Style-Property-Editor-ver-2025-0) | (2025.0) 스티치 스타일 속성: OBJ/텍스처 종류, 오프셋, 줄 수 1~5, 모양(Bartack, Buttonhole, Single, Overlock, Pickstitch, Zigzag), SPI 길이·간격·실 두께, 재질 PBR, 면, 줄 간격, 3D; 개별 속성(늘이기, 모서리, Z 오프셋); 목록 우클릭(삭제, 안 쓰는 것 삭제, 이름, 초기화) | 의상 고유 | 2 | 없음 |  |
| [Segment Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358178144025-Segment-Topstitch) | Segment Topstitch: 선분 클릭, 드래그·올가미로 여러 선분, 시뮬레이션 중 OBJ 스티치 숨김 | 의상 고유 | 2 | 없음 |  |
| [Free Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358222294937-Free-Topstitch) | Free Topstitch: 점과 무관하게 시작·끝 클릭, 우클릭 길이 입력 | 의상 고유 | 2 | 없음 |  |
| [Seamline Topstitch (ver MD10)](https://support.marvelousdesigner.com/hc/en-us/articles/47358211010457-Seamline-Topstitch-ver-MD10) | (MD10) Seamline Topstitch: 재봉선 위에 시작·끝 클릭 | 의상 고유 | 2 | 없음 |  |
| [Edit Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358245443993-Edit-Topstitch) | Edit Topstitch: 끌어 위치 옮기기, 끝점 끌어 길이, Linked Editing 풀기(2026.2) | 의상 고유 | 2 | 없음 |  |
| [Delete Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358262174361-Delete-Topstitch) | 스티치 삭제(우클릭) | 의상 고유 | 2 | 없음 |  |
| [Topstitch Right-Click Pop-Up Menu](https://support.marvelousdesigner.com/hc/en-us/articles/47358290872985-Topstitch-Right-Click-Pop-Up-Menu) | 스티치 우클릭: 같은 속성 모두 선택, 새 스타일 할당, 삭제, 스티치 위에 내부선 만들기 | 의상 고유 | 2 | 없음 |  |
| [Texture Stitch (Above ver. 11)](https://support.marvelousdesigner.com/hc/en-us/articles/47358269706009-Texture-Stitch-Above-ver-11) | (11 이상) 텍스처 스티치: 스티치 노멀 맵을 쓰거나 굽기 | 의상 고유 | 5 | 없음 | Unity 출력에서는 스티치를 텍스처로 굽는 편이 폴리곤이 적다 [미검증] |
| [Show/Hide Topstitch (Below ver.10)](https://support.marvelousdesigner.com/hc/en-us/articles/47358324542873-Show-Hide-Topstitch-Below-ver-10) | (10 이하) 2D 스티치 보이기·숨기기 | 의상 고유 | 2 | 없음 |  |
| [Topstitch List Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358319306521-Topstitch-List-Window) | 스티치 목록 창: 만들기, 복사, 적용, Default_Topstitch는 삭제 불가 | 의상 고유 | 2 | 없음 |  |
| [Create Additional Topstitch Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358333771801-Create-Additional-Topstitch-Style) | 스티치 스타일 추가(Topstitch_1…), 라이브러리·파일에서 .sst 끌어 놓기 | 의상 고유 | 2 | 없음 |  |
| [Apply Topstitch Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358373087641-Apply-Topstitch-Style) | 고른 스티치에 스타일 적용·새 스타일로 적용 | 의상 고유 | 2 | 없음 |  |
| [Copy Topstitch Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358347217433-Copy-Topstitch-Style) | 스티치 스타일 복사 | 의상 고유 | 2 | 없음 |  |
| [Reset Topstitch Style Property](https://support.marvelousdesigner.com/hc/en-us/articles/47358367113753-Reset-Topstitch-Style-Property) | (2.5) 스티치 스타일 속성 초기화 | 의상 고유 | 2 | 없음 |  |
| [Open/ Save Topstitch Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358389918873-Open-Save-Topstitch-Style) | 스티치 스타일 .sst 열기·저장 | 의상 고유 | — | 제외 | MD 전용 파일 ⚑ |
| [Delete Topstitch Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358384635033-Delete-Topstitch-Style) | 스티치 스타일 삭제(쓰이지 않을 때만) | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Open/Save Topstitch Item](https://support.marvelousdesigner.com/hc/en-us/articles/47358401584921-TOPSTITCH-STYLE-PROPERTIES-Open-Save-Topstitch-Item) | 스티치 항목 .sst 저장·열기 | 의상 고유 | — | 제외 | 위 줄과 같은 MD 전용 파일 ⚑ |
| [TOPSTITCH STYLE PROPERTIES: Rename Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358393041305-TOPSTITCH-STYLE-PROPERTIES-Rename-Topstitch) | 스티치 이름 바꾸기 | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Topstitch Style Preset](https://support.marvelousdesigner.com/hc/en-us/articles/47358403528985-TOPSTITCH-STYLE-PROPERTIES-Topstitch-Style-Preset) | 스티치 프리셋(Custom, Bartack, Buttonhole, Single, Overlock, Pickstitch, Zigzag), 값을 바꾸면 Custom | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Topstitch Length](https://support.marvelousdesigner.com/hc/en-us/articles/47358394757273-TOPSTITCH-STYLE-PROPERTIES-Topstitch-Length) | 스티치 길이(3D에 보이는 땀 길이) | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Topstitch Offset](https://support.marvelousdesigner.com/hc/en-us/articles/47358395317913-TOPSTITCH-STYLE-PROPERTIES-Topstitch-Offset) | 스티치 오프셋(외곽선·내부선에서 떨어진 거리) | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Apply Topstitch Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358440413849-TOPSTITCH-STYLE-PROPERTIES-Apply-Topstitch-Texture) | 스티치 텍스처 적용(종류가 Texture일 때) | 의상 고유 | 5 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Apply Normal Map to Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358426952729-TOPSTITCH-STYLE-PROPERTIES-Apply-Normal-Map-to-Topstitch) | 스티치 노멀 맵 세기 -10~10, 이미지 | 의상 고유 | 5 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Topstitch Default Color Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358397640601-TOPSTITCH-STYLE-PROPERTIES-Topstitch-Default-Color-Setting) | 스티치 기본 색 | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Topstitch Face Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358431751449-TOPSTITCH-STYLE-PROPERTIES-Topstitch-Face-Setting) | 스티치 면(앞·뒤·양쪽) | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Number of Topstitch Line Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358442246297-TOPSTITCH-STYLE-PROPERTIES-Number-of-Topstitch-Line-Setting) | 스티치 줄 수와 줄 간격 | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH STYLE PROPERTIES: Exaggerate Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358420787993-TOPSTITCH-STYLE-PROPERTIES-Exaggerate-Topstitch) | 3D 옵션: 스티치 아래 눌린 자국(노멀 맵, 세기, 두께) | 의상 고유 | 5 | 없음 |  |
| [TOPSTITCH PROPERTIES: Extend Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358429068057-TOPSTITCH-PROPERTIES-Extend-Topstitch) | 스티치 시작·끝을 패턴 외곽까지 늘이기 | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH PROPERTIES: Flip Topstitch](https://support.marvelousdesigner.com/hc/en-us/articles/47358459736729-TOPSTITCH-PROPERTIES-Flip-Topstitch) | 내부선 스티치 방향 뒤집기(재단선 위는 항상 안쪽) | 의상 고유 | 2 | 없음 |  |
| [TOPSTITCH PROPERTIES: Topstitch Corner Type](https://support.marvelousdesigner.com/hc/en-us/articles/47358449159961-TOPSTITCH-PROPERTIES-Topstitch-Corner-Type) | 스티치 모서리: Curved, Right Angled, Smooth | 의상 고유 | 2 | 없음 |  |

## 26. Puckering

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Puckering Style Window (2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358111713817-Puckering-Style-Window-2025-0) | (2025.0) Object Browser 퍼커링 스타일: 추가, .ptp 끌어 놓기, 복사, 할당, 새 스타일 할당 | 의상 고유 | 후 | 없음 |  |
| [Puckering (ver 2024.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358162160409-Puckering-ver-2024-0) | (2024.0) Puckering: 선분·자유·재봉선 퍼커링(노멀·색 맵으로 주름 표현), 편집(이동·길이), 속성(늘이기, 오프셋, 양쪽, 뒤집기), 스타일 속성(재질 프리셋, 텍스처, 노멀, 밀도, 폭), 보이기 | 의상 고유 | 후 | 없음 |  |

## 27. Button

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Buttonhole Style Window (ver. 2025)](https://support.marvelousdesigner.com/hc/en-us/articles/47358111951769-Buttonhole-Style-Window-ver-2025) | (2025.0) Object Browser 단춧구멍 탭: 추가·끌어 놓기, 복사, 할당, 새 스타일 할당, 우클릭(삭제, 안 쓰는 것 삭제, 이름, 초기화) | 의상 고유 | 2 | 없음 | 단추·단춧구멍이 없다(옛 표 범위 밖 → 계획서 3.1에서 범위 안으로 바뀜) |
| [Snap Button (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65111178894745-Snap-Button-ver-2026-2) | (2026.2) Snap Button: Cap/Socket/Stud/Post 네 부분, 소켓·스터드 배치, 두 번 클릭으로 채우기, 우클릭(복사, 삭제, 대칭 복제, 반대 종류로 바꾸기), 스타일 속성, .sbtn 세트 등록 | 의상 고유 | — | 제외 | 설치본에 없다 ⚑ |
| [Button Style Window (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358142293785-Button-Style-Window-ver-2025-0) | (2025.0) Object Browser 단추 탭: 추가·끌어 놓기, 복사, 할당, 새 스타일 할당 | 의상 고유 | 2 | 없음 |  |
| [Buttonhole Style Property (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358144548377-Buttonhole-Style-Property-Ver-2025-0) | (2025.0) 단춧구멍 스타일 속성: 이름, 모양(+로 OBJ 등록), 폭, 재질(색, 변위, 불투명, 거칠기, 금속성) | 의상 고유 | 2 | 없음 |  |
| [Button Property Editor (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358121260441-Button-Property-Editor-ver-2025-0) | (2025.0) 단추 스타일 속성: 모양(OBJ 등록, CONNECT), 실 종류(Cross/Parallel/Square), 폭, 단춧구멍 연동, 두께, 무게, 재질 PBR, 폴리곤 최적화(Count, Plane); 개별 속성(각도, 실 길이, 충돌 켜기/끄기, 2D 측정); 목록 우클릭 | 의상 고유 | 2 | 없음 |  |
| [Create Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358185011225-Create-Button) | Button: 3D 옷·2D 패턴 클릭으로 단추 만들기, 우클릭 거리 입력 | 의상 고유 | 2 | 없음 |  |
| [Create Buttons along Pattern Outline](https://support.marvelousdesigner.com/hc/en-us/articles/47358214462745-Create-Buttons-along-Pattern-Outline) | 패턴 외곽선을 따라 단추 만들기: 시작 위치 반복 또는 고르게 나누기(11), 거리·간격·개수·반대 방향, 묶음 선택·풀기 | 의상 고유 | 2 | 없음 |  |
| [Create Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358241901593-Create-Buttonhole) | Buttonhole: 클릭해 단춧구멍과 옷 겹 수 입력, 우클릭 거리 입력 | 의상 고유 | 2 | 없음 |  |
| [Create Buttonholes along Pattern Outline (Ver. 5.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358235204121-Create-Buttonholes-along-Pattern-Outline-Ver-5-1) | (5.1) 패턴 외곽선을 따라 단춧구멍 만들기(거리, 간격, 개수, 묶음) | 의상 고유 | 2 | 없음 |  |
| [Mirror Paste](https://support.marvelousdesigner.com/hc/en-us/articles/47358296814745-Mirror-Paste) | 패턴·내부 도형 대칭 붙여넣기(Ctrl+R), Shift 직선 이동 | 의상 고유 | 2 | 없음 | 단추 장에 있으나 패턴 편집 기능이다. 패턴 복사·붙여넣기 줄과 같이 없다 |
| [Fasten/Unfasten Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358265086361-Fasten-Unfasten-Button) | Fasten Button: 단추를 누른 뒤 단춧구멍을 눌러 채우기, 잠금 아이콘, 드래그로 여러 개, 다시 눌러 풀기 | 의상 고유 | 2 | 없음 |  |
| [Move Fastened Button/Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358254665113-Move-Fastened-Button-Buttonhole) | 채운 단추만, 또는 단추와 단춧구멍을 함께 옮기기(Shift) | 의상 고유 | 2 | 없음 |  |
| [Copy/Paste Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358280720153-Copy-Paste-Button) | 단추 복사·붙여넣기, 우클릭으로 간격·개수·위치 입력, 대칭 패턴에 복제 | 의상 고유 | 2 | 없음 |  |
| [Copy/Paste Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358296297881-Copy-Paste-Buttonhole) | 단춧구멍 복사·붙여넣기, 간격·개수·위치 입력 | 의상 고유 | 2 | 없음 |  |
| [Mirror Paste Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358342146841-Mirror-Paste-Button) | 단추 대칭 붙여넣기(Ctrl+R, 위치만 대칭) | 의상 고유 | 2 | 없음 |  |
| [Mirror Paste Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358343781529-Mirror-Paste-Buttonhole) | 단춧구멍 대칭 붙여넣기(Ctrl+R) | 의상 고유 | 2 | 없음 |  |
| [Move Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358330682649-Move-Button) | 단추 끌어 옮기기(2D·3D), 우클릭 이동 거리·위치 입력, 2D 여러 개, 3D 이동 기즈모 | 의상 고유 | 2 | 없음 |  |
| [Move Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358374861849-Move-Buttonhole) | 단춧구멍 끌어 옮기기, 이동 거리 입력(패턴 안에서만) | 의상 고유 | 2 | 없음 |  |
| [Show/Hide Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358363971353-Show-Hide-Button) | 단추·단춧구멍 보이기·숨기기 | 의상 고유 | 2 | 없음 |  |
| [Show/Hide Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358383443737-Show-Hide-Buttonhole) | 단춧구멍 보이기·숨기기(위 줄과 같은 스위치) | 의상 고유 | 2 | 없음 |  |
| [Button Right-Click Menus](https://support.marvelousdesigner.com/hc/en-us/articles/47358370192153-Button-Right-Click-Menus) | 단추 우클릭: 3D 위치 초기화, 복사, 붙여넣기, 대칭 붙여넣기, 삭제, 대칭 복제, 활성/비활성, 고정, 재봉 겹 수, 뒤집기, 정렬, 고르게 나누기 | 의상 고유 | 2 | 없음 |  |
| [Buttonhole Right-Click Menus](https://support.marvelousdesigner.com/hc/en-us/articles/47358385690649-Buttonhole-Right-Click-Menus) | 단춧구멍 우클릭(단추와 같은 메뉴) | 의상 고유 | 2 | 없음 |  |
| [Button Property Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358408637721-Button-Property-Setting) | 단추 속성: 각도, 실 길이 0~1 cm, 스타일, 충돌, 2D 측정, 폴리곤 최적화 | 의상 고유 | 2 | 없음 |  |
| [Buttonhole Property Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358387376025-Buttonhole-Property-Setting) | 단춧구멍 속성: 스타일, 각도, Z 오프셋(기본 0.13 mm), 채움 위치(Bind Position), 2D 측정 | 의상 고유 | 2 | 없음 |  |
| [Duplicate as Button to Symmetric Pattern](https://support.marvelousdesigner.com/hc/en-us/articles/47358394793369-Duplicate-as-Button-to-Symmetric-Pattern) | 단추를 대칭 패턴에 단춧구멍으로 복제(또는 반대) | 의상 고유 | 2 | 없음 |  |
| [Duplicate as Buttonhole to Symmetric Pattern](https://support.marvelousdesigner.com/hc/en-us/articles/47358425259161-Duplicate-as-Buttonhole-to-Symmetric-Pattern) | 단춧구멍을 대칭 패턴에 단추로 복제(위 줄과 같은 내용) | 의상 고유 | 2 | 없음 |  |
| [Create 2D Button Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358405577881-Create-2D-Button-Measurement) | (2.5) 단추 위치를 패턴 외곽까지 2D 측정 | 의상 고유 | 2 | 없음 |  |
| [Create 2D Buttonhole Measurement](https://support.marvelousdesigner.com/hc/en-us/articles/47358418555417-Create-2D-Buttonhole-Measurement) | (2.5) 단춧구멍 위치 2D 측정 | 의상 고유 | 2 | 없음 |  |
| [Button List Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358419042969-Button-List-Window) | 단추 목록 창: Default Button, 삭제 불가 | 의상 고유 | 2 | 없음 |  |
| [Create Additional Button Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358413237145-Create-Additional-Button-Style) | 단추 스타일 추가(Button 1, 2…) | 의상 고유 | 2 | 없음 |  |
| [Apply Button Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358413628185-Apply-Button-Style) | 단추 스타일 적용: 속성 창에서 고르기, 고른 단추에 할당, 새 스타일로 할당 | 의상 고유 | 2 | 없음 |  |
| [Copy Button Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358414075929-Copy-Button-Style) | 단추 스타일 복사 | 의상 고유 | 2 | 없음 |  |
| [Reset Button Style Property](https://support.marvelousdesigner.com/hc/en-us/articles/47358428820249-Reset-Button-Style-Property) | (2.5) 단추 스타일 초기화 | 의상 고유 | 2 | 없음 |  |
| [Delete Button Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358459289113-Delete-Button-Style) | 단추 스타일 삭제(Delete·우클릭) | 의상 고유 | 2 | 없음 |  |
| [BUTTON STYLE PROPERTIES: Button Name](https://support.marvelousdesigner.com/hc/en-us/articles/47358459788057-BUTTON-STYLE-PROPERTIES-Button-Name) | 단추 스타일 이름 | 의상 고유 | 2 | 없음 |  |
| [BUTTON STYLE PROPERTIES: Button Shape](https://support.marvelousdesigner.com/hc/en-us/articles/47358422092697-BUTTON-STYLE-PROPERTIES-Button-Shape) | 단추 모양 프리셋 바꾸기(같은 스타일 단추 모두 바뀜) | 의상 고유 | 2 | 없음 | 단추 모양 프리셋 자체는 MD 내장 콘텐츠다(계획서 3.1) |
| [BUTTON STYLE PROPERTIES: Button Size](https://support.marvelousdesigner.com/hc/en-us/articles/47358444176153-BUTTON-STYLE-PROPERTIES-Button-Size) | 단추 폭·두께·무게(4.0 이후) | 의상 고유 | 2 | 없음 |  |
| [BUTTON STYLE PROPERTIES: Button Weight](https://support.marvelousdesigner.com/hc/en-us/articles/47358449621017-BUTTON-STYLE-PROPERTIES-Button-Weight) | 단추 무게(g)를 시뮬레이션에 반영 | 의상 고유 | 2 | 없음 |  |
| [BUTTON STYLE PROPERTIES: Button Material](https://support.marvelousdesigner.com/hc/en-us/articles/47358430371865-BUTTON-STYLE-PROPERTIES-Button-Material) | 단추 재질: 텍스처, 색, 광택, 불투명 | 의상 고유 | 5 | 없음 |  |
| [BUTTON STYLE PROPERTIES: Button Thread Material (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358460972057-BUTTON-STYLE-PROPERTIES-Button-Thread-Material-Above-ver4-2-0) | (4.2 이상) 단추 실 종류와 따로 쓰는 실 재질 | 의상 고유 | 5 | 없음 |  |
| [Buttonhole List Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358431125017-Buttonhole-List-Window) | 단춧구멍 목록 창: Default Buttonhole, 삭제 불가 | 의상 고유 | 2 | 없음 |  |
| [Create Additional Buttonhole Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358474122649-Create-Additional-Buttonhole-Style) | 단춧구멍 스타일 추가 | 의상 고유 | 2 | 없음 |  |
| [Apply Buttonhole Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358445550617-Apply-Buttonhole-Style) | 단춧구멍 스타일·.zfab 적용, 새 스타일로 할당 | 의상 고유 | 2 | 없음 |  |
| [Copy Buttonhole Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358465332121-Copy-Buttonhole-Style) | 단춧구멍 스타일 복사 | 의상 고유 | 2 | 없음 |  |
| [Reset Buttonhole Style Property](https://support.marvelousdesigner.com/hc/en-us/articles/47358451786777-Reset-Buttonhole-Style-Property) | (2.5) 단춧구멍 스타일 초기화 | 의상 고유 | 2 | 없음 |  |
| [Delete Buttonhole Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358465587737-Delete-Buttonhole-Style) | 단춧구멍 스타일 삭제 | 의상 고유 | 2 | 없음 |  |
| [BUTTONHOLE STYLE PROPERTIES: Buttonhole Name](https://support.marvelousdesigner.com/hc/en-us/articles/47358436149913-BUTTONHOLE-STYLE-PROPERTIES-Buttonhole-Name) | 단춧구멍 스타일 이름 | 의상 고유 | 2 | 없음 |  |
| [BUTTONHOLE STYLE PROPERTIES: Buttonhole Shape](https://support.marvelousdesigner.com/hc/en-us/articles/47358452179993-BUTTONHOLE-STYLE-PROPERTIES-Buttonhole-Shape) | 단춧구멍 모양 프리셋 바꾸기 | 의상 고유 | 2 | 없음 |  |
| [BUTTONHOLE STYLE PROPERTIES: Buttonhole Size](https://support.marvelousdesigner.com/hc/en-us/articles/47358475547801-BUTTONHOLE-STYLE-PROPERTIES-Buttonhole-Size) | 단춧구멍 크기 | 의상 고유 | 2 | 없음 |  |
| [BUTTONHOLE STYLE PROPERTIES: Buttonhole Material](https://support.marvelousdesigner.com/hc/en-us/articles/47358466093977-BUTTONHOLE-STYLE-PROPERTIES-Buttonhole-Material) | 단춧구멍 재질: 색, 종류, 불투명 | 의상 고유 | 5 | 없음 |  |
| [CREATE CUSTOM BUTTON TEXTURE: Create Button Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358436696473-CREATE-CUSTOM-BUTTON-TEXTURE-Create-Button-Texture) | Photoshop .psd 템플릿으로 단추 텍스처 만들기 | 의상 고유 | — | 제외 | MD 라이브러리 템플릿과 외부 앱 작업이다 |
| [CREATE CUSTOM BUTTON TEXTURE: Apply Custom Button Texture](https://support.marvelousdesigner.com/hc/en-us/articles/47358466293785-CREATE-CUSTOM-BUTTON-TEXTURE-Apply-Custom-Button-Texture) | 만든 단추 텍스처를 Diffuse Map에 적용 | 의상 고유 | 5 | 없음 |  |
| [ADD CUSTOM BUTTON AND BUTTONHOLE: Register Custom OBJ as Button](https://support.marvelousdesigner.com/hc/en-us/articles/47358452715161-ADD-CUSTOM-BUTTON-AND-BUTTONHOLE-Register-Custom-OBJ-as-Button) | OBJ를 단추로 등록(Y축 면, 원점 접점, mm, 꼭짓점 1000개 이하, 크기별 OBJ, 실 종류별 REN_BUTTON/REN_THREAD, .btn) | 의상 고유 | 2 | 없음 | 사용자가 단추 모양을 넣는 길이다. .btn 쓰기는 MD 전용 파일이다 |
| [ADD CUSTOM BUTTON AND BUTTONHOLE: Register Custom Image as Buttonhole](https://support.marvelousdesigner.com/hc/en-us/articles/47358446869401-ADD-CUSTOM-BUTTON-AND-BUTTONHOLE-Register-Custom-Image-as-Buttonhole) | 이미지를 단춧구멍으로 등록 | 의상 고유 | 2 | 없음 |  |

## 28. Zipper

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [ZIPPER: Create Zippers](https://support.marvelousdesigner.com/hc/en-us/articles/47358168494745-ZIPPER-Create-Zippers) | Zipper: 패턴 외곽선을 클릭·더블클릭해 한쪽, 같은 길이 파란 점까지 다른 쪽, 손잡이·슬라이더·멈춤쇠 자동, 닫힌 상태로 시뮬레이션, 슬라이더 끌어 열기, Esc/Delete 취소 | 의상 고유 | 3 | 없음 | 지퍼가 없다 |
| [ZIPPER: Edit Zipper](https://support.marvelousdesigner.com/hc/en-us/articles/51757259179545-ZIPPER-Edit-Zipper) | Edit Zipper: 끝점 끌어 길이 바꾸기, 반대쪽은 같은 길이에 파란 점 | 의상 고유 | 3 | 없음 |  |
| [ZIPPER: Zipper Style](https://support.marvelousdesigner.com/hc/en-us/articles/48920706512665-ZIPPER-Zipper-Style) | (2025.1) 지퍼 스타일: 한쪽/양쪽 열림, 종류(플라스틱·나일론·금속), 게이지, 부품별 이름·크기·무게, 체인 길이·늘이기(2026.1)·입자 간격·접힘·물성, 채움 방향, 재질, .zps 저장·열기, 할당, 우클릭(삭제, 이름, 초기화) | 의상 고유 | 3 | 없음 | .zps 쓰기는 MD 전용 파일이다 |
| [Zipper Animation (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993454226841-Zipper-Animation-ver-2026-2) | (2026.2) 지퍼 애니메이션: 시뮬레이션 중 실시간 열고 닫기, Puller Position 키프레임 | 의상 고유 | — | 제외 | 설치본에 없다 ⚑ |
| [ZIPPER: Unzip/ Zip Zippers](https://support.marvelousdesigner.com/hc/en-us/articles/47358239210777-ZIPPER-Unzip-Zip-Zippers) | Select/Move로 슬라이더를 끌어 지퍼 열고 닫기 | 의상 고유 | 3 | 없음 |  |
| [ZIPPER: Zipper Tape Properties](https://support.marvelousdesigner.com/hc/en-us/articles/47358231940889-ZIPPER-Zipper-Tape-Properties) | 지퍼 테이프 속성: 이름, 길이, 프리셋(2025.0), 이 종류 텍스처/OBJ, 크기, 이 폭, 전체 폭, 두께, 입자 간격, 채우기, 접힘, 재질, 물성 | 의상 고유 | 3 | 없음 |  |
| [ZIPPER: Zipper Slider and Stopper Properties](https://support.marvelousdesigner.com/hc/en-us/articles/47358259456665-ZIPPER-Zipper-Slider-and-Stopper-Properties) | 슬라이더·손잡이·멈춤쇠 속성: 한쪽/양쪽(2025.0), 방향, 모양, 열림/닫힘 끝, 게이지, 무게, 방향 뒤집기, 반대쪽으로, 재질, 폴리곤 최적화(2024.0) | 의상 고유 | 3 | 없음 |  |
| [ZIPPER: Assign Different Materials to Slider, Puller, Stopper & Teeth](https://support.marvelousdesigner.com/hc/en-us/articles/47358264161433-ZIPPER-Assign-Different-Materials-to-Slider-Puller-Stopper-Teeth) | 슬라이더·손잡이·멈춤쇠·이에 재질 따로 | 의상 고유 | 5 | 없음 |  |
| [ZIPPER: Slider Gizmo](https://support.marvelousdesigner.com/hc/en-us/articles/47358278497305-ZIPPER-Slider-Gizmo) | 슬라이더 기즈모: 시뮬레이션이 꺼진 동안 앞뒤 이동·X/Y/Z 회전, 손잡이만 회전, 우클릭 배치 초기화 | 의상 고유 | 3 | 없음 |  |
| [ZIPPER: Zipper/Slider Right-Click Pop-Up Menu](https://support.marvelousdesigner.com/hc/en-us/articles/47358288593177-ZIPPER-Zipper-Slider-Right-Click-Pop-Up-Menu) | 지퍼·슬라이더 우클릭: 삭제, 비활성, 고정, 테이프 재봉 방향 뒤집기, 노멀 뒤집기, 뒤집기, 대칭 복제, 배치 초기화, 부품 보이기·숨기기 | 의상 고유 | 3 | 없음 |  |
| [Zipper OBJ Registration](https://support.marvelousdesigner.com/hc/en-us/articles/47358323508377-Zipper-OBJ-Registration) | 슬라이더·손잡이·멈춤쇠·이 OBJ 등록(축 규칙, 크기, 축 변환, 세트, 미리보기, 손잡이 위치) | 의상 고유 | 3 | 없음 |  |

## 29. Piping/Binding

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Create Piping](https://support.marvelousdesigner.com/hc/en-us/articles/47358192016537-Create-Piping) | Piping: 3D 옷·2D 패턴(MD10) 외곽을 클릭·더블클릭해 파이핑, 한 패턴 한 바퀴 | 의상 고유 | 후 | 없음 | 계획서 3.1은 파이핑을 범위 안에 두나 사다리 단계에 이름이 없다. 단계 배정 확인 필요 |
| [Edit Piping Length](https://support.marvelousdesigner.com/hc/en-us/articles/47358202942489-Edit-Piping-Length) | Edit Piping: 끝점 끌어 길이 | 의상 고유 | 후 | 없음 |  |
| [Piping Property Setting](https://support.marvelousdesigner.com/hc/en-us/articles/47358232127129-Piping-Property-Setting) | 파이핑 속성: 이름, 길이, 폭 1~15 mm, 입자 간격 1~5 mm, 시작·끝 막기, 원단, 숨기기 | 의상 고유 | 후 | 없음 |  |
| [Modify Piping Status](https://support.marvelousdesigner.com/hc/en-us/articles/47358235732761-Modify-Piping-Status) | 파이핑 우클릭: 삭제, 모두 다시 드레이프, 비활성, 고정, 사각/삼각 메시, 숨기기, 모두 보이기 | 의상 고유 | 후 | 없음 |  |
| [Show/Hide Piping](https://support.marvelousdesigner.com/hc/en-us/articles/47358238187929-Show-Hide-Piping) | 파이핑 모두 보이기·숨기기 | 의상 고유 | 후 | 없음 |  |
| [Binding (ver. 11)](https://support.marvelousdesigner.com/hc/en-us/articles/47358290200217-Binding-ver-11) | (11) Binding: 외곽선·내부선을 따라 바인딩, 속성(Under/Over/Both, 폭 1~50 mm, 길이 50~200%, 입자 간격 4~20 mm, 충돌 두께, 원단, 결 Bias/Warp/각도, 스티치, 재봉선 종류, 늘이기), 우클릭(삭제, 배치 초기화, 비활성, 고정, 노멀 뒤집기) | 의상 고유 | 후 | 없음 | 바인딩 단계도 사다리에 이름이 없다 |

## 30. Retopology

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Marvelous Designer 12 Retopology Improvements](https://support.marvelousdesigner.com/hc/en-us/articles/47358176294809-Marvelous-Designer-12-Retopology-Improvements) | (12) 리토폴로지 개선: 면 자르기(5각 이상 주황), 내부선에 붙기, 재봉 맞은편 유령 점, 드래그 선택·빼기, Patch가 내부선·볼록 곡선에 붙기, 겹침 검사 | 결과만 맞춤 | 5 | 없음 | 리토폴로지가 없다. 결과(사각 메시)만 맞추면 되고, Houdini Quad Remesh SOP가 임의 메시를 사각 메시로 바꾼다 [문서 nodes/sop/quadremesh]. 손으로 토폴로지를 그리는 도구는 velvet에 없다 |
| [Retopology (ver. 12 & Above)](https://support.marvelousdesigner.com/hc/en-us/articles/47358214227353-Retopology-ver-12-Above) | (12 이상) Retopology: 패턴 위에 점을 찍어 3·4각 면, Shift+Ctrl 에지 루프, Edit Topology(이동, 삭제, 루프 선택, 돌출, 합치기, 나누기, Remesh/Convert 복제·교체), Patch Topology(나눔 수, Grid/Uniform 2024.1), 재봉 맞은편 유령 점 | 결과만 맞춤 | 5 | 없음 |  |
| [Retopology (ver 5.1.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358219101081-Retopology-ver-5-1-0) | (5.1) Retopology 옛 판(위 줄과 같은 기능의 이전 설명) | 결과만 맞춤 | 5 | 없음 |  |
| [Remeshing to Retopology (Selected)  (ver. 5.1.4)](https://support.marvelousdesigner.com/hc/en-us/articles/47358258770073-Remeshing-to-Retopology-Selected-ver-5-1-4) | (5.1.4) Remeshing to Retopology: 폴리곤 수를 넣으면 정렬된 사각 메시와 리토폴로지 선 생성, Undo Remeshing | 결과만 맞춤 | 5 | 없음 |  |
| [Lock Remesh Patterns](https://support.marvelousdesigner.com/hc/en-us/articles/47358261226905-Lock-Remesh-Patterns) | 리메시한 패턴과 원래 패턴을 선택 잠금으로 나누기 | 결과만 맞춤 | 5 | 없음 |  |
| [Remeshing](https://support.marvelousdesigner.com/hc/en-us/articles/47358347315481-Remeshing) | (MD8) Remeshing / Mesh Style Quad (Grid)(2024.0): 2D 축에 맞춘 사각 메시 | 결과만 맞춤 | 5 | 없음 | velvet 메시는 Planar Patch 삼각형뿐이다(garment_tools.py). Houdini Quad Remesh SOP [문서 nodes/sop/quadremesh]. 패턴 2D 축에 맞춘 격자 사각 메시인지는 확인하지 않았다 [미검증] |

## 31. Animation

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Animation Clip (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001097417625-Animation-Clip-ver-2026-2) | (2026.2) Animation Clip: 불러온 모션을 클립으로 묶어 옮기기·자르기·합치기·붙여넣기 | 결과만 맞춤 | — | 제외 | 설치본에 없다 ⚑ |
| [Animation Graph Editor (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993395688345-Animation-Graph-Editor-ver-2026-2) | (2026.2) Animation Graph Editor: 키 곡선, 선택, 이동, 탄젠트 핸들, 보간, 간격 비율 | 결과만 맞춤 | — | 제외 | 설치본에 없다. Houdini Animation Editor가 키 곡선을 편집한다 [문서 ref/panes/animeditor] ⚑ |
| [Animation Marker](https://support.marvelousdesigner.com/hc/en-us/articles/56122489802009-Animation-Marker) | (2026.0) Animation Marker: 타임라인 표시, 이름·주석, 이동, 복사, 삭제, API 이벤트 | 결과만 맞춤 | 후 | 다름 | Houdini Animation bookmarks가 타임라인 프레임 표시를 한다 [문서 anim/bookmarks] |
| [Bake Sub-frame Keyframes (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001017437593-Bake-Sub-frame-Keyframes-ver-2026-2) | (2026.2) 서브프레임 키 굽기·정리 | 결과만 맞춤 | — | 제외 | 설치본에 없다 ⚑ |
| [Keyframe Animation (ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358157019161-Keyframe-Animation-ver-2025-0) | (2025.0) Keyframe Animation: 원단·패턴(수축, 압력 2025.2)·아바타 관절·핀·택·바람·중력·공기 저항·캐시 레이어 키, Auto Keying, 보간, 재생 범위 | 결과만 맞춤 | 후 | 없음 | velvet은 정지 드레이프만 만든다(Drape 노드는 프레임마다 쌓는 시뮬레이션). 파라미터 키는 Houdini 키프레임으로 걸 수 있으나 Garment Drape이 그 값을 시뮬레이션 중에 읽는지는 확인하지 않았다 [미검증] |
| [MetaHuman DNA Animation (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993172162713-MetaHuman-DNA-Animation-ver-2026-2) | (2026.2) MetaHuman DNA 애니메이션 FBX 가져오기 | 결과만 맞춤 | — | 제외 | MetaHuman은 범위 밖(Avatar 장), 설치본에 없다 |
| [Scale Keyframes (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000941221657-Scale-Keyframes-ver-2026-2) | (2026.2) Scale Keyframes: 키 간격을 같은 비율로 늘이고 줄이기 | 결과만 맞춤 | — | 제외 | 설치본에 없다 ⚑ |
| [Animation Changes (Above ver. 11)](https://support.marvelousdesigner.com/hc/en-us/articles/47358154415897-Animation-Changes-Above-ver-11) | (11 이상) 애니메이션 변경점, Maya로 보내는 흐름(본문은 제목뿐) | 결과만 맞춤 | 후 | 없음 |  |
| [[Mode] Animation](https://support.marvelousdesigner.com/hc/en-us/articles/47358202260761--Mode-Animation) | Animation 모드로 옷 애니메이션 녹화, Simulation Quality Complete 권장 | 결과만 맞춤 | 후 | 없음 | 없다(옛 표). VRChat 출력은 스키닝으로 움직이므로 녹화 캐시는 1차 목표가 아니다 |
| [ANIMATION MODE: Garment Animation Making](https://support.marvelousdesigner.com/hc/en-us/articles/47358255571609-ANIMATION-MODE-Garment-Animation-Making) | 다층 옷 애니메이션 요령: 안쪽 겹 입자 간격 20 mm, 바깥 5~10 mm, 아바타 테이프·택 고정, 전환 시간, Complete 품질, 녹화 뒤 드레이프 재점검 | 결과만 맞춤 | 후 | 없음 |  |
| [ANIMATION MODE: Record Animation](https://support.marvelousdesigner.com/hc/en-us/articles/47358228358425-ANIMATION-MODE-Record-Animation) | Record: 시뮬레이션을 켜고 프레임마다 기록, 전환 애니메이션 끝에서 멈춤, Copy Frame(Dynamic Wrinkle용) | 결과만 맞춤 | 후 | 없음 |  |
| [ANIMATION MODE: Deactivate Timeline](https://support.marvelousdesigner.com/hc/en-us/articles/47358282063513-ANIMATION-MODE-Deactivate-Timeline) | 타임라인에서 모션을 꺼 재생에서 빼기 | 결과만 맞춤 | 후 | 없음 |  |
| [ANIMATION MODE: Scene Time Warp](https://support.marvelousdesigner.com/hc/en-us/articles/47358267558297-ANIMATION-MODE-Scene-Time-Warp) | (2.5) Scene Time Warp: 모든 애니메이션 재생 속도 비율 | 결과만 맞춤 | 후 | 없음 | Houdini 시간 설정 [미검증] |
| [ANIMATION MODE: Play Animation](https://support.marvelousdesigner.com/hc/en-us/articles/47358280523033-ANIMATION-MODE-Play-Animation) | 재생 도구: 녹화, 처음, 한 프레임 앞뒤, 재생/멈춤, 끝, 반복, 속도 1/4~8배, 합치기, 자르기, 삭제, 키 만들기, 품질, 설정(FPS, 범위, 단위) | 결과만 맞춤 | 후 | 일부 | Houdini 재생 막대가 재생·프레임 이동을 한다. Drape 노드는 재생으로 시뮬레이션이 진행된다(옛 표 Simulate 일부). 녹화·레이어 편집은 없다 |
| [ANIMATION MODE: Delete Animation](https://support.marvelousdesigner.com/hc/en-us/articles/47358304034713-ANIMATION-MODE-Delete-Animation) | 불러온 모션·녹화한 애니메이션 삭제(Undo 불가) | 결과만 맞춤 | 후 | 없음 |  |
| [ANIMATION MODE: Wind Animation](https://support.marvelousdesigner.com/hc/en-us/articles/47358326766233-ANIMATION-MODE-Wind-Animation) | (MD7) 바람 애니메이션 키: 바람 컨트롤러 위치·방향·세기를 프레임별로, 키 사이 보간 | 결과만 맞춤 | 후 | 없음 | 바람 자체가 없다(garment_link.py rg 확인) |
| [Animation Keyframe and Layer Editing (ver. 12)](https://support.marvelousdesigner.com/hc/en-us/articles/47358333269529-Animation-Keyframe-and-Layer-Editing-ver-12) | (12) 키프레임·레이어 편집: 캐시 키 삭제·보간, 기즈모로 고쳐 S로 키, 복사·붙여넣기, 레이어 자르기·합치기·이동·잠금·숨기기·이름 | 결과만 맞춤 | 후 | 없음 |  |
| [Video Capture (ver. 2024.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358345086233-Video-Capture-ver-2024-0) | (2024.0) Video Capture: 크기 프리셋, MP4/AVI/MOV, 이름·경로·번호 | 범용 | — | 다름 | Houdini 플립북으로 영상을 만든다 [미검증] |

## 32. UV Editor

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [[Mode] UV EDITOR](https://support.marvelousdesigner.com/hc/en-us/articles/47358198817689--Mode-UV-EDITOR) | UV Editor: U/V 타일, 와이어 보기, 렌더 맵 보기(Diffuse·Metalness·Normal·Roughness·변위), Unified 텍스처 매핑, Move UV 값 입력, 뒷면·옆면 UV 내보내기(2025.0) | 결과만 맞춤 | 5 | 일부 | 패턴 2D 좌표를 점 uv로 쓴다(garment_tools.py pattern_coords: uv = 패턴 위치). 편집 창과 타일 맞춤은 없다. Houdini UV 뷰포트·UV 노드로 편집할 수 있다 [미검증] |
| [[MODE] UV EDITOR: Bake Textures](https://support.marvelousdesigner.com/hc/en-us/articles/47358222133657--MODE-UV-EDITOR-Bake-Textures) | Bake Textures: 경로, PNG/JPEG, 크기, 이음매 채우기 1~256 px·무한(2024.1), 0-1/고른/모든 타일, 맵 종류, 재봉선 노멀 맵 함께 굽기 | 결과만 맞춤 | 5 | 없음 | Houdini COP Bake Geometry Textures, Karma Texture Baker가 텍스처를 굽는다 [문서 nodes/cop/bakegeometrytextures, nodes/lop/karmatexturebaker]. 재봉선 노멀 맵은 velvet에 없다 |
| [Edit UV](https://support.marvelousdesigner.com/hc/en-us/articles/47358224694041-Edit-UV) | Edit UV: 내보내기 전 UV 확인, 수동/자동 UV 영역, 패턴 옮기기 | 결과만 맞춤 | 5 | 일부 | uv는 패턴 좌표 그대로다. 영역 맞춤 없음 |
| [UV EDITOR MODE: Edit UV location](https://support.marvelousdesigner.com/hc/en-us/articles/47358235084313-UV-EDITOR-MODE-Edit-UV-location) | UV 위치 편집: 표시 대상(2026.0), 선택(같은 속성, 재봉된 패턴 모두), 정렬, 뒤집기, 0-1 맞추기, 패턴 배치대로, UV Packing(간격, Fidelity, 비율 고정, 회전, Advanced Placement 2024.1) | 결과만 맞춤 | 5 | 없음 | Houdini UV Layout SOP가 UV 섬을 채워 넣는다 [문서 nodes/sop/uvlayout]. velvet 출력에 넣지 않았다 |
| [UV EDITOR MODE: Change Normal Map Blending Method](https://support.marvelousdesigner.com/hc/en-us/articles/47358274479129-UV-EDITOR-MODE-Change-Normal-Map-Blending-Method) | 노멀 맵 섞는 방식 선택(스티치 3D 노멀을 구울 때) | 결과만 맞춤 | 5 | 없음 |  |
| [UV EDITOR MODE: UV Snapshot](https://support.marvelousdesigner.com/hc/en-us/articles/47358413069209-UV-EDITOR-MODE-UV-Snapshot) | (7.5) UV Snapshot: 와이어를 PNG/JPEG로, 크기, 안티에일리어싱(2025.0), 선 색, 타일 범위 | 결과만 맞춤 | 5 | 없음 |  |

## 33. Modular

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Modular Library (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358157799961-Modular-Library-Ver-2025-0) | (2025.0) Modular Library: Group·Category·Line·Style·Block 폴더 구조, 블록에 패턴 넣기, 블록 공유·교체, Auto Modular Labeling(패턴 모양으로 부위 자동 인식), Configurator로 저장, 설정(기본 폴더, 편집 잠금, 섞기 막기, 노치 재봉) | 결과만 맞춤 | 후 | 없음 | 블록 조합 기능이 없다. 내장 블록 라이브러리는 범위 밖(계획서 3.1). 결과(부위를 바꿔 끼운 옷)는 Houdini 노드 분기·Switch로 맞출 수 있는지 확인하지 않았다 [미검증] |
| [[Mode] Modular (ver3.0.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358333534873--Mode-Modular-ver3-0-0) | (3.0) Modular 모드: Block Editor 창 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Module Structure](https://support.marvelousdesigner.com/hc/en-us/articles/47358322391321-MODULAR-MODE-Module-Structure) | 모듈 구조: Block Box끼리 미리 재봉된 틀, 패턴을 상자에 재봉하면 이웃과 자동으로 이어짐, 같은 상자의 블록은 서로 바꿀 수 있음 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: General Process of Using Modular Mode](https://support.marvelousdesigner.com/hc/en-us/articles/47358351535385-MODULAR-MODE-General-Process-of-Using-Modular-Mode) | Modular 모드 작업 순서: 템플릿 열기 → 패턴 넣기 → 상자에 끌기 → 재봉 → 블록 파일 저장 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Create Custom Blocks](https://support.marvelousdesigner.com/hc/en-us/articles/47358381653273-MODULAR-MODE-Create-Custom-Blocks) | 템플릿 프리셋(옷 종류별 Modular Template)으로 사용자 블록 만들기 | 결과만 맞춤 | — | 제외 | 템플릿이 MD 내장 콘텐츠다(계획서 3.1) |
| [MODULAR MODE: Edit Blocks](https://support.marvelousdesigner.com/hc/en-us/articles/47358383015449-MODULAR-MODE-Edit-Blocks) | 블록 편집: 하나만 풀고 나머지 고정해 시뮬레이션, 패턴 바꿔 끼우기 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Sew Blocks](https://support.marvelousdesigner.com/hc/en-us/articles/47358370004249-MODULAR-MODE-Sew-Blocks) | 블록 재봉: 상자와 패턴 1:1 선분 재봉(M:N 불가), 혼자 재봉되는 패턴은 제외, Show Modular/Pattern Sewing | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Open/Save Blocks](https://support.marvelousdesigner.com/hc/en-us/articles/47358401393049-MODULAR-MODE-Open-Save-Blocks) | 블록 .zblc 열기·저장 | 결과만 맞춤 | — | 제외 | MD 전용 파일 ⚑ |
| [MODULAR MODE: Order of Use of the Modular Configurator Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358386386457-MODULAR-MODE-Order-of-Use-of-the-Modular-Configurator-Window) | Configurator 사용 순서: 사용자 폴더 추가, 편집 모드, 그룹, .zmdr/.zblc 보이기, 구조 파일 저장 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Add Block Folders in the Modular Configurator Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358387175705-MODULAR-MODE-Add-Block-Folders-in-the-Modular-Configurator-Window) | Configurator 폴더 추가·이름·삭제, 새로 고침, 표시 방식 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Edit Block Folders in the Modular Configurator Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358416403097-MODULAR-MODE-Edit-Block-Folders-in-the-Modular-Configurator-Window) | Configurator에서 블록 폴더 편집: 모듈 구조별로 맞는 블록 보이기·숨기기, 구성 파일 저장 | 결과만 맞춤 | 후 | 없음 |  |
| [MODULAR MODE: Select a Block in the Modular Configurator Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358417043865-MODULAR-MODE-Select-a-Block-in-the-Modular-Configurator-Window) | Configurator에서 블록 골라 바꿔 끼우기 | 결과만 맞춤 | 후 | 없음 |  |

## 34. Script

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [Python Editor 2.0 (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993783491609-Python-Editor-2-0-ver-2026-2) | (2026.2) Python Editor 2.0: 스크립트 목록·그룹·고정·탭·찾기·바꾸기·외부 변경 표시·단축키 | 범용 | — | 제외 | 설치본에 없다. Houdini Python Source Editor·Python Shell이 같은 자리다 [미검증] ⚑ |
| [Python Script](https://support.marvelousdesigner.com/hc/en-us/articles/47358277921177-Python-Script) | Python 스크립트(API 문서는 developer.marvelousdesigner.com) | 범용 | — | 다름 | velvet 자체가 Houdini hou Python으로 돌아간다(garment_tools.py 등). MD API와 호환은 없다 |

## 35. AI Studio

| 글 | MD 내용 | 구분 | 단계 | 상태 | velvet 쪽 |
|---|---|---|---|---|---|
| [AI Image Generator](https://support.marvelousdesigner.com/hc/en-us/articles/51581344460185-AI-Image-Generator) | AI Image Generator: 생성형 AI 이미지 | 제외 | — | 제외 | 계획서 3.1 제외 |
| [AI Pose Generator (Beta)](https://support.marvelousdesigner.com/hc/en-us/articles/48920289920537-AI-Pose-Generator-Beta) | AI Pose Generator (Beta) | 제외 | — | 제외 | 계획서 3.1 제외 |
| [AI Studio Plug-In Activation](https://support.marvelousdesigner.com/hc/en-us/articles/49694260744089-AI-Studio-Plug-In-Activation) | AI Studio 플러그인 활성화 | 제외 | — | 제외 | 계획서 3.1 제외 |
| [Pattern Drafter (Beta)](https://support.marvelousdesigner.com/hc/en-us/articles/48920347302297-Pattern-Drafter-Beta) | Pattern Drafter (Beta): AI 패턴 초안 | 제외 | — | 제외 | 계획서 3.1 제외 |
| [[Beta] AI Graphic Generator (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358161486361--Beta-AI-Graphic-Generator-Ver-2024-1) | [Beta] AI Graphic Generator (2024.1) | 제외 | — | 제외 | 계획서 3.1 제외 |
| [[Beta] AI Texture Generator (Ver. 2024.1)](https://support.marvelousdesigner.com/hc/en-us/articles/47358351055897--Beta-AI-Texture-Generator-Ver-2024-1) | [Beta] AI Texture Generator (2024.1) | 제외 | — | 제외 | 계획서 3.1 제외 |

## 2026.2 글

설치본(2026.1.237)에 없는 2026.2 기능을 다루는 글이다. 기준을 설치본으로 둘지 매뉴얼로 둘지는 사용자가 정한다.

| 섹션 | 글 | 단계 | 상태 |
|---|---|---|---|
| Setting | [3D View Navigator (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65137781880217-3D-View-Navigator-ver-2026-2) | 후 | 없음 |
| Setting | [Edit Render Properties (3D Window) (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000344452505-Edit-Render-Properties-3D-Window-ver-2026-2) | 후 | 만듦 |
| New Features | [Marvelous Designer 2026.2 New Feature List](https://support.marvelousdesigner.com/hc/en-us/articles/64933695115929-Marvelous-Designer-2026-2-New-Feature-List) | — | 제외 |
| 3D Window Environment | [Cross Section View (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000195262873-Cross-Section-View-ver-2026-2) | 후 | 없음 |
| Avatar | [Create Blend Shape (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000787487513-Create-Blend-Shape-ver-2026-2) | 후 | 없음 |
| Avatar | [MetaHuman Control Rig (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993030138393-MetaHuman-Control-Rig-ver-2026-2) | — | 제외 |
| Trim | [Hook & Loop  (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65019228314777-Hook-Loop-ver-2026-2) | 후 | 없음 |
| Edit 2D Pattern | [Repeat Last Action (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65138842723865-Repeat-Last-Action-ver-2026-2) | 후 | 없음 |
| Edit 2D Pattern | [Stamp to Stacked Patterns (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65120173008281-Stamp-to-Stacked-Patterns-ver-2026-2) | — | 제외 |
| Edit 3D Garment | [Embossing (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64996963747225-Embossing-ver-2026-2) | — | 제외 |
| Edit 3D Garment | [Fray (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64992856524185-Fray-ver-2026-2) | — | 제외 |
| Edit 3D Garment | [Knot (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64992408103833-Knot-ver-2026-2) | — | 제외 |
| Graphic | [Group Graphics (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65208009457433-Group-Graphics-ver-2026-2) | — | 제외 |
| Select Mesh/Pin | [Mask Mesh (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001284654105-Mask-Mesh-ver-2026-2) | — | 제외 |
| Tack | [Line Tack (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65210815944985-Line-Tack-ver-2026-2) | — | 제외 |
| Button | [Snap Button (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65111178894745-Snap-Button-ver-2026-2) | — | 제외 |
| Zipper | [Zipper Animation (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993454226841-Zipper-Animation-ver-2026-2) | — | 제외 |
| Animation | [Animation Clip (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001097417625-Animation-Clip-ver-2026-2) | — | 제외 |
| Animation | [Animation Graph Editor (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993395688345-Animation-Graph-Editor-ver-2026-2) | — | 제외 |
| Animation | [Bake Sub-frame Keyframes (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001017437593-Bake-Sub-frame-Keyframes-ver-2026-2) | — | 제외 |
| Animation | [MetaHuman DNA Animation (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993172162713-MetaHuman-DNA-Animation-ver-2026-2) | — | 제외 |
| Animation | [Scale Keyframes (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000941221657-Scale-Keyframes-ver-2026-2) | — | 제외 |
| Script | [Python Editor 2.0 (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993783491609-Python-Editor-2-0-ver-2026-2) | — | 제외 |

## 사용자가 정할 제외 제안 (⚑)

| 섹션 | 글 | 지금 판정 | 이유 |
|---|---|---|---|
| Setting | [Other (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358409175577-Other-Above-ver4-2-0) | 후 없음 | CONNECT·LiveSync는 MD 온라인 서비스다 |
| Setting | [CLOSET (Above ver4.2.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358394561689-CLOSET-Above-ver4-2-0) | 후 없음 | MD 온라인 서비스 |
| Window | [Connect Store (ver.11-2024.2)](https://support.marvelousdesigner.com/hc/en-us/articles/47358320627865-Connect-Store-ver-11-2024-2) | 후 없음 | MD 온라인 서비스(계획서 3.1의 MD 내장 콘텐츠와 같은 이유) |
| Open / Save | [Avatar (*.avt) Open/Save](https://support.marvelousdesigner.com/hc/en-us/articles/47358320191897-Avatar-avt-Open-Save) | 후 다름 | 아바타는 Houdini가 읽는 메시를 노드 입력으로 넣는다. .avt 읽기는 계획에 없다 |
| Import / Export | [3D File (LXO) Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358306254233-3D-File-LXO-Export) | 후 없음 | Houdini 22 도움말에 LXO 출력이 없다(검색 결과 없음) |
| Import / Export | [USD Export: Garment Simulation Data Option (2024.0.173)](https://support.marvelousdesigner.com/hc/en-us/articles/47358334956953-USD-Export-Garment-Simulation-Data-Option-2024-0-173) | 후 없음 | 목적지(VRChat)와 관계가 적다 |
| Import / Export | [Omniverse Connector](https://support.marvelousdesigner.com/hc/en-us/articles/47358361874329-Omniverse-Connector) | 후 없음 | 외부 서비스 연동 |
| Import / Export | [File Sharing via CLO-SET (Above ver. 10)](https://support.marvelousdesigner.com/hc/en-us/articles/47358393385241-File-Sharing-via-CLO-SET-Above-ver-10) | 후 없음 | MD 온라인 서비스 |
| Import / Export | [Sansar Export](https://support.marvelousdesigner.com/hc/en-us/articles/47358387837337-Sansar-Export) | 후 없음 | 종료된 플랫폼용 형식 |
| Import / Export | [GoZ for Mac](https://support.marvelousdesigner.com/hc/en-us/articles/47358395785625-GoZ-for-Mac) | 후 없음 | macOS용 글이다 |
| Avatar | [MetaHuman Control Rig (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993030138393-MetaHuman-Control-Rig-ver-2026-2) | — 제외 | MetaHuman DNA 전용 기능 |
| Avatar | [MetaHuman DNA Importer](https://support.marvelousdesigner.com/hc/en-us/articles/51752244831897-MetaHuman-DNA-Importer) | — 제외 | 목적지가 VRChat이라 관계가 적다 |
| Measure | [AVATAR MEASUREMENT SETTING: Open/Save Tape Measure](https://support.marvelousdesigner.com/hc/en-us/articles/47358374612889-AVATAR-MEASUREMENT-SETTING-Open-Save-Tape-Measure) | 후 없음 | MD 전용 파일 형식. 읽기만 대상이 될 수 있다 |
| Edit 2D Pattern | [Stamp to Stacked Patterns (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65120173008281-Stamp-to-Stacked-Patterns-ver-2026-2) | — 제외 | 신발·가죽 제품용. 설치본에 없다 |
| Edit 3D Garment | [Embossing (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64996963747225-Embossing-ver-2026-2) | — 제외 | 설치본 2026.1에 없다 |
| Edit 3D Garment | [Fray (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64992856524185-Fray-ver-2026-2) | — 제외 | 설치본에 없다. 실 가닥은 VRChat 메시로 쓰기 어렵다 |
| Edit 3D Garment | [Knot (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64992408103833-Knot-ver-2026-2) | — 제외 | 설치본에 없다 |
| Edit 3D Garment | [Seamline Rip](https://support.marvelousdesigner.com/hc/en-us/articles/59816167297433-Seamline-Rip) | — 제외 | 찢어진 옷은 목적과 거리가 멀다 |
| Arrangement | [Open/Save Arrangement Point](https://support.marvelousdesigner.com/hc/en-us/articles/47358280634905-Open-Save-Arrangement-Point) | 후 없음 | MD 전용 파일 형식 |
| Arrangement | [Open/Save Bounding Volume](https://support.marvelousdesigner.com/hc/en-us/articles/47358328549913-Open-Save-Bounding-Volume) | 후 없음 | MD 전용 파일 형식 |
| Sewing | [Auto Sewing (Ver. 2025.0)](https://support.marvelousdesigner.com/hc/en-us/articles/47358149073305-Auto-Sewing-Ver-2025-0) | — 제외 | MD 기본 바운딩 볼륨·배치 포인트에서만 동작한다(계획서 3.1 MD 내장 콘텐츠) |
| Fabric | [Open/Save Fabric File](https://support.marvelousdesigner.com/hc/en-us/articles/47358267968153-Open-Save-Fabric-File) | 후 없음 | MD 전용 파일 쓰기는 범위 밖(계획서 3.1), 읽기는 후 |
| Fabric | [FABRIC PHYSICAL PROPERTIES: Open/Save Fabric](https://support.marvelousdesigner.com/hc/en-us/articles/47358434392857-FABRIC-PHYSICAL-PROPERTIES-Open-Save-Fabric) | — 제외 | MD 전용 파일 |
| Material | [Denim Wet Wash Effect](https://support.marvelousdesigner.com/hc/en-us/articles/48920020621849-Denim-Wet-Wash-Effect) | — 제외 | VRChat 출력에 불필요한 렌더링 효과 |
| Material | [Apply Substance SBSAR Materials to Trims, Buttons, and Avatars](https://support.marvelousdesigner.com/hc/en-us/articles/47358170767897-Apply-Substance-SBSAR-Materials-to-Trims-Buttons-and-Avatars) | — 제외 | Substance 연동은 VRChat 출력에 필요 없다 |
| Material | [[Beta] Fur Rendering in 3D Window](https://support.marvelousdesigner.com/hc/en-us/articles/47358127687193--Beta-Fur-Rendering-in-3D-Window) | — 제외 | VRChat 아바타 의상 범위 밖. Houdini Groom이 같은 결과를 낸다 [미검증] |
| Graphic | [Group Graphics (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65208009457433-Group-Graphics-ver-2026-2) | — 제외 | 설치본에 없다 |
| Select Mesh/Pin | [Mask Mesh (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001284654105-Mask-Mesh-ver-2026-2) | — 제외 | 설치본에 없다 |
| Tack | [Line Tack (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65210815944985-Line-Tack-ver-2026-2) | — 제외 | 설치본에 없다(같은 기능의 옛 Line Tack은 아래 줄) |
| Topstitch | [Open/ Save Topstitch Style](https://support.marvelousdesigner.com/hc/en-us/articles/47358389918873-Open-Save-Topstitch-Style) | — 제외 | MD 전용 파일 |
| Topstitch | [TOPSTITCH STYLE PROPERTIES: Open/Save Topstitch Item](https://support.marvelousdesigner.com/hc/en-us/articles/47358401584921-TOPSTITCH-STYLE-PROPERTIES-Open-Save-Topstitch-Item) | — 제외 | 위 줄과 같은 MD 전용 파일 |
| Button | [Snap Button (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65111178894745-Snap-Button-ver-2026-2) | — 제외 | 설치본에 없다 |
| Zipper | [Zipper Animation (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993454226841-Zipper-Animation-ver-2026-2) | — 제외 | 설치본에 없다 |
| Animation | [Animation Clip (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001097417625-Animation-Clip-ver-2026-2) | — 제외 | 설치본에 없다 |
| Animation | [Animation Graph Editor (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993395688345-Animation-Graph-Editor-ver-2026-2) | — 제외 | 설치본에 없다. Houdini Animation Editor가 키 곡선을 편집한다 [문서 ref/panes/animeditor] |
| Animation | [Bake Sub-frame Keyframes (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65001017437593-Bake-Sub-frame-Keyframes-ver-2026-2) | — 제외 | 설치본에 없다 |
| Animation | [Scale Keyframes (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/65000941221657-Scale-Keyframes-ver-2026-2) | — 제외 | 설치본에 없다 |
| Modular | [MODULAR MODE: Open/Save Blocks](https://support.marvelousdesigner.com/hc/en-us/articles/47358401393049-MODULAR-MODE-Open-Save-Blocks) | — 제외 | MD 전용 파일 |
| Script | [Python Editor 2.0 (ver. 2026.2)](https://support.marvelousdesigner.com/hc/en-us/articles/64993783491609-Python-Editor-2-0-ver-2026-2) | — 제외 | 설치본에 없다. Houdini Python Source Editor·Python Shell이 같은 자리다 [미검증] |
