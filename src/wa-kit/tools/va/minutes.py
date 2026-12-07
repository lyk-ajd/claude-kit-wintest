"""회의록: Claude 가 뽑은 구조(JSON) → 정해진 양식으로 그리기. 같은 구조에서 양식만 바꿔 그릴 수 있다(Claude 다시 안 부름).

양식 (설정 minutes_layout, 작성자 기본값 B)
  A 안건형(개조식 표준): 안건마다 현황 · 문제 · 논점 · 방향 · 결론
  B 결론 먼저(한 장 브리프): 결론 · 정한 것 · 할 일 · 확인할 것, 상세는 뒤에
  C 배경 · 문제 · 해결 방안 · 이슈업 · 액션(문제 해결 보고서형)
  D 표로 한눈에: 안건별 결론 표 + 결정 · 할 일 · 이슈
마크다운(앱·기록 문서·Claude 연결)과 HTML(공유용 파일) 두 가지로 그린다. 시각(분:초)은 넣지 않는다(작성자 기본값).
"""
import html, re

LAYOUTS = {'A': '안건형(개조식 표준)', 'B': '결론 먼저(한 장 브리프)', 'C': '배경 · 문제 · 해결 방안 · 이슈업', 'D': '표로 한눈에'}


def _l(xs):
    return [x for x in (xs or []) if x]


def _bul(xs, ind=''):
    xs = _l(xs)
    return [f'{ind}- {x}' for x in xs] if xs else [f'{ind}- 없음']


def _cell(x):
    return str(x or '').replace('|', '/').replace('\n', ' ')


def _table(head, rows):
    if not rows:
        return ['- 없음']
    return ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)] + ['| ' + ' | '.join(_cell(c) for c in r) + ' |' for r in rows]


def _mine(a):
    """담당에 '나' 가 들어 있나('나', '나·기획 담당', '나(추정)')."""
    return '나' in re.split(r'[\s·,/()+]+', str(a.get('owner') or ''))


def _acts(d):
    """할 일: 내 할 일 먼저(같은 무리 안에서는 원래 순서)."""
    return sorted(d.get('actions', []), key=lambda a: not _mine(a))


def _actions(d):
    return _table(['할 일', '담당', '기한'], [[a.get('task'), a.get('owner') or '미정', a.get('due') or '미정'] for a in _acts(d)])


def _issues(d):
    return _table(['구분', '내용', '누가 → 누구에게'],
                  [[i.get('kind'), i.get('item'), (i.get('owner') or '미정') + (f" → {i['ask_to']}" if i.get('ask_to') else '')]
                   for i in d.get('issues', [])])


def _decisions(d):
    out = [f"- **{x.get('what')}**" + (f" (근거: {x['why']})" if x.get('why') else '') for x in d.get('decisions', [])]
    return out or ['- 없음']


def _header(d):
    ppl = ', '.join(p.get('name', '') + (f"({p['role']})" if p.get('role') else '') for p in d.get('participants', []))
    out = [f"> 성격: {d.get('type') or '-'}" + (f" · 참석: {ppl}" if ppl else '')]
    if d.get('purpose'):
        out.append(f"> 목적: {d['purpose']}")
    return out + ['']


def to_markdown(d, layout='A'):
    """앱·기록 문서용. 섹션 제목은 ### (기록 문서의 '## 회의록' 아래에 들어감)."""
    L = _header(d)
    ag = d.get('agenda', [])
    if layout == 'B':
        L += ['### 결론'] + _bul(d.get('summary')) + ['', '### 정한 것'] + _decisions(d) + ['', '### 할 일'] + _actions(d)
        L += ['', '### 확인할 것'] + _issues(d) + ['', '### 안건별 결론']
        L += [f"- **{a.get('title')}** ({a.get('status')}): {a.get('conclusion')}" for a in ag] or ['- 없음']
        L += ['', '### 배경'] + _bul(d.get('background'))
    elif layout == 'C':
        L += ['### 한 줄 요약'] + _bul(d.get('summary')) + ['', '### 배경'] + _bul(d.get('background'))
        L += ['', '### 현재 (As-Is)'] + _bul([x for a in ag for x in _l(a.get('as_is'))])
        L += ['', '### 문제'] + _bul([x for a in ag for x in _l(a.get('problem'))])
        L += ['', '### 해결 방안 (To-Be)']
        for a in ag:
            L += [f"#### {a.get('title')} · {a.get('status')}"] + _bul(a.get('direction')) + [f"- **→ {a.get('conclusion')}**"]
        L += ['', '### 결정 사항'] + _decisions(d) + ['', '### 이슈업'] + _issues(d) + ['', '### 액션 리스트'] + _actions(d)
        L += ['', '### 다음 단계'] + _bul(d.get('next_steps'))
    elif layout == 'D':
        L += ['### 요약'] + _bul(d.get('summary')) + ['', '### 안건별 결론']
        L += _table(['안건 · 결론', '상태'], [[f"**{a.get('title')}**: {a.get('conclusion')}" + (f" (방향: {'; '.join(_l(a.get('direction'))[:2])})" if _l(a.get('direction')) else ''),
                                             a.get('status')] for a in ag])
        L += ['', f"### 결정 {len(d.get('decisions', []))}"] + [f"- {x.get('what')}" for x in d.get('decisions', [])]
        L += ['', f"### 할 일 {len(d.get('actions', []))}"] + [f"- {a.get('task')} · {a.get('owner') or '미정'} · {a.get('due') or '미정'}" for a in _acts(d)]
        L += ['', f"### 이슈 {len(d.get('issues', []))}"] + [f"- [{i.get('kind')}] {i.get('item')}" for i in d.get('issues', [])]
        L += ['', '### 다음 단계'] + _bul(d.get('next_steps'))
    else:   # A
        L += ['### 핵심 요약'] + _bul(d.get('summary')) + ['', '### 배경'] + _bul(d.get('background')) + ['', '### 안건별 논의']
        for a in ag:
            L += ['', f"#### {a.get('title')} · {a.get('status')}"]
            for k, key in [('현황', 'as_is'), ('문제', 'problem'), ('논점', 'discussion'), ('방향', 'direction')]:
                if _l(a.get(key)):
                    L += [f'- **{k}**'] + _bul(a.get(key), '  ')
            L += [f"- **결론**: {a.get('conclusion')}"]
        L += ['', '### 결정 사항'] + _decisions(d) + ['', '### 액션 아이템'] + _actions(d)
        L += ['', '### 이슈업 (미결 · 확인 필요 · 리스크)'] + _issues(d) + ['', '### 다음 단계'] + _bul(d.get('next_steps'))
    return '\n'.join(L).strip() + '\n'


# ── 공유용 HTML: 보이스 아카이브 문서 DS (doc_ds.css, 디자인 토큰 기반) ─────────────
# 문서 DS 원본: tools/doc-ds/gen.py  (부품 vd-*, 토큰 doc-*/status-*)
import base64, pathlib, urllib.request

_HERE = pathlib.Path(__file__).resolve().parent
FONT_WEIGHTS = [('Regular', 400), ('Medium', 500), ('SemiBold', 600), ('Bold', 700)]
STATUS = {'결정': 'is-done', '보류': 'is-hold', '확인 필요': 'is-check', '미결': 'is-open', '리스크': 'is-risk'}


def _e(x):
    return html.escape(str(x or ''))


def font_faces(font_dir=None):
    """Pretendard(문서 DS 글꼴)를 파일 안에 넣는 @font-face. 처음 한 번 jsDelivr(Pretendard 1.3.9 npm 배포본)에서 받아 font_dir 에 둔다. 못 받으면 시스템 글꼴."""
    d = pathlib.Path(font_dir) if font_dir else _HERE.parents[1] / 'state' / 'fonts'
    out = []
    for name, w in FONT_WEIGHTS:
        f = d / f'Pretendard-{name}.subset.woff2'
        if not f.exists():
            try:
                d.mkdir(parents=True, exist_ok=True)
                with urllib.request.urlopen(f'https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/woff2-subset/Pretendard-{name}.subset.woff2', timeout=20) as r:
                    f.write_bytes(r.read())
            except Exception:
                return ''
        b64 = base64.b64encode(f.read_bytes()).decode()
        out.append(f"@font-face{{font-family:'Pretendard';font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return '\n'.join(out)


def _chip(word):
    return f'<span class="vd-chip {STATUS.get(word, "is-check")}">{_e(word)}</span>' if word else ''


def _ul(xs, cls='vd-list'):
    xs = _l(xs)
    return f'<ul class="{cls}">' + ''.join(f'<li>{_e(x)}</li>' for x in xs) + '</ul>' if xs else '<p style="margin:0;color:var(--doc-muted)">없음</p>'


def _title(title, n=None, sub=''):
    """섹션 제목: 이름 + 항목 수(강조색) + 덧붙임(흐리게)."""
    return (_e(title) + (f'<span class="n">{n}</span>' if n is not None else '') + (f'<span class="sub">{_e(sub)}</span>' if sub else ''))


def _sec(title, body, n=None, sub=''):
    return f'<section class="vd-section"><h2 class="vd-section-title">{_title(title, n, sub)}</h2>{body}</section>'


_UNSET = {'', '미정', '없음', '모름', '-', '?', '추후', '추후 결정', '미지정'}


def _val(x):
    """빈 값 · '미정' 같은 값은 흐린 '미정'(Claude 가 기한을 '미정' 글자로 적는다)."""
    return '<span class="muted">미정</span>' if str(x or '').strip() in _UNSET else _e(x)


def _act_sec(d, title):
    xs = d.get('actions', []); k = sum(map(_mine, xs))
    return _sec(title, _actions_html(d), len(xs), f'내 할 일 {k}' if k else '')


_LOGO = None


def _logo():
    """로고(선택): 이 폴더에 logo.svg 를 두면 회의록 HTML 머리에 넣는다. 색은 CSS(.vd-logo) 로. 없으면 뺀다."""
    global _LOGO
    if _LOGO is None:
        f = _HERE / 'logo.svg'
        _LOGO = f.read_text().strip() if f.exists() else ''
    return _LOGO


def _summary(d, title):
    return _sec(title, f'<div class="vd-summary">{_ul(d.get("summary"))}</div>')


def _decisions_html(d):
    xs = d.get('decisions', [])
    if not xs:
        return _ul([])
    return '<ul class="vd-decisions">' + ''.join(
        f'<li><span class="what">{_e(x.get("what"))}</span>'
        + (f'<span class="why">근거: {_e(x["why"])}' + (f' · {_e(x["by"])}' if x.get('by') else '') + '</span>' if x.get('why') else '')
        + '</li>' for x in xs) + '</ul>'


def _actions_html(d):
    xs = _acts(d)
    if not xs:
        return _ul([])
    rows = ''.join(('<tr class="is-mine">' if _mine(a) else '<tr>') + f'<td>{_e(a.get("task"))}'
                   + (f'<span class="sub">완료 기준: {_e(a["done_when"])}</span>' if a.get('done_when') else '')
                   + f'</td><td class="nowrap owner" data-label="담당">{_val(a.get("owner"))}</td><td class="nowrap" data-label="기한">{_val(a.get("due"))}</td></tr>' for a in xs)
    return f'<div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>할 일</th><th>담당</th><th>기한</th></tr></thead><tbody>{rows}</tbody></table></div>'


def _issues_html(d):
    xs = d.get('issues', [])
    if not xs:
        return _ul([])
    rows = ''.join(f'<tr><td class="nowrap">{_chip(i.get("kind"))}</td><td>{_e(i.get("item"))}</td>'
                   f'<td class="nowrap">{_val(i.get("owner"))}' + (f' → {_e(i["ask_to"])}' if i.get('ask_to') else '') + '</td></tr>' for i in xs)
    return f'<div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>구분</th><th>내용</th><th>누가 → 누구에게</th></tr></thead><tbody>{rows}</tbody></table></div>'


def _agenda_rows(a):
    rows = ''.join(f'<div class="k">{k}</div><div class="v">{_ul(a.get(key))}</div>'
                   for k, key in [('현황', 'as_is'), ('문제', 'problem'), ('논점', 'discussion'), ('방향', 'direction')] if _l(a.get(key)))
    return ((f'<div class="vd-rows">{rows}</div>' if rows else '')
            + f'<div class="vd-callout"><span class="k">결론</span><p>{_val(a.get("conclusion"))}</p></div>')


def _agenda_card(i, a):
    """안건 하나를 카드로: 번호 + 제목 + 상태 칩, 칸들, 결론 상자."""
    return (f'<div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">{i}</span>{_e(a.get("title"))} {_chip(a.get("status"))}</h3>'
            f'{_agenda_rows(a)}</div>')


def _details(label, hint, body):
    """접어 두는 내용. 줄 전체가 누르는 막대, 오른쪽 '펼치기 / 접기' 알약(11-06: 회색 작은 글자라 잘 안 보였음)."""
    return (f'<details class="vd-details"><summary><span class="t">{_e(label)}' + (f'<span class="hint">{_e(hint)}</span>' if hint else '')
            + '</span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary>'
            f'<div class="vd-details-body">{body}</div></details>')


def _people(ps):
    """참석: 이름 칩만 보이고, 역할은 '역할 보기' 를 펼치면(역할이 길어 두 줄을 넘던 것, 11-06)."""
    chips = ''.join(f'<span class="vd-person"' + (f' title="{_e(p["role"])}"' if p.get('role') else '') + f'>{_e(p.get("name"))}</span>' for p in ps)
    roles = ''.join(f'<li><b>{_e(p.get("name"))}</b> {_e(p["role"])}</li>' for p in ps if p.get('role'))
    return (f'<div class="vd-people">{chips}</div>'
            + (f'<details class="vd-roles"><summary><span class="closed">역할 보기</span><span class="opened">역할 접기</span></summary><ul class="vd-list">{roles}</ul></details>' if roles else ''))


def _head(d, layout, when, length):
    ps = [p for p in d.get('participants', []) if p.get('name')]
    brand = f'<span class="vd-brand">{_logo()}</span>' if _logo() else ''
    return (f'<div class="vd-eyebrow">{brand}<b>회의록 · 양식 {layout}</b><span>{_e(LAYOUTS.get(layout, ""))}</span></div>'
            f'<header class="vd-head"><h1 class="vd-title">{_e(d.get("title"))}</h1><dl class="vd-meta">'
            f'<div><dt>일시</dt><dd>{_e(when)}</dd></div><div><dt>길이</dt><dd>{_e(length)}</dd></div><div><dt>성격</dt><dd>{_e(d.get("type"))}</dd></div>'
            + (f'<div class="wide"><dt>참석</dt><dd>{_people(ps)}</dd></div>' if ps else '')
            + (f'<div class="wide"><dt>목적</dt><dd>{_e(d.get("purpose"))}</dd></div>' if d.get('purpose') else '') + '</dl></header>')


_TEXT = re.compile(r'>([^<]+)<')             # 태그 밖 글
_TOKEN = re.compile(r'&#?\w+;|[\s\S]')       # 글자 하나 또는 엔티티 하나(엔티티 중간에 끼우지 않게)
_WJ = '&#8288;'                                # U+2060 줄바꿈 막는 글자. 날글자 대신 엔티티(아티팩트로 옮겨 적을 때 안 빠지게)


def _dot_text(s):
    if '\u00b7' not in s:
        return s
    out = []
    for t in _TOKEN.findall(s):
        if t == '\u00b7':
            if out and (out[-1].isspace() or out[-1] == '&nbsp;'):   # 띄어 쓴 「가 · 나」: 앞 공백 묶음을 붙는 공백 하나로
                ws = []
                while out and (out[-1].isspace() or out[-1] == '&nbsp;'):
                    ws.append(out.pop())
                out.append('&nbsp;' if out else ''.join(reversed(ws)))   # 글 맨 앞 공백은 그대로(&nbsp; 면 줄 맨 앞 빈칸이 보임)
            elif not out or out[-1] != _WJ:                          # 붙여 쓴 「가·나」(태그 바로 뒤 점 포함)
                out.append(_WJ)
        out.append(t)
    return ''.join(out)


def _dot_nobreak(h):
    """가운뎃점이 줄 맨 앞에 오지 않게 한다(폰에서 「단말 / ·배송·개통은」처럼 보였음).
    붙여 쓴 「가·나」 는 점 앞에 &#8288;(U+2060), 띄어 쓴 「가 · 나」 는 점 앞 공백을 &nbsp; 로. 보이는 글 · 모양은 그대로.
    지난 회의록 85장 폰 390: 줄 맨 앞 가운뎃점 30 → 0, PC 1280 0 그대로, 85장 보이는 글 같음.
    버린 방법: 점 앞뒤 띄우기(85장 글이 다 바뀌고 줄 맨 앞 점 34 로 늘어남),
    앞 글자와 점을 nowrap span 으로 감싸기(폰 표 담당자 칸이 inline-flex 라 상자가 따로 떨어져 57장 모양이 바뀜).
    남는 것: 복사한 글에 U+2060 이 따라간다(보이지 않음. &nbsp; 는 복사하면 공백)."""
    return _TEXT.sub(lambda m: '>' + _dot_text(m.group(1)) + '<', h)


def body_html(d, layout='A', when='', length=''):
    """문서 DS 부품으로 회의록 본문(<main class="vd-doc">)을 그린다."""
    ag = d.get('agenda', []); bg = _l(d.get('background'))
    parts = [_head(d, layout, when, length)]
    if layout == 'B':
        parts += [_summary(d, '결론'), _sec('정한 것', _decisions_html(d), len(d.get('decisions', []))), _act_sec(d, '할 일'),
                  _sec('확인할 것', _issues_html(d), len(d.get('issues', []))),
                  _sec('안건별 결론', '<ul class="vd-list">' + ''.join(f'<li><b>{_e(a.get("title"))}</b> {_chip(a.get("status"))}<br>{_e(a.get("conclusion"))}</li>' for a in ag) + '</ul>', len(ag)),
                  _details('배경과 안건 상세', ' · '.join(x for x in [f'배경 {len(bg)}' if bg else '', f'안건 {len(ag)}' if ag else ''] if x),
                           (f'<div><h3 class="vd-sub-title">배경</h3>{_ul(bg)}</div>' if bg else '')
                           + (f'<div><h3 class="vd-sub-title">안건 상세</h3><div class="vd-agenda">' + ''.join(_agenda_card(i, a) for i, a in enumerate(ag, 1)) + '</div></div>' if ag else ''))]
    elif layout == 'C':
        asis = [x for a in ag for x in _l(a.get('as_is'))]
        prob = [x for a in ag for x in _l(a.get('problem'))]
        tobe = ''.join(f'<div class="vd-item"><h3 class="vd-item-title">{_e(a.get("title"))} {_chip(a.get("status"))}</h3>{_ul(a.get("direction"))}'
                       f'<div class="vd-conclusion" style="font-size:14px">→ {_e(a.get("conclusion"))}</div></div>' for a in ag)
        parts += [_summary(d, '한 줄 요약'), _sec('배경', _ul(d.get('background'))),
                  f'<div class="vd-flow"><section class="vd-box"><h2 class="vd-section-title">현재 (As-Is)</h2>{_ul(asis)}'
                  f'<h2 class="vd-section-title" style="margin-top:8px">문제</h2>{_ul(prob)}</section><div class="arrow" aria-hidden="true">→</div>'
                  f'<section class="vd-box"><h2 class="vd-section-title">해결 방안 (To-Be)</h2><div class="vd-agenda" style="gap:16px">{tobe}</div></section></div>',
                  _sec('결정 사항', _decisions_html(d), len(d.get('decisions', []))), _sec('이슈업', _issues_html(d), len(d.get('issues', []))),
                  _act_sec(d, '액션 리스트'), _sec('다음 단계', _ul(d.get('next_steps')))]
    elif layout == 'D':
        # 긴 글(결론 · 방향)을 칸마다 나누면 폭을 늘려도 좁게 꺾인다(11-09 문서 DS 표 규칙): 한 칸에 안건 · 결론, 방향은 그 아래 sub 줄
        rows = ''.join(f'<tr><td><b>{_e(a.get("title"))}</b><br>{_e(a.get("conclusion"))}'
                       + (f'<span class="sub">방향: {_e("; ".join(_l(a.get("direction"))[:2]))}</span>' if _l(a.get('direction')) else '')
                       + f'</td><td class="nowrap" data-label="상태">{_chip(a.get("status"))}</td></tr>' for a in ag)
        dec = ''.join(f'<li>{_e(x.get("what"))}</li>' for x in d.get('decisions', []))
        act = ''.join(f'<li>{_e(a.get("task"))}<br><span style="color:var(--doc-muted);font-size:13px">{_e(a.get("owner") or "미정")} · {_e(a.get("due") or "미정")}</span></li>' for a in _acts(d))
        iss = ''.join(f'<li style="list-style:none;margin-left:-1.15em">{_chip(i.get("kind"))} {_e(i.get("item"))}</li>' for i in d.get('issues', []))
        parts += [_summary(d, '요약'),
                  _sec('안건별 결론', f'<div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>안건 · 결론</th><th>상태</th></tr></thead><tbody>{rows}</tbody></table></div>', len(ag)),
                  f'<div class="vd-cols"><section class="vd-box"><h2 class="vd-section-title">{_title("결정", len(d.get("decisions", [])))}</h2><ul class="vd-list">{dec}</ul></section>'
                  f'<section class="vd-box"><h2 class="vd-section-title">{_title("할 일", len(d.get("actions", [])))}</h2><ul class="vd-list">{act}</ul></section>'
                  f'<section class="vd-box"><h2 class="vd-section-title">{_title("이슈", len(d.get("issues", [])))}</h2><ul class="vd-list" style="gap:8px">{iss}</ul></section></div>',
                  _sec('다음 단계', _ul(d.get('next_steps')))]
    else:   # A
        items = ''.join(_agenda_card(i, a) for i, a in enumerate(ag, 1))
        parts += [_summary(d, '핵심 요약'), _sec('배경', _ul(d.get('background'))), _sec('안건별 논의', f'<div class="vd-agenda">{items}</div>', len(ag)),
                  _sec('결정 사항', _decisions_html(d), len(d.get('decisions', []))), _act_sec(d, '액션 아이템'),
                  _sec('이슈업', _issues_html(d), len(d.get('issues', [])), '미결 · 확인 필요 · 리스크'),
                  _sec('다음 단계', _ul(d.get('next_steps')))]
    parts.append('<div class="vd-foot">녹음 받아쓰기로 자동 정리한 회의록입니다. 이름·숫자는 받아쓰기라 틀릴 수 있어요.</div>')
    return _dot_nobreak('<main class="vd-doc">' + '\n'.join(parts) + '</main>')


# 문서 한 장의 바깥(종이 둘레 여백). 공유용 파일 · 아티팩트 · 문서 DS 안내(gen.py)가 같이 쓴다.
PAGE_CSS = ('body{margin:0;background:var(--doc-bg)}'
            '.vd-page{padding-block:28px 48px;padding-left:max(16px, env(safe-area-inset-left, 0px));padding-right:max(16px, env(safe-area-inset-right, 0px))}')


def ds_css():
    return (_HERE / 'doc_ds.css').read_text()


def ds_version():
    """doc_ds.css 첫 줄 '/* doc-ds 4 */' 의 판 번호(gen.py 가 적는다)."""
    m = re.search(r'doc-ds (\S+) \*/', ds_css()[:200])
    return m.group(1) if m else '?'


def ds_mark():
    """문서 DS 로 만든 페이지 표식. 게시 직전 검사(doc-ds 스킬)가 이것을 본다. 지우지 않는다."""
    return f'<meta name="doc-ds" content="{ds_version()}">'


def compact_css(css, extra=''):
    """옮겨 적기 쉬운 CSS(모양은 같다): 주석 · 빈칸을 빼고, CSS 와 extra(본문 HTML) 어디서도 안 부르는 변수(--이름) 선언을 뺀다."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    decl = re.compile(r'(--[\w-]+)\s*:\s*([^;{}]*);?')
    vals = {}
    for n, v in decl.findall(css):
        vals.setdefault(n, []).append(v)
    used = set(re.findall(r'var\((--[\w-]+)', decl.sub('', css) + extra))
    todo = list(used)
    while todo:
        for v in vals.get(todo.pop(), []):
            for n in re.findall(r'var\((--[\w-]+)', v):
                if n not in used:
                    used.add(n); todo.append(n)
    css = decl.sub(lambda m: m.group(0) if m.group(1) in used else '', css)
    css = re.sub(r'\s+', ' ', css)
    css = re.sub(r'\s*([{};,>])\s*', r'\1', css)
    return css.replace(';}', '}').strip()


def _short_svg(svg):
    """로고 좌표를 소수 첫째 자리로 반올림(115x25 그림을 20px 높이로 그려 0.1 은 0.08px, 눈에 차이 없음).
    Claude 가 옮겨 적을 때 긴 숫자에서 글자가 바뀌던 것(11-07 시험: 9.69 → 9.690)을 줄인다."""
    def r1(m):
        x = f'{float(m.group()):.1f}'.rstrip('0').rstrip('.')
        return '0' if x in ('-0', '') else x
    return re.sub(r'-?\d+\.\d+', r1, svg)


def to_html(d, layout, title, when, length, artifact=False, font_dir=None):
    """공유용 회의록 한 파일. artifact=True 면 아티팩트 페이지 규칙(바깥 html·head·body 없이, 안전 영역 여백)."""
    css = ds_css() + '\n' + font_faces(font_dir)
    doc = f'<div class="vd-page">{body_html(d, layout, when, length)}</div>'
    if artifact:
        return (f'<title>{_e(title)} 회의록 {layout}</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n{ds_mark()}\n'
                f'<style>{css}\n{PAGE_CSS}</style>\n{doc}\n')
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'{ds_mark()}<title>{_e(title)} 회의록</title><style>{css}\n{PAGE_CSS}</style></head><body>{doc}</body></html>')


def artifact_page(d, layout, title, when, length):
    """Claude(데스크톱 앱)가 그대로 옮겨 HTML 아티팩트로 만드는 회의록 한 장(업무 비서 연결 minutes_html).
    공유용 파일(to_html)과 마크업 · 문서 DS CSS 가 같다. 옮겨 적기 쉽게 CSS 를 줄이고 로고 좌표를 줄였고,
    글꼴 파일은 넣지 않는다(1MB 라 옮겨 적을 수 없음. 아티팩트에서는 Pretendard 대신 시스템 글꼴)."""
    body = body_html(d, layout, when, length)
    if _logo():
        body = body.replace(_logo(), _short_svg(_logo()))
    css = compact_css(ds_css(), body) + PAGE_CSS
    return ('<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'<meta name="claude:viewport-fit-sides" content="cover">{ds_mark()}<title>{_e(title)} 회의록</title>\n'
            f'<style>{css}</style></head>\n<body><div class="vd-page">{body}</div></body></html>\n')


# 회의록 틀 예시용 가짜 회의(실제 기록 아님)
SAMPLE = {
    'title': '예시: 접수 화면 개편 범위 정리', 'type': '의사결정', 'purpose': '이번 단계 개발 범위와 담당 확정',
    'participants': [{'name': '나', 'role': '방향 결정'}, {'name': '기획 담당', 'role': '안 보고'}, {'name': '개발 담당'}],
    'summary': ['이번 단계는 접수 화면 입력칸 정리까지', '자동 추천은 다음 단계로 미룸', '데이터 이관 담당 미정(확인 필요)'],
    'decisions': [{'what': '이번 단계 범위는 입력칸 정리까지', 'why': '일정 2주 안에 끝낼 수 있는 범위', 'by': '나 결정'}],
    'actions': [{'task': '입력칸 정리안 확정해 공유하기', 'owner': '기획 담당', 'due': '2026-11-10', 'done_when': '정리안 공유 완료'},
                {'task': '개발 일정 회신 받기', 'owner': '나', 'due': '미정'}],
    'issues': [{'kind': '확인 필요', 'item': '데이터 이관 담당 미정', 'owner': '나', 'ask_to': '개발 담당'},
               {'kind': '리스크', 'item': '2주 일정이 빠듯함', 'owner': '개발 담당'}],
    'agenda': [{'title': '이번 단계 범위', 'status': '결정', 'as_is': ['입력칸이 많아 접수가 느림'], 'problem': ['같은 값을 두 번 입력'],
                'direction': ['중복 입력칸 없애기'], 'conclusion': '입력칸 정리까지만 이번 단계로'},
               {'title': '자동 추천', 'status': '보류', 'discussion': ['정확도 검증 필요'], 'conclusion': '다음 단계에서 다시 논의'}],
    'background': ['접수팀 요청으로 시작'],
}


def template_md(layout='B'):
    """회의록 틀(11-06 확정 모양) 안내 MD. gen.py 가 tools/va/minutes_template.md 로 쓰고, 회귀 시험이 같은지 본다."""
    sample = body_html(SAMPLE, layout, '2026-11-06 (금) 15:00', '20분')
    if _logo():
        sample = sample.replace(_logo(), _short_svg(_logo()))
    return f"""# 회의록 틀 (작성자 기본값: 양식 {layout} {LAYOUTS[layout]} + 문서 DS {ds_version()}판)

> `tools/doc-ds/gen.py` 가 `tools/va/minutes.py` 로 만든다. 손으로 고치지 않는다.
> 업무 비서의 회의록은 Mac 이 이 틀로 이미 그려 둔다(연결 도구 `minutes_html`, 공유용 파일 `va share`). 그것이 있으면 고치지 말고 그대로 쓴다.
> 아래는 틀을 손으로 따라 만들 때(완성본이 없을 때)의 기준이다. 쪽 바깥은 문서 DS 안내의 "페이지 틀".

## 순서 (양식 {layout})
1. 문서 머리: 로고(있으면) · '회의록 · 양식 {layout}' · 제목 · 일시 / 길이 / 성격 · 참석 이름 칩(역할은 '역할 보기' 펼치기) · 목적
2. 결론: 요약 상자, 3줄 이내
3. 정한 것: 결정 목록, 줄마다 근거 · 누가
4. 할 일: 표(할 일 · 담당 · 기한), 내 할 일('나') 먼저 · 왼쪽 강조 막대, 빈 값은 흐린 '미정', 섹션 제목에 '내 할 일 k'
5. 확인할 것: 표(구분 칩 · 내용 · 누가 → 누구에게)
6. 안건별 결론: 안건 이름 + 상태 칩 + 결론 한 줄
7. 배경과 안건 상세: 펼치기 막대 안에 배경 목록과 번호 안건 카드(현황 · 문제 · 논점 · 방향 칸, 결론 상자)
8. 꼬리말: 받아쓰기로 자동 정리했다는 한 줄

## 지키는 것
- 회의록에 있는 내용만 쓴다. 지어내거나 줄이거나 덧붙이지 않는다.
- 녹음 시각(분:초) · 화자 라벨(A · B) · 긴 줄표는 쓰지 않는다. 이름을 모르면 역할로.
- 상태 칩 낱말은 결정 · 보류 · 확인 필요 · 미결 · 리스크 다섯 가지.

## 예시 마크업 (가짜 회의, `<main class="vd-doc">` 부분)
```html
{sample}
```
"""
