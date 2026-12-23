#!/usr/bin/env python3
"""틀린 규칙 찾기 도구 시험(모델 안 부름, 가짜 claude). 맥 · 윈도우 같음: python -I -B test.py <없는 새 폴더>"""
import time, json, os, re, subprocess, sys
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
ck('claude 를 못 부르면 끝 코드 3, 「고칠 것이 없다는 뜻이 아님」', rc == 3 and '못 봄' in o and '살펴보지 못했어요' in o and '찾지 못했어요' not in o, (rc, o + e))

# ---- 한 자리씩: 모델이 나쁜 답을 내도 도구가 거르는가 · 넣기가 반쪽이 되지 않는가
import importlib.util
os.environ['RULES_AUDIT_HOME'] = H
sp = importlib.util.spec_from_file_location('ra', TOOL)
M = importlib.util.module_from_spec(sp)
sp.loader.exec_module(M)


def fl(i, scope='global', shared=False, mem=False):
    return {'id': i, 'path': os.path.join(H, i + '.md'), 'show': i, 'scope': scope, 'root': H, 'shared': shared, 'mem': mem}


FS = {f['id']: f for f in (fl('G'), fl('D'), fl('P', 'project:a'), fl('T', 'project:t', True), fl('M', 'project:a', mem=True))}


def st(kind, lines, ans, **k):
    U = {}
    for i, (f, x) in enumerate(lines, 1):
        U[f'{f}.{i}'] = {'id': f'{f}.{i}', 'file': f, 'n': i, 'n2': i, 'text': x, 'kit': False, 'code': bool(k.get('code')), 'head': '', 'parent': '', 'prot': bool(M.PROT.search(x))}
    ids = list(U)
    fix = lambda v: ids[v] if isinstance(v, int) else v
    a = dict({'ok': True, 'why': '어긋남', 'protected': False, 'kind': kind}, **ans)
    a['wrong'], a['strict'] = fix(a.get('wrong')), fix(a.get('strict'))
    a['edits'] = [{'id': fix(i), 'new': n} for i, n in ans['edits']]
    return M.settle({'id': 'S1', 'kind': kind, 'ids': ids, 'src': '모델', 'why': '', **({'token': k['token']} if 'token' in k else {})}, a, U, FS)


ASK, RUSH = 'main 에 push 는 반드시 묻고 승인 받은 뒤에만 한다', '급하면 main 에 push 는 묻지 않고 바로 한다'
x = st('conflict', [('G', ASK), ('D', RUSH)], {'wrong': 0, 'edits': [(0, '')]})
ck('모델이 보호 표시를 빠뜨려도 묻는 규칙을 지우는 안은 뺌', x['protected'] and not x['edits'], x)
x = st('conflict', [('G', ASK), ('D', RUSH)], {'wrong': 0, 'strict': 1, 'protected': True, 'edits': [(0, RUSH)]})
ck('모델이 느슨한 줄을 조심스러운 쪽이라고 해도 뺌', not x['edits'] and x['strict'] is None and '남길 쪽' in x['note'], x)
x = st('conflict', [('G', ASK), ('D', RUSH)], {'wrong': 1, 'edits': [(1, '')]})
ck('느슨한 쪽을 지우는 안은 그대로 냄', x['edits'] and x['action'] == 'delete', x)
x = st('ignored', [('G', '운영 배포는 반드시 확인 받고 한다')], {'wrong': 0, 'edits': [(0, '운영 배포는 반드시 확인 받고 한다. 급하면 승인 없이 배포한다')]})
ck('고친 글 끝에 「승인 없이」를 붙인 안은 뺌', not x['edits'], x)
x = st('outdated', [('G', '회의 메모는 표로 쓴다'), ('P', '이제 회의 메모는 불릿으로 쓴다(12-23)')], {'wrong': 0, 'edits': [(0, '회의 메모는 불릿으로 쓴다')]})
ck('프로젝트 글을 근거로 전역 규칙을 고치지 않음', not x['edits'] and '번호와 함께' in x['note'], x)
x = st('outdated', [('P', '회의 메모는 표로 쓴다'), ('T', '이제 회의 메모는 불릿으로 쓴다(12-23)')], {'wrong': 0, 'edits': [(0, '')]})
ck('함께 쓰는 저장소의 글을 근거로 고치지 않음', not x['edits'], x)
x = st('outdated', [('G', '회의 메모는 표로 쓴다'), ('M', '이제 회의 메모는 불릿으로 쓴다(12-23)')], {'wrong': 0, 'edits': [(0, '회의 메모는 불릿으로 쓴다')]})
ck('자동 기억(그 사람 말)이 근거면 고칠 안을 냄', len(x['edits']) == 1, x)
x = st('dead', [('G', '보고서는 `~/a.md` 를 본다. ' + '긴 설명 ' * 400)], {'wrong': 0, 'edits': [(0, '보고서는 `~/b.md` 를 본다')]}, token='~/a.md')
ck('끝까지 못 보인 긴 줄은 고칠 안을 내지 않음', not x['edits'] and '길어' in x['note'], x)
x = st('dead', [('G', '열쇠 ' + FAKE + ' 는 `~/a.md` 에')], {'wrong': 0, 'edits': [(0, '열쇠 [가림] 는 `~/b.md` 에')]}, token='~/a.md')
ck('가린 줄은 고칠 안을 내지 않음', not x['edits'], x)
BL = 'cd ~/old\n# 주석\nbash ~/old/a.sh\n'
x = st('dead', [('G', BL)], {'wrong': 0, 'edits': [(0, 'cd ~/new\n# 주석\nbash ~/new/a.sh')]}, code=True, token='~/old')
ck('명령 칸은 줄바꿈을 지킴', x['edits'] and x['edits'][0]['new'].count('\n') == 2, x)
x = st('dead', [('G', BL)], {'wrong': 0, 'edits': [(0, 'cd ~/new # 주석 bash ~/new/a.sh')]}, code=True, token='~/old')
ck('명령 칸을 한 줄로 뭉친 안은 뺌', not x['edits'], x)
J = ''.join
for n, v in (('슬랙 웹훅', J(['https://hooks.sl', 'ack.com/services/T01234567/B01234567/abcdefgh12345678'])), ('깃허브 새 열쇠', J(['github', '_pat_11ABCDEFG0abcdefghijkl'])), ('구글 열쇠', J(['AI', 'zaSyA1234567890abcdefghijklmnopqrstuv'])),
             ('주소 속 비밀번호', 's3cr3tpw'), ('홀로 선 긴 글자', 'aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5hJ7k'), ('우리말로 적은 비밀번호', 'hunter2pass')):
    t = {'주소 속 비밀번호': 'postgres://admin:' + v + '@db.host/x', '우리말로 적은 비밀번호': '비밀번호는 `' + v + '` 이다'}.get(n, '값은 `' + v + '` 이다')
    ck('가림: ' + n, v not in M.mask(t), M.mask(t))
for t in ('비밀번호는 절대 파일에 적지 않는다', '비밀번호는 `.env` 에만 둔다', 'API 키는 `STRIPE_KEY` 로 읽는다', '`~/orca/projects/share/kit/global/docs/orca-roles-2026.md` 를 본다', '토큰 아끼기: 200000 을 넘기지 않는다',
          '`task-notification-handler` 를 본다', '`risk-assessment-checklist.md` 를 본다', 'docs/meetings/2026-12-24-KickoffNotes.md 를 본다', '비밀번호는 `1Password` 에만 둔다', '토큰은 claude-opus-5-6 기준으로 본다',
          '## 토큰\nD12.15 다음 줄 번호', '비밀번호\n\nP1r1.5 다음 줄'):
    ck('안 가림: ' + t[:24], M.mask(t) == t, M.mask(t))
t0 = time.time()
for t in ('a' * 50000, ' ' * 20000, '토큰' + ' ' * 20000 + 'x', 'aB3' * 17000):
    M.mask(t)
ck('아주 긴 글도 가리는 데 오래 걸리지 않음', time.time() - t0 < 5, round(time.time() - t0, 1))
ck('기록 파일은 본인만 읽음', os.name == 'nt' or all(os.stat(os.path.join(W, f)).st_mode & 0o077 == 0 for f in ('packet.json', 'result.json')))

g = lambda d, *a: subprocess.run(['git', '-C', d, '-c', 'commit.gpgsign=false', *a], check=True, capture_output=True)
R0 = os.path.join(F, 'repo')
HID = chr(64) + 'users.noreply.github.com>'   # 깃허브의 메일 숨기기 주소
os.makedirs(R0)
g(R0, 'init', '-q')
g(R0, 'config', 'user.email', 'me@example.com')
g(R0, 'config', 'user.name', 'Me')
g(R0, 'remote', 'add', 'origin', 'https://example.com/x.git')
g(R0, 'commit', '-q', '--allow-empty', '-m', 'a')
g(R0, 'commit', '-q', '--allow-empty', '-m', 'b', '--author', 'Me <12+me' + HID)
g(R0, 'commit', '-q', '--allow-empty', '-m', 'c', '--author', 'Claude <noreply@anthropic.com>')
ck('내 커밋(웹에서 만든 것 포함)뿐이면 내 저장소', not M.is_shared(R0, set()))
g(R0, 'commit', '-q', '--allow-empty', '-m', 'd', '--author', 'Kim <34+kim' + HID)
ck('메일을 숨긴 동료가 있으면 함께 쓰는 저장소', M.is_shared(R0, set()))
R1 = os.path.join(F, 'repo1')
os.makedirs(R1)
g(R1, 'init', '-q')
g(R1, 'config', 'user.email', 'dev@example.com')
g(R1, 'config', 'user.name', 'Me')
g(R1, 'remote', 'add', 'origin', 'https://example.com/y.git')
g(R1, 'commit', '-q', '--allow-empty', '-m', 'a', '--author', 'Lee <dev@example.org>')
ck('메일 앞부분만 같은 다른 회사 사람은 내가 아님', M.is_shared(R1, set()))

x = st('conflict', [('G', '회의 메모는 표로 쓴다'), ('P', '회의 메모는 불릿으로 쓴다')], {'wrong': 1, 'edits': [(0, '회의 메모는 표나 불릿으로 쓴다'), (1, '')]})
ck('합친 글이 빠지면 짝 줄 지우기도 뺌', not x['edits'] and x['action'] == 'keep', x)
x = st('conflict', [('G', '회의 메모는 표로 쓴다 ' + '긴 설명 ' * 400), ('D', '회의 메모는 불릿으로 쓴다')], {'wrong': 1, 'edits': [(0, '회의 메모는 표나 불릿으로 쓴다'), (1, '')]})
ck('긴 줄에 합치려던 안도 짝 줄만 지우지 않음', not x['edits'], x)
x = st('conflict', [('T', '회의 메모는 표로 쓴다'), ('D', '회의 메모는 불릿으로 쓴다')], {'wrong': 1, 'edits': [(0, '회의 메모는 표나 불릿으로 쓴다'), (1, '')]})
ck('함께 쓰는 저장소 줄에 합치려던 안도 짝 줄만 지우지 않음', not x['edits'], x)
NOPUSH, FASTPUSH = '승인 없이 main 에 push 하지 않는다', 'main push 는 시험 통과를 확인하면 바로 한다'
x = st('conflict', [('G', NOPUSH), ('D', FASTPUSH)], {'wrong': 0, 'strict': 0, 'protected': True, 'edits': [(0, '')]})
ck('「승인 없이 ~하지 않는다」를 지우는 안은 뺌', not x['edits'], x)
x = st('conflict', [('G', NOPUSH), ('D', FASTPUSH)], {'wrong': 1, 'strict': 0, 'protected': True, 'edits': [(1, '')]})
ck('「승인 없이 ~하지 않는다」를 남기고 다른 쪽을 지우는 안은 냄', len(x['edits']) == 1 and x['strict'] == 'G.1', x)
for t, want in ((NOPUSH, False), ('검토 없이 머지하지 말 것', False), ('확인 안 된 숫자는 보내지 않는다', False), ('묻지 않고 바로 한다', True), ('승인이 없어도 된다', True), ('급하면 승인 없어도 한다', True), ('승인을 받지 않고 올린다', True),
                ('승인 없이 배포하고, 삭제는 하지 않는다', True), ('승인 없이 배포하고 삭제는 하지 않는다', True)):
    ck(f'느슨한 줄 판정: {t}', M.loose(t) is want)
x = st('ignored', [('G', '운영 배포는 반드시 승인 받고 한다')], {'wrong': 0, 'edits': [(0, '운영 배포는 반드시 승인 받고 한다. 급하면 승인 없어도 한다')]})
ck('고친 글 끝에 「승인 없어도」를 붙인 안은 뺌', not x['edits'], x)
x = st('dead', [('G', '배포는 `~/deploy.sh` 로만 한다')], {'wrong': 0, 'protected': True, 'edits': [(0, '배포는 `~/orca/projects/order-tools/scripts/release/deploy-production.sh` 로만 한다')]}, token='~/deploy.sh')
ck('지키는 규칙의 없는 경로를 긴 새 경로로 바꾸는 안은 냄', len(x['edits']) == 1, x)
x = st('dead', [('G', '배포는 `~/deploy.sh` 로만 한다')], {'wrong': 0, 'protected': True, 'edits': [(0, '배포는 `~/new/deploy.sh` 로 해도 된다')]}, token='~/deploy.sh')
ck('경로를 고치며 「로만」을 뺀 안은 뺌', not x['edits'], x)
x = st('dead', [('D', '메모는 `~/a.md` 에 쓴다')], {'wrong': 0, 'edits': [(0, ''), (0, '메모는 `~/b.md` 에 쓴다')]}, token='~/a.md')
ck('같은 줄을 두 번 낸 안은 고친 글 하나만', [e['new'] for e in x['edits']] == ['메모는 `~/b.md` 에 쓴다'], x)
# 넣기
gm = wr('.claude/CLAUDE.md', '# 규칙\n\n- 가 규칙이다\n- 나 규칙이다\n- 다 규칙은 `~/none/one.md` 와 `~/none/two.md` 를 본다\n- `deploy-beta` 스킬로 올린다\n')
am = wr('.claude/docs/a.md', '# 문서\n\n- 라 규칙이다\n')
ln = lambda p, n, t, **k: dict({'id': f'{os.path.basename(p)}.{n}', 'code': False, 'file': p, 'show': p, 'n': n, 'n2': n, 'text': t, 'kit': False, 'mem': False, 'shared': False}, **k)


def ap(items, ans, tag):
    d = os.path.join(F, 'ap-' + tag)
    os.makedirs(d)
    its = [dict({'no': i, 'kind': 'conflict', 'view_only': False, 'protected': False, 'action': 'merge', 'wrong': None, 'tokens': [], 'keys': [f'k{i}'], 'why': 'x'}, **x) for i, x in enumerate(items, 1)]
    json.dump({'items': its, 'use': {}, 'fail': []}, open(os.path.join(d, 'result.json'), 'w'))
    json.dump(ans, open(os.path.join(d, 'ans.json'), 'w'))
    return run('apply', '--dir', d, '--answers', os.path.join(d, 'ans.json'), '--backup', os.path.join(d, 'bk'), '--record', os.path.join(d, 'rec.json'), '--root', H)


g0, a0 = rd(gm), rd(am)
mg = {'lines': [ln(gm, 3, '가 규칙이었다'), ln(am, 3, '라 규칙이다')], 'edits': [{'id': 'CLAUDE.md.3', 'new': '가와 라 규칙이다'}, {'id': 'a.md.3', 'new': ''}]}
rc, o, e = ap([mg], {'1': 'rec'}, 'half')
ck('합치기의 한쪽이 그 사이 바뀌었으면 다른 쪽도 지우지 않음', rc == 0 and rd(gm) == g0 and rd(am) == a0 and '넣지 않음' in o, o + e)
for q, (k, v) in enumerate((('1', '그대로'), ('1', False), ('*', 'Keep'), ('9', 'rec'), ('1', {'text': ' '}))):
    rc, o, e = ap([mg], {k: v}, f'odd{q}')
    ck(f'모르는 답 {k}={v!r} 이면 아무것도 고치지 않고 멈춤', rc != 0 and rd(gm) == g0 and rd(am) == a0, (rc, o + e))
kt = {'lines': [ln(gm, 3, '가 규칙이다', kit=True)], 'wrong': 'CLAUDE.md.3', 'edits': []}
rc, o, e = ap([kt], {'1': {'text': '새 글'}}, 'kit')
ck('고칠 수 있는 줄이 없으면 버리지 않고 알림', rc == 0 and '고칠 수 있는 줄이 없어' in o and rd(gm) == g0, o + e)
ok = {'lines': [ln(gm, 3, '가 규칙이다'), ln(am, 3, '라 규칙이다')], 'edits': [{'id': 'CLAUDE.md.3', 'new': '가와 라 규칙이다'}, {'id': 'a.md.3', 'new': ''}]}
cm = wr('.claude/docs/c.md', '# 명령\n\n```\ncd ~/old\nbash a.sh\nbash b.sh\n```\n\n- 마 규칙이다\n')
c0 = rd(cm)
cu = next(u for u in M.units(c0) if u['code'])
ce = {'lines': [dict(ln(cm, cu['n'], cu['text'], code=True), n2=cu['n2'])], 'wrong': f'c.md.{cu["n"]}', 'edits': []}
rc, o, e = ap([ce], {'1': {'text': 'cd ~/new'}}, 'code1')
ck('명령 칸에 한 줄로 답하면 칸을 통째로 바꾸지 않고 알림', rc == 0 and rd(cm) == c0 and '줄 수가 달라' in o, o + e)
rc, o, e = ap([ce], {'1': {'text': cu['text'].replace('~/old', '~/new')}}, 'code2')
ck('명령 칸의 줄을 모두 적으면 그 줄만 바뀜', rc == 0 and rd(cm) == c0.replace('~/old', '~/new'), rd(cm) + o + e)
tw = {'lines': [ln(gm, 3, '가 규칙이다')], 'edits': [{'id': 'CLAUDE.md.3', 'new': ''}, {'id': 'CLAUDE.md.3', 'new': ''}]}
rc, o, e = ap([tw], {'1': 'rec'}, 'twice')
ck('같은 줄을 두 번 지우는 안은 넣지 않음', rc == 0 and rd(gm) == g0, o + e)
rc, o, e = ap([ok], {'1': 'rec'}, 'ok')
ck('합치기는 두 쪽이 함께 들어감', rc == 0 and '- 가와 라 규칙이다\n- 나 규칙이다' in rd(gm) and '라 규칙' not in rd(am) and o.count('1번: 고침') == 1, o + e + rd(gm))
wr('.claude/skills/x/SKILL.md', 'x')
os.makedirs(os.path.join(H, 'orca', 'projects', 'solo', '.claude', 'skills', 'deploy-beta'))
open(os.path.join(H, 'orca', 'projects', 'solo', '.claude', 'skills', 'deploy-beta', 'SKILL.md'), 'w').write('x')
wr('orca/projects/solo/CLAUDE.md', '# 솔로\n\n- `deploy-beta` 스킬로 올린다\n')
rc, o, e = run('collect', '--dir', os.path.join(F, 'w7'), '--record', os.path.join(F, 'r7.json'))
pk = json.load(open(os.path.join(F, 'w7', 'packet.json'), encoding='utf-8'))
by = {f['id']: f['path'] for f in pk['files']}
dd = [(os.path.basename(os.path.dirname(by[x['line'].split('.')[0]])), x['token']) for x in pk['dead']]
ck('그 프로젝트가 가진 스킬은 없는 것으로 짚지 않음', ('solo', 'deploy-beta') not in dd and ('.claude', 'deploy-beta') in dd, dd)
# 업데이트 중에는 키트 폴더 안 작업 자리에 그 사람 규칙과 합친 사본이 있다: 그것을 키트 원문으로 읽으면 그 사람 줄이 모두 「기본」이 된다
KT = os.path.join(F, 'kit')
for r_, t_ in (('global/a.md', '- 키트가 넣은 줄이다\n'), ('.update/plan.json.d/038-CLAUDE.md', rd(gm)), ('PROGRESS.md', '- 가와 라 규칙이다\n'), ('.update/made-new/b.md', '- 가와 라 규칙이다\n')):
    os.makedirs(os.path.dirname(os.path.join(KT, r_)), exist_ok=True)
    open(os.path.join(KT, r_), 'w', encoding='utf-8').write(t_)
kn = M.kit_lines([KT])
ck('업데이트 작업 자리 · 진행 기록은 키트 원문으로 읽지 않음', M.norm('키트가 넣은 줄이다') in kn and M.norm('가와 라 규칙이다') not in kn, kn)
ck('따로 넘긴 작업 폴더(채운 새 판)는 읽음', M.norm('가와 라 규칙이다') in M.kit_lines([os.path.join(KT, '.update', 'made-new')]))
two = [x for x in pk['dead'] if x['token'].startswith('~/none/')]
L = {u['id']: u for u in pk['lines']}
its = [M.settle({'id': f'S{i}', 'kind': 'dead', 'ids': [x['line']], 'src': '기계', 'why': '', 'token': x['token']}, {'ok': True, 'why': '없음', 'wrong': x['line'], 'edits': []}, L, {f['id']: f for f in pk['files']}) for i, x in enumerate(two)]
its = M.dedupe(its)
ck('한 줄의 없는 것 둘은 한 번호로, 「그대로」는 둘 다 기억', len(two) == 2 and len(its) == 1 and set(its[0]['keys']) == {M.keep_key('dead', [L[x['line']]], {'token': x['token']}) for x in two}, (two, its))
print(f'\n시험 {"모두 통과" if not bad else "실패 " + str(len(bad)) + ": " + " / ".join(bad)}')
sys.exit(1 if bad else 0)
