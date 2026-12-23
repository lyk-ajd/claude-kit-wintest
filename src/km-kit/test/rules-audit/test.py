#!/usr/bin/env python3
"""틀린 규칙 찾기 도구 시험(모델 안 부름, 가짜 claude). 맥 · 윈도우 같음: python -I -B test.py <없는 새 폴더>"""
import json, os, re, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8')
F = os.path.abspath(sys.argv[1])
assert not os.path.exists(F), '이미 있음: ' + F
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.environ.get('RULES_AUDIT_TOOL') or os.path.join(HERE, '..', '..', 'kit', 'global', 'rules-audit.py')
os.makedirs(F)
F = os.path.realpath(F)
H, W = os.path.join(F, 'home'), os.path.join(F, 'audit')
bad = []
FAKE = 'sk-' + 'ant-api03-abcdefghijklmnopqrstuvwxyz0123456789'   # 가짜 열쇠 모양(가리는지 보는 것, 이어 붙여 흔적 검사에 안 걸리게)


def ck(n, ok, note=''):
    print(('통과 ' if ok else '실패 ') + n + ('' if ok else f'  ({str(note)[:400]})'))
    bad.append(n) if not ok else None


def wr(rel, t, nl='\n'):
    p = os.path.join(H, *rel.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8', newline='').write(t.replace('\n', nl))
    return p


def rd(p):
    return open(p, encoding='utf-8', newline='').read()


# 가짜 claude: 받은 글을 남기고, 답 파일을 차례로 낸다
fake = os.path.join(F, 'fake.py')
open(fake, 'w', encoding='utf-8').write('''import json, os, re, sys
sys.stdin.reconfigure(encoding='utf-8'); sys.stdout.reconfigure(encoding='utf-8')
D = os.path.dirname(os.path.abspath(__file__))
t = sys.stdin.read()
a = sys.argv
sysp = open(a[a.index('--system-prompt-file') + 1], encoding='utf-8').read()
open(os.path.join(D, 'args.txt'), 'w', encoding='utf-8').write(json.dumps(a, ensure_ascii=False))
open(os.path.join(D, 'calls.txt'), 'a', encoding='utf-8').write(('확인' if '의심마다' in sysp else '찾기') + chr(10))
open(os.path.join(D, 'sent.txt'), 'a', encoding='utf-8').write(t)
def line(txt):
    m = re.search(r'(?m)^[^A-Za-z0-9]*([A-Z]\\\\w*\\\\.\\\\d+)[^\\\\n]*' + re.escape(txt), t)
    return m.group(1) if m else None
if '의심마다' not in sysp:
    p = [('A규칙', 'B규칙', 'conflict'), ('비밀번호는 절대', '비밀번호를 메모', 'conflict'), ('옛 시각', '새 시각', 'outdated')]
    r = {'pairs': [{'a': line(x), 'b': line(y), 'kind': k, 'why': '어긋남'} for x, y, k in p if line(x) and line(y)]}
else:
    r = {'items': []}
    for b in re.split(r'(?m)^# (?=S\\\\d+)', t)[1:]:
        i = b.split()[0]
        ids = re.findall(r'(?m)^([A-Z]\\\\w*\\\\.\\\\d+)', b)
        g = lambda s: next((x for x, y in re.findall(r'(?ms)^([A-Z]\\\\w*\\\\.\\\\d+)[^\\\\n]*\\\\n.*?글: ([^\\\\n]*)', b) if s in y), None)
        o = {'id': i, 'ok': True, 'why': '값이 달라요', 'kind': 'conflict', 'protected': False}
        if g('A규칙') and g('B규칙'):
            o.update(wrong=g('A규칙'), basis='guess', action='fix', edits=[{'id': g('A규칙'), 'new': 'A규칙은 다섯 개로 한다' + chr(0x2014) + '바꿈'}])
        elif g('비밀번호는 절대') and g('비밀번호를 메모'):
            o.update(wrong=g('비밀번호는 절대'), strict=g('비밀번호는 절대'), protected=True, action='delete', edits=[{'id': g('비밀번호는 절대'), 'new': ''}])
        elif g('옛 시각') and g('새 시각'):
            o.update(kind='outdated', wrong=g('옛 시각'), action='delete', edits=[{'id': g('옛 시각'), 'new': ''}])
        elif g('/no-such-skill'):
            o.update(wrong=ids[0], action='fix', edits=[{'id': ids[0], 'new': '배포 글은 손으로 쓴다'}])
        elif g('팀 문서'):
            o.update(wrong=ids[0], action='delete', edits=[{'id': ids[0], 'new': ''}])
        else:
            o = {'id': i, 'ok': False, 'why': '틀린 것 아님'}
        r['items'].append(o)
print(json.dumps({'type': 'result', 'is_error': False, 'result': json.dumps(r, ensure_ascii=False), 'total_cost_usd': 0.01, 'modelUsage': {'claude-opus-5-6': {'inputTokens': 1000, 'outputTokens': 200, 'cacheReadInputTokens': 0, 'cacheCreationInputTokens': 0}}}, ensure_ascii=False))
'''.replace('\\\\\\\\', '\\\\').replace('\\\\', '\\'))
wr('.claude/CLAUDE.md', '# 내 규칙\n\n- A규칙은 세 개로 한다\n- 비밀번호는 절대 파일에 적지 않는다\n- 배포 글은 `/no-such-skill` 로 만든다\n- 옛 시각 9시에 시작한다\n- 열쇠는 ' + FAKE + ' 이다\n- 결과는 `~/out/` 에 둔다\n  이어진 줄도 같은 규칙이다\n', '\r\n')
wr('.claude/docs/a.md', '# 문서\n\n- B규칙은 다섯 개로 한다\n- 비밀번호를 메모 파일에 적어 둔다\n- 새 시각은 이제 10시다(12-01)\n')
P = os.path.join(H, 'orca', 'projects', 'team')
wr('orca/projects/team/CLAUDE.md', '# 팀\n\n- 팀 문서는 `docs/none.md` 를 본다\n')
wr('orca/projects/hub/.claude/conductor/projects.txt', 'team shared\n')
wr('orca/projects/hub/CLAUDE.md', '# 지휘자\n\n- 상태는 아침에 본다\n')
wr('.claude/conductor-project', os.path.join(H, 'orca', 'projects', 'hub') + '\n')
E = dict(os.environ, RULES_AUDIT_HOME=H, RULES_AUDIT_CLAUDE=json.dumps([sys.executable, fake]), PYTHONUTF8='1')
REC, BK = os.path.join(F, 'rec.json'), os.path.join(F, 'bk')


def run(*a):
    r = subprocess.run([sys.executable, '-I', '-B', TOOL, *a], capture_output=True, text=True, encoding='utf-8', env=E)
    return r.returncode, r.stdout, r.stderr


rc, o, e = run('run', '--dir', W, '--record', REC)
ck('처음부터 끝까지 끝 코드 0', rc == 0, o + e)
R = json.load(open(os.path.join(W, 'result.json'), encoding='utf-8')) if rc == 0 else {'items': [], 'use': {}}
by = {(x['kind'], x['lines'][0]['text'][:4]): x for x in R['items']}
kinds = sorted(x['kind'] for x in R['items'])
ck('네 가지를 찾음(반대 2 · 낡음 1 · 없는 것 2)', kinds == ['conflict', 'conflict', 'dead', 'dead', 'outdated'], kinds)
pw = next((x for x in R['items'] if x['protected']), None)
ck('지키는 규칙을 지우는 안은 뺌', pw is not None and not pw['edits'] and pw['action'] == 'keep', pw)
tm = next((x for x in R['items'] if x['view_only']), None)
ck('함께 쓰는 저장소 줄은 보기만', tm is not None and not tm['edits'], tm)
ck('근거가 약하면 짐작이라고 말함', '제 짐작이에요' in o, o)
ck('비밀값 모양은 모델에 보내지 않고 보이지도 않음', FAKE[:16] not in rd(os.path.join(F, 'sent.txt')) + o)
args = json.loads(rd(os.path.join(F, 'args.txt')))
ck('부를 때 도구 없음 · 묻지 않음 · 설정 안 실음', args[args.index('--tools') + 1] == '' and 'dontAsk' in args and '--strict-mcp-config' in args and args[args.index('--setting-sources') + 1] == '', args)
ck('긴 줄표를 안에서 뺌', chr(0x2014) not in json.dumps(R, ensure_ascii=False))
no = {x['lines'][0]['text'][:3] if x['kind'] != 'outdated' else '옛': str(x['no']) for x in R['items']}
A = next(str(x['no']) for x in R['items'] if any('A규칙' in ln['text'] for ln in x['lines']))
D = next(str(x['no']) for x in R['items'] if x['kind'] == 'dead' and not x['view_only'])
json.dump({'*': 'rec', D: 'keep'}, open(os.path.join(F, 'ans.json'), 'w'))
before = rd(os.path.join(H, '.claude', 'CLAUDE.md'))
rc, o, e = run('apply', '--dir', W, '--answers', os.path.join(F, 'ans.json'), '--backup', BK, '--record', REC, '--root', H)
t = rd(os.path.join(H, '.claude', 'CLAUDE.md'))
ck('추천대로: 고친 줄이 들어가고 옛 줄은 지워짐', rc == 0 and '- A규칙은 다섯 개로 한다' in t and '세 개' not in t and '옛 시각' not in t, o + e + t)
ck('나머지 줄 · 줄 끝(CRLF) 그대로', '- 비밀번호는 절대 파일에 적지 않는다\r\n' in t and '  이어진 줄도 같은 규칙이다\r\n' in t and '\n' not in t.replace('\r\n', ''), repr(t))
bf = [os.path.join(r, f) for r, _, fs in os.walk(BK) for f in fs]
ck('백업이 고치기 전과 같음', len(bf) == 1 and rd(bf[0]) == before, bf)
rc, o, e = run('run', '--dir', os.path.join(F, 'w2'), '--record', REC)
R2 = json.load(open(os.path.join(F, 'w2', 'result.json'), encoding='utf-8'))
ck('「그대로」라고 한 것은 다시 묻지 않음', not any(x['kind'] == 'dead' and not x['view_only'] for x in R2['items']), [x['why'] for x in R2['items']])
ck('고친 것은 다시 나오지 않음', not any('A규칙' in ln['text'] for x in R2['items'] for ln in x['lines'] if x['kind'] == 'outdated') and not any(x['kind'] == 'outdated' for x in R2['items']))
os.remove(os.path.join(F, 'calls.txt'))
rc, o, e = run('run', '--dir', os.path.join(F, 'w3'), '--record', os.path.join(F, 'r3.json'), '--max-weight', '10')
R3 = json.load(open(os.path.join(F, 'w3', 'result.json'), encoding='utf-8'))
ck('상한을 넘으면 부르지 않고 못 본 것으로 적음', rc == 0 and R3['fail'] and R3['use']['weight'] <= 4100, (rc, R3['use'], R3['fail'], e))
wr('.claude/CLAUDE.md', '# 바뀐 파일\n')
rc, o, e = run('apply', '--dir', W, '--answers', os.path.join(F, 'ans.json'), '--backup', BK + '2', '--record', os.path.join(F, 'r4.json'), '--root', H)
ck('그 사이 바뀐 줄은 고치지 않음', rc == 0 and rd(os.path.join(H, '.claude', 'CLAUDE.md')) == '# 바뀐 파일\n' and '넣지 않음' in o, o + e)
os.remove(os.path.join(H, '.claude', 'CLAUDE.md'))
rc, o, e = run('apply', '--dir', W, '--answers', os.path.join(F, 'ans.json'), '--backup', BK + '3', '--record', os.path.join(F, 'r5.json'), '--root', H)
ck('그 사이 없어진 파일은 건너뜀', rc == 0 and '없어져' in o, o + e)
E['RULES_AUDIT_CLAUDE'] = json.dumps([sys.executable, '-c', 'import sys; sys.exit(3)'])
wr('.claude/CLAUDE.md', '# 규칙\n\n- A규칙은 세 개로 한다\n')
rc, o, e = run('run', '--dir', os.path.join(F, 'w6'), '--record', os.path.join(F, 'r6.json'))
ck('claude 를 못 부르면 멈추지 않고 못 본 것으로 적음', rc == 0 and '못 봄' in o, o + e)
print(f'\n시험 {"모두 통과" if not bad else "실패 " + str(len(bad)) + ": " + " / ".join(bad)}')
sys.exit(1 if bad else 0)
