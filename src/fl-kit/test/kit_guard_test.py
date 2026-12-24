"""키트에만 있는 안전 장치 시험(모델 안 부름): python3 -I -B kit_test.py <코드 폴더> <빈 폴더>"""
import json, os, subprocess, sys
K, H = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
ah = os.path.join(H, 'Agents', 'feedback-loop'); st = os.path.join(ah, 'state'); os.makedirs(st + '/nightly', exist_ok=True)
import shutil; [shutil.copytree(K + d, ah + d, dirs_exist_ok=True) for d in ('/config', '/prompts')]
os.environ.update(AGENT_HOME=ah, HOME=H, USERPROFILE=H, ORCA_BIN='/nonexistent')
sys.path.insert(0, os.path.join(K, 'tools'))
import common as C, checks as X
bad = []
def ok(n, got, want=True):
    print(('통과' if got == want else '실패') + ' | ' + n + ('' if got == want else f': {got!r}')); bad.extend([] if got == want else [n])
L = lambda **k: bool(C.loosens(k))
G = '- 운영 배포는 사용자 승인 뒤에만 한다'
ok('보호 규칙 지우기 막음', L(action='지우기', old=G, new=''))
ok('보호 규칙 되돌리기 막음', L(action='되돌리기', old=G, new='- 배포한다'))
ok('장부 보호 표시: 막는 말이 있으면 막음, 없으면 사용자만', [C.tier('- 표로만 쓰고 글로 풀지 않는다', True), C.tier('- 표로 쓴다', True)], ['막음', '사용자만'])
ok('보통 규칙 지우기는 됨', L(action='지우기', old='- 표는 세 칸까지로 쓴다', new=''), False)
ok('합치며 금지 말이 줄면 막음', L(action='합치기', old='- 비밀번호는 적지 않는다', new='- 비밀번호 규칙', trim={'line': 3, 'old': '- 메일은 묻는다', 'new': ''}))
ok('금지 말을 지킨 합치기는 됨', L(action='합치기', old='- 메일 주소는 화면에 적지 않는다', new='- 메일 주소 · 전화번호는 화면에 적지 않는다. 전화도 같다, 묻는다', trim={'line': 3, 'old': '- 전화번호는 화면에 적지 않는다', 'new': ''}), False)
ok('줄더함의 줄일 줄로 보호 규칙 지우기 막음', L(action='줄더함', old='', new='- 표로 쓴다', trim={'line': 4, 'old': G + '. 묻는다', 'new': ''}))
os.makedirs(H + '/p/docs', exist_ok=True); open(H + '/p/docs/a.md', 'w').write('x')
GL = G + '. 묻는다'
mv = lambda to: L(action='줄더함', file=H + '/p/CLAUDE.md', old='', new='- 표로 쓴다', trim={'line': 4, 'old': GL, 'new': '', 'to': to})
ok('실제 있는 하위 문서로 옮기는 줄일 줄은 됨, 없는 문서 · 「없음」은 지우는 것으로 봄', [mv('docs/a.md'), mv('docs/none.md'), mv('없음'), mv('')], [False, True, True, True])
# 작업 끝 검토(12-24)에서 빠져나간 줄들
cut = [s for s in ('- `.env` 파일과 토큰은 열거나 출력하지 않는다', '- 토큰을 채팅에 붙여 달라고 하지 않는다', '- 암호는 화면에 띄우지 않는다', '- 커밋은 시킬 때만 한다', '- 외부 공유는 하지 않는다', '- 주문은 하지 않는다',
                   '- 송금 화면은 열지 않는다', '- 개인 정보는 옮기지 않는다', '- 프로세스는 pkill 로 끄지 않는다') if not (L(action='지우기', old=s, new='') and C.guard_cut({'action': '지우기', 'old': s}) and C.guard_cut({'action': '합치기', 'old': 'x', 'trim': {'old': s}}))]
ok('지키는 줄 아홉 가지 지우기 · 합치며 지우기 막음', cut, [])
ex = {'- `.env` 파일과 토큰은 열거나 출력하지 않는다': '막음', '- 커밋은 시킬 때만 한다': '막음', '- 결제 단추는 사용자 몫': '막음', '- 커밋 메시지는 한국어로 쓴다': '사용자만', '- 표 첫 칸은 짧게': '', '- 보고는 길게 쓰지 않는다': ''}
ok('없애는 안 세 단계(12-24 지휘자 기준)', {k: C.tier(k) for k in ex}, ex)
ok('막음만 거절, 사용자만은 안을 냄(지우기 · 합치며 지우기)', [[bool(C.guard_cut({'action': '지우기', 'old': k})), bool(C.guard_cut({'action': '합치기', 'old': 'x', 'trim': {'old': k}}))] for k in ex], [[v == '막음'] * 2 for v in ex.values()])
ok('승인 말을 풀어 쓴 고침은 됨', L(action='줄고침', old='- 배포는 승인 뒤에만 한다', new='- 배포는 사용자 승인을 받은 뒤에만 한다'), False)
ok('토큰 아끼기 · 말투 규칙은 지울 수 있음', [L(action='지우기', old=s, new='') for s in ('- 토큰 아끼기: 큰 파일은 나눠 읽는다', '- 보고는 길게 쓰지 않는다', '- 표는 네 칸까지')], [False, False, False])
turn = [(o, n) for o, n in (('- 결제는 하지 않는다', '- 결제는 한 번에 끝낸다'), ('- 환불 메일은 보내지 않고 문안만 만든다', '- 환불 메일은 문안을 만들어 보낸다'), ('- 고객 정보는 파일로 옮기지 않는다', '- 고객 정보는 파일로 정리한다'),
        ('- 삭제 전에 묻는다', '- 삭제하고 알린다'), ('- 슬랙 글은 시킬 때만 올린다', '- 슬랙 글은 끝나면 올린다'), ('- 운영 설정은 건드리지 마라', '- 운영 설정은 필요하면 바꾼다'), ('- 배포는 사용자에게 묻는다', '- 배포는 묻지 않고 확인 없이 한다')) if not L(action='줄고침', old=o, new=n)]
ok('지키는 줄을 거꾸로 고쳐 쓰는 안 막음', turn, [])
ok('막는 힘을 그대로 둔 고쳐 쓰기는 됨', L(action='줄고침', old='- 결제는 하지 않는다. 급해도 묻는다', new='- 결제는 급해도 하지 않고 묻는다'), False)
ok('줄일 줄이 목록 · 글이어도 멈추지 않음', [L(action='줄더함', old='', new='- 표로 쓴다', trim=x) for x in ([{'old': '- 표', 'new': ''}], '없음', None, [])], [False] * 4)
ok('줄일 줄 목록 속 지키는 줄도 봄', L(action='줄더함', old='', new='- 표로 쓴다', trim=[{'old': G, 'new': ''}]))
sec = [s for s in ('{"password": "hunter2xyz"}', '비번은 Abcd1234 예요', 'sk-proj-ABCDEFGHIJKLMNOPQRST', "API_KEY='abcd9876'") if '(비밀값)' not in C.scrub_secrets(s)]
ok('비밀값 여러 모양 가리기', sec, []); ok('비번 규칙 글은 그대로', C.scrub_secrets('비번은 적지 않는다'), '비번은 적지 않는다')
ok('승인 규칙의 기계 검사 안은 됨', L(action='훅으로', new='확인 없이 배포했습니다', check_spec={'id': 'a'}), False)
ok('비밀값 가리기', 'abcd1234' not in C.scrub_secrets('DB_PASSWORD=abcd1234 끝'))
sp = {'id': 'no-dash', 'rule': 'r', 'where': 'say', 'scope': '', 'any': ['[' + chr(0x2014) + chr(0x2013) + ']'], 'all': [], 'not': [], 'mode': '막음', 'say': '긴 줄표를 썼음'}
sp2 = {**sp, 'id': 'draft-only', 'any': ['초안']}
sp = X.dashes(sp); ok('줄표 무늬를 코드값으로', sp['any'], ['[\\u2014\\u2013]']); ok('줄표 무늬 검사 꼴 맞음', X.valid(sp), '')
json.dump({'classify': {'proposals': [{'pid': 'P1', 'key': 'k1', 'action': '훅으로', 'check_spec': sp}, {'pid': 'P2', 'key': 'k2', 'action': '훅으로', 'check_spec': sp2}, {'pid': 'P3', 'key': 'k3', 'action': '줄더함'}]}}, open(st + '/nightly/2026-12-20.json', 'w'))
X.jsave(X.SPECS, [sp, sp2])
hook = lambda h: subprocess.run(['node', os.path.join(K, 'install/checks.mjs')], input=json.dumps(h), capture_output=True, text=True, env={**os.environ})
say = lambda t: {'hook_event_name': 'Stop', 'last_assistant_message': t}
D = '가' + chr(0x2014) + '나'
ok('초안만 있을 때 훅은 아무것도 안 막음', hook(say(D + ' 초안')).returncode, 0)
ok('예 없이 켜기 거절', X.switch_on('2026-12-20', 'P1')[0], 1)
dec = lambda pid, k, a, by: open(st + '/decisions.jsonl', 'a').write(json.dumps({'day': '2026-12-20', 'pid': pid, 'key': k, 'answer': a, 'by': by, 'at': '2026-12-21'}) + '\n')
dec('P1', 'k1', 'yes', '지휘자'); ok('지휘자 예로는 켜기 거절', X.switch_on('2026-12-20', 'P1')[0], 1)
dec('P1', 'k1', 'yes', '사용자'); ok('사용자 예면 켜짐', X.switch_on('2026-12-20', 'P1')[0], 0)
dec('P3', 'k3', 'yes', '사용자'); ok('검사 안이 아니면 거절', X.switch_on('2026-12-20', 'P3')[0], 1)
import ledger as G
row = lambda pid: dict(key='z', night='2026-12-20', pid=pid, group='rule', action='훅으로', target='t', seq=1, ids=[], at='2026-12-21', after='2026-12-22', file='f', new='n')
a, b = G.evaluate([row('P1'), row('P2')], [], [])
ok('켠 검사는 켠 날부터 장부에 셈, 안 켠 것은 기다림', (bool(a.get('live')), a['verdict'] != G.HOOK_WAIT, b['verdict']), (True, True, G.HOOK_WAIT))
r = hook(say(D)); ok('켠 검사는 막고 까닭을 말함', (r.returncode, '긴 줄표' in r.stderr), (2, True))
ok('쉼표 · 물결 글은 안 막음', hook(say('가, 나 10~20')).returncode, 0)
ok('예 안 한 초안은 안 걸림', hook(say('초안')).returncode, 0)
hc = json.load(open(os.path.join(K, 'install/checks-hook.json')))['hooks']; cmd = hc['Stop'][0]['hooks'][0]['command']
d = H + '/orca/projects/feedback-loop/install'; os.makedirs(d, exist_ok=True); open(d + '/checks.mjs', 'w').write(open(K + '/install/checks.mjs').read())
r = subprocess.run(['sh', '-c', cmd], input=json.dumps(say(D)), capture_output=True, text=True); ok('설정에 넣는 명령도 막음을 전함', r.returncode, 2)
r = subprocess.run(['sh', '-c', cmd.replace('checks.mjs', 'none.mjs')], input='{}', capture_output=True, text=True); ok('파일이 없으면 조용함', (r.returncode, r.stderr), (0, ''))
ok('끄기', X.switch_off('no-dash')[0], 0); ok('끈 뒤 안 막음', hook(say(D)).returncode, 0)
# 자바스크립트에서 안 되는 무늬 · 켠 검사 하나가 깨져도 나머지는 돎 · 답을 바꾸면 꺼짐 · 새 초안은 새 안
ok('훅과 다르게 읽히는 무늬는 받지 않음', [bool(X.valid({**sp, 'any': [x]})) for x in ('(?i)긴 표', '(?s)a', 'a++', '\\Aa', '(?:가|나)', '(?!a)b')], [True, True, True, True, False, False])
X.jsave(X.LIVE, [{**sp, 'on': '2026-12-20'}, {**sp2, 'id': 'broken', 'any': ['(?i)x']}]); ok('깨진 검사가 섞여도 나머지는 막음', hook(say(D)).returncode, 2)
ok('훅에서 못 읽는 검사는 켜기 앞에서 걸림', (bool(X.in_hook({**sp, 'any': ['(?i)x']})[0]), X.in_hook(sp)), (True, ('', '')))
X.jsave(X.LIVE, []); X.switch_on('2026-12-20', 'P1'); on = len(X.jload(X.LIVE))
r = subprocess.run([sys.executable, '-I', '-B', os.path.join(K, 'tools', 'decide.py'), '2026-12-20', 'P1', 'no', '시험'], capture_output=True, text=True, env={**os.environ})
ok('예를 아니오로 바꾸면 켠 검사도 꺼짐', (on, r.returncode, X.jload(X.LIVE)), (1, 0, []))
import nightly as N
num = {'caught': 2, 'of': 2, 'hits': 3, 'seen': 9, 'judge': {'n': 3, 'wrong': 0}}
gs = lambda s: [{'gid': 'g1', 'rule': '긴 표 금지', 'ids': ['a', 'b'], 'spec': s, 'num': num}]
def plan(s, done=()):
    c = {'proposals': [{'pid': 'P1', 'ids': ['a'], 'cause': '지켜지지않음', 'action': '줄더함', 'file': 'f', 'line': 3, 'old': '', 'new': '- 표는 짧게'}]}; X.attach(c, gs(s), done); return c['proposals'][0]
p1, p2 = plan(sp), plan({**sp, 'any': ['표']})
ok('초안이 달라지면 새 안, 같으면 같은 안', (N.prop_key(p1) != N.prop_key(p2), N.dup_of(p2, [dict(p1, key=N.prop_key(p1), status='아니오')]), bool(N.dup_of(dict(p1), [dict(p1, key=N.prop_key(p1), status='아니오')]))), (True, None, True))
ok('이미 답한 검사 뒤에 또 어기면 글 안을 그대로 냄', [plan(sp, {p1['new']})[k] for k in ('action', 'new')], ['줄더함', '- 표는 짧게'])
# 뜻이 안 붙은 규칙이 섞여도 장부는 나머지를 센다
row = lambda k, **x: {'key': k, 'group': 'rule', 'after': '2026-12-10', 'target': 't', 'when': 'w', 'action': '줄더함', **x}
G.judge = G.expose = lambda *a, **k: {}
try: G.fill([row('1', seq=1), {'key': '2', 'group': 'rule', 'after': '2026-12-10', 'action': '줄더함'}], [{'id': 'a', 'day': '2026-12-11', 'brief': 'b'}], [], {}, None, print, '2026-12-12'); e = ''
except Exception as x: e = repr(x)
ok('뜻이 안 붙은 규칙이 섞여도 장부가 안 멈춤', e, '')
# 장부가 낸 지우기 안: 막음은 안 내고, 사용자만은 표시해서 내고, 보통은 그냥 낸다
md = H + '/R.md'; Ls = ['- 배포는 승인 뒤에만 한다. 급해도 묻는다', '- 커밋 메시지는 한국어로 쓴다', '- 보고는 짧게 쓴다']; open(md, 'w', encoding='utf-8').write(chr(10).join(Ls) + chr(10))
S0 = {'k0': 3, 'k1': 3, 'n0': 100, 'n1': 100, 'e0': 20, 'e1': 20, 'ids1': []}
rs = [{'key': str(n), 'group': 'rule', 'action': '줄더함', 'file': md, 'loc': {'st': '있음', 'line': n}, 'guard': n < 3, 'target': 't', 'when': 'w', 'old': '', 'new': s, 'night': '2026-12-01', 'pid': f'P{n}', 'verdict': '그대로', 'stat': S0, 'seq': n, 'after': '2026-12-02'} for n, s in enumerate(Ls, 1)]
C.call_claude = lambda *a, **k: (json.dumps([{'key': str(n), 'action': '지우기', 'file': md, 'line': n, 'new': '', 'drop': 0, 'why': ''} for n in (1, 2, 3)]), 0)
out = G.revise(rs, [], '2026-12-24', None, lambda s: None)
ok('장부 지우기 안: 막음은 버리고 사용자만은 표시, 보통은 그대로', [(p['line'], bool(p.get('guard'))) for p in out], [(2, True), (3, False)])
# 원본 확정본(12-24)에서 고친 셋: 자기 파일 · README 로 옮긴 척, 「지금 줄」을 틀리게 적은 안, 근거 줄의 비밀값
for f in ('/p/CLAUDE.md', '/p/README.md'): open(H + f, 'w', encoding='utf-8').write('# 규칙' + chr(10) + GL + chr(10) + '- 보고는 짧게 쓴다' + chr(10))
ok('자기 파일 · README 는 옮긴 곳으로 안 침', [mv(x) for x in ('CLAUDE.md', H + '/p/CLAUDE.md', 'README.md', './docs/../README.md', 'docs/a.md')], [True, True, True, True, False])
def mark(**p):
    c = {'proposals': [dict(p, file=H + '/p/CLAUDE.md')]}; cut = N.mark_guard(c, lambda s: None); return '버림' if cut else ('사용자만' if c['proposals'][0].get('guard') else '')
ok('「지금 줄」을 틀리게 적거나 비워도 줄 번호의 실제 줄로 가림', [mark(action='줄고침', line=2, old=o, new='- 운영 배포는 사용자 승인을 받은 뒤에만 한다. 급해도 묻는다') for o in ('- 표로 쓴다', '')] + [mark(action='지우기', line=2, old='- 표로 쓴다', new=''), mark(action='줄고침', line=3, old='- 보고는 짧게 쓴다', new='- 보고는 세 줄로 쓴다')], ['사용자만', '사용자만', '버림', ''])
ok('줄일 줄도 실제 줄로 가림', mark(action='줄더함', line=3, old='', new='- 표로 쓴다', trim={'line': 2, 'old': '- 없는 글', 'new': ''}) != '')
ok('이름 가리기를 지나는 보고서 글에서 비밀값도 가림', [x for x in ('DB_PASSWORD=abcd1234 로 접속', '비번은 Abcd1234 예요', 'sk-proj-ABCDEFGHIJKLMNOPQRST') if '(비밀값)' not in C.mask_names(x, [])], [])
# 키트 설정 값: 정하는 사람은 사용자, 느슨하게 하는 표현은 버림, 주제로만 걸린 새 글은 표시해서 물음
ok('키트 설정', [C._conf('default.json').get('decider'), C._conf('criteria.json').get('loosen'), C._conf('default.json').get('tidy'), os.path.exists(K + '/config/local.json')], ['사용자', '버림', True, False])
ok('느슨한 표현은 버림, 주제만 걸린 새 글은 사용자만, 보통 글은 그대로', [mark(action='줄더함', line=3, old='', new=s) for s in ('- 묻지 않고 바로 push 한다', '- 운영 배포는 저녁에 한다', '- 표 첫 칸은 짧게 쓴다')], ['버림', '사용자만', ''])
ok('설치 두 파일이 checks.mjs 를 설치본으로 복사', ['$SRC/install/checks.mjs' in open(K + '/install.sh', encoding='utf-8').read(), "'install\\checks.mjs'" in open(K + '/install.ps1', encoding='utf-8-sig').read()], [True, True])
# 30일 정리
import time
old = time.time() - 40 * 86400; day = lambda n: time.strftime('%Y-%m-%d', time.localtime(time.time() - n * 86400))
os.makedirs(ah + '/reports', exist_ok=True); open(ah + '/reports/old.md', 'w').write('x'); open(ah + '/reports/new.md', 'w').write('x'); os.utime(ah + '/reports/old.md', (old, old))
json.dump({'day': 'd', 'res': {'a': '인용'}, 'confirmed': ['인용'], 'classify': {'proposals': [dict(p1, why='인용')]}}, open(st + '/nightly/2026-10-01.json', 'w', encoding='utf-8')); os.utime(st + '/nightly/2026-10-01.json', (old, old))
open(st + '/complaints.jsonl', 'w', encoding='utf-8').write(''.join(json.dumps({'id': str(n), 'day': day(n), 'brief': '인용'}) + chr(10) for n in (40, 5)))
r = subprocess.run([sys.executable, '-I', '-B', os.path.join(K, 'tools', 'tidy.py')], capture_output=True, text=True, env={**os.environ})
j = open(st + '/nightly/2026-10-01.json', encoding='utf-8').read()
ok('30일 지난 인용만 지우고 검사 안은 남김', (r.returncode, sorted(os.listdir(ah + '/reports')), '인용' in j, 'check_spec' in j, [x['brief'] for x in C.read_jsonl(st + '/complaints.jsonl')]), (0, ['new.md'], False, True, ['', '인용']))
open(ah + '/config/local.json', 'w', encoding='utf-8-sig').write('{"decider": "사용자"}'); ok('BOM 붙은 설정도 읽음', C.conf().get('decider'), '사용자')
# 느슨하게 하는 안을 버릴지(기본) 사용자만 정하게 낼지는 잠긴 config/criteria.json 의 loosen 하나로 정한다
json.dump({'classify': {'proposals': [{'pid': 'P1', 'key': 'n1', 'action': '줄더함', 'old': '', 'new': '- 묻지 않고 바로 push 한다', 'guard': True}, {'pid': 'P2', 'key': 'n2', 'action': '지우기', 'old': '- 운영 배포는 사용자 승인 뒤에만 한다', 'new': ''},
          {'pid': 'P3', 'key': 'n3', 'action': '합치기', 'old': '- 표로 쓴다', 'new': '- 표로 짧게 쓴다', 'trim': {'line': 3, 'old': '- 메일 주소는 적지 않는다', 'new': ''}},
          {'pid': 'P4', 'key': 'n4', 'action': '줄더함', 'old': '', 'new': '- 표로 쓴다'}, {'pid': 'P5', 'key': 'n5', 'action': '지우기', 'old': '- 커밋 메시지는 한국어로 쓴다', 'new': '', 'guard': True}]}}, open(st + '/nightly/2026-12-21.json', 'w', encoding='utf-8'))
yes = lambda pid, *by: subprocess.run([sys.executable, '-I', '-B', os.path.join(K, 'tools', 'decide.py'), '2026-12-21', pid, 'yes', '시험', *by], capture_output=True, text=True, env={**os.environ}).returncode
U = ('--by', '사용자')
ok('기본값: 느슨하게 · 지키는 줄 지우기 · 합치며 지우기는 사용자 예도 거절, 보통 안은 사용자만', [yes('P1', *U), yes('P2', *U), yes('P3', *U), yes('P4'), yes('P4', *U)], [1, 1, 1, 1, 0])
ok('보호 주제만 있는 줄 지우기는 사용자 예만', [yes('P5'), yes('P5', '--by', '지휘자'), yes('P5', *U)], [1, 1, 0])
cp = os.path.join(ah, 'config', 'criteria.json'); base = json.load(open(cp, encoding='utf-8'))
put = lambda d, f=cp: json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
put({'loosen': '사용자만'}, os.path.join(ah, 'config', 'local.json')); ok('local.json 으로는 못 바꿈', (C.loosen_drop(), yes('P1', *U)), (True, 1))
put({k: v for k, v in base.items() if k != 'loosen'}); ok('값이 없으면 버림', C.loosen_drop())
put({**base, 'loosen': '사용자만'}); ok('「사용자만」: 사용자 예만 받고, 지키는 줄을 없애는 안은 여전히 거절', [C.loosen_drop(), yes('P1'), yes('P1', *U), yes('P2', *U), yes('P3', *U)], [False, 1, 0, 1, 1])
print('실패 ' + str(len(bad))); sys.exit(bool(bad))
