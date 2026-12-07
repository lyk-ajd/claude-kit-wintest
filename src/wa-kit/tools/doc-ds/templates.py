"""문서 유형별 틀: 보고서 · 분석, 검토 · 설명. 문서 DS 부품(vd-*)만으로 짠다.
gen.py 가 불러서 MD(순서 · 지키는 것 · 예시 마크업)로 내보낸다. 회의록 틀은 tools/va/minutes.py 가 만든다.
예시 내용은 모두 가짜다(틀 모양을 보여 주려는 것)."""

TYPES = {'minutes': '회의록', 'report': '보고서 · 분석', 'review': '검토 · 설명'}


def ul(items):
    return '<ul class="vd-list">' + ''.join(f'<li>{x}</li>' for x in items) + '</ul>'


def chip(kind, text):
    return f'<span class="vd-chip is-{kind}">{text}</span>'


def head(kind, sub, title, meta):
    """meta: (이름, 값, 한 줄 전체?) 목록."""
    wide_cls = ' class="wide"'
    cells = ''.join(f'<div{wide_cls if wide else ""}><dt>{k}</dt><dd>{v}</dd></div>' for k, v, wide in meta)
    return (f'<div class="vd-eyebrow"><b>{kind}</b><span>{sub}</span></div>\n'
            f'<header class="vd-head"><h1 class="vd-title">{title}</h1>\n<dl class="vd-meta">{cells}</dl></header>\n')


def section(title, inner, n=None, sub=None):
    t = title + (f'<span class="n">{n}</span>' if n is not None else '') + (f'<span class="sub">{sub}</span>' if sub else '')
    return f'<section class="vd-section"><h2 class="vd-section-title">{t}</h2>{inner}</section>\n'


def summary(lines):
    return section('핵심 결론', f'<div class="vd-summary">{ul(lines)}</div>')


def decisions(rows):
    return '<ul class="vd-decisions">' + ''.join(f'<li><span class="what">{w}</span><span class="why">{y}</span></li>' for w, y in rows) + '</ul>'


def table(heads, rows):
    """rows: 칸 목록. 첫 칸은 본문, 나머지는 짧은 칸(nowrap). 칸 값이 None 이면 흐린 '미정'."""
    th = ''.join(f'<th>{h}</th>' for h in heads)
    none = '<span class="muted">미정</span>'
    body = ''
    for r in rows:
        cells = f'<td>{r[0]}</td>' + ''.join(
            f'<td class="nowrap" data-label="{h}">{v if v is not None else none}</td>' for h, v in zip(heads[1:], r[1:]))
        body += f'<tr>{cells}</tr>'
    return f'<div class="vd-table-wrap"><table class="vd-table"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def item(num, title, state, rows, conclusion):
    """번호 카드: rows 는 (칸 이름, 줄 목록)."""
    kv = ''.join(f'<div class="k">{k}</div><div class="v">{ul(v)}</div>' for k, v in rows)
    return (f'<div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">{num}</span>{title} {chip(*state)}</h3>'
            f'<div class="vd-rows">{kv}</div><div class="vd-callout"><span class="k">결론</span><p>{conclusion}</p></div></div>')


def details(name, hint, inner):
    return (f'<details class="vd-details"><summary><span class="t">{name}<span class="hint">{hint}</span></span>'
            '<span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary>'
            f'<div class="vd-details-body">{inner}</div></details>')


def foot(text):
    return f'<div class="vd-foot">{text}</div>'


def report_body():
    meta = [('작성일', '2026-11-07 (토)', False), ('범위', '최근 6개월 상담 신청', False), ('근거', '내부 지표 3 · 기사 4', False),
            ('목적', '상담 신청 감소 원인과 우선 손볼 곳 정리', True)]
    topics = (item(1, '유입은 그대로, 신청 화면에서 이탈', ('check', '확인 필요'),
                   [('현황', ['방문 수는 6개월 동안 비슷', '신청 화면 이탈이 9월부터 늘어남']),
                    ('근거', ['신청 화면 이탈률 38% → 51%(10월 퍼널 지표)', '같은 기간 광고비 변화 없음']),
                    ('해석', ['9월 신청 화면 개편 뒤 입력 칸이 늘어난 것과 시점이 맞음'])],
                   '원인 후보 1순위는 신청 화면 개편, 칸 수 비교로 확인 필요')
              + item(2, '경쟁사 가격 인하 영향은 작음', ('done', '결정'),
                     [('현황', ['경쟁사 두 곳이 10월에 가격 인하']),
                      ('근거', ['인하 전후 우리 신청 수 차이 없음(10월 1주 대 4주)']),
                      ('해석', ['감소는 9월에 먼저 시작돼 가격 인하보다 앞섬'])],
                     '가격 대응보다 신청 화면을 먼저 손본다'))
    body = (head('보고서 · 분석', '예시', '상담 신청 감소 원인 분석', meta)
            + summary(['상담 신청 감소는 유입이 아니라 신청 화면 이탈 탓', '9월 신청 화면 개편 시점과 겹침(확인 필요)',
                       '먼저 입력 칸 줄이기, 가격 대응은 보류'])
            + section('판단과 근거', decisions([('감소 원인은 신청 화면 이탈', '근거: 퍼널 지표, 방문 수는 비슷 · 믿을 만한 정도 높음'),
                                                ('경쟁사 가격 인하는 주원인 아님', '근거: 감소 시작이 인하보다 한 달 앞섬 · 믿을 만한 정도 중간')]), n=2)
            + section('주제별 분석', f'<div class="vd-agenda">{topics}</div>', n=2)
            + section('숫자 비교', table(['구분', '8월', '10월'], [['방문 수', '10.2만', '10.0만'], ['신청 화면 이탈률', '38%', '51%']]))
            + section('리스크 · 확인 필요', table(['내용', '구분'], [
                ['개편 전후 입력 칸 수가 정말 늘었는지<span class="sub">확인: 개편 전후 화면 기록을 나란히 놓고 칸 수 세기</span>', chip('check', '확인 필요')],
                ['모바일만의 문제일 가능성<span class="sub">확인: 기기별 이탈률을 8월과 10월로 나눠 보기</span>', chip('risk', '리스크')]]), n=2)
            + section('다음 행동', table(['할 일', '담당', '기한'], [['신청 화면 입력 칸 수 개편 전후 비교', '기획 담당', '2026-11-12'],
                                                                     ['칸 줄인 시안으로 작은 시험', None, None]]), n=2)
            + details('근거 장부', '근거 3', table(['내용', '출처', '믿을 만한 정도'], [
                ['방문 수 8월 10.2만, 10월 10.0만', '내부 퍼널 지표', '높음'], ['신청 화면 이탈률 38% → 51%', '내부 퍼널 지표', '높음'],
                ['경쟁사 두 곳 10월 가격 인하', '각 사 가격 공지', '중간']]))
            + details('조사 방법 · 출처', '지표 3 · 기사 4', ul(['내부 퍼널 지표: 2026-05 ~ 2026-10', '경쟁사 가격: 각 사 공지 4건']))
            + foot('예시 보고서입니다. 숫자는 틀 모양을 보여 주려는 가짜 값이에요.'))
    return f'<main class="vd-doc">\n{body}\n</main>'


def review_body():
    meta = [('대상', '상담 신청 화면 개편안', False), ('기준일', '2026-11-07 (토)', False), ('판정', chip('check', '확인 필요'), False),
            ('요청', '개편안을 이번 달에 내도 되는지 검토', True)]
    flow = ('<div class="vd-flow"><section class="vd-box"><h2 class="vd-section-title">지금</h2>' + ul(['신청 화면 한 장에 입력 칸 9개', '전화번호 확인을 맨 끝에'])
            + '</section><span class="arrow" aria-hidden="true">→</span><section class="vd-box"><h2 class="vd-section-title">바꾼 뒤</h2>'
            + ul(['한 화면에 한 질문, 칸 4개', '전화번호 확인을 맨 앞에']) + '</section></div>')
    items = (item(1, '입력 칸 줄이기', ('done', '문제 없음'),
                  [('현황', ['칸 9개 중 5개는 상담 뒤에 받아도 되는 정보']), ('제안', ['5개는 상담 중 확인으로 옮김'])],
                  '그대로 진행')
             + item(2, '전화번호 확인 위치', ('risk', '리스크'),
                    [('현황', ['맨 앞에서 인증하면 시작부터 이탈할 수 있음']), ('문제', ['인증 실패 시 되돌아갈 길이 없음']),
                     ('제안', ['인증은 마지막 단계로 두고 번호만 먼저 받기'])],
                    '바꾼 뒤 안에서 이 부분만 고쳐서 진행'))
    body = (head('검토 · 설명', '예시', '상담 신청 화면 개편안 검토', meta)
            + summary(['개편 방향은 맞음, 이번 달 진행 가능', '전화번호 인증 위치만 고쳐서 진행', '시험 기간 2주 뒤 이탈률로 다시 판단'])
            + section('한눈에', flow)
            + section('검토 항목', f'<div class="vd-agenda">{items}</div>', n=2)
            + section('정할 것', decisions([('인증을 마지막 단계로 둘지', '근거: 시작 이탈 위험 · 정할 사람: 기획 담당')]), n=1)
            + section('다음 단계', table(['할 일', '담당', '기한'], [['인증 위치 고친 시안', '기획 담당', '2026-11-10'], ['2주 시험 뒤 이탈률 비교', None, None]]), n=2)
            + details('자세한 설명', '용어 2', ul(['이탈률: 화면에 들어온 사람 중 신청을 끝내지 않은 비율', '한 화면 한 질문: 칸 하나씩 차례로 묻는 방식']))
            + foot('예시 검토 문서입니다. 내용은 틀 모양을 보여 주려는 가짜예요.'))
    return f'<main class="vd-doc">\n{body}\n</main>'


REPORT = {
    'title': '보고서 · 분석 틀', 'kind': 'report', 'body': report_body,
    'when': '조사 · 분석 · 현황 보고 · 리서치 결과처럼 "무엇을 알아냈고 그래서 어떻게 하나" 를 전하는 문서.',
    'order': [
        "문서 머리: '보고서 · 분석' 표시(뒤 span 은 짧은 분류, 예: 리서치 · 현황 · 사업성) · 제목 · 작성일 / 범위 / 근거 수(예: 근거 233 · 출처 73) · 목적(한 줄 전체)",
        '핵심 결론: 요약 상자, 3줄 이내. 결론과 그래서 할 일',
        '판단과 근거: 결정 목록. 줄마다 판단(굵게) + 근거 · 믿을 만한 정도',
        '주제별 분석: 번호 카드 하나에 주제 하나(현황 · 근거 · 해석 칸, 결론 상자), 상태 칩',
        '숫자 비교: 표(있을 때만). 차트 부품은 아직 없다. 그림이 꼭 필요하면 만들지 말고 사용자에게 부품을 제안',
        '리스크 · 확인 필요: 표(내용 · 구분 칩). 확인 방법은 따로 열을 두지 않고 내용 칸 아래 span.sub 줄("확인: …")로 쓴다(긴 글이 두 칸에 나뉘면 폭을 늘려도 깨져 보인다)',
        '다음 행동: 표(할 일 · 담당 · 기한), 빈 값은 흐린 미정',
        '근거 장부 · 조사 방법 · 출처: 문서 맨 끝 펼치기 막대 안에(여러 개 가능). 긴 근거 장부는 펼치기 안 표(내용 · 출처 · 믿을 만한 정도, 번호 없이), 출처는 목록',
        '꼬리말: 누가 · 어떻게 만들었는지, 기준일 한 줄',
    ],
    'keep': [
        '결론이 맨 위다. 조사한 순서대로 늘어놓지 않는다.',
        '숫자 · 고유명사에는 근거를 붙이고, 확실하지 않으면 "(확인 필요)".',
        '본문에는 근거 번호(C1 · S2 같은 것)를 쓰지 않는다. 출처가 필요하면 짧은 출처 이름(예: "11-23 서치콘솔")을 쓰고, 근거 장부는 맨 끝 펼치기 안에. 링크 · 새 클래스는 쓰지 않는다(읽는 사람은 번호가 무엇인지 모르고 찾아보지도 않는다).',
        '상태 칩 낱말은 결정 · 보류 · 확인 필요 · 미결 · 리스크 다섯 가지. 사업성 같은 판정은 요약 상자에 글로 쓴다.',
        '원문 인용은 따옴표로 그대로 둬도 된다(개조식 예외).',
    ],
}

REVIEW = {
    'title': '검토 · 설명 틀', 'kind': 'review', 'body': review_body,
    'when': '안을 검토한 결과, 바뀌는 것 설명, 어떻게 동작하는지 설명, 코드 · 기획 리뷰처럼 "이것을 어떻게 볼 것인가" 를 전하는 문서.',
    'order': [
        "문서 머리: '검토 · 설명' 표시 · 제목 · 대상 / 기준일 / 판정 칩 · 요청(한 줄 전체)",
        '핵심 결론: 요약 상자, 3줄 이내. 판정과 조건',
        '한눈에: 지금 → 바꾼 뒤 두 상자(흐름). 설명 문서는 단계 흐름으로',
        '검토 항목: 번호 카드 하나에 항목 하나(현황 · 문제 · 제안 칸, 결론 상자), 상태 칩',
        '정할 것: 결정 목록. 줄마다 정할 것 + 근거 · 정할 사람',
        '다음 단계: 표(할 일 · 담당 · 기한)',
        '자세한 설명: 펼치기 막대 안에 용어 · 참고',
        '꼬리말: 기준일 · 만든 방법 한 줄',
    ],
    'keep': [
        '판정을 먼저 쓴다(그대로 진행 · 고쳐서 진행 · 보류).',
        '검토 항목 칩 낱말은 문제 없음(is-done) · 확인 필요(is-check) · 리스크(is-risk) · 보류(is-hold) 네 가지.',
        '설명 문서는 순서가 중요한 것만 흐름(vd-flow)으로, 나머지는 개조식 목록.',
    ],
}

COMMON_KEEP = [
    '부품은 문서 DS 의 `vd-*` 와 그 안의 도움 클래스(`k` · `v` · `n` · `sub` · `what` · `why` · `nowrap` · `muted` · `is-*` 등)만 쓴다. 자체 부품(`vr-*` 같은 새 접두사)을 만들지 않는다.',
    'CSS 만 넣고 끝내지 않는다. 위 순서의 머리 · 요약 상자 · 섹션 부품으로 짜야 DS 를 쓴 것이다.',
    '제목은 명사형 25자 안팎, 날짜는 메타로. `page.py --title`, `h1.vd-title`, 게시 제목을 같게.',
    '개조식, 결론 먼저. 긴 줄표 · 엔 대시 금지(바깥 출처 제목에 있어도 쉼표 · 물결로 바꾼다. 검사기가 막는다).',
]


def template_md(t):
    order = '\n'.join(f'{i}. {s}' for i, s in enumerate(t['order'], 1))
    keep = '\n'.join(f'- {s}' for s in t['keep'] + COMMON_KEEP)
    return (f"# {t['title']} (문서 DS 부품으로)\n\n> `tools/doc-ds/templates.py` 를 `gen.py` 가 MD 로 낸 것. 손으로 고치지 않는다.\n\n"
            f"## 언제\n{t['when']}\n\n## 순서\n{order}\n\n## 지키는 것\n{keep}\n\n"
            f"## 예시 마크업 (가짜 내용, `<main class=\"vd-doc\">` 부분)\n"
            f"`scripts/page.py --type {t['kind']}` 로 감싸면 완성 페이지가 된다.\n\n```html\n{t['body']()}\n```\n")
