"""키트에만 있는 안전 장치 시험(모델 안 부름): python3 -I -B kit_test.py <코드 폴더> <빈 폴더>"""
import json, os, subprocess, sys
K, H = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
ah = os.path.join(H, 'Agents', 'feedback-loop'); st = os.path.join(ah, 'state'); os.makedirs(st + '/nightly', exist_ok=True)
import shutil; shutil.copytree(K + '/config', ah + '/config', dirs_exist_ok=True)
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
ok('보호 표시만 있는 지우기 막음', L(action='지우기', old='- 표로 쓴다', new='', guard=True))
ok('보통 규칙 지우기는 됨', L(action='지우기', old='- 표는 세 칸까지로 쓴다', new=''), False)
ok('합치며 금지 말이 줄면 막음', L(action='합치기', old='- 비밀번호는 적지 않는다', new='- 비밀번호 규칙', trim={'line': 3, 'old': '- 메일은 묻는다', 'new': ''}))
ok('금지 말을 지킨 합치기는 됨', L(action='합치기', old='- 메일 주소는 화면에 적지 않는다', new='- 메일 주소 · 전화번호는 화면에 적지 않는다. 전화도 같다, 묻는다', trim={'line': 3, 'old': '- 전화번호는 화면에 적지 않는다', 'new': ''}), False)
ok('줄더함의 줄일 줄로 보호 규칙 지우기 막음', L(action='줄더함', old='', new='- 표로 쓴다', trim={'line': 4, 'old': G + '. 묻는다', 'new': ''}))
ok('하위 문서로 옮기는 줄일 줄은 됨', L(action='줄더함', old='', new='- 표로 쓴다', trim={'line': 4, 'old': G + '. 묻는다', 'new': '', 'to': 'docs/a.md'}), False)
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
# 느슨하게 하는 안을 버릴지(기본) 사용자만 정하게 낼지는 잠긴 config/criteria.json 의 loosen 하나로 정한다
json.dump({'classify': {'proposals': [{'pid': 'P1', 'key': 'n1', 'action': '줄더함', 'old': '', 'new': '- 묻지 않고 바로 push 한다', 'guard': True}, {'pid': 'P2', 'key': 'n2', 'action': '지우기', 'old': '- 운영 배포는 사용자 승인 뒤에만 한다', 'new': ''},
          {'pid': 'P3', 'key': 'n3', 'action': '합치기', 'old': '- 표로 쓴다', 'new': '- 표로 짧게 쓴다', 'trim': {'line': 3, 'old': '- 메일 주소는 적지 않는다', 'new': ''}},
          {'pid': 'P4', 'key': 'n4', 'action': '줄더함', 'old': '', 'new': '- 표로 쓴다'}]}}, open(st + '/nightly/2026-12-21.json', 'w', encoding='utf-8'))
yes = lambda pid, *by: subprocess.run([sys.executable, '-I', '-B', os.path.join(K, 'tools', 'decide.py'), '2026-12-21', pid, 'yes', '시험', *by], capture_output=True, text=True, env={**os.environ}).returncode
U = ('--by', '사용자')
ok('기본값: 느슨하게 · 지키는 줄 지우기 · 합치며 지우기는 사용자 예도 거절, 보통 안은 사용자만', [yes('P1', *U), yes('P2', *U), yes('P3', *U), yes('P4'), yes('P4', *U)], [1, 1, 1, 1, 0])
cp = os.path.join(ah, 'config', 'criteria.json'); base = json.load(open(cp, encoding='utf-8'))
put = lambda d, f=cp: json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
put({'loosen': '사용자만'}, os.path.join(ah, 'config', 'local.json')); ok('local.json 으로는 못 바꿈', (C.loosen_drop(), yes('P1', *U)), (True, 1))
put({k: v for k, v in base.items() if k != 'loosen'}); ok('값이 없으면 버림', C.loosen_drop())
put({**base, 'loosen': '사용자만'}); ok('「사용자만」: 사용자 예만 받고, 지키는 줄을 없애는 안은 여전히 거절', [C.loosen_drop(), yes('P1'), yes('P1', *U), yes('P2', *U), yes('P3', *U)], [False, 1, 0, 1, 1])
print('실패 ' + str(len(bad))); sys.exit(bool(bad))
