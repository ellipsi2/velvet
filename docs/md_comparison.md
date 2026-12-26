# Marvelous Designer 기능 대조

velvet의 garment 도구를 Marvelous Designer(이하 MD) 공식 매뉴얼의 기능과 하나씩 맞대어 본 표다.

- 작성일: 2026-12-27
- MD 쪽 근거: 공식 매뉴얼 <https://www.marvelousdesigner.com/manuals>의 섹션 목록(2026-12-27에 열람). 2D Pattern Shape, Edit 2D Pattern, Sewing, Edit 3D Garment, Arrangement, Select Mesh/Pin, Fabric, Avatar, Garment Properties 섹션의 글 제목을 보고 주요 기능 51개를 골랐다. 매뉴얼에는 이 밖에도 기능이 많다(Trim, UV Editor, Modular, Script, AI Studio 등). 이 표는 그 전부를 다루지 않는다.
- 우리 쪽 근거: [research/garment_studio_plan.md](../research/garment_studio_plan.md) 3.3절과 5.7절(2026-11-18 기준), 그리고 코드(`houdini/viewer_states/garment_pattern_edit.py`의 `TOOLS`, `garment_sew_pick.py`의 키와 메뉴, `garment_tools.py`의 파라미터)를 2026-12-27에 다시 읽어 확인했다.
- 실측 수치는 계획서의 [실측]·[실측 GUI] 기록에서 옮겼다.

## 상태 표기

| 표기 | 뜻 |
|---|---|
| 만듦 | MD 매뉴얼과 같은 조작으로 만들었다 |
| 일부 | 기본 조작만 있고 MD의 부가 기능 일부가 없다 |
| 다름 | 결과는 낼 수 있지만 조작 방식이 MD와 다르다 |
| 없음 | 아직 만들지 않았다 |
| 범위 밖 | 계획서 7장에서 의도적으로 뺐다 |

## 요약

| 상태 | 개수 |
|---|---|
| 만듦 | 8 |
| 일부 | 9 |
| 다름 | 5 |
| 없음 | 26 |
| 범위 밖 | 3 |
| 합계 | 51 |

**공통 한계.** 단축키, 우클릭 메뉴, 손으로 쥔 마우스는 아직 실제 입력으로 확인하지 않았다. 확인은 스테이트 처리 함수에 만든 이벤트와 cua-driver의 합성 입력으로 했다. 속도 수치는 GPU가 한가할 때(사용률 7~8%) 잰 것이다.

## 2D 패턴 그리기

| MD 기능 (키) | 상태 | 우리 쪽 |
|---|---|---|
| Polygon (H) | 일부 | 클릭, Ctrl+클릭 곡선점, Shift 수평·수직·45도, Del 마지막 점 취소, Esc 전체 취소, 시작점 눌러 닫기, 선마다 길이(mm) 표시. 우클릭 길이 입력 창과 Mirror Creation이 없다 |
| Rectangle (S) | 일부 | 누르고 끌기, Shift 정사각형, Ctrl 중심 기준. 클릭만 했을 때의 치수 입력 창이 없다 |
| Ellipse | 없음 | |
| Internal Polygon/Line (G) | 없음 | 계획서상 다음 차례 |
| Internal Rectangle / Ellipse | 없음 | |
| Dart / Segment Darts | 없음 | |
| Pleats, Fold/Sew Pleats | 없음 | Planar Pleat로 평면 메시를 변형하는 것만 시험했다 |
| Trace, Slash & Spread | 없음 | |

## 2D 패턴 편집

| MD 기능 (키) | 상태 | 우리 쪽 |
|---|---|---|
| Transform Pattern (A) | 일부 | 클릭 선택(Shift로 여러 개), 끌어 이동, 삭제. 상자 선택, 크기·회전 조절점, 화살표 키 이동이 없다 |
| Edit Pattern (Z) | 일부 | 점·선분 선택과 이동(Shift 직선), 점 삭제, 선분 길이 표시. 상자 선택, 이동 거리 입력, 선분 삭제, 끝점 각도 표시가 없다 |
| Add Point / Split Line (X) | 일부 | 선분 클릭으로 점 추가만. 우클릭 길이·비율·등분 창이 없다 |
| Edit Curvature (C) | 다름 | 곡선이 포인터를 지나는 결과는 같다. MD는 선 위에 점이 생기지 않고, 우리는 곡선점 하나가 보인다 |
| Edit Curve Point (V) | 만듦 | |
| Cut / Cut & Sew | 다름 | Garment Cut 노드에 선을 숫자로 넣는다. 내부 선이 없어서 MD처럼 선을 우클릭해 자를 수 없다 |
| 대칭 패턴 (Clone as Symmetric) | 다름 | Mirror SOP 노드와 패널 이름을 바꾸는 Wrangle 한 줄로 된다(실측) |
| 실행 취소 / 다시 실행 | 만듦 | Houdini 실행 취소 한 단계가 편집 하나 |
| Change Length, Offset, Unfold | 없음 | |

## 재봉

| MD 기능 (키) | 상태 | 우리 쪽 |
|---|---|---|
| Segment Sewing (N) | 만듦 | 청록색 미리보기, 선분 길이 20% 지점의 노치, `차이 (첫째 / 둘째)` mm 표시(1인치까지 파랑, 넘으면 빨강). 실제 MD를 조작해 보고 맞췄다(`md_observed.out`) |
| Edit Sewing (B) | 일부 | 선택, 뒤집기(Ctrl+B), 삭제(Del). 재봉선을 끌어 옮기는 것이 없다 |
| Check Sewing Length | 만듦 | 우클릭 메뉴의 토글 |
| 3D 창 재봉 안내선 | 만듦 | 2D에서 재봉하는 동안 옷 뷰에 맞닿을 점끼리 선이 그려지고 천을 따라 움직인다 |
| Free Sewing (M) | 없음 | 재봉 한쪽이 변 하나 전체라는 규칙(계획서 5.3) 때문 |
| 1:N / M:N Sewing | 없음 | 같은 이유 |
| 한 선분에 재봉 여러 개 | 없음 | MD는 된다. 우리는 이미 재봉된 변을 빨간색으로 거부한다 |
| 3D 창에서 재봉 (3D Sewing) | 없음 | |
| Sewing Line Type, Fold Seam | 없음 | |

## 시뮬레이션과 3D 편집

| MD 기능 | 상태 | 우리 쪽 |
|---|---|---|
| Simulation (계속 도는 솔버) | 만듦 | Garment Sim 노드(Newton Style3D, 별도 프로세스). 재봉 클릭에서 옷이 닫히기까지 0.33초(1,209점). MD의 Space 대신 버튼·Enter·우클릭 메뉴로 켠다(Space는 Houdini 뷰 조작 키) |
| Select/Move 3D 끌기 | 만듦 | 5,777점에서 솔버 초당 50프레임, 지연 중앙값 37 ms. 요구 하한(5.5천 점, 초당 11~13프레임, 지연 0.2초)보다 빠르다 |
| 패턴 수정이 바로 3D에 | 일부 | 재봉은 즉시 반영. 패턴 점을 끄는 동안은 솔버가 따라오지 못하고 손을 뗀 뒤 약 1.6초에 따라온다 |
| Particle Distance | 만듦 | Edge Length 파라미터 |
| 천끼리 충돌 | 일부 | Cloth Against Cloth로 켤 수 있지만 재봉이 4.6 mm 벌어지고 천이 멈추지 않는다. 기본은 꺼짐 |
| 시뮬레이션 꺼짐 상태에서 3D 패널 이동 | 없음 | |
| Freeze / Deactivate / Strengthen | 없음 | |
| Fold Arrangement, Press, Solidify | 없음 | |
| 여러 벌 동시 / Layer | 없음 | 한 번에 옷 하나만 시뮬레이션한다 |

## 핀과 메시 선택

| MD 기능 (키) | 상태 | 우리 쪽 |
|---|---|---|
| Create / Delete Pin (W) | 없음 | |
| Select Mesh (Brush) | 없음 | |
| Attach Pin to Avatar | 없음 | |

## 배치

| MD 기능 | 상태 | 우리 쪽 |
|---|---|---|
| Arrangement Points | 없음 | 새로 그린 패널을 몸 둘레에 놓을 방법이 없다. 지금 드레이핑되는 것은 체인이 처음 만드는 앞판·뒤판뿐이다 |
| Gizmo 이동·회전 | 다름 | Transform 노드 파라미터로 |
| Bounding Volume, Smart Arrangement | 없음 | |

## 원단과 옷 속성

| MD 기능 | 상태 | 우리 쪽 |
|---|---|---|
| 물성 프리셋 / 세부값 (Stretch, Bend, Density, Friction 등) | 없음 | Newton Style3D 예제 값으로 고정(`garment_link.py`). 사용자가 조절할 수 없다 |
| 원단 텍스처·재질 | 없음 | |
| Elastic, Shrink, Bond, Seam Taping | 없음 | |

## 아바타

| MD 기능 | 상태 | 우리 쪽 |
|---|---|---|
| 아바타 입력과 충돌 | 일부 | 몸을 노드 입력으로 받는다. 팔 없는 타원체로만 시험했다 |
| 패턴 치수가 몸을 따라감 | 다름 | `bbox()` 채널 참조로 된다(실측). 실제 아바타로는 해 보지 않았다 |
| Size Editor, Pose, Motion | 없음 | |

## 부자재와 출력

| MD 기능 | 상태 | 우리 쪽 |
|---|---|---|
| Topstitch, Button, Zipper, Piping | 범위 밖 | 계획서 7장 |
| Retopology | 범위 밖 | 요청 범위가 아니다 |
| FBX·OBJ 출력 | 범위 밖 | 도구의 출력은 SOP 출력 하나로 끝난다 |
| Animation 녹화 | 없음 | |
