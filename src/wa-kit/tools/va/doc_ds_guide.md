# 문서 DS 안내 (보이스 아카이브 문서 DS 4판)

> `tools/doc-ds/gen.py` 가 만든다. 손으로 고치지 않는다(고칠 것은 gen.py 에서 고치고 다시 돌린다).

## 언제 쓰나
- **읽는 문서형 결과**를 아티팩트나 공유용 HTML 로 만들 때: 회의록 공유본, 보고서, 분석, 검토, 설명, 정리 문서.
- 쓰지 않는 것: 제품 화면 시안(그 앱의 DS 를 따른다), 발표 자료, 디자인 시스템 자체, 게임 · 도구 · 입력 화면 같은 상호작용 페이지.
  이때는 문서 맨 위에 이유를 적은 표식을 둔다: `<!-- doc-ds: skip 제품 화면 시안이라 그 앱 DS -->`
- Claude Docs(문서 도구)로 옮기지 않는다. HTML 아티팩트로 만든다.
- 업무 비서 회의록은 Mac 이 회의록 틀로 이미 그려 둔다(`minutes_html`). 있으면 그 HTML 을 고치지 말고 그대로 쓴다.

## 문서 유형별 틀 (먼저 고른다)
| 유형 | 이럴 때 | 틀 | `doc-ds-type` |
|---|---|---|---|
| 보고서 · 분석 | 여러 기록 · 자료를 묶은 보고서, 주간 정리, 조사 · 리서치 · 현황 보고 | `report_template.md` | `report` |
| 검토 · 설명 | 안 검토, 코드 · 기획 리뷰, 바뀌는 것 · 동작 설명 | `review_template.md` | `review` |
| 회의록 | 회의 · 통화 한 건(완성본 `minutes_html` 이 없을 때만 손으로) | `minutes_template.md` | `minutes` |
- 어느 쪽도 아니면 가까운 틀을 고르고 섹션 이름만 바꾼다. 틀의 순서(결론 먼저)와 예시 마크업의 부품을 그대로 쓴다.
- 틀을 받는 곳: Claude 데스크톱은 업무 비서 연결 `doc_guide(type)`, Claude Code 는 doc-ds 스킬 `references/`.

## 페이지 틀
```html
<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="doc-ds" content="4"><meta name="doc-ds-type" content="report">  <!-- minutes · report · review -->
<title>문서 제목</title>
<style>
/* doc_ds.css 전부를 고치지 말고 그대로 */
body{margin:0;background:var(--doc-bg)}.vd-page{padding-block:28px 48px;padding-left:max(16px, env(safe-area-inset-left, 0px));padding-right:max(16px, env(safe-area-inset-right, 0px))}
</style></head>
<body><div class="vd-page"><main class="vd-doc">
  <!-- 문서 머리 → 요약 상자 → 섹션들 (아래 부품) -->
</main></div></body></html>
```
- Claude Code 에서는 doc-ds 스킬의 `page.py` 가 이 틀을 만든다(본문만 쓰고 CSS 는 손으로 옮겨 적지 않는다).
- `doc_ds.css` 는 통째로 `<style>` 안에 넣는다. 아티팩트는 바깥 CSS 파일을 못 불러온다. 새 색 · 새 클래스를 만들지 말고 아래 부품과 토큰만 쓴다.
- 글꼴 Pretendard 는 아티팩트에서 못 불러오면 시스템 글꼴로 대신 보인다(공유용 파일은 글꼴을 파일 안에 넣는다).
- `<meta name="doc-ds">` 표식은 지우지 않는다(게시 직전 검사가 본다).
- 밝은 화면 · 어두운 화면(`prefers-color-scheme`, `data-theme="dark"`)과 폰 폭(640px 이하에서 표가 줄마다 카드)은 CSS 가 맡는다.

## 이 DS 는
회의록·업무 문서를 **한 장의 회사 문서처럼** 보이게 하는 디자인 시스템. 작성자가 쓰던 **디자인 시스템**에서 색·글꼴·모서리·타이포를 그대로 가져오고, 문서에 필요한 어두운 화면 값과 상태 표시만 더했다.

## 쓰는 곳
- 보이스 아카이브의 회의록 공유 파일(HTML)과 아티팩트 문서(시안 A·B·C·D).
- 화면(앱)이 아니라 **읽는 문서**용이다. 버튼·입력칸 대신 제목·요약·안건·표·상태 칩만 있다.

## 글쓰기 원칙 (모양보다 먼저)
- **개조식**: 한 줄에 한 가지, 명사형으로 끝낸다. "접수 화면 입력칸 정리까지만 개발", "할인 금액 담당 미정(확인 필요)". 서술형(~다, ~했다)은 쓰지 않는다.
- **결론 먼저**: 문서 첫 상자(`.vd-summary`)는 핵심 결론 3줄 이내.
- **안건 단위**: 대화 순서가 아니라 주제별로 묶는다. 누가 무슨 말을 했는지 나열하지 않는다.
- **표시하지 않는 것**: 녹음 시각(분:초), 화자 라벨(A·B), 긴 줄표. 이름을 모르면 역할로 쓴다(기획 담당, 정책팀).
- **불확실하면 표시**: 고유명사·숫자가 확실하지 않으면 "(확인 필요)".

## 색
- 바탕은 `doc-bg`, 문서 종이는 `doc-paper`, 한 단 낮은 면(요약 상자·표 머리)은 `doc-soft`, 선은 `doc-line` 1px.
- 글자: 제목·강조 `doc-ink`, 본문 `doc-text`, 보조(메타·섹션 이름·근거) `doc-muted`.
- 강조색은 `doc-accent`(원본 `primary-600` #145CE6) **하나**. 문서 구분 표시, 결정 점, 옛 비교 틀(`vd-flow`) 화살표, 링크, 흐름 그림의 바뀐 단계(옅은 면 `doc-accent-soft`)에만 쓴다. 그 밖의 면을 파랗게 칠하지 않는다. 흐름 그림 화살표는 흐린 회색, 위험한 흐름만 `status-risk-fg`.
- 상태는 칩으로만 표시한다: 결정 `status-done-*`, 보류 `status-hold-*`, 확인 필요 `status-check-*`, 미결 `status-open-*`, 리스크 `status-risk-*`. 칩 글자색은 원본 단계보다 진하게 맞춰 바탕 위 4.5:1 을 넘긴다(결정·보류).
- 원본 팔레트(`gray`·`primary`·`red`·`yellow`·`green`·`teal`·`purple`)는 그대로 들어 있다. 새 색을 만들지 말고 이 단계에서 고른다.

## 글꼴과 크기
Pretendard 하나(400·500·600·700). 원본 타이포 스케일을 쓰되, 문서는 한 단계 작게 읽힌다.

| 자리 | 스타일 | 크기 |
|---|---|---|
| 문서 제목 | `heading-l` | 24/34, 700 |
| 섹션 이름 | `doc-ink`, 항목 수는 `doc-accent` | 16/24, 700 |
| 안건 제목 | `heading-xs` | 16/22, 700 |
| 본문(개조식 줄) | `body-s-400` | 15/24 |
| 강조 본문(요약·결정) | `body-s-500`, 결정은 600 | 15/24 |
| 메타·근거·표 머리 | `body-xs-400` | 13/20 |
| 상태 칩 | `button-xs` 600 | 12/16 |

## 간격과 모서리
- 문서 폭 880px, 종이 안쪽 위아래 `space-32`, 좌우 `space-40`(좁은 화면은 18px).
- 섹션 사이 `space-24`, 안건 사이 `space-20`, 목록 줄 사이 4px.
- 종이 모서리 `radius-m`(12), 요약 상자·표 `radius-xs`(8), 칩 `radius-full`.
- 그림자는 쓰지 않는다. 경계는 `doc-line` 1px 로만.

## 부품
`doc_ds.css` 의 클래스(`vd-` 접두사)로 마크업한다. 각 부품 카드에 쓰는 법이 있다.
- 문서 머리(`DocHeader`, 로고 자리 · 참석 이름 칩), 요약 상자(`SummaryBox`), 섹션 제목(`SectionTitle`, 항목 수), 안건 카드(`AgendaItem`), 펼치기(`Disclosure`), 상태 칩(`StatusChip`), 표(`DataTable`, 내 할 일 먼저), 결정 목록(`DecisionList`), 흐름 그림(`Steps`, 필요할 때만).
- 회의록 양식 A~D 는 이 부품을 다르게 배치한 것이다: A 안건형, B 결론 먼저, C 배경·문제·해결 방안·이슈업(`vd-flow`), D 표와 세 칸(`vd-cols` + `vd-box`).

## 부품 쓰는 법
### DocHeader
문서 맨 위: 구분 표시(양식 이름), 제목, 메타(일시·길이·성격·참석·목적).

- 마크업: `.vd-eyebrow`(로고를 넣으면 맨 앞 `span.vd-brand` 안에 `svg.vd-logo`, 굵은 부분 `b` 는 `doc-accent`) → `.vd-head` 안에 `h1.vd-title` 과 `dl.vd-meta`.
- 로고(선택): `tools/va/logo.svg` 에 자기 SVG 를 두면 들어간다(없으면 뺀다). 칠할 면은 `.b`(primary-600), 글자는 `.w`(doc-accent 라 어두운 화면에서 밝아짐), 구멍 뒤 흰 판이 필요하면 `.bg` 를 붙인다. 높이 20px.
- 메타 한 칸은 `div > dt + dd`, 일시 · 길이 · 성격은 한 줄에 붙여서. 긴 값(참석·목적)은 `div.wide` 로 한 줄 전체.
- 참석은 이름 칩(`.vd-people > .vd-person`)만 보이고 역할은 `details.vd-roles`(역할 보기) 안에.
- 제목은 회의 이름을 명사형으로(25자 안팎). 날짜는 제목에 넣지 않고 메타로.

### SummaryBox
문서에서 가장 먼저 읽히는 결론 상자. 3줄 이내, 개조식.

- `.vd-summary`(바탕 `doc-soft`, 글자 `doc-ink` 500) 안에 `ul.vd-list`.
- 한 문서에 하나. 결론이 없으면 "결론 없음, 다음 회의에서 결정" 처럼 쓴다.

### SectionTitle
섹션(장) 이름: 20px 굵은 진한 글자와 아래 진한 2px 선, 항목 수(`span.n`, doc-accent 18px), 덧붙임(`span.sub`, 흐리게).
제목 단계: 문서 제목 24 > 장 20 > 소제목 · 카드 제목 16 > 본문 15. 테두리 상자(`vd-box`) 안 제목은 선 없이 16px.

- `section.vd-section > h2.vd-section-title`. 섹션 사이는 `space-24`.
- 목록 섹션은 항목 수를 붙인다(예: 할 일 9 · 내 할 일 3). 요약 · 배경에는 안 붙인다.
- 이름은 짧은 명사: 배경, 안건별 논의, 결정 사항, 액션 아이템, 이슈업, 다음 단계.

### AgendaItem
안건 하나: 테두리 카드에 번호 + 제목 + 상태 칩, 칸 이름(현황·문제·논점·방향)과 개조식 줄, 맨 아래 결론 상자.

- `.vd-item.is-card > h3.vd-item-title`(`span.vd-num` 번호 + 제목 + `StatusChip`), `.vd-rows` 안에 `.k`(칸 이름) / `.v`(내용) 쌍.
- 칸과 칸 사이는 가는 선으로 나눈다. 칸 이름은 진하게(흐리면 어디서 칸이 바뀌는지 안 보임).
- 결론은 `.vd-callout`(연한 강조색 바탕, `span.k` 결론 + `p`). 비어 있는 칸은 빼고, 결론은 늘 둔다.
- 좁은 화면에서는 칸 이름이 내용 위로 올라가고 결론 상자도 두 줄로.

### Disclosure
접어 두는 내용(배경 · 안건 상세)을 여는 막대와 작은 펼치기(역할 보기).

- 큰 펼치기: `details.vd-details > summary` 안에 `span.t`(이름 + `span.hint` 개수) 와 `span.vd-toggle`(`span.closed` 펼치기 / `span.opened` 접기, 꺾쇠는 CSS). 내용은 `div.vd-details-body`.
- 줄 전체가 누르는 곳이고, 테두리 · 연한 바탕 · 강조색 알약으로 '눌러서 연다' 가 바로 보이게 한다. 열리면 바탕이 종이색으로, 꺾쇠가 위로.
- 펼친 안에서 묶음 이름은 `h3.vd-sub-title`(16px 진하게, 왼쪽 강조 막대), 안건은 `AgendaItem` 카드.
- 소제목 여백: 섹션 · 펼치기 바로 아래 소제목은 위 24 · 아래 8(아래는 위의 1/3 이하, 섹션 첫 자식은 섹션 사이 24 가 위 여백). 감싼 `div` 안 소제목(회의록 배경 · 안건 상세)은 위 20 · 아래 8.
- 작은 펼치기: `details.vd-roles > summary`(강조색 12px + 꺾쇠). 머리의 참석 역할처럼 짧은 보조 정보에.
- 기본 브라우저 삼각형은 숨긴다(`list-style: none`, `::-webkit-details-marker`).

### StatusChip
안건·이슈의 상태를 한 단어로 보여 주는 알약 모양 칩.

- `span.vd-chip.is-done|is-hold|is-check|is-open|is-risk` → 결정 · 보류 · 확인 필요 · 미결 · 리스크.
- 색만으로 구분하지 않도록 칩 안에 항상 글자를 쓴다. 한 줄에 칩 하나.

### DataTable
액션 아이템·이슈업처럼 열이 정해진 목록.

- `.vd-table-wrap` > `table.vd-table`. 짧은 열(담당·기한)은 `td.nowrap`, 칸마다 `data-label`(머리글 이름).
- 폰 폭(640px 이하)에서는 줄마다 카드: 첫 칸이 본문, `td.nowrap` 은 아래에 "담당 나 · 기한 미정" 처럼 이어 붙는다.
- 보조 줄(완료 기준 등)은 칸 안 `span.sub`.
- `td.nowrap` 은 칩 · 담당 · 기한 · 숫자 같은 짧은 값만(한글 24자 이하). 긴 글은 한 행에 한 칸만 둔다: 둘째 긴 글(확인 방법 · 근거 · 이유)은 첫 칸 아래 `span.sub` 줄("확인: …"), 옆에 둘 짧은 값도 없으면 표 대신 결정 목록(`vd-decisions`), 긴 글이 셋 이상이면 번호 카드(`vd-item`). 2열 비교 표(지금 · 바뀐 뒤)는 예외(2026-11-09, 열을 넓혀도 좁은 칸이 깨져 보여 구조로 푼다).
- 액션: 할 일 · 담당 · 기한. 이슈: 구분(칩) · 내용 · 누가 → 누구에게.
- 내 할 일(담당에 '나')은 맨 위로 올리고 `tr.is-mine`(왼쪽 강조 막대, 담당 칸 `td.owner` 강조색). 빈 담당 · 기한은 `span.muted` 로 흐린 '미정'.
- 표가 이어지면 표 사이 소제목 `h3.vd-sub-title`, 공통 설명은 그 안 `span.sub`(앞 표와 `space-32` 띄운다, 위 44 · 아래 8).

### CodeBlock
복사할 명령 · 값 · 주소. 표 사이 소제목.

- 코드 블록 `pre.vd-code`: 복사할 명령 · 값은 번호 · 불릿 줄 안 inline code 대신 그 항목 아래 이 블록에(줄째 복사하면 번호까지 같이 복사된다).
- 줄바꿈은 `white-space: pre-wrap`(폰 폭에서 문서 전체가 가로로 넘치지 않게). 한 블록에 복사할 것 하나.
- 표가 이어지면 표 사이 소제목 `h3.vd-sub-title`, 공통 설명은 그 안 `span.sub`.

### DecisionList
정한 것 목록: 결정 문장(굵게)과 근거 한 줄.

- `ul.vd-decisions > li` 안에 `span.what` 과 `span.why`. 앞의 점은 `doc-accent`.
- 보조 줄이 둘 이상이면 `span.why` 를 쌓지 않고 `div.why > ul.vd-list`(줄마다 사실 하나). 안쪽 점은 `doc-muted` 4px, 들여쓰기 12(결정 글자 시작에 점을 맞춤).
- 결정은 주어와 내용이 분명한 한 줄. 할 일과 섞지 않는다.

### Steps
흐름 그림: 단계 상자를 위에서 아래로 잇고, 화살표 옆에 무엇이 넘어가는지 적는다. 흐름 그림은 손으로 그린 SVG 대신 이 부품을 먼저 쓴다(11-14 사용자: 글자 11~12px 로 작고, 화살표가 투박하고, 좌우 배치라 폰에서 좁았음).

넣을 때
- 단계 3개 이상이고 순서 · 갈래 · 시스템 사이 이동이 요점일 때, 또는 지금 · 바꾼 뒤 구조 비교. 표 · 목록으로 충분하면 넣지 않는다.
- 문서당 1~2개, 흐름 하나에 8단계 이하(넘으면 나눈다). 갈래 묶음도 한 단계로 센다.
- 그림 하나에 주장 하나: `figcaption` 첫 줄에 그림이 보여 주는 것을 한 줄로.

정확성
- 상자 이름은 실제 시스템 · 서버 · 화면 이름 그대로. 없는 단계를 지어내지 않는다. "원문 그대로 나감" 같은 성질은 상자가 아니라 화살표 라벨에 쓴다.
- 줄였으면(여러 서버를 한 상자로, 갈래 일부 생략) `figcaption` 안 둘째 줄 `span` 에 "단순화: …" 와 짧은 출처 이름(근거 번호 C1 같은 것은 쓰지 않음).
- 그림 속 말은 본문과 같은 사실만. 본문에 없는 숫자 · 이름을 그림에만 쓰지 않는다.
- 비교는 달라지는 곳이 보이게 그린다: 바뀐 단계만 `is-new`, 위험한 흐름만 `is-risk`. 두 칸에 같은 상자만 늘어놓으면 비교가 아니다.

마크업
- `figure.vd-figure` 안에 `ol.vd-steps` 와 `figcaption`. 단계 `li` 안에 상자 `div.vd-step`(`b.t` 제목 15px 굵게, `span.d` 보조 13px 흐리게)과 다음 단계로 가는 화살표 `div.vd-step-to`(무엇이 넘어가는지 13px, 마지막 단계에는 없음, 라벨 없이 화살표만이면 빈 `div`).
- 색은 뜻이 있을 때만: 위험 단계 `.vd-step.is-risk`, 바뀐 단계 `.vd-step.is-new`(강조 옅은 면), 위험한 흐름 `.vd-step-to.is-risk`. 나머지는 회색.
- 갈래(한 단계에서 여러 곳으로, 여러 곳에서 하나로): 단계 `li` 안에 `ul.vd-step-branch > li.vd-step`. PC 2열, 폰 1열.
- 지금 · 바꾼 뒤 비교: `div.vd-steps-compare` 안에 칸 둘(`div` 안에 `h3.vd-sub-title` 과 `ol.vd-steps`). PC 두 열, 폰 위아래.
- 방향은 위에서 아래가 기본. 단계 4개 이하이고 라벨이 짧으면(한글 6자 안팎) `ol.vd-steps.is-row` 로 가로, 640px 아래는 저절로 세로.
- 화살표는 CSS 선이라 화면 읽기 프로그램에 읽히지 않고 라벨 글만 읽힌다. 순서는 `ol` 이 알려 준다.

```html
<figure class="vd-figure"><ol class="vd-steps">
<li><div class="vd-step"><b class="t">폰 녹음</b><span class="d">녹음 앱 · 통화 녹음</span></div><div class="vd-step-to">녹음 파일</div></li>
<li><div class="vd-step is-new"><b class="t">맥 받아쓰기</b><span class="d">바뀐 단계</span></div><div class="vd-step-to is-risk">위험한 흐름 라벨</div></li>
<li><ul class="vd-step-branch"><li class="vd-step"><b class="t">회의록</b></li><li class="vd-step"><b class="t">할 일</b></li></ul></li>
</ol><figcaption>그림이 보여 주는 것 한 줄<span>단순화: 뺀 것 (11-23 서버 목록)</span></figcaption></figure>
```
