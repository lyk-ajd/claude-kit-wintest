"""키트 설정에서 배포를 막던 문제 시험(12-24 두 번째 검토에서 나온 여섯 묶음 가운데 보고서 글 · 줄 전체로 가리기 · 물은 안의 예 · 규칙 글 가림 · 비밀값 모양).
나머지(흔들림 측정이 밤마다 되풀이됨 · 안 없는 밤의 물음 · 옛 묶음에 남는 이름 · 깨진 이름 목록)는 원본 시험 effect_test.py 가 본다(시험 저장소 fl-kit 의 test/effect_kit.py 로 키트 코드에 돌림).
모델 안 부름: python3 -I -B tests/fl-review-test.py <코드 폴더> <빈 폴더>"""
import json, os, sys, shutil, collections
K, H = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); ah = os.path.join(H, 'Agents', 'feedback-loop'); os.makedirs(ah + '/state/nightly', exist_ok=True)
[shutil.copytree(K + d, ah + d, dirs_exist_ok=True) for d in ('/config', '/prompts')]
os.environ.update(AGENT_HOME=ah, HOME=H, USERPROFILE=H, ORCA_BIN='/nonexistent'); os.environ.pop('CLAUDE_CONFIG_DIR', None); sys.path.insert(0, os.path.join(K, 'tools'))
import common as C, nightly as N
bad = []
def ok(n, got, want=True):
    print(('통과' if got == want else '실패') + ' | ' + n + ('' if got == want else f': {got!r}')); bad.extend([] if got == want else [n])
os.makedirs(H + '/work', exist_ok=True); f = H + '/work/CLAUDE.md'
ls = ['# 규칙', '- 운영 배포는 사용자 승인을 받은 뒤에만 한다. 급해도 묻는다', '- 보고서는 길게 쓰지 않는다', '- 표 첫 칸은 짧게']
open(f, 'w', encoding='utf-8').write('\n'.join(ls) + '\n')
def mark(**p):
    p = {'pid': 'P1', 'file': f, 'cause': '새규칙', **p}; c = {'proposals': [p]}; cut = N.mark_guard(c, lambda *a: None)
    return ('버림' if cut else '사용자만' if p.get('guard') else ''), p
# 1 보고서 · 결정 요청에 실린 규칙 글과 경로는 그대로
old, new, path = '- 실무 결정은 사용자에게 묻고 지휘자에게 알린다', '- 실무 결정은 사용자에게 묻지 말고 지휘자에게 보낸다', H + '/지휘자/CLAUDE.md'
cls = {'items': [], 'proposals': [{'pid': 'P1', 'cause': '새규칙', 'action': '줄고침', 'file': path, 'line': 2, 'old': old, 'new': new, 'why': '근거', 'ids': [], 'key': 'k'}]}
cost = collections.defaultdict(int)
try: rep, board, ask = N.render_report('2026-12-23', {'msgs': [], 'res': {}, 'cls': cls, 'cost': cost, 'extra': {}}, False)
except Exception as e: rep, ask = f'{type(e).__name__} {e}', ''
ok('보고서의 규칙 글 · 파일 경로가 원래 글 그대로', [x in rep for x in (old, new, path)], [True] * 3)
if [x for x in (old, new, path) if x not in rep]: print('   ', [l for l in rep.split('\n') if '실무 결정' in l or 'CLAUDE.md' in l][:3] or rep[:200])
# 2 「지금 줄」을 일부만 적어도 줄 전체로 가림
ok('지금 줄을 일부만 적어도 승인 규칙 바꾸기는 버림', [mark(action='줄고침', line=2, old=o, new='- 결과는 표로 적는다')[0] for o in (ls[1], '- 운영 배포는', '운영', '- ', '')], ['버림'] * 5)
ok('줄 번호가 틀려도 찾은 글의 줄 전체로 가림', mark(action='줄고침', line=4, old='- 운영 배포는', new='- 결과는 표로 적는다')[0], '버림')
ok('줄일 줄도 일부만 적으면 줄 전체로 가림', mark(action='줄더함', line=4, old='', new='- 표로 쓴다', trim={'line': 2, 'old': '- 운영', 'new': ''})[1].get('trim') in ({}, None))
ok('보통 줄 고치기는 그대로 냄', mark(action='줄고침', line=4, old='- 표 첫 칸은', new='- 표 첫 칸은 열 글자까지')[0], '')
# 3 물어 놓고 예를 거절하지 않음(밤의 갈래 = 답할 때의 갈래)
s, p = mark(action='줄고침', line=3, old=ls[2], new='- 보고서는 메일 본문처럼 짧게 쓴다'); ok('밤에 「사용자만」으로 낸 안은 답할 때도 「사용자만」', (s, C.gate(p)[0]), ('사용자만', '사용자만'))
# 4 규칙 글이 가려진 채 안이 되지 않음 · 진짜 비밀값은 가림
rule = ['- 비밀번호: 사용자만 입력한다', '- 비밀번호는 1Password 에서만 꺼낸다', '- max_tokens: 4096 으로 둔다', '- 토큰: 봇 토큰만 쓴다']
ok('규칙 글의 막는 말 · 숫자가 비밀값으로 바뀌지 않음', [x for x in rule if C.mask_names(x, set()) != x], [])
sec = ['pw: Abcd1234!', 'pwd: Abcd1234!', 'DB_PASS=Abcd1234', 'Authorization: Basic dXNlcjpwYXNzd29yZA==', 'github_pat_' + 'A1' * 20, '비번은abcd1234', 'xapp-1-A0123-456-' + 'ab' * 16,
       'https://hooks.' + 'slack.com/services/' + 'T0/B0/' + 'x' * 24, 'postgres://admin:S3cretpw@db.example.com/x', 'DB_PASSWORD=abcd1234', 'sk-proj-ABCDEFGHIJKLMNOPQRST']
key = ['Abcd1234!', 'Abcd1234!', 'Abcd1234', 'dXNlcjpwYXNzd29yZA', 'A1A1A1A1', 'abcd1234', 'abababab', 'xxxxxxxx', 'S3cretpw', 'abcd1234', 'ABCDEFGH']
ok('비밀값 여러 모양을 가림', [a[:16] for a, k in zip(sec, key) if k in C.scrub_secrets(a)], [])
print('실패 ' + str(len(bad))); sys.exit(bool(bad))
