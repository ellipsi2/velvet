# velvet

Houdini 22 안에서 2D 패턴을 그리고, 재봉하고, 실시간 천 솔버로 입혀 보고 잡아당기는 의상 도구다. 조작은 Marvelous Designer를 따르고, 데이터는 Houdini 노드와 지오메트리 속성으로 흐른다.

- 계획과 현재 상태: [docs/plan.md](docs/plan.md)
- Marvelous Designer와의 기능 대조: [docs/md_comparison.md](docs/md_comparison.md)
- 설계 기록과 근거: [research/garment_studio_plan.md](research/garment_studio_plan.md), [research/garment_performance.md](research/garment_performance.md), [research/garment_probes/](research/garment_probes/)

## 구성

| 경로 | 내용 |
|---|---|
| `houdini/otls/garment_tools.hdalc` | 에셋: Garment Pattern, Sew, Mesh, Avatar, Arrange, Sim |
| `houdini/python3.13libs/garment_*.py` | 에셋 생성(`garment_tools.build_hdas()`), 체인 생성(`make_chain()`), 솔버 연결 |
| `houdini/viewer_states/garment_*.py` | 패턴 편집, 재봉, 배치, 천 끌기 뷰어 스테이트 |
| `houdini/toolbar/garment.shelf` | 셸프 도구 Garment Chain, Garment Workspace, Drag Cloth |
| `houdini/newton_requirements.txt` | Newton 솔버 환경의 패키지 버전 |
| `velvet.json` | Houdini 패키지 파일 |

## 설치

1. `velvet.json`의 `VELVET_ROOT`를 이 저장소 위치로 맞추고, Houdini의 `packages` 폴더(예: `Documents/houdini22.0/packages`)에 복사한다.
2. Newton 솔버 환경을 만든다. Houdini의 Python에는 아무것도 설치하지 않는다.

   ```
   python -m venv %LOCALAPPDATA%\HoudiniAI\newton_env
   %LOCALAPPDATA%\HoudiniAI\newton_env\Scripts\python.exe -m pip install -r houdini/newton_requirements.txt
   ```

   다른 위치에 만들었다면 환경 변수 `NEWTON_PYTHON`에 그 `python.exe` 경로를 적는다.
3. Houdini를 다시 시작하고 셸프 모음에 Garment 탭을 추가한 뒤 **Garment Chain**을 누른다.

## 헤드리스 확인

```
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_chain.py
```

```
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_drape.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_arrange.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pattern.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_sew_gizmo.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_sim_fabric.py [parms fabric friction air panels layers list self]
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_ui_hud.py [parms stats display3d avatar display2d props]
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_internals.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pattern_ops_sew.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_fold_bond_fabric.py [edit3d sym fabric friction grain buckle stiff fold press drape]
```

`test_chain.py`는 Garment Chain이 만드는 체인을 솔버 없이 검사한다: 노드 종류, 노드 오류, 솔버에 넘기는 패널·재봉 점 쌍(`research/garment_probes/zn_panels_1k.npz`와 비교), Simulate, 실행 중인 솔버로 가는 Reset 3D Arrangement 요청, Stop. `test_drape.py`는 같은 옷을 타원체에, 1단계 티셔츠를 기준 아바타 피부(Garment Avatar, Garment Arrange; 아바타는 `tests/drape_util.py`의 `AVATAR` 또는 `VELVET_AVATAR`, 파일이 없으면 건너뜀)에 솔버(`garment_link.py --until-rest`)로 멈출 때까지 드레이핑하고(몸을 치운 바닥, Skin Offset 12 mm 티셔츠도) 재봉 간격(2 mm 이하), 변 길이 비(1.6 이하), 몸 안의 점 수(0)를 검사한다. 드레이핑된 티셔츠에서 솔버를 다시 띄워 왼소매, 이어서 움직이는 옷 전체를 Reset 3D Arrangement로 배치 자리에 되돌리고(속도 0) 다시 드레이핑되는지도 본다. 솔버 스텝 시간은 출력만 한다. `test_arrange.py`는 Garment Arrange의 배치 논리(반대쪽 이름, 대칭 배치, Flip Wrap Direction, 미리보기가 노드 결과와 같은지), 배치 점의 Flat/Curved·Flip Wrap Direction과 패널별 덮어쓰기(Off/On/From Point), `_L`/`_R` 대칭 배치 점 만들기·맞추기, Box(Round Corner) 경계 볼륨의 단면(가이드 고리와 패널 감싸기가 둥근 상자 단면을 따르는지, 호 길이), 경계 볼륨 삭제(배치 점까지, 실행 취소 1단계; Garment Avatar 뷰어 스테이트의 클릭 선택과 Del 키, 버튼)와, 배치 뷰어 스테이트에 만든 마우스·키·메뉴 이벤트를 넣어 Flip Horizontally/Vertically, Direct Positioning(Shift 회전 고정), Reset 2D/3D Arrangement(선택·전체, 멈춘 옷의 Kept Shape까지)를 아바타 위 티셔츠로 검사한다. `test_pattern.py`는 패턴 도구가 부르는 편집(Snap to Grid, 화살표 키 이동, Delete All Curve Points, Change Length)을 검사한다. `test_sew_gizmo.py`는 재봉 도구 Edit Sewing(B)에 만든 이벤트를 넣어 겹친 재봉선 순환·Select Overlapping Sewing 목록, Shift 클릭, 박스 선택, 여러 재봉선 Reverse·Delete, 재봉선 반쪽을 다른 변으로 드래그해 옮기기(방향·노치 유지, Linked Editing 대칭 재봉선 연동, 재봉된 변 거부, 실행 취소 1단계)를 보고; 3D 도구(Garment Sim의 Select/Move)를 시뮬레이션 꺼진 아바타 위 티셔츠(피부만)에서 패널 선택, Unified/Divided 기즈모(Q/W/E)의 축 화살표·평면 사각형·회전 고리 드래그, Local/World/Screen 축, 기즈모 크기(+ - =, 메뉴)와 히트 반경, Garment Arrange(Direct Positioning)와 Kept Shape에 같은 강체 변환이 실행 취소 1단계로 들어가는지 검사한다; 끝으로 Quick/Advanced Pinch의 감쇠 모양·세기·표면/직선 거리·선택 패널만을 드레이핑된 옷(두 겹이 9 cm 떨어진 납작한 몸)에서 고르고, 솔버(`garment_link.py --trace`)에 실제로 보내 결과 위치와 프레임별 키네마틱 점 수로 확인하고, Symmetric Pinch(Ctrl+Q, 메뉴)가 Linked Editing 대칭 패널의 거울 위치를 같은 세기로 함께 잡아 거울로 끌고 솔버에서도 두 소매가 함께 들리는지 본다. `test_sim_fabric.py`는 Garment Sim의 Simulation Properties(Preset Normal/Animation/Fitting, Time Step, Substeps, 반복 수, Air Damping, Avatar-Cloth Collision, Avatar Static/Kinetic Friction)와 Default Fabric(밀도, Stretch Weft/Warp, Shear, Bending Weft/Warp, Friction, Collision Thickness, Reset Default Fabric) 값이 솔버에 도달하고 결과를 바꾸는지(늘어남, 처짐, 경사면에서 정지/미끄러짐, 쿨롱 비, 자유 낙하 감쇠), 패널별 Particle Distance(15 mm와 30 mm 패널을 재봉해 메시·재봉 점 쌍·2 mm 이내 닫힘)와 패널별 Collision Thickness(두 겹이 두 두께의 합만큼 떨어져 멈춤), Cloth Against Cloth를 켠 낙하와 티셔츠 드레이핑이 멈추는지(바닥 떨림 수정), Fabric List(`list`: Default_Fabric 외 원단을 추가·삭제·초기화하고 한 옷의 앞판·뒤판에 다른 원단을 줘 한 솔버에서 동시에 늘어남이 원단을 따라가는지, 바꿔 주면 뒤바뀌는지, 경사면에서 Friction이 다른 두 원단이 하나는 멈추고 하나는 미끄러지는지)를 검사한다. `test_ui_hud.py`는 Garment Sim·Garment Pattern의 Display 파라미터와 Fabric List의 기본값(`parms`), Show Statistics의 점·변·삼각형·패턴·재봉 수와 실행 중인 솔버의 FPS·스텝 ms를 담은 `hudInfo`(`stats`), 3D 창 표시(VIEW 노드: Show Garment/Avatar/Arrangement Points, 3D Surface Solid/Wireframe/Translucent, Show Sewing Lines; `display3d`), 손·발 경계 볼륨과 아바타 우클릭 메뉴(Hide/Show Avatar, Deactivate/Activate Avatar Collision, Move Avatar to Ground/Center, Reset Avatar Transform)와 Arrangement Point Size(`avatar`), 2D 창 표시(Show Sewing Lines/Line Lengths/Pattern Names/Grainline/Symmetry Lines, 2D Surface; `display2d`), 2D·재봉·3D 도구의 Properties...와 Select All with Same Property(`props`)를 뷰어 스테이트에 만든 이벤트로 검사한다(아바타는 피부만). `test_internals.py`는 2단계 2A(내부 선·내부 도형·구멍·다트·내부 선 Cut / Cut & Sew·Lock·2D 측정)를 검사한다: `garment_internal.py`의 편집(내부 다각형·선·사각형·타원·다트 다이아몬드, Convert to Hole/Internal Shape, Trace, Clone as Pattern/Internal Shape(재봉 포함), 열린 선·꺾인 선·닫힌 도형으로 자르기와 간격, Add Point to Intersection, Add Perpendicular Internal Line, Offset as Internal Line(along Curved 포함), Divide Internal Lines, Extend/Trim(& Add Point), Replace as Pattern Outline, Merge Points, Segment Darts의 Add/Edit Dart 값(Total/Arm Width, Angle, Length, Leg Length, Flip, Fold, Blending, Cap, Keep Line Length), 끝점 호 드래그, Convert Dart to Outline, Lock), 노드 왕복과 Garment Mesh(구멍에 삼각형이 없음, 내부 선이 메시 변으로 남음, 기준선은 메시에 들어가지 않음, 내부 변 재봉 그룹), 패턴 뷰어 스테이트에 만든 마우스·키·메뉴 이벤트로 도구(Internal Polygon/Line의 Length·Mirror Creation·Position 창 포함)와 우클릭 메뉴 전체를 보고, 끝으로 Garment Chain의 시작 옷(앞판·뒷판, 자리표시 타원체 몸)을 솔버로 드레이핑해 내부 다트와 세그먼트 다트의 벌어진 다리(패턴에서 50 mm)가 2 mm 이내로 닫히는지, Cut & Sew로 나눈 뒷판의 자른 변이 꿰매져 닫히는지, Cut만 한 뒷판은 꿰매지지 않는지 본다. `test_pattern_ops_sew.py`는 2단계 2B를 검사한다: `garment_edit.py`의 편집(Smooth Curve의 모서리 둥글리기 길이·곡률과 둥근 선분 다시 둥글리기, Create Smooth Curve의 두 점 사이 한쪽을 기준선 위 곡선 하나로 바꾸기·범위 안 비례 이동·D 키 한 점만, Offset Pattern Outline의 Extend/Retract(줄이기는 거리만)·개수·Create Internal Line·Corner Default/Right Angled/Unfilled·고른 선분만 옮길 때 Side Segment Type Perpendicular/Extend/Mirror·뒤집히는 거리 거부, Merge와 Merge Symmetric Patterns(맞닿은 선은 기준선, 떨어져 있으면 B를 옮겨 맞춤, 링크 해제), 패턴과 내부 도형의 Rotate·Align to X/Y·Parallel To·Flip, Match Up(시작·가운데·끝, 점, Match Measurement의 방향과 입력 길이), Unfold(외곽선, 닫힌 내부 도형)와 Unfold Symmetric Editing(한쪽 점을 옮기면 거울 점이 따라옴, Remove Linked Editing으로 풀림), 1:N 균등 분할, Polygon Lasso), 패턴 뷰어 스테이트에 만든 이벤트로 Polygon Lasso(빈 곳 더블클릭으로 시작)·Invert Selection, Edit Pattern의 Transform Point/Segment 상자, Smooth Curve 도구(모서리·둥근 선분 드래그, D 키, 클릭 창), Create Smooth Curve 도구(시작·끝 클릭, 선분 클릭이면 점 추가, 쪽 고르기, 기준선 드래그, 범위 드래그와 D 키 누름, 우클릭 Moving Distance, Ctrl 곡선점, Del 한 단계 되돌리기, Enter 끝, Esc 전체 취소, 열린 내부 선, 바뀐 쪽 재봉선 삭제), Pattern Edits 메뉴(Offset 여섯 칸, 선을 클릭해 고르는 Align·Parallel To, 내부 도형 회전·뒤집기·맞추기·펼치기, 두 선분·두 점을 고른 Match Up, Match Measurement 창, Flip·Merge·Unfold·Unfold Symmetric과 재봉선 따라가기); 재봉 도구의 Free Sewing(M, 파란 안내점에 포인터가 붙음, 길이 차 파랑/1인치 넘으면 빨강, Free Sewing Length 창), 1:N Free/Segment Sewing(Shift, Shift를 떼면 완성, Segment는 1쪽을 N등분, Delete로 마지막 취소, Esc 전체 취소), Edit Sewing Line Length(끝점 드래그, 이동 거리·전체 길이 창), Show/Hide Sewing, Seamline Property 창(이름, Turned이면 접기 잠김, 접는 각·세기, 장력 Ease/Stretch·세기·비율, 서브레이어, Sublayer Reverse Direction), Save/Open Sewing Style, 재봉선 Polygon Lasso(더블클릭)·Invert Selection·Merge; 3D 도구의 3D Segment Sewing(재봉 가능한 변을 굵게, Shift로 M:N, 2D 재봉 도구와 3D 재봉선에 함께 보임)과 3D Edit Line(Trace as Internal Lines, Convert to Hole/Internal Shape); 끝으로 솔버(GPU, 하나씩)로 Free Sewing이 옆선 위 70 %만 꿰맨 시작 옷(꿰맨 곳은 2 mm 이내로 닫히고 아래는 벌어져 있음), 뒷판 옆선을 둘로 나눠 앞판 옆선을 N등분해 1:N으로 꿰맨 시작 옷(모든 재봉 2 mm 이내), 무중력 두 패널의 Fold Angle 0/90/180·Turned·Tension·Sublayer 앞/뒤를 잰다. `test_fold_bond_fabric.py`는 2단계 2C를 검사한다: 아바타 피부 위 시작 옷(시뮬레이션 전, 배치 그대로)에서 3D 도구에 만든 키·메뉴로 Ctrl+C/Ctrl+V/Ctrl+R(번호 붙은 복사본이 패턴 옆에, 3D 모양은 Paste Offset만큼 옮겨 또는 아바타 대칭면에 거울로, Garment Arrange Direct Positioning 줄까지), 화살표 키 이동(X, Y, Ctrl은 Z, Shift 10배), Ctrl+H Strengthen(주황 표시, 솔버 ×10)과 Unstrengthen, Flip Normal(메시 감김 반대, 내부 선·재봉선 접는 각 360−a, 솔버 힌지 앞면 반대), Fold Properties 창(힌지 세기·각, sharp면 정점 노멀 분리), Fold Arrangement 드래그(접힌 쪽이 선 축으로 돌고 Fold Angle이 그 각이 됨), Seam Taping 클릭(변 전체)·끌기(끈 구간만)와 외곽까지 늘인 내부 선 테이프, Press 클릭(Turned + PRESS_K), Bond(패턴 전체, 닫힌 내부 도형 안 삼각형만, 반투명 주황), Smart Arrangement와 Superimpose Over/Under(재봉 자리, 짝 패턴 위·아래 오프셋); 대칭 링크 두 패널에서 Fold Arrangement가 짝의 거울 선도 접고 Symmetrical 3D State가 거울 모양을 주는지; Fabric List의 추가·복사·사용 중 삭제 거부·Delete Unused·이름 바꾸기(패널 따라감)·Apply/Apply to New·Reset, Edit Texture·Unified Map·Texture Repeat(메시 uv), 결(솔버 점별 grain, 선분에 결 평행), Detail 0~99 슬라이더(Grouped/Individual), 물성 값·Buckling이 솔버에 닿는지; 끝으로 솔버(GPU, 하나씩)로 경사 20°에서 두 겹 천의 천끼리 마찰 0.05(미끄러짐, g(sin−μcos)와 비교)와 0.8(멈추고 떨지 않음), 결 0°/90°가 늘어나는 방향을 바꾸는지, Buckling Ratio 90 %/Stiffness 5 %가 뻣뻣한 천을 상자 옆으로 꺾이게 하는지, Strengthen·Bond(반쪽만)·테이프(Normal, Strong)가 그곳만 덜 늘어나게 하는지, 무중력 내부 선 Fold Angle 90/45 유지·Flip Normal 뒤에도 같은 접힘·시뮬레이션 뒤 Kept Shape에서 Fold Arrangement, 받침 위 패널 밑으로 Turned된 시접이 자기 무게에 처질 때 Press가 더 평평하게 잡는지, 아바타 위 1단계 티셔츠에서 앞판 복사본(Ctrl+C/V)을 목둘레에 재봉해 앞판 위에 Superimpose Over한 드레이핑(Cloth Against Cloth, 정지, 재봉 2 mm 이내, 몸 안 점 0, 덧판이 바깥에 남고 두 겹 사이 꿰뚫음 없음)을 잰다. 내부 선이 없는 패널은 예전과 같은 메시를 낸다(`test_chain.py`). 하나라도 실패하면 종료 코드 1이다. 에셋 파일은 `hython -c "import garment_tools; garment_tools.build_hdas()"`로 다시 만든다.
