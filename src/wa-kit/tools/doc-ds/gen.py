"""보이스 아카이브 문서 DS: 작성자가 쓰던 디자인 토큰 → 디자인 시스템 파일 + 문서용 CSS + 안내 MD.

  python3 gen.py <폴더> <tools/va/doc_ds.css> [<스킬 폴더>]
  원본은 이 파일 하나다. 만드는 것: <폴더>/project/…(부품 카드 · 미리 보기 파일), tools/va/doc_ds.css, tools/va/doc_ds_guide.md(문서 DS 안내),
  tools/va/minutes_template.md(회의록 틀). 스킬 폴더를 주면 그 아래 references/ 에 같은 사본을 둔다(doc-ds 스킬)."""
import json, sys, datetime, pathlib

OUT = pathlib.Path(sys.argv[1])          # <dir> (그 아래 project/)
REPO_CSS = pathlib.Path(sys.argv[2])     # 정리 작업이 쓰는 문서 CSS 경로
P = OUT / 'project'
DS_VERSION = '4'                          # 판 번호. doc_ds.css 첫 줄과 페이지 표식(<meta name="doc-ds">)에 들어간다
NOW = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

# ── 원본 토큰 (작성자가 쓰던 디자인 시스템의 tokens.css, 그대로) ──
RAW = {
    'white': '#ffffff', 'black': '#000000',
    'gray-900': '#292929', 'gray-800': '#353a3f', 'gray-700': '#575e64', 'gray-600': '#6e757c', 'gray-500': '#8c939a',
    'gray-400': '#acb3ba', 'gray-300': '#cfd4d9', 'gray-200': '#dee2e6', 'gray-100': '#ecf0f4', 'gray-50': '#f4f6fa', 'gray-025': '#f7fbff',
    'primary-900': '#0a2f75', 'primary-800': '#0d3e9b', 'primary-700': '#114dc0', 'primary-600': '#145ce6', 'primary-500': '#3574ed',
    'primary-400': '#5b8ef1', 'primary-300': '#80a8f4', 'primary-200': '#b2caf8', 'primary-100': '#cfdefb', 'primary-50': '#e9f1ff',
    'red-900': '#9b0d0d', 'red-800': '#c01111', 'red-700': '#e61414', 'red-600': '#ed3535', 'red-500': '#f15b5b',
    'red-400': '#f48080', 'red-300': '#f7a6a6', 'red-200': '#ffcfcf', 'red-100': '#fdecec',
    'yellow-600': '#eeab00', 'yellow-500': '#ffcc00', 'yellow-400': '#ffd633', 'yellow-300': '#ffe066', 'yellow-200': '#fff0b3', 'yellow-100': '#fff7d9',
    'green-600': '#009645', 'green-500': '#0cb459', 'green-400': '#31d17b', 'green-300': '#71e6a7', 'green-200': '#b1f2cf', 'green-100': '#e4fbea',
    'teal-600': '#0f88c8', 'teal-500': '#00afe5', 'teal-400': '#29d1ff', 'teal-300': '#7fe3ff', 'teal-200': '#a9edff', 'teal-100': '#e4f9ff',
    'purple-600': '#6b3cc9', 'purple-500': '#8556e3', 'purple-400': '#a17df5', 'purple-300': '#bd9ff5', 'purple-200': '#d4c4f5', 'purple-100': '#f5ebff',
}
RAW_USE = {
    'gray': '회색 단계(원본). 글자는 900·800·700·600, 면은 50·100, 구분선은 200.',
    'primary': '파랑 단계(원본). 강조·링크는 600·700, 옅은 면은 50·100.',
    'red': '빨강 단계(원본). 위험·리스크 표시에만.', 'yellow': '노랑 단계(원본). 보류·주의 면에만.',
    'green': '초록 단계(원본). 결정·완료 면에만.', 'teal': '청록 단계(원본). 정보 보조색.', 'purple': '보라 단계(원본). 미결 표시에만.',
    'white': '흰색(원본). 문서 종이 면.', 'black': '검정(원본).',
}

# ── 문서용 의미 토큰 (이 DS 가 더함: 원본 는 밝은 화면 한 벌뿐이라 어두운 값과 상태 칩 글자색을 정함) ──
SEM = [
    ('doc-bg', '{gray-100}', '#111418', '문서 바깥 바탕(종이 뒤). 원본 gray-100.'),
    ('doc-paper', '{white}', '#1a1e24', '문서 종이 면. 표·요약 상자 바탕은 doc-soft.'),
    ('doc-soft', '{gray-50}', '#222831', '요약 상자·표 머리처럼 한 단 낮은 면.'),
    ('doc-line', '{gray-200}', '#2e353e', '구분선·표 테두리(1px).'),
    ('doc-ink', '{gray-900}', '#eceff3', '제목·강조 글자. doc-paper 위 대비 14:1 이상.'),
    ('doc-text', '{gray-800}', '#d5dae0', '본문 글자. doc-paper 위 대비 11:1 이상.'),
    ('doc-muted', '{gray-600}', '#9ba4ae', '보조 글자(메타·섹션 이름·근거). 흰 종이 위 4.6:1, 어두운 종이 위 6.9:1.'),
    ('doc-accent', '{primary-600}', '#86acf6', '강조(문서 구분 표시, 링크, 결론 화살표). 흰 종이 위 5.1:1.'),
    ('doc-accent-soft', '{primary-50}', '#1d2b45', '강조 옅은 면(확인 필요 칩 바탕).'),
    ('status-done-fg', '#00733a', '#62d396', '"결정" 칩 글자. 원본 green-600(3.9:1)보다 진하게 맞춤(green-100 위 5.4:1).'),
    ('status-done-bg', '{green-100}', '#15301f', '"결정" 칩 바탕.'),
    ('status-hold-fg', '#805a00', '#f1c24f', '"보류" 칩 글자. 원본 yellow-600 은 글자로 쓰기에 옅어 진하게 맞춤(yellow-100 위 5.8:1).'),
    ('status-hold-bg', '{yellow-100}', '#322810', '"보류" 칩 바탕.'),
    ('status-check-fg', '{primary-700}', '#94b5f8', '"확인 필요" 칩 글자(primary-50 위 6.4:1).'),
    ('status-check-bg', '{primary-50}', '#1d2b45', '"확인 필요" 칩 바탕.'),
    ('status-open-fg', '{purple-600}', '#c6aaf8', '"미결" 칩 글자(purple-100 위 5.9:1).'),
    ('status-open-bg', '{purple-100}', '#2a2142', '"미결" 칩 바탕.'),
    ('status-risk-fg', '{red-800}', '#f4a0a0', '"리스크" 칩 글자(red-100 위 5.6:1).'),
    ('status-risk-bg', '{red-100}', '#3a1d1e', '"리스크" 칩 바탕.'),
]

colors = []
for k, v in RAW.items():
    stem = k.split('-')[0]
    colors.append({'name': k, 'value': v, 'usage': RAW_USE.get(stem, '')})
for n, light, dark, use in SEM:
    colors.append({'name': n, 'value': {'light': light, 'dark': dark}, 'usage': use})

def style(name, size, lh, w, use):
    return {'name': name, 'fontSize': f'{size}px', 'lineHeight': f'{lh}px', 'fontWeight': w, 'usage': use}

TYPE = {
    'fonts': [{'family': 'Pretendard', 'file': f'fonts/Pretendard-{n}.subset.woff2', 'weight': w, 'style': 'normal'}
              for n, w in [('Regular', '400'), ('Medium', '500'), ('SemiBold', '600'), ('Bold', '700')]],
    'families': {'sans': 'Pretendard, "Apple SD Gothic Neo", "Malgun Gothic", system-ui, sans-serif'},
    'groups': [
        {'name': 'Display', 'family': 'sans', 'styles': [
            style('display-l', 56, 68, 700, '원본. 문서에는 쓰지 않음.'), style('display-m', 40, 52, 700, '원본. 표지 이름에만.')]},
        {'name': 'Heading', 'family': 'sans', 'styles': [
            style('heading-xxl', 32, 44, 700, '원본. 문서에는 쓰지 않음.'), style('heading-xl', 28, 40, 700, '원본. 긴 보고서 표지 제목.'),
            style('heading-l', 24, 34, 700, '문서 제목(회의 이름).'), style('heading-m', 20, 28, 700, '원본. 큰 묶음 제목이 필요할 때.'),
            style('heading-s', 18, 26, 700, '원본. 카드형 문서의 카드 제목.'), style('heading-xs', 16, 22, 700, '안건 제목.'),
            style('heading-xxs', 14, 20, 700, '섹션 이름(doc-muted, 글자 사이 0.02em).')]},
        {'name': 'Body', 'family': 'sans', 'styles': [
            style('body-m-400', 17, 28, 400, '원본 기본 본문. 문서에서는 한 단계 작은 body-s-400 을 본문으로.'),
            style('body-s-400', 15, 24, 400, '문서 본문(개조식 줄).'), style('body-s-500', 15, 24, 500, '요약 상자·결정 문장처럼 강조할 본문.'),
            style('body-xs-400', 13, 20, 400, '메타·근거·표 머리·보조 설명.'), style('body-xs-500', 13, 20, 500, '안건 칸 이름(현황·문제·논점).'),
            style('body-xxs-400', 11, 18, 400, '각주·출처.')]},
        {'name': 'Label', 'family': 'sans', 'styles': [
            style('button-s', 13, 16, 500, '원본 버튼 글자. 문서에서는 링크 버튼.'), style('button-xs', 12, 14, 500, '상태 칩 글자(600 굵기로).')]},
    ],
}

SPACING = [('space-4', 4, '칩 안 위아래·작은 간격.'), ('space-8', 8, '목록 줄 사이, 칩 좌우.'), ('space-12', 12, '표 칸 안쪽 좌우, 안건 칸 사이.'),
           ('space-16', 16, '요약 상자 안쪽, 상자 사이.'), ('space-20', 20, '안건 사이.'), ('space-24', 24, '섹션 사이.'),
           ('space-32', 32, '문서 종이 안쪽 위아래.'), ('space-40', 40, '문서 종이 안쪽 좌우(넓은 화면).')]
RADIUS = [('radius-xxs', 6, '원본. 작은 표시.'), ('radius-xs', 8, '원본. 요약 상자·표 테두리.'), ('radius-s', 10, '원본.'),
          ('radius-m', 12, '원본. 문서 종이 모서리.'), ('radius-l', 16, '원본.'), ('radius-xl', 20, '원본.'), ('radius-xxl', 24, '원본.'),
          ('radius-full', 999, '상태 칩(알약 모양).')]

tokens = {
    'name': '보이스 아카이브 문서 DS', 'version': 1,
    'meta': {'source': 'local', 'note': '작성자가 쓰던 디자인 토큰을 옮겨 왔다',
             'paths': {'fonts': ['Pretendard subset (cdn.jsdelivr.net/npm/pretendard@1.3.9)']},
             'synced': datetime.date.today().isoformat()},
    'color': {'themes': [{'id': 'light', 'name': '밝게'}, {'id': 'dark', 'name': '어둡게'}], 'tokens': colors},
    'type': TYPE,
    'spacing': {'tokens': [{'name': n, 'value': f'{v}px', 'usage': u} for n, v, u in SPACING]},
    'radius': {'tokens': [{'name': n, 'value': f'{v}px', 'usage': u} for n, v, u in RADIUS]},
}

# ── 문서 부품 CSS (DS 의 tokens.css 변수 이름 그대로 → 문서 HTML 에도 같은 CSS) ──
BUNDLE_CSS = """/* 보이스 아카이브 문서 DS: 문서 부품. tokens.css 의 변수(--doc-*, --status-*, --space-*, --radius-*, --font-sans)만 쓴다 */
.vd-page { background: var(--doc-bg); color: var(--doc-text); font-family: var(--font-sans); font-size: 15px; line-height: 24px; }
/* 한글은 낱말(띄어쓰기) 단위로 꺾고, 한 줄보다 긴 영문 · 경로만 글자 단위로 꺾는다. 문서 전체에 물려준다(11-14: 흐름 그림 갈래 상자에서 「스노우플레/이크」).
   anywhere 가 아니라 break-word 인 까닭: 표 칸 최소 폭을 줄여 버려 표 안 한글이 다시 음절로 꺾임(기획 공유 회의록 폰 390: 꺾인 낱말 94 → anywhere 80 · break-word 8) */
.vd-page { word-break: keep-all; overflow-wrap: break-word; }
.vd-doc { max-width: 880px; margin: 0 auto; background: var(--doc-paper); border: 1px solid var(--doc-line); border-radius: var(--radius-m);
  padding: var(--space-32) clamp(18px, 4vw, var(--space-40)); display: grid; gap: var(--space-24); }
.vd-eyebrow { display: flex; flex-wrap: wrap; gap: var(--space-8); align-items: center; font-size: 13px; line-height: 20px; color: var(--doc-muted); }
.vd-eyebrow b { color: var(--doc-accent); font-weight: 600; }
.vd-brand { display: inline-flex; align-items: center; padding-right: var(--space-12); margin-right: 4px; border-right: 1px solid var(--doc-line); }
.vd-logo { display: block; height: 20px; width: auto; }
.vd-logo .b { fill: var(--primary-600); } .vd-logo .w { fill: var(--doc-accent); } .vd-logo .bg { fill: #ffffff; }
.vd-head { display: grid; gap: var(--space-12); }
.vd-title { margin: 0; color: var(--doc-ink); font-size: 24px; line-height: 34px; font-weight: 700; text-wrap: balance; letter-spacing: -0.01em; }
.vd-meta { margin: 0; display: flex; flex-wrap: wrap; gap: 6px 24px; font-size: 13px; line-height: 20px; }
.vd-meta > div { display: flex; gap: var(--space-8); min-width: 0; }
.vd-meta dt { color: var(--doc-muted); flex: none; } .vd-meta dd { margin: 0; color: var(--doc-text); min-width: 0; }
.vd-meta .wide { flex-basis: 100%; }
.vd-people { display: flex; flex-wrap: wrap; gap: 4px 6px; }
.vd-person { display: inline-flex; align-items: center; padding: 0 8px; border: 1px solid var(--doc-line); border-radius: var(--radius-full);
  background: var(--doc-soft); color: var(--doc-text); font-size: 12px; line-height: 20px; white-space: nowrap; }
.vd-roles { margin-top: 4px; }
.vd-roles .vd-list { margin-top: 4px; } .vd-roles b { color: var(--doc-ink); font-weight: 600; }
.vd-section { display: grid; gap: var(--space-12); min-width: 0; }
/* 장 제목: 20px + 아래 진한 2px 선. 장 제목이 작으면 장끼리 잘 구분되지 않는다(소제목을 16px 로 올리며 장 제목 16px 와 같아졌음).
   단계: 문서 제목 24 > 장 20 > 소제목 16(강조 막대) · 카드 제목 16(테두리 상자) > 본문 15 */
.vd-section-title { margin: 0; padding-bottom: var(--space-8); border-bottom: 2px solid var(--doc-ink); color: var(--doc-ink);
  font-size: 20px; line-height: 28px; font-weight: 700; letter-spacing: -0.01em; display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; }
.vd-section-title .n { color: var(--doc-accent); font-size: 18px; font-variant-numeric: tabular-nums; }
.vd-section-title .sub { color: var(--doc-muted); font-size: 13px; font-weight: 500; letter-spacing: 0; }
.vd-list { margin: 0; padding-left: 1.15em; display: grid; gap: 4px; }
.vd-list li::marker { color: var(--doc-muted); }
.vd-list .vd-list { margin-top: 4px; }
.vd-summary { background: var(--doc-soft); border-radius: var(--radius-xs); padding: var(--space-16) 18px; color: var(--doc-ink); font-weight: 500; }
.vd-summary .vd-list { gap: 6px; }
.vd-agenda { display: grid; gap: var(--space-16); }
.vd-item { display: grid; gap: var(--space-8); min-width: 0; }
.vd-item.is-card { gap: var(--space-12); padding: var(--space-16) 18px; border: 1px solid var(--doc-line); border-radius: var(--radius-s); background: var(--doc-paper); }
.vd-item-title { margin: 0; display: flex; flex-wrap: wrap; gap: var(--space-8); align-items: center; color: var(--doc-ink); font-size: 16px; line-height: 22px; font-weight: 700; }
.vd-num { flex: none; box-sizing: border-box; display: inline-grid; place-items: center; min-width: 22px; height: 22px; padding: 0 6px; border-radius: var(--radius-full);
  background: var(--doc-accent); color: var(--doc-paper); font-size: 12px; line-height: 1; font-weight: 700; font-variant-numeric: tabular-nums; }
/* 칸 이름(현황 · 문제 · 논점 · 방향) + 내용. 칸 사이 가는 선으로 덩어리를 나눈다(11-06: 펼친 안건이 한 덩어리 줄글로 보였음) */
.vd-rows { display: grid; grid-template-columns: 68px 1fr; }
.vd-rows > .k, .vd-rows > .v { padding: 10px 0; min-width: 0; }
.vd-rows > .k:first-child, .vd-rows > .k:first-child + .v { padding-top: 0; }
.vd-rows > .k:not(:first-child), .vd-rows > .k:not(:first-child) + .v { border-top: 1px solid var(--doc-line); }
.vd-rows > .k { color: var(--doc-ink); font-size: 13px; line-height: 22px; font-weight: 700; }
.vd-rows > .v { font-size: 14px; line-height: 22px; }
.vd-rows > .k { padding-right: var(--space-12); }
.vd-callout { display: flex; gap: var(--space-12); align-items: baseline; padding: var(--space-12) 14px; border-radius: var(--radius-xs);
  background: var(--doc-accent-soft); color: var(--doc-ink); }
.vd-callout > .k { flex: none; width: 44px; color: var(--doc-accent); font-size: 13px; line-height: 22px; font-weight: 700; }
.vd-callout > p { margin: 0; min-width: 0; font-weight: 600; }
.vd-chip { display: inline-flex; align-items: center; padding: 2px 9px; border-radius: var(--radius-full); font-size: 12px; line-height: 16px; font-weight: 600; white-space: nowrap; }
.vd-chip.is-done { color: var(--status-done-fg); background: var(--status-done-bg); }
.vd-chip.is-hold { color: var(--status-hold-fg); background: var(--status-hold-bg); }
.vd-chip.is-check { color: var(--status-check-fg); background: var(--status-check-bg); }
.vd-chip.is-open { color: var(--status-open-fg); background: var(--status-open-bg); }
.vd-chip.is-risk { color: var(--status-risk-fg); background: var(--status-risk-bg); }
.vd-table-wrap { overflow-x: auto; border: 1px solid var(--doc-line); border-radius: var(--radius-xs); }
.vd-table { width: 100%; border-collapse: collapse; font-size: 14px; line-height: 22px; }
.vd-table th { text-align: left; padding: var(--space-8) var(--space-12); background: var(--doc-soft); color: color-mix(in srgb, var(--doc-muted) 70%, var(--doc-ink));
  font-size: 13px; line-height: 20px; font-weight: 500; white-space: nowrap; }
.vd-table td { padding: 9px var(--space-12); border-top: 1px solid var(--doc-line); vertical-align: top; color: var(--doc-text); }
.vd-table td.nowrap { white-space: nowrap; font-variant-numeric: tabular-nums; }
.vd-table .sub { display: block; font-size: 13px; line-height: 20px; color: var(--doc-muted); }
.vd-table .muted { color: var(--doc-muted); }
.vd-table tr.is-mine > td:first-child { box-shadow: inset 3px 0 0 var(--doc-accent); }
.vd-table tr.is-mine .owner { color: var(--doc-accent); font-weight: 600; }
.vd-decisions { margin: 0; padding: 0; list-style: none; display: grid; gap: var(--space-12); }
.vd-decisions li { display: grid; gap: 2px; padding-left: var(--space-16); position: relative; }
.vd-decisions li::before { content: ""; position: absolute; left: 0; top: 9px; width: 6px; height: 6px; border-radius: 50%; background: var(--doc-accent); }
.vd-decisions .what { color: var(--doc-ink); font-weight: 600; }
.vd-decisions .why { color: var(--doc-muted); font-size: 13px; line-height: 20px; }
/* 보조 줄이 둘 이상(div.why > ul.vd-list): 위 결정의 강조색 점 · 들여쓰기(목록 15 + 16)를 물려받지 않게 흐린 작은 점 · 얕은 들여쓰기 12 (11-14) */
.vd-decisions .why .vd-list { padding-left: 0; list-style: none; }
.vd-decisions .why li { display: block; padding-left: var(--space-12); }
.vd-decisions .why li::before { top: 8px; width: 4px; height: 4px; background: var(--doc-muted); }
.vd-cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: var(--space-16); }
.vd-box { border: 1px solid var(--doc-line); border-radius: var(--radius-xs); padding: 14px var(--space-16); display: grid; gap: var(--space-8); align-content: start; min-width: 0; }
.vd-box > .vd-section-title { border: 0; padding: 0; font-size: 16px; line-height: 24px; }   /* 테두리 상자 안 제목은 카드 제목 크기 */
.vd-box > .vd-section-title .n { font-size: 15px; }
.vd-flow { display: grid; grid-template-columns: 1fr auto 1fr; gap: 14px; align-items: stretch; }
.vd-flow > .arrow { align-self: center; color: var(--doc-accent); font-size: 20px; font-weight: 700; }
/* 흐름 그림(Steps, 11-14 사용자: 손으로 그린 SVG 는 글자 11~12px · 투박한 화살표 · 좌우 배치라 폰에서 좁았음).
   HTML 이라 글자가 본문 크기를 따르고 폭에 맞게 꺾이며 다크 토큰이 그대로 먹는다. 옛 .vd-flow(지금 → 바꾼 뒤 두 상자)는 그대로 둔다 */
.vd-figure { margin: 0; display: grid; gap: var(--space-12); min-width: 0; }
.vd-figure > figcaption { color: var(--doc-muted); font-size: 13px; line-height: 20px; }
.vd-figure > figcaption > span { display: block; }
.vd-steps { margin: 0; padding: 0; list-style: none; display: grid; max-width: 560px; min-width: 0; }
.vd-steps > li { display: grid; min-width: 0; }
/* 상자는 폭이 좁아(갈래 2열 200px 안팎) 한 줄보다 긴 영문 · 경로도 상자 안에서 꺾는다(anywhere). keep-all 은 .vd-page 밖에 옮겨 붙여도 지키게 다시 적음 */
.vd-step { box-sizing: border-box; min-width: 0; padding: 10px 14px; border: 1px solid var(--doc-line); border-radius: var(--radius-xs); background: var(--doc-paper);
  word-break: keep-all; overflow-wrap: anywhere; }
.vd-step .t { display: block; color: var(--doc-ink); font-size: 15px; line-height: 22px; font-weight: 700; }
.vd-step .d { display: block; color: var(--doc-muted); font-size: 13px; line-height: 20px; }
.vd-step.is-risk { background: var(--status-risk-bg); border-color: color-mix(in srgb, var(--status-risk-fg) 45%, transparent); }
.vd-step.is-new { background: var(--doc-accent-soft); border-color: color-mix(in srgb, var(--doc-accent) 45%, transparent); }
.vd-step.is-risk .d, .vd-step.is-new .d { color: var(--doc-text); }
/* 화살표: 얇은 선 · 작은 꺾쇠 머리 · 흐린 색(위험한 흐름만 리스크 색), 옆에 무엇이 넘어가는지 13px. CSS 선이라 화면 읽기에 안 읽히고 라벨 글만 읽힌다 */
.vd-step-to { --to-line: color-mix(in srgb, var(--doc-muted) 55%, transparent); position: relative; box-sizing: border-box; min-height: 36px;
  padding: 8px 0 11px 40px; color: var(--doc-muted); font-size: 13px; line-height: 20px; }
.vd-step-to:empty { min-height: 30px; padding: 0; }
.vd-step-to::before { content: ""; position: absolute; left: 23px; top: 3px; bottom: 4px; border-left: 1.5px solid var(--to-line); }
.vd-step-to::after { content: ""; position: absolute; left: 20.5px; bottom: 5px; width: 5px; height: 5px; border-right: 1.5px solid var(--to-line); border-bottom: 1.5px solid var(--to-line); transform: rotate(45deg); }
.vd-step-to.is-risk { --to-line: var(--status-risk-fg); color: var(--status-risk-fg); font-weight: 600; }
/* 갈래: 한 단계에서 여러 곳으로(PC 2열, 폰 1열). 화살표가 묶음 전체로 들어가게 연한 면으로 감싼다 */
.vd-step-branch { margin: 0; padding: var(--space-8); list-style: none; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-8);
  border: 1px solid var(--doc-line); border-radius: var(--radius-s); background: var(--doc-soft); }
.vd-step-branch > .vd-step { padding: 8px 12px; }
.vd-step-branch > .vd-step .t { font-size: 14px; line-height: 20px; }
/* 지금 · 바꾼 뒤 비교: PC 두 열(사이 가는 선), 폰 위아래 */
.vd-steps-compare { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-24); }
.vd-steps-compare > * { min-width: 0; }
.vd-steps-compare > * + * { padding-left: var(--space-24); border-left: 1px solid var(--doc-line); }
.vd-steps-compare .vd-steps { max-width: none; }
.vd-foot { padding-top: var(--space-12); border-top: 1px solid var(--doc-line); color: var(--doc-muted); font-size: 12px; line-height: 18px; }
/* 펼치기: 줄 전체가 누르는 막대, 오른쪽에 '펼치기 / 접기' 알약과 꺾쇠(11-06: 13px 회색 글자라 있는 줄 몰랐음) */
.vd-details > summary { list-style: none; cursor: pointer; display: flex; align-items: center; justify-content: space-between; gap: var(--space-12);
  padding: 14px var(--space-16); border: 1px solid var(--doc-line); border-radius: var(--radius-s); background: var(--doc-soft);
  color: var(--doc-ink); font-size: 15px; line-height: 22px; font-weight: 700; transition: border-color .15s, background-color .15s; }
.vd-details > summary::-webkit-details-marker { display: none; }
.vd-details > summary:hover { border-color: var(--doc-accent); }
.vd-details > summary .t { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; min-width: 0; }
.vd-details > summary .hint { color: var(--doc-muted); font-size: 13px; font-weight: 500; }
.vd-details[open] > summary { background: var(--doc-paper); }
.vd-toggle { flex: none; display: inline-flex; align-items: center; gap: 8px; padding: 4px 12px; border-radius: var(--radius-full);
  background: var(--doc-accent-soft); color: var(--doc-accent); font-size: 13px; line-height: 20px; font-weight: 700; }
.vd-toggle::after { content: ""; width: 6px; height: 6px; border-right: 2px solid currentColor; border-bottom: 2px solid currentColor;
  transform: translateY(-2px) rotate(45deg); transition: transform .15s; }
details[open] > summary .vd-toggle::after { transform: translateY(2px) rotate(-135deg); }
details:not([open]) > summary .opened, details[open] > summary .closed { display: none; }
.vd-details-body { display: grid; gap: var(--space-20); padding-top: var(--space-20); }
/* 소제목: 16px + 왼쪽 강조 막대. 첫 줄 제목과 그 아래 소제목이 같은 크기로 보이지 않게
   (14px 700 이라 바로 아래 결정 목록 .what(15px 600)보다 작아 소제목으로 안 보였음) */
.vd-sub-title { margin: 0 0 var(--space-8); padding-left: 10px; border-left: 3px solid var(--doc-accent); color: var(--doc-ink); font-size: 16px; line-height: 24px; font-weight: 700; }
/* 섹션 · 펼치기 바로 아래 소제목: 위 24 · 아래 8(아래는 위의 1/3 이하). 감싼 grid 간격(섹션 12 · 펼치기 20)에 margin 을 더하고 뺀다.
   11-14 사용자: "소제목 아래 패딩이 위보다 커서 디자인 문제"(섹션 안 위 12 · 아래 20, 펼치기 안 위 20 · 아래 28 이었음) */
.vd-section > .vd-sub-title { margin: var(--space-12) 0 calc(-1 * var(--space-4)); }
.vd-details-body > .vd-sub-title { margin: var(--space-4) 0 calc(-1 * var(--space-12)); }
.vd-section > .vd-sub-title:first-child { margin-top: 0; }   /* 섹션 사이 space-24 가 이미 위 여백 */
/* 표 사이 소제목: 앞 표에 붙지 않게(위 여백을 위 규칙보다 뒤에서 덮는다), 소제목 옆 공통 설명(.sub) */
.vd-table-wrap + .vd-sub-title, .vd-table + .vd-sub-title { margin-top: var(--space-32); }
.vd-sub-title .sub { margin-left: var(--space-8); color: var(--doc-muted); font-size: 13px; font-weight: 500; }
/* 코드 블록: 복사할 명령 · 값(번호 · 불릿 줄 밖, 그 아래에 둔다) */
.vd-code { margin: var(--space-8) 0 0; padding: var(--space-12) var(--space-16); background: var(--doc-soft); border: 1px solid var(--doc-line); border-radius: var(--radius-xs); overflow-x: auto; color: var(--doc-ink); font: 13px/20px ui-monospace, SFMono-Regular, Menlo, monospace; white-space: pre-wrap; overflow-wrap: anywhere; tab-size: 2; }
/* 작은 펼치기(역할 보기): 강조색 글자 + 꺾쇠 */
.vd-roles > summary { list-style: none; display: inline-flex; align-items: center; gap: 6px; cursor: pointer; color: var(--doc-accent); font-size: 12px; line-height: 20px; font-weight: 600; }
.vd-roles > summary::-webkit-details-marker { display: none; }
.vd-roles > summary::after { content: ""; width: 5px; height: 5px; border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor;
  transform: translateY(-2px) rotate(45deg); transition: transform .15s; }
.vd-roles[open] > summary::after { transform: translateY(1px) rotate(-135deg); }
.vd-doc a { color: var(--doc-accent); }
.vd-doc :focus-visible { outline: 2px solid var(--doc-accent); outline-offset: 2px; border-radius: 4px; }
@media (max-width: 640px) {
  .vd-item.is-card { padding: 14px; }
  .vd-rows { grid-template-columns: 1fr; }
  .vd-rows > .k { padding: 10px 0 2px; line-height: 20px; }
  .vd-rows > .k + .v, .vd-rows > .k:not(:first-child) + .v { padding-top: 0; border-top: 0; }
  .vd-callout { flex-direction: column; gap: 2px; }
  .vd-details > summary { padding: 12px 14px; }
  .vd-flow { grid-template-columns: 1fr; } .vd-flow > .arrow { justify-self: center; transform: rotate(90deg); }
  .vd-step-branch { grid-template-columns: 1fr; }
  .vd-steps-compare { grid-template-columns: 1fr; }
  .vd-steps-compare > * + * { padding: var(--space-20) 0 0; border-left: 0; border-top: 1px solid var(--doc-line); }
  /* 폰: 표를 줄마다 카드로. 첫 칸은 본문, 짧은 칸(td.nowrap)은 아래에 '머리글 값' 으로 (11-06: 390px 에서 할 일 칸이 한 줄 6자로 눌리고 이슈 표가 옆으로 넘쳤음) */
  .vd-table-wrap { overflow: visible; }
  .vd-table thead { display: none; }
  .vd-table, .vd-table tbody, .vd-table tr { display: block; }
  .vd-table tr { padding: 10px var(--space-12); }
  .vd-table tr + tr { border-top: 1px solid var(--doc-line); }
  .vd-table td { display: block; padding: 0; border: 0; }
  .vd-table td.nowrap { display: inline-flex; flex-wrap: wrap; gap: 0 6px; margin: 6px 16px 0 0; font-size: 13px; line-height: 20px; white-space: normal; }
  .vd-table td.nowrap:first-child { margin: 0 0 6px; }
  .vd-table td[data-label]::before { content: attr(data-label); color: var(--doc-muted); margin-right: 6px; }
  .vd-table td.nowrap[data-label]::before { margin-right: 0; }
  .vd-table tr.is-mine { box-shadow: inset 3px 0 0 var(--doc-accent); } .vd-table tr.is-mine > td:first-child { box-shadow: none; }
}
/* 가로 흐름(단계 4개 이하 · 짧은 라벨일 때만): 넓은 화면에서만 가로, 640px 아래는 위 세로 규칙 그대로 */
@media (min-width: 641px) {
  .vd-steps.is-row { max-width: none; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); }
  .vd-steps.is-row > li { grid-template-columns: minmax(0, 1fr) 72px; }
  /* 라벨은 선 위, 선(요소 아래 끝)은 상자 가운데 높이: 가운데 맞춘 뒤 자기 높이 절반만큼 올린다(라벨 줄 수 · 빈 라벨과 상관없이 선 높이가 같게) */
  .vd-steps.is-row .vd-step-to { align-self: center; transform: translateY(-50%); min-height: 0; padding: 0 10px 8px 6px; text-align: center; font-size: 12px; line-height: 16px; }
  .vd-steps.is-row .vd-step-to:empty { padding: 0; height: 0; }
  .vd-steps.is-row .vd-step-to::before { left: 6px; right: 10px; top: auto; bottom: 0; border-left: 0; border-top: 1.5px solid var(--to-line); }
  .vd-steps.is-row .vd-step-to::after { left: auto; right: 10.5px; bottom: -3px; transform: rotate(-45deg); }
}
"""

def css_vars(theme):
    """문서 HTML 에 넣을 :root 변수(tokens.css 와 같은 이름). alias 는 원본 값으로 풀어 씀."""
    def res(v):
        return RAW[v[1:-1]] if isinstance(v, str) and v.startswith('{') else v
    out = []
    if theme == 'light':
        out += [f'--{k}: {v};' for k, v in RAW.items()]
        out += [f'--{n}: {res(l)};' for n, l, d, u in SEM]
        out += [f'--{n}: {v}px;' for n, v, u in SPACING] + [f'--{n}: {v}px;' for n, v, u in RADIUS]
        out.append('--font-sans: ' + TYPE['families']['sans'] + ';')
    else:
        out += [f'--{n}: {d};' for n, l, d, u in SEM]
    return ' '.join(out)

DOC_CSS = (f"/* doc-ds {DS_VERSION} */\n"
           f":root {{ {css_vars('light')} color-scheme: light; }}\n"
           f"@media (prefers-color-scheme: dark) {{ :root:not([data-theme=\"light\"]) {{ {css_vars('dark')} color-scheme: dark; }} }}\n"
           f":root[data-theme=\"dark\"] {{ {css_vars('dark')} color-scheme: dark; }}\n" + BUNDLE_CSS)
REPO_CSS.write_text(DOC_CSS)

# ── 파일 쓰기 ──
(P / 'components').mkdir(parents=True, exist_ok=True)
(P / 'tokens.json').write_text(json.dumps(tokens, ensure_ascii=False, indent=1))
(P / 'components/bundle.css').write_text(BUNDLE_CSS)

README = """# 보이스 아카이브 문서 DS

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
`components/bundle.css` 의 클래스(`vd-` 접두사)로 마크업한다. 각 부품 카드에 쓰는 법이 있다.
- 문서 머리(`DocHeader`, 로고 자리 · 참석 이름 칩), 요약 상자(`SummaryBox`), 섹션 제목(`SectionTitle`, 항목 수), 안건 카드(`AgendaItem`), 펼치기(`Disclosure`), 상태 칩(`StatusChip`), 표(`DataTable`, 내 할 일 먼저), 결정 목록(`DecisionList`), 흐름 그림(`Steps`, 필요할 때만).
- 회의록 양식 A~D 는 이 부품을 다르게 배치한 것이다: A 안건형, B 결론 먼저, C 배경·문제·해결 방안·이슈업(`vd-flow`), D 표와 세 칸(`vd-cols` + `vd-box`).

## 출처와 동기화 메모
- 출처: 작성자가 쓰던 디자인 시스템의 `tokens.css`·`theme.css`·`fonts.css` 와 토큰 · 타이포 안내.
- 그대로 가져온 것: 원시 색 전부, radius 7단계, Display·Heading·Body·Button 스타일(문서에 쓰는 것 위주로 골라 담음), Pretendard 400·500·600·700 subset 파일.
- 가져오지 않은 것: B2C 디자인 시스템(랜딩·폼용), Body xl·l·xxs-500 등 문서에 쓰지 않는 스타일, 애니메이션 유틸.
- 이 DS 가 더한 것: 어두운 화면 값(원본은 밝은 화면만), `doc-*`·`status-*` 의미 토큰, 문서 부품. 원본 에는 React 부품이 없어 부품은 정적 마크업으로 직접 만들었다.
"""
(P / 'README.md').write_text(README)

# 로고(선택): 자기 SVG 를 tools/va/logo.svg 에 두면 부품 카드 · 회의록 HTML 머리에 들어간다. 없으면 뺀다.
_LOGO_FILE = pathlib.Path(__file__).resolve().parents[1] / 'va/logo.svg'
LOGO = _LOGO_FILE.read_text().strip() if _LOGO_FILE.exists() else ''


CARDS = []      # 부품 안내(문서 DS 안내 MD 에 모은다)


def card(name, group, height, html, readme):
    d = P / 'components' / name; d.mkdir(parents=True, exist_ok=True)
    (d / 'preview.html').write_text(f'<!-- @dsCard group="{group}" height={height} -->\n<div class="vd-page" style="padding:16px">{html}</div>\n')
    (d / 'README.md').write_text(readme)
    CARDS.append(readme)

card('DocHeader', '문서', 200, """<div class="vd-doc" style="padding:24px">
<div class="vd-eyebrow">""" + (f'<span class="vd-brand">{LOGO}</span>' if LOGO else '') + """<b>회의록 · 양식 A</b><span>안건형(개조식 표준)</span></div>
<header class="vd-head"><h1 class="vd-title">접수 화면 개편 범위 공유</h1>
<dl class="vd-meta"><div><dt>일시</dt><dd>2026-11-05 (목) 16:08</dd></div><div><dt>길이</dt><dd>21분</dd></div><div><dt>성격</dt><dd>정보공유</dd></div>
<div class="wide"><dt>참석</dt><dd><div class="vd-people"><span class="vd-person">나</span><span class="vd-person">기획 담당(보고)</span><span class="vd-person">기획 담당(보충)</span></div><details class="vd-roles"><summary>역할 보기</summary><ul class="vd-list"><li><b>나</b> 보고 수신 · 방향 제시</li></ul></details></dd></div><div class="wide"><dt>목적</dt><dd>현업 회의 결과 공유와 범위 싱크</dd></div></dl></header></div>""",
"""# DocHeader
문서 맨 위: 구분 표시(양식 이름), 제목, 메타(일시·길이·성격·참석·목적).

- 마크업: `.vd-eyebrow`(로고를 넣으면 맨 앞 `span.vd-brand` 안에 `svg.vd-logo`, 굵은 부분 `b` 는 `doc-accent`) → `.vd-head` 안에 `h1.vd-title` 과 `dl.vd-meta`.
- 로고(선택): `tools/va/logo.svg` 에 자기 SVG 를 두면 들어간다(없으면 뺀다). 칠할 면은 `.b`(primary-600), 글자는 `.w`(doc-accent 라 어두운 화면에서 밝아짐), 구멍 뒤 흰 판이 필요하면 `.bg` 를 붙인다. 높이 20px.
- 메타 한 칸은 `div > dt + dd`, 일시 · 길이 · 성격은 한 줄에 붙여서. 긴 값(참석·목적)은 `div.wide` 로 한 줄 전체.
- 참석은 이름 칩(`.vd-people > .vd-person`)만 보이고 역할은 `details.vd-roles`(역할 보기) 안에.
- 제목은 회의 이름을 명사형으로(25자 안팎). 날짜는 제목에 넣지 않고 메타로.
""")
card('SummaryBox', '문서', 150, """<section class="vd-section"><h2 class="vd-section-title">핵심 요약</h2><div class="vd-summary"><ul class="vd-list">
<li>이번 단계는 입력칸 정리까지, 접수팀 확인과 수동 변경 유지</li><li>할인 기준표는 관리 화면으로 이관</li><li>할인 금액 담당, 옛 공유 폴더 정리는 미결</li></ul></div></section>""",
"""# SummaryBox
문서에서 가장 먼저 읽히는 결론 상자. 3줄 이내, 개조식.

- `.vd-summary`(바탕 `doc-soft`, 글자 `doc-ink` 500) 안에 `ul.vd-list`.
- 한 문서에 하나. 결론이 없으면 "결론 없음, 다음 회의에서 결정" 처럼 쓴다.
""")
card('SectionTitle', '문서', 100, """<section class="vd-section"><h2 class="vd-section-title">할 일<span class="n">9</span><span class="sub">내 할 일 3</span></h2><ul class="vd-list"><li>내용 줄</li></ul></section>""",
"""# SectionTitle
섹션(장) 이름: 20px 굵은 진한 글자와 아래 진한 2px 선, 항목 수(`span.n`, doc-accent 18px), 덧붙임(`span.sub`, 흐리게).
제목 단계: 문서 제목 24 > 장 20 > 소제목 · 카드 제목 16 > 본문 15. 테두리 상자(`vd-box`) 안 제목은 선 없이 16px.

- `section.vd-section > h2.vd-section-title`. 섹션 사이는 `space-24`.
- 목록 섹션은 항목 수를 붙인다(예: 할 일 9 · 내 할 일 3). 요약 · 배경에는 안 붙인다.
- 이름은 짧은 명사: 배경, 안건별 논의, 결정 사항, 액션 아이템, 이슈업, 다음 단계.
""")
card('AgendaItem', '문서', 340, """<div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">1</span>접수 배정과 자동 추천 범위 <span class="vd-chip is-done">결정</span></h3>
<div class="vd-rows"><div class="k">현황</div><div class="v"><ul class="vd-list"><li>접수팀이 노션 기준표를 보고 담당을 수동 선택</li></ul></div>
<div class="k">문제</div><div class="v"><ul class="vd-list"><li>같은 고객의 여러 건은 묶어서 접수 필요</li></ul></div>
<div class="k">방향</div><div class="v"><ul class="vd-list"><li>접수 배정 메뉴 신설</li></ul></div>
</div><div class="vd-callout"><span class="k">결론</span><p>이번 단계는 자동 추천까지, 확인 단계 유지</p></div></div>""",
"""# AgendaItem
안건 하나: 테두리 카드에 번호 + 제목 + 상태 칩, 칸 이름(현황·문제·논점·방향)과 개조식 줄, 맨 아래 결론 상자.

- `.vd-item.is-card > h3.vd-item-title`(`span.vd-num` 번호 + 제목 + `StatusChip`), `.vd-rows` 안에 `.k`(칸 이름) / `.v`(내용) 쌍.
- 칸과 칸 사이는 가는 선으로 나눈다. 칸 이름은 진하게(흐리면 어디서 칸이 바뀌는지 안 보임).
- 결론은 `.vd-callout`(연한 강조색 바탕, `span.k` 결론 + `p`). 비어 있는 칸은 빼고, 결론은 늘 둔다.
- 좁은 화면에서는 칸 이름이 내용 위로 올라가고 결론 상자도 두 줄로.
""")
card('Disclosure', '문서', 300, """<div style="display:grid;gap:16px"><details class="vd-details"><summary><span class="t">배경과 안건 상세<span class="hint">배경 3 · 안건 4</span></span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary><div class="vd-details-body"><p style="margin:0">펼친 내용</p></div></details>
<details class="vd-details" open><summary><span class="t">배경과 안건 상세<span class="hint">배경 3 · 안건 4</span></span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary><div class="vd-details-body"><div><h3 class="vd-sub-title">배경</h3><ul class="vd-list"><li>운영팀이 매달 초 기준표 엑셀 약 30개를 수작업으로 취합</li></ul></div></div></details>
<details class="vd-roles"><summary>역할 보기</summary><ul class="vd-list"><li><b>나</b> 보고 수신 · 방향 제시</li></ul></details></div>""",
"""# Disclosure
접어 두는 내용(배경 · 안건 상세)을 여는 막대와 작은 펼치기(역할 보기).

- 큰 펼치기: `details.vd-details > summary` 안에 `span.t`(이름 + `span.hint` 개수) 와 `span.vd-toggle`(`span.closed` 펼치기 / `span.opened` 접기, 꺾쇠는 CSS). 내용은 `div.vd-details-body`.
- 줄 전체가 누르는 곳이고, 테두리 · 연한 바탕 · 강조색 알약으로 '눌러서 연다' 가 바로 보이게 한다. 열리면 바탕이 종이색으로, 꺾쇠가 위로.
- 펼친 안에서 묶음 이름은 `h3.vd-sub-title`(16px 진하게, 왼쪽 강조 막대), 안건은 `AgendaItem` 카드.
- 소제목 여백: 섹션 · 펼치기 바로 아래 소제목은 위 24 · 아래 8(아래는 위의 1/3 이하, 섹션 첫 자식은 섹션 사이 24 가 위 여백). 감싼 `div` 안 소제목(회의록 배경 · 안건 상세)은 위 20 · 아래 8.
- 작은 펼치기: `details.vd-roles > summary`(강조색 12px + 꺾쇠). 머리의 참석 역할처럼 짧은 보조 정보에.
- 기본 브라우저 삼각형은 숨긴다(`list-style: none`, `::-webkit-details-marker`).
""")
card('StatusChip', '표시', 90, """<div style="display:flex;gap:8px;flex-wrap:wrap"><span class="vd-chip is-done">결정</span><span class="vd-chip is-hold">보류</span>
<span class="vd-chip is-check">확인 필요</span><span class="vd-chip is-open">미결</span><span class="vd-chip is-risk">리스크</span></div>""",
"""# StatusChip
안건·이슈의 상태를 한 단어로 보여 주는 알약 모양 칩.

- `span.vd-chip.is-done|is-hold|is-check|is-open|is-risk` → 결정 · 보류 · 확인 필요 · 미결 · 리스크.
- 색만으로 구분하지 않도록 칩 안에 항상 글자를 쓴다. 한 줄에 칩 하나.
""")
card('DataTable', '문서', 220, """<div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>할 일</th><th>담당</th><th>기한</th></tr></thead><tbody>
<tr class="is-mine"><td>접수팀 팀장과 자동화 범위 논의하기</td><td class="nowrap owner" data-label="담당">나</td><td class="nowrap" data-label="기한">2026-11-10</td></tr>
<tr><td>할인 금액 담당을 운영팀과 확인하기<span class="sub">완료 기준: 담당 1명 지정</span></td><td class="nowrap owner" data-label="담당">기획 담당</td><td class="nowrap" data-label="기한"><span class="muted">미정</span></td></tr></tbody></table></div>""",
"""# DataTable
액션 아이템·이슈업처럼 열이 정해진 목록.

- `.vd-table-wrap` > `table.vd-table`. 짧은 열(담당·기한)은 `td.nowrap`, 칸마다 `data-label`(머리글 이름).
- 폰 폭(640px 이하)에서는 줄마다 카드: 첫 칸이 본문, `td.nowrap` 은 아래에 "담당 나 · 기한 미정" 처럼 이어 붙는다.
- 보조 줄(완료 기준 등)은 칸 안 `span.sub`.
- `td.nowrap` 은 칩 · 담당 · 기한 · 숫자 같은 짧은 값만(한글 24자 이하). 긴 글은 한 행에 한 칸만 둔다: 둘째 긴 글(확인 방법 · 근거 · 이유)은 첫 칸 아래 `span.sub` 줄("확인: …"), 옆에 둘 짧은 값도 없으면 표 대신 결정 목록(`vd-decisions`), 긴 글이 셋 이상이면 번호 카드(`vd-item`). 2열 비교 표(지금 · 바뀐 뒤)는 예외(2026-11-09, 열을 넓혀도 좁은 칸이 깨져 보여 구조로 푼다).
- 액션: 할 일 · 담당 · 기한. 이슈: 구분(칩) · 내용 · 누가 → 누구에게.
- 내 할 일(담당에 '나')은 맨 위로 올리고 `tr.is-mine`(왼쪽 강조 막대, 담당 칸 `td.owner` 강조색). 빈 담당 · 기한은 `span.muted` 로 흐린 '미정'.
- 표가 이어지면 표 사이 소제목 `h3.vd-sub-title`, 공통 설명은 그 안 `span.sub`(앞 표와 `space-32` 띄운다, 위 44 · 아래 8).
""")
card('CodeBlock', '문서', 190, """<ol class="vd-list"><li>터미널에서 설치 미리 보기를 돌린다.
<pre class="vd-code">zsh install.sh -n</pre></li><li>문제가 없으면 설치한다.
<pre class="vd-code">zsh install.sh</pre></li></ol>
<div class="vd-table-wrap" style="margin-top:16px"><table class="vd-table"><tbody><tr><td>앞 표</td></tr></tbody></table></div>
<h3 class="vd-sub-title">다음 표 소제목<span class="sub">금액은 VAT 별도</span></h3>
<div class="vd-table-wrap"><table class="vd-table"><tbody><tr><td>뒤 표</td></tr></tbody></table></div>""",
"""# CodeBlock
복사할 명령 · 값 · 주소. 표 사이 소제목.

- 코드 블록 `pre.vd-code`: 복사할 명령 · 값은 번호 · 불릿 줄 안 inline code 대신 그 항목 아래 이 블록에(줄째 복사하면 번호까지 같이 복사된다).
- 줄바꿈은 `white-space: pre-wrap`(폰 폭에서 문서 전체가 가로로 넘치지 않게). 한 블록에 복사할 것 하나.
- 표가 이어지면 표 사이 소제목 `h3.vd-sub-title`, 공통 설명은 그 안 `span.sub`.
""")
card('DecisionList', '문서', 230, """<ul class="vd-decisions"><li><span class="what">이번 단계 범위는 입력칸 정리까지로 확정</span><span class="why">근거: 자동 추천은 예외 처리 규칙이 더 필요</span></li>
<li><span class="what">접수 배정 메뉴를 관리 화면에 신설</span><span class="why">근거: 노션·엑셀 분산 관리 해소</span></li>
<li><span class="what">조회 화면에 접근 기록을 남김</span><div class="why"><ul class="vd-list"><li>지금은 누가 언제 봤는지 남지 않음</li><li>정할 사람: 개발 팀장</li></ul></div></li></ul>""",
"""# DecisionList
정한 것 목록: 결정 문장(굵게)과 근거 한 줄.

- `ul.vd-decisions > li` 안에 `span.what` 과 `span.why`. 앞의 점은 `doc-accent`.
- 보조 줄이 둘 이상이면 `span.why` 를 쌓지 않고 `div.why > ul.vd-list`(줄마다 사실 하나). 안쪽 점은 `doc-muted` 4px, 들여쓰기 12(결정 글자 시작에 점을 맞춤).
- 결정은 주어와 내용이 분명한 한 줄. 할 일과 섞지 않는다.
""")
card('Steps', '문서', 760, """<figure class="vd-figure"><ol class="vd-steps">
<li><div class="vd-step"><b class="t">폰 녹음</b><span class="d">녹음 앱 · 통화 녹음</span></div><div class="vd-step-to">녹음 파일(FolderSync 가 올림)</div></li>
<li><div class="vd-step"><b class="t">개인 구글 드라이브</b><span class="d">voice-inbox, 지나가는 통로</span></div><div class="vd-step-to">1분마다 가져오고 드라이브에서 지움</div></li>
<li><div class="vd-step is-new"><b class="t">맥 받아쓰기 · 화자 나누기</b><span class="d">메모 whisper, 회의 · 통화 VibeVoice. 11-13 부터 말소리 없는 60초 넘는 구간은 빼고 넣음</span></div><div class="vd-step-to">글 · 화자</div></li>
<li><div class="vd-step"><b class="t">Claude 정리</b><span class="d">분류 · 요약 · 결정 · 할 일을 판정만, 쓰기는 도구가</span></div><div class="vd-step-to">~/VoiceArchive 에 저장</div></li>
<li><ul class="vd-step-branch"><li class="vd-step"><b class="t">기록 문서</b><span class="d">요약 · 결정</span></li><li class="vd-step"><b class="t">할 일</b><span class="d">기한별 묶음</span></li>
<li class="vd-step"><b class="t">회의록</b><span class="d">1분 넘는 녹음</span></li><li class="vd-step"><b class="t">사람 · 프로젝트 기록</b><span class="d">이름 · 별칭</span></li></ul></li>
</ol><figcaption>녹음은 드라이브를 잠깐 거쳐 맥에서만 받아쓰고 정리함<span>단순화: 목소리 지문으로 이름 붙이기, 잠깐 실패 다시 하기는 뺌 (README 흐름)</span></figcaption></figure>
<figure class="vd-figure" style="margin-top:24px"><ol class="vd-steps is-row">
<li><div class="vd-step"><b class="t">폰</b><span class="d">녹음</span></div><div class="vd-step-to">파일</div></li>
<li><div class="vd-step"><b class="t">드라이브</b><span class="d">통로</span></div><div class="vd-step-to is-risk">1분 머묾</div></li>
<li><div class="vd-step"><b class="t">맥</b><span class="d">받아쓰기</span></div></li></ol>
<figcaption>가로 흐름: 넓은 화면에서만 가로, 640px 아래는 세로</figcaption></figure>""",
"""# Steps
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
""")

# 표지 (top-band: 이름이 440px 영역에 안 들어가서 위쪽 띠 + 아래 이름)
COVER = """<!-- @dsCard height=300 -->
<style>
.cv { position: relative; width: 960px; height: 300px; background: var(--doc-paper); font-family: var(--font-sans); overflow: hidden; }
.cv svg { position: absolute; left: 0; top: 0; }
.b-brand { fill: var(--primary-600); } .b-ink { fill: var(--primary-900); } .b-tint { fill: var(--primary-100); }
.b-teal { fill: var(--teal-500); } .b-line { fill: var(--doc-line); } .dot { fill: var(--primary-300); }
.cv h1 { position: absolute; left: 48px; top: 150px; margin: 0; font-size: 64px; line-height: 0.95; font-weight: 700; color: var(--doc-ink); letter-spacing: -0.02em; }
.cv p { position: absolute; left: 48px; top: 228px; margin: 0; font-size: 14px; line-height: 20px; color: var(--doc-muted); max-width: 440px; }
</style>
<div class="cv">
<svg width="960" height="120" viewBox="0 0 960 120" aria-hidden="true">
<!-- 블록: primary-600(브랜드, 넓게) · primary-900(진한 잉크) · primary-100(옅은 면) · teal-500(보조, 작게) · doc-line(종이 선 띠)
     배치: 위쪽 띠(이름이 440px 안에 안 들어감) 안에 서로 다른 폭의 판을 왼쪽부터 이어 붙임, 오른쪽 판은 끝을 넘김
     패턴: "어드민·문서, 1px 단위의 정밀한 격자" → 진한 판 위 12px 간격 점 격자(space-12)
     단계: 높이 96 = space-32×3, 판 사이 space-16, 모서리 radius-m(12) -->
<rect class="b-brand" x="48" y="12" width="360" height="96" rx="12"/>
<rect class="b-ink" x="424" y="12" width="232" height="96" rx="12"/>
<rect class="b-tint" x="672" y="12" width="168" height="96" rx="12"/>
<rect class="b-teal" x="856" y="12" width="72" height="44" rx="12"/>
<rect class="b-line" x="856" y="64" width="140" height="44" rx="12"/>
<g>""" + ''.join(f'<circle class="dot" cx="{448 + 24 * i}" cy="{36 + 24 * j}" r="2.5"/>' for i in range(9) for j in range(3)) + """</g>
</svg>
<h1>보이스 아카이브 문서 DS</h1>
<p>회의록과 업무 문서를 한 장의 회사 문서처럼. 디자인 토큰 기반.</p>
</div>
"""
(P / 'components/Cover').mkdir(parents=True, exist_ok=True)
(P / 'components/Cover/preview.html').write_text(COVER)

INDEX = {'v': 3, 'layout': 'files', 'createdOnFiles': {'v': 1, 'at': NOW}, 'title': '보이스 아카이브 문서 DS', 'namespace': 'VoiceDoc',
         'libraries': [], 'sections': {}, 'groups': [], 'assetGroups': {}, 'blobs': {}, 'docs': {'readme': 'project/README.md', 'sections': []},
         'lastChange': {'by': '작성자', 'at': NOW, 'via': 'tools/doc-ds/gen.py',
                        'note': '11-06 손질: 펼치기 막대(Disclosure 새로) · 안건 번호 카드와 결론 상자 · 섹션 제목 16px 과 항목 수 · 내 할 일 먼저 · 흐린 미정 · 참석 이름 칩 · 로고 자리 · 폰에서 표를 카드로(문서 부품 8개)'}}
(P / 'design-system.json').write_text(json.dumps(INDEX, ensure_ascii=False, indent=1))
files = sorted(str(p.relative_to(OUT)) for p in P.rglob('*') if p.is_file() and p.name != 'design-system.json')
print(json.dumps(files, ensure_ascii=False))
D = chr(0x2014) + chr(0x2013)
bad = [str(p) for p in P.rglob('*') if p.suffix in ('.md', '.json', '.html', '.css') and any(c in p.read_text() for c in D)]
print('긴 줄표 있는 파일:', bad)

# ── 문서 DS 안내 MD · 회의록 틀 MD (업무 비서 연결 doc_guide, doc-ds 스킬이 같이 쓴다) ──
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from va import minutes  # noqa: E402  (표준 라이브러리만 쓰는 모듈)

_readme = README.split('\n## 출처와 동기화 메모')[0].split('\n', 1)[1].strip().replace('`components/bundle.css`', '`doc_ds.css`')
_parts = '\n\n'.join(c.strip().replace('\n# ', '\n### ', 1) if not c.startswith('# ') else '### ' + c.strip()[2:] for c in CARDS)
GUIDE = f"""# 문서 DS 안내 (보이스 아카이브 문서 DS {DS_VERSION}판)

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
<meta name="doc-ds" content="{DS_VERSION}"><meta name="doc-ds-type" content="report">  <!-- minutes · report · review -->
<title>문서 제목</title>
<style>
/* doc_ds.css 전부를 고치지 말고 그대로 */
{minutes.PAGE_CSS}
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
{_readme}

## 부품 쓰는 법
{_parts}
"""
D2 = chr(0x2014) + chr(0x2013)
assert not any(c in GUIDE for c in D2), 'GUIDE 에 긴 줄표'
VA = REPO_CSS.parent
(VA / 'doc_ds_guide.md').write_text(GUIDE)
TEMPLATE = minutes.template_md('B')
(VA / 'minutes_template.md').write_text(TEMPLATE)

# ── 문서 유형별 틀(보고서 · 분석, 검토 · 설명)과 페이지 껍데기: doc-ds 스킬이 쓴다 ──
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import templates  # noqa: E402
TPL = {'report_template.md': templates.template_md(templates.REPORT), 'review_template.md': templates.template_md(templates.REVIEW)}
SHELL = ('<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
         f'<meta name="claude:viewport-fit-sides" content="cover"><meta name="doc-ds" content="{DS_VERSION}"><meta name="doc-ds-type" content="{{{{type}}}}">'
         '<title>{{title}}</title>\n<style>\n' + DOC_CSS + minutes.PAGE_CSS + '\n</style></head>\n<body><div class="vd-page">\n{{body}}\n</div></body></html>\n')
for name, text in TPL.items():
    assert not any(c in text for c in D2), name + ' 에 긴 줄표'
    (VA / name).write_text(text)      # 원본 쪽에도 둔다(스킬 fresh.sh 가 사본과 비교)
if len(sys.argv) > 3:      # doc-ds 스킬 사본(스킬 팩): 원본은 여기, 스킬은 따라간다
    ref = pathlib.Path(sys.argv[3]) / 'references'; ref.mkdir(parents=True, exist_ok=True)
    (ref / 'doc_ds.css').write_text(DOC_CSS)
    (ref / 'guide.md').write_text(GUIDE)
    (ref / 'minutes_template.md').write_text(TEMPLATE)
    for name, text in TPL.items():
        (ref / name).write_text(text)
    (ref / 'page.html').write_text(SHELL)
    if LOGO:
        (ref / 'logo.svg').write_text(minutes._short_svg(LOGO) + '\n')
    print('스킬 사본:', ref, sorted(x.name for x in ref.iterdir()))
print('안내:', VA / 'doc_ds_guide.md', len(GUIDE), '자 / 회의록 틀:', len(TEMPLATE), '자')
