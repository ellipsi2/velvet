# GUI 확인 결과 (2026-11-17)

열린 Houdini 22.0.466 Indie 세션(pid 76792, 데스크톱 `picokyun`)에서 houdini-ai 브리지와 cua-driver(백그라운드 마우스 입력)로 확인한 기록이다.
씬은 `i_gui_build.py`의 `build()`로 만들었다: `/obj/pattern` + `/obj/garment` (Edge Length 0.03, 1,159점), `_5k` (0.0135, 5,642점), `_20k` (0.0068, 21,835점).
수치는 대화형 호출의 반환값을 옮겨 적은 것이고, 다시 돌리는 스크립트는 없다. 각 수치는 한 번씩만 쟀다.
OpenCL 장치: GPU `NVIDIA GeForce RTX 3080 Ti`, CPU `AMD Ryzen 9 3900X` (환경 변수로 장치를 지정하지 않음).

## 1. Vellum Drape 속도 (프레임당 초, `hou.setFrame` + `cook`)

| 점 개수 | 기본 설정 | Self Collisions 끔 | Constraint Iterations 20, Smoothing 0 | 둘 다 |
|---|---|---|---|---|
| 1,159 | 0.37 | | | |
| 5,642 | 0.64 | | 0.33 | |
| 21,835 | 1.86 | 0.52 | | 0.34 |

- 기본 설정: Substeps 1, Constraint Iterations 100, Smoothing 10, Collision Passes 10, Post Collision 3, Self Collisions 켬.
- 21,835점에서 VDB Collider + Self Collisions 끔 + Iterations 20: 0.47 (폴리곤 충돌체보다 빠르지 않음).
- 헤드리스 측정(g_gaps.out G5: 0.43 / 0.63 / 2.04)과 사실상 같다. GUI라서 빨라지지 않는다.

같은 1,159점 옷을 Vellum Solver SOP에 직접 넣은 경우:

| 설정 | 프레임당 초 |
|---|---|
| 기본 | 0.307 |
| Self Collisions 끔 | 0.287 |
| 충돌 전부 끔 | 0.156 |
| Constraint Iterations 20, Smoothing 0 | 0.092 |
| Collision Passes 1, Post 0 | 0.278 |
| Minimal 모드 | 쿠킹 오류 (VDB Collider 필요) |

## 2. Vellum Brush: 서브스텝 수에 따른 속도와 옷의 상태

Settle 모드, 스크립트로 스텝을 진행(`omitdynamics=0`, `simframe += 1`, `cook(force=True)`), 워밍업 3스텝 뒤 측정.
"처짐"은 시작 대비 bbox 아래쪽이 내려간 거리, "변 최대"는 변 길이 / 원래 길이의 최댓값이다.

| 점 개수 | 충돌 | 서브스텝 | 스텝당 초 | 결과 |
|---|---|---|---|---|
| 1,159 | Polygons, Self 켬 | 5 (기본) | 0.130 | 유지. 변 최대 1.28 |
| 1,159 | Polygons, Self 켬 | 2 | 0.062 | 유지. 처짐 0.03 m, 변 최대 1.39 |
| 1,159 | Polygons, Self 켬 | 1 | 0.039 | 늘어짐. 처짐 0.11 m, 변 최대 2.16 |
| 5,642 | Polygons, Self 켬 | 5 | 0.231 | 유지 |
| 5,642 | Polygons, Self 켬 | 2 | 0.103 | 실패. 처짐 0.13 m, 변 최대 3.9, 16점이 몸 안 |
| 21,835 | Polygons, Self 켬 | 5 | 0.977 | (속도만 측정) |
| 21,835 | Polygons, Self 끔 | 5 | 0.238 | 유지 |
| 21,835 | Polygons, Self 끔 | 2 | 0.102 | 떨어짐 (y -0.93까지) |
| 21,835 | Polygons, Self 끔 | 1 | 0.079 | 떨어짐 (y -0.80까지) |
| 21,835 | Dense Volume, Self 끔 | 5 | 0.17~0.28 | 유지 |
| 21,835 | Dense Volume, Self 끔 | 3 | 0.170 | 떨어짐 |
| 21,835 | Dense Volume, Self 끔 | 2 | 0.118 | 떨어짐 |
| 21,835 | Dense Volume, Self 끔 | 1 | 0.053 | 떨어짐 |
| 21,835 | Dense Volume, Self 끔, 볼륨 해상도 3배 | 1 | 0.094 | 떨어짐 |

- 21,835점에서 떨어진 경우 변 최대는 1.13~1.17이었다. 이 값은 다 떨어진 뒤에 잰 것이다. 이후 스텝마다 기록해 보니 떨어지는 동안 변이 3.9~4.2배까지 늘어났고 몸 안으로 들어간 점은 0개였다. 충돌체를 통과한 것이 아니라 늘어나서 벗겨진 것이다 (m_sweep_5k.out, m_sweep_22k.out의 M2).
- 모든 경우 재봉선 간격 0.
- 1,159점, 충돌 없음: 0.094. 5,642점 Dense Volume + Self 끔: 0.179. `autostash`를 꺼도 차이 없음.
- Damped 모드 기본값은 서브스텝 1, 반복 100회다. 1,159점에서 스텝당 0.100초.

## 3. Vellum Brush 마우스 끌기 (cua-driver로 실제 드래그 입력)

스테이트 `sidefx_vellumbrush`에 `enterCurrentNodeState()`로 진입, 모드 Drag. 끄는 동안의 최대 변위와 재봉선 간격은 이벤트 루프 콜백으로 샘플링했다.

시간을 기록하며 잰 것 (Settle + Live Simulation, 서브스텝 5, 드래그 4초 포함 구간):

| 점 개수 | 충돌 | 초당 시뮬레이션 스텝 | 점 최대 변위 | 재봉선 간격 최대 |
|---|---|---|---|---|
| 1,159 | Polygons, Self 켬 | 5.6 | 0.018 m | 0.0 |
| 5,642 | Polygons, Self 켬 | 3.7 | 0.024 m | 0.0 |
| 21,835 | Polygons, Self 끔 | 3.3 | 0.137 m | 0.0 |

Damped 모드 (Live Simulation 없음, 마우스 이벤트가 올 때만 진행):

| 점 개수 | 측정 | 점 최대 변위 | 놓은 뒤 변위 | 재봉선 간격 최대 |
|---|---|---|---|---|
| 1,159 | 드래그 3.9초 동안 12스텝 (시간 기록) | 0.199 m | | 0.0 |
| 1,159 | 스텝 102회 (시간 기록 없음, 구간 불명) | 1.009 m (앞판 밑단) | 0.281 m | 0.0 |

- 끄는 동안 재봉선은 모든 경우에 벌어지지 않았다.
- Settle 모드에서는 끌어도 변위가 작았다. Damped 모드에서 크게 따라왔고 놓은 뒤에도 모양이 남았다.
- Settle 모드는 손을 대지 않아도 `simframe`이 계속 올라갔다(타임라인 재생 없이 Live Simulation 동작).
- Settle + Live에서는 UI 이벤트 루프도 시뮬레이션 속도로 묶였다(초당 3~6회). 21,835점에서 뷰포트 표시는 3.2 fps였다.
- Reset All Changes 직후 첫 스텝들은 느리다(스텝 9개에 20초 걸린 적이 있다).
- `reset` 버튼의 효과는 같은 스크립트 호출 안에서는 반영되지 않았고 다음 호출에서 반영됐다. Brush가 디스플레이 노드가 아닐 때는 스크립트 스텝이 진행되지 않은 적이 있다.

화면: `gui_brush_drag.png`.

## 4. 두 화면 배치

- Scene View 창을 `pane.splitHorizontally()`로 나누고, 한쪽은 `/obj/pattern`에 고정 + Front 뷰, 다른 쪽은 `/obj/garment`에 고정.
- `vieweroption -a 0 <desktop>.<panetab>.world`로 다른 오브젝트 숨김. 패턴 쪽 뷰어에는 평면 패널만 보인다.
- 두 뷰어의 스테이트는 따로다(패턴 쪽 `sopview`/`sidefx_curve`, 시뮬레이션 쪽 `select`).
- 화면: `gui_two_views.png` (왼쪽 드레이핑 결과, 가운데 평면 패턴).
- 한 네트워크 안에서 두 뷰어: 두 뷰어를 모두 `/obj/pattern`에 두고 한쪽에 `vieweroption -c 1`을 주고 디스플레이 노드가 아닌 `edge_index`를 선택하자, 그 뷰어의 통계가 `12 prims`(변 곡선)로 바뀌고 다른 뷰어는 `2,161 prims`(메시) 그대로였다. 다만 화면에는 메시도 같이 보였다. 완전히 분리해서 보이는지는 확인하지 못했다.

## 5. Curve SOP로 그리기

- 패턴 쪽 뷰어(Front)에서 Curve SOP 2.0의 스테이트(`sidefx_curve`)에 진입, 4곳 클릭 + 첫 점 다시 클릭.
- 결과: 닫힌 3차 베지어 1개, 버텍스 12개(매듭 4개), 전부 z = 0.
- Name(`panel` = drawn) → Carve(모든 매듭에서 분할) 뒤 변 4개, 길이 0.401 / 0.298 / 0.401 / 0.298.

## 6. 변 클릭으로 재봉 지정 (`j_sew_state.py`의 시제품 스테이트)

- 패턴 쪽 뷰어에서 4번 클릭: 앞판 옆선 아래쪽, 뒤판 옆선 아래쪽, 앞판 어깨선 왼쪽 끝, 뒤판 어깨선 왼쪽 끝.
- 저장된 값: `front (1.0, 0.168)`, `back (1.0, 0.168)`, `front (0.062, 1.0)`, `back (0.056, 1.0)`. 클릭과 변 사이 거리 0.3~2 mm.
- 이 값을 Sew에 넣자 재봉 0 = front e1 ↔ back e1, 재봉 1 = front e4 ↔ back e4. 오류·경고 없음.
- Drape의 사용 슬롯이 2개로 바뀌고 그룹 이름이 `front_e1`/`back_e1`, `front_e4`/`back_e4`로 풀렸다. 40프레임 뒤 재봉선 간격 0.
- 고치면서 알게 된 것:
  - 클릭은 `Located → Start → Active → Changed` 순으로 들어왔고 `Picked`는 오지 않았다. `Start`에서 처리해야 한다. (cua-driver가 보낸 클릭 기준. 실제 마우스와 비교하지 않았다.)
  - `hou.Geometry.nearestPrim`이 돌려주는 u는 폴리라인에서 버텍스 단위다. `버텍스 수 - 1`로 나눠야 0~1이 된다.
  - 자기 스테이트가 있는 노드(Attribute Wrangle)가 선택돼 있으면 뷰어가 그 노드의 스테이트로 돌아가 버린다. 선택을 비우면 유지됐다. 실제 도구에서는 Garment Sew HDA 자신의 스테이트로 등록해야 한다.

## 세션에 남긴 것

- `/obj/pattern`, `/obj/garment`, `_5k`, `_20k` 오브젝트 6개가 열린 세션(untitled.hip, 저장 안 함)에 남아 있다.
- 나눈 뷰어 창은 닫았다. 남은 뷰어는 고정 해제, Perspective, `vieweroption -c 0 -a 2`(디스플레이 SOP 표시, 다른 오브젝트 고스트)로 맞췄다. 바꾸기 전의 원래 값은 기록하지 않았다.
- 시제품 스테이트 등록은 해제했다.
- `garment_probes/`에 `gui_*_cloth.bgeo.sc`, `gui_*_con.bgeo.sc` 6개가 생겼다. 세션의 Brush 노드들이 이 파일을 읽는다.
