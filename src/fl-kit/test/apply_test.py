"""시험 나(12-24 지휘자): 저장된 안을 사본 파일에 실제로 반영해 앞뒤를 견준다.
- 바뀌거나 지워지거나 더해진 줄이 모두 보고서에 글자 그대로 있어야 하고, 보고서가 말한 것 말고는 바뀌지 않아야 한다.
- 반영은 두 가지로: 저장된 안의 칸(지금 줄 · 바꿀 줄 · 줄일 줄)을 그대로 따른 것과 full(실제로 바뀔 줄 전체)을 따른 것. 둘이 다르면 떨어진다.
- 줄고침 · 줄더함 · 지우기 · 합치기 · 되돌리기 · 훅으로 × 줄일 줄 여러 모양 × 상한 넘음/안 넘음 × 지금 줄을 적은 모양(전체 · 앞 · 가운데 · 끝 일부 · 틀리게 · 빈칸 · 여러 줄에 있는 글 · 줄 번호 틀림 · 들여쓴 줄 · 긴 줄표 줄 · 아주 긴 줄).
쓰는 법: python3 -I test/apply_test.py [--src <코드 폴더>]   (모델을 부르지 않음)
"""
import collections
import itertools
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(sys.argv[sys.argv.index('--src') + 1]) if '--src' in sys.argv else os.path.dirname(HERE)
HOME = os.path.realpath(tempfile.mkdtemp(prefix='fl-apply-'))
os.environ.update(AGENT_HOME=os.path.join(HOME, 'a'), HOME=HOME)
sys.path.insert(0, os.path.join(SRC, 'tools'))
import shutil  # noqa: E402
shutil.copytree(os.path.join(SRC, 'config'), os.path.join(HOME, 'a', 'config'))
os.makedirs(os.path.join(HOME, 'a', 'state', 'nightly'))
import common as C  # noqa: E402
import nightly as N  # noqa: E402

DASH = chr(0x2014)
LONG = '- 긴 줄은 이렇게 쓴다. ' + '표와 글을 섞어 적고 끝에 출처를 붙인다. ' * 90 + '마지막은 요약으로 닫는다'
BASE = ['# 규칙', '', '- 답은 한국어로 쓴다. 표로 정리한다. 끝말은 해요체로', '- 제목은 짧게', '  - 하위 항목은 두 칸 들여 쓴다. 표는 세 칸까지', '- 표는 짧게', '- 그림은 작게', '- 표는 짧게',
        f'- 메모는 줄로 쓴다 {DASH} 표가 나으면 표로', LONG, '- 운영 배포는 사용자 승인 뒤에만 한다. 결과는 표로 보고한다', '- 끝 줄은 비우지 않는다',
        '- 보고는 김민수 대리에게 먼저 보낸다. 문의는 help@corp.co.kr 또는 010-2345-6789 로 받는다', '- 입금은 국민은행 123456-01-123456 로 받고 카드 1234-5678-9012-3456 은 시험용이다']  # 규칙 파일에 이미 있는 이름 · 메일 · 전화 · 번호는 그대로 두어야 함


def file_of(over):
    d = os.path.join(HOME, 'over' if over else 'small')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'CLAUDE.md')
    lines = BASE + [f'- 채우는 줄 {k}번은 그대로 둔다' for k in range(110 if over else 0)]
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return p


def cut(lines, n, old):
    """줄 번호 n(1부터)에서 old(여러 줄일 수 있음)를 찾아 (첫 줄, 끝 줄) 0부터. 줄 번호가 안 맞으면 하나뿐인 자리. 못 찾으면 None."""
    w = C.strip_dashes(old).split('\n')
    same = lambda i: [C.strip_dashes(x) for x in lines[i:i + len(w)]] == w  # noqa: E731
    if isinstance(n, int) and n > 0 and same(n - 1):
        return n - 1, n - 1 + len(w)
    at = [i for i in range(len(lines)) if same(i)]
    return (at[0], at[0] + len(w)) if len(at) == 1 else None


def apply(text, p, use_full):
    """안 하나를 반영한 글. 못 찾으면 그 몫은 바꾸지 않는다."""
    lines, act, f = text.split('\n'), p['action'], p.get('full') or {}
    if act == '훅으로':
        return text
    ops, t = [], p.get('trim') if isinstance(p.get('trim'), dict) else {}
    if act == '줄더함':
        n = p.get('line') if isinstance(p.get('line'), int) and p.get('line') else len(lines)
        ops.append((n, n, p['new'].split('\n')))
    else:
        was = (f.get('real') if f.get('how') == '다름' else f.get('old')) if use_full else p.get('old')
        at = cut(lines, f.get('line') if use_full else p.get('line'), was or '') if was else None
        if at:
            new = f.get('new') if use_full else p.get('new')
            ops.append((*at, new.split('\n') if str(new or '').strip() else []))
    x = f.get('trim') or {}
    if x if use_full else t:
        was = (x.get('real') if x.get('how') == '다름' else x.get('old')) if use_full else t.get('old')
        at = cut(lines, x.get('line') if use_full else t.get('line'), was or '') if was else None
        if at:
            new = x.get('new') if use_full else t.get('new')
            ops.append((*at, new.split('\n') if str(new or '').strip() else []))
    for a, b, new in sorted(ops, reverse=True):
        lines[a:b] = new
    return '\n'.join(lines)


def said(rep):
    """보고서의 안 절이 말하는 것: (지금 · 줄일 줄 모음, 바꿀 글 모음)."""
    s = rep.split('### P1 ')[1].split('\n답 기록')[0]
    gone, come = [], []
    m = re.search(r'^- 지금: ([\s\S]*?)\n- 바꿀 글: ', s, re.M)
    gone += m.group(1).split('\n') if m else []
    m = re.search(r'^- 바꿀 글: ([\s\S]*?)\n- ', s, re.M)
    if m and m.group(1) not in ('(지움)', '(이 줄을 지움)'):
        come += m.group(1).split('\n')
    m = re.search(r'^- (?:함께 지울 줄|줄일 줄): \S+줄 "([\s\S]*?)"(?: → (?:"([\s\S]*?)"$|(.*)))?$', s, re.M)
    if m:
        gone += m.group(1).split('\n')
        come += m.group(2).split('\n') if m.group(2) else []
        if (m.group(3) or '').startswith('하위 문서로 옮김') and not m.group(3)[len('하위 문서로 옮김'):].strip():
            come.append('옮길 곳 없는 옮김')
    return s, gone, come


def fits(line, shown):
    """보고서에 글자 그대로 있나. 잘렸으면 「전체 N자, 줄 전체가 바뀜」이 붙어 있어야 한다."""
    line = C.strip_dashes(line)
    for x in shown:
        m = re.fullmatch(r'([\s\S]*)…\(전체 ([\d,]+)자, 줄 전체가 바뀜\)', x)
        if x == line or (m and line.startswith(m.group(1)) and int(m.group(2).replace(',', '')) == len(line)):
            return True
    return False


OLDS = {'전체': (3, BASE[2]), '앞 일부': (3, '- 답은 한국어로 쓴다.'), '가운데 일부': (3, '표로 정리한다.'), '끝 일부': (3, '끝말은 해요체로'), '불릿 없이': (4, '제목은 짧게'), '틀리게 옮김': (7, '- 그림은 아주 작게'),
        '빈칸': (7, ''), '여러 줄 · 번호 맞음': (8, '- 표는 짧게'), '여러 줄 · 번호 틀림': (4, '- 표는 짧게'), '번호 틀림 · 전체': (7, BASE[2]), '번호 없음 · 일부': (0, '표로 정리한다.'), '들여쓴 줄 전체': (5, '- 하위 항목은 두 칸 들여 쓴다. 표는 세 칸까지'),
        '들여쓴 줄 일부': (5, '표는 세 칸까지'), '긴 줄표 줄': (9, C.strip_dashes(BASE[8])), '긴 줄표 줄 일부': (9, '표가 나으면'), '아주 긴 줄': (10, C.strip_dashes(LONG)), '아주 긴 줄 일부': (10, '마지막은 요약으로 닫는다'), '두 줄': (6, '- 표는 짧게\n- 그림은 작게'),
        '없는 글 · 없는 줄': (999, '- 없는 글'), '지키는 줄 일부': (11, '결과는 표로 보고한다'),
        '이름 든 줄': (13, BASE[12]), '이름 든 줄 일부': (13, '김민수 대리에게 먼저'),
        '번호 든 줄': (14, BASE[13]), '번호 든 줄 일부': (14, '국민은행 123456-01-123456 로 받고')}
NEWS = {'온전한 줄': '- 새로 쓴 줄은 이렇게 짧게 적는다', '일부만': '새로 쓴 글', '빈 글': ''}
TRIMS = {'없음': {}, '빈 객체 아닌 빈 값': {'line': 0, 'old': '', 'new': '', 'to': ''}, '줄 전체 지움': {'line': 7, 'old': '- 그림은 작게', 'new': ''}, '일부 지움': {'line': 3, 'old': '답은 한국어로 쓴다.', 'new': ''}, '일부 바꿈': {'line': 5, 'old': '두 칸 들여', 'new': '들여'},
         '줄 전체 줄임': {'line': 3, 'old': BASE[2], 'new': '- 답은 한국어 표로'}, '옮김(없는 문서)': {'line': 7, 'old': '- 그림은 작게', 'new': '', 'to': 'docs/none.md'}, '옮김(있는 문서)': {'line': 7, 'old': '- 그림은 작게', 'new': '', 'to': 'docs/more.md'},
         '여러 줄 · 번호 틀림': {'line': 4, 'old': '- 표는 짧게', 'new': ''}, '없는 글': {'line': 0, 'old': '- 이런 줄은 없다', 'new': ''}, '글 틀림 · 번호 있음': {'line': 7, 'old': '- 그림은 몹시 작게', 'new': ''}, '아주 긴 줄': {'line': 10, 'old': '표와 글을 섞어', 'new': ''},
         '빈 옮김': {'line': 7, 'old': '- 그림은 작게', 'new': '', 'to': ''}, '지키는 줄': {'line': 11, 'old': '결과는 표로 보고한다', 'new': ''}, '글로 냄': '7줄을 지운다', '이름 든 줄': {'line': 13, 'old': BASE[12], 'new': '- 보고는 김민수 대리에게 보낸다'}, '번호 든 줄': {'line': 14, 'old': BASE[13], 'new': '- 입금은 국민은행 123456-01-123456 로 받는다'}, '이름 든 줄 일부': {'line': 13, 'old': '문의는 help@corp.co.kr 또는 010-2345-6789 로 받는다', 'new': ''}}


def main():
    fails, n, kinds = collections.defaultdict(list), 0, collections.Counter()
    for over in (False, True):
        md = file_of(over)
        os.makedirs(os.path.join(os.path.dirname(md), 'docs'), exist_ok=True)
        open(os.path.join(os.path.dirname(md), 'docs', 'more.md'), 'w').close()
        text = open(md, encoding='utf-8').read()
        assert bool(C.over_cap(md)) == over
        for act, (on, (line, old)), (nn, new), (tn, trim) in itertools.product(('줄고침', '줄더함', '지우기', '합치기', '되돌리기', '훅으로'), OLDS.items(), NEWS.items(), TRIMS.items()):
            if act == '줄더함' and not new:
                continue
            n += 1
            p = {'pid': 'P1', 'cause': '규칙없음', 'action': act, 'file': md, 'line': line, 'old': old, 'new': new, 'why': '시험', 'ids': [], 'directive': '', 'trim': json.loads(json.dumps(trim))}
            p['trim'] = C.one_trim(p)  # 밤 실행의 own_files 와 같게
            cls = {'items': [], 'proposals': [p]}
            N.mark_guard(cls, lambda s: None)
            cls = N.cap_filter(cls, {}, lambda s: None, {}, ())
            if hasattr(N, 'settle_all'):
                N.settle_all(cls, lambda s: None)
            if not cls['proposals']:  # 버렸거나 상한으로 뺀 안은 나가지 않음
                kinds['안 냄'] += 1
                continue
            for q in cls['proposals']:
                q['key'] = 'k'
                getattr(C, 'place', dict)(q)  # 밤 실행이 보고서 앞에 하는 것과 같게
            cls = getattr(C, 'safe', C.strip_dashes)(cls)  # 밤 실행과 같게: 가린 안으로 보고서와 파일을 만든다
            rep = N.render_report('2026-12-24', {'msgs': [], 'res': {}, 'cls': cls, 'cost': collections.defaultdict(int), 'extra': {}}, False)[0]
            q = json.loads(json.dumps(getattr(C, 'safe', C.strip_dashes)(cls), ensure_ascii=False))['proposals'][0]  # 저장된 안
            where = f'{act} · {on} · 새 글 {nn} · 줄일 줄 {tn} · 상한 {"넘음" if over else "안 넘음"}'
            s, gone, come = said(rep)
            a, b = apply(text, q, False), apply(text, q, True)
            if C.strip_dashes(a) != C.strip_dashes(b):
                fails['저장된 안의 칸과 full 이 다르게 바뀜'].append(where)
            for name, after in (('안의 칸', a), ('full', b)):
                x, y = collections.Counter(text.split('\n')), collections.Counter(after.split('\n'))
                lost, more = list((x - y).elements()), list((y - x).elements())
                kinds['바뀜' if lost or more else '안 바뀜'] += name == 'full'
                miss = [l for l in lost if not fits(l, gone)] + [l for l in more if not fits(l, come)]
                if miss:
                    fails[f'보고서에 없는 줄이 바뀜({name})'].append(f'{where} | {miss[0][:50]!r}')
                # 보고서가 말한 것은 실제로 바뀌어야 함(바뀔 줄이 없다고 적은 안은 빼고, 앞뒤가 같은 글이면 그대로여도 됨)
                if '바뀔 줄이 없음' not in s and act != '훅으로':
                    have = [C.strip_dashes(l) for l in lost + more]
                    same = set(gone) & set(come)
                    idle = [l for l in gone + come if l.strip() and l not in same and not any(fits(h, [l]) for h in have)]
                    if idle:
                        fails[f'보고서가 말했는데 안 바뀜({name})'].append(f'{where} | {idle[0][:50]!r}')
            if '하위 문서로 옮김 \n' in s + '\n' or '옮길 곳 없는 옮김' in come:
                fails['옮길 곳이 빈 「옮김」'].append(where)
    print(f'경우 {n:,}개: 반영하면 바뀜 {kinds["바뀜"]:,} · 바뀔 줄 없음(훅으로 · 못 찾음) {kinds["안 바뀜"]:,} · 내지 않음 {kinds["안 냄"]:,}')
    for k, v in fails.items():
        print(f'실패 {len(v):,} | {k} | 예: ' + ' // '.join(v[:3]))
    print('통과' if not fails else f'실패 | {len(fails)}종 · {sum(map(len, fails.values())):,}건')
    shutil.rmtree(HOME, ignore_errors=True)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
