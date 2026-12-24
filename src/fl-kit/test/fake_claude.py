"""시험용 가짜 claude -p(모델을 부르지 않음, 2026-12-02). 윈도우 시험(test/ci.ps1)은 test/fake-claude.cmd 로, 맥 시험은 PATH 앞의 claude 로 부른다.

- 받은 것을 FEEDBACK_LOOP_FAKE_DIR/call-*.json 에 호출마다 남긴다(단계 · 인자 · 시스템 글을 파일로 받았는지 · 받은 id 수).
- 지시문 첫머리로 단계를 알아보고, 받은 id 마다 정해 둔 답을 --output-format json 꼴로 낸다.
  1차 거름: 모두 후보 / 확정: 모두 정정 / 원인 · 안: 안 둘(P1 · P2) / 쓸모 판정: 모두 쓸모 있음.
- FEEDBACK_LOOP_FAKE_FAIL=login 이면 로그인 없는 claude 처럼 is_error 답과 끝 코드 1.
  net · billing 은 12-18 · 12-16 실제 실패 글(ENOTFOUND · 결제 밀림)로, hang 은 FEEDBACK_LOOP_FAKE_HANG 초 멈춤(실제 시계 상한 시험, 12-21).
  FEEDBACK_LOOP_FAKE_FAIL_PHASE=verify 처럼 주면 그 단계만 실패(일부 실패 밤 흉내).
- FEEDBACK_LOOP_FAKE_PROPS=<JSON 파일> 이면 원인 단계가 그 안들을 낸다.
- FEEDBACK_LOOP_FAKE_MARK=<폴더> 이면 답의 모든 칸에 서로 다른 표시 비밀값 · 이름을 넣고(marks.py), 무엇을 어디에 넣었는지 그 폴더에 적는다.
  FEEDBACK_LOOP_FAKE_BAD=error · garbage · nojson 이면 표시가 든 오류 글 · JSON 아닌 출력 · JSON 없는 답을 낸다(FAIL_PHASE 로 단계를 고름).
- --no-session-persistence 가 없으면 진짜 claude 처럼 받은 글을 ~/.claude/projects 에 남긴다. --help 에 그 옵션이 있다고 답한다.
- FEEDBACK_LOOP_FAKE_SKIP=1 이면 확정 단계 답에서 마지막 id 를 늘 빼먹는다(부르기는 잘 되는데 답이 빠지는 밤, 12-21).
"""
import json
import os
import re
import sys
import time


def arg(name):
    a = sys.argv
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else None


def keep_session(system, user):
    """진짜 claude -p 는 받은 글을 작업 폴더 이름의 기록 폴더에 남긴다."""
    d = os.path.join(os.path.expanduser('~'), '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', os.getcwd()))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f'{time.time_ns()}-{os.getpid()}.jsonl'), 'w', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': user}}, ensure_ascii=False) + '\n')


def main():
    if '--help' in sys.argv:
        print('  --no-session-persistence   Disable session persistence')
        return
    sf = arg('--system-prompt-file')
    system = open(sf, encoding='utf-8').read() if sf else (arg('--system-prompt') or '')
    user = sys.stdin.read()
    ids = list(dict.fromkeys(re.findall(r'^### 메시지 (\S+) \(', user, re.M)))
    mark = os.environ.get('FEEDBACK_LOOP_FAKE_MARK')
    if mark and '--no-session-persistence' not in sys.argv:
        keep_session(system, user)
    no = {i for i in ids if mark and int(re.sub(r'\D', '', i.split(':')[-1]) or 0) % 3 == 1}  # 채점 묶음이 만들어지게 셋 중 하나는 지적 아님
    if '**후보**를 넓게 골라내는 1차 거름' in system:
        phase, out = 'scan', [{'id': i, 'c': 1} for i in ids]
    elif '**확정**하는 판정자' in system:
        phase, out = 'verify', [{'id': i, 'label': 'Y', 'kind': '정정', 'evidence': '표로 하라고 했잖아',
                                 'claude_did': '표 대신 글로 정리함', 'lesson': '정리 형식을 사용자가 말한 대로 따른다'} for i in ids]
        out = [{**x, 'label': 'N'} if x['id'] in no else x for x in out]
        if os.environ.get('FEEDBACK_LOOP_FAKE_SKIP') and out:
            out = out[:-1]
    elif '**원인**을 가리고' in system:
        first, last = (ids[0], ids[-1]) if ids else ('', '')
        phase, out = 'classify', {
            'items': [{'id': i, 'cause': os.environ.get('FEEDBACK_LOOP_FAKE_CAUSE') or '규칙없음', 'rule_ref': '', 'why': '시험'} for i in ids],
            'proposals': [
                {'pid': 'P1', 'ids': [first], 'cause': os.environ.get('FEEDBACK_LOOP_FAKE_CAUSE') or '규칙없음', 'action': '줄더함', 'file': '~/.claude/CLAUDE.md', 'line': 2,
                 'old': '', 'new': '- 정리 형식은 사용자가 말한 대로 따른다(시험 안 1)', 'why': '시험 1번', 'directive': '', 'trim': {}},
                {'pid': 'P2', 'ids': [last], 'cause': os.environ.get('FEEDBACK_LOOP_FAKE_CAUSE') or '규칙없음', 'action': '줄더함', 'file': '~/.claude/CLAUDE.md', 'line': 60,
                 'old': '', 'new': '- 고친 뒤에는 바뀐 줄을 먼저 보여 준다(시험 안 2)', 'why': '시험 1번', 'directive': '', 'trim': {}}],
            'observe': [], 'direction': [], 'again': [], 'memory_done': []}
        mems = re.findall(r'^----- 기억 (.+?) -----$', user, re.M) if mark else []
        if mems:  # 기억 파일 이름이 근거 · 처리 결과로 보고서에 가게
            out['proposals'][0]['ids'] += ['mem:' + os.path.basename(mems[0])]
            out['memory_done'] = [{'file': m, 'result': '안 냄: 이미 있음'} for m in mems[1:]]
        if os.environ.get('FEEDBACK_LOOP_FAKE_PROPS'):  # 정해 둔 안을 냄(규칙 글이 보고서에 그대로 실리나, 12-24)
            with open(os.environ['FEEDBACK_LOOP_FAKE_PROPS'], encoding='utf-8') as f:
                out['proposals'] = [{'pid': f'P{k}', 'ids': [first], 'cause': '규칙없음', 'why': '시험', 'directive': '', 'trim': {}, **p} for k, p in enumerate(json.load(f), 1)]
    elif '규칙 파일 개선 안을 채점' in system:
        pids = re.findall(r'^## 안 (\S+)', user, re.M)
        phase, out = 'useful', [{'pid': p, 'verdict': 'useful', 'why': '시험'} for p in pids]
    elif '# 규칙 목록' in system and '규칙 장부의 판정자' in system:  # 12-24 장부: 지적마다 첫 규칙과 같다고 답함
        phase, out = 'recur', [{'id': i, 'blame': '시험', 'same': ['R1'], 'near': []} for i in re.findall(r'^(C\d+): ', user, re.M)]
    elif '# 상황 목록' in system:
        phase, out = 'expose', [{'id': i, 'r': ['R1']} for i in re.findall(r'^### (M\d+)$', user, re.M)]
    elif '지금 어느 줄에 있는지 찾는' in system:
        phase, out = 'locate', [{'key': k, 'line': 0} for k in re.findall(r'^- key (\S+):', user, re.M)]
    elif '실제로 지적을 줄이는지 보고' in system:
        phase, out = 'revise', [{'key': k, 'action': '검사로', 'file': '', 'line': 0, 'new': '시험 검사: 마지막 글에 표가 없으면 알림', 'drop': 0, 'why': '시험'}
                                for k in re.findall(r'^## key (\S+)', user, re.M)]
    elif re.search(r'^## key \S+\n갈래:', user, re.M):
        phase, out = 'target', [{'key': k, 'target': 'Claude 가 정리 형식을 사용자가 말한 대로 하지 않았다', 'when': '정리 글을 쓸 때', 'guard': False}
                                for k in re.findall(r'^## key (\S+)', user, re.M)]
    elif '정답표를 만드는 채점자' in system and '원인 셋' in system:
        phase, out = 'cause', [{'id': i, 'cause': '규칙없음', 'why': '시험'} for i in dict.fromkeys(re.findall(r'\b[0-9a-f]{8}:\d+\b', user))]
    elif '정답표를 만드는 채점자' in system and ids:
        off = {i for i in ids if mark and int(re.sub(r'\D', '', i.split(':')[-1]) or 0) % 5 == 2}  # 자기 고치기가 볼 틀린 사례
        phase, out = 'grade', [{'id': i, 'label': 'N' if (i in no) != (i in off) else 'Y', 'kind': '정정', 'sure': '높음', 'reason': '시험'} for i in ids]
    elif '어긴 규칙끼리 묶는 사람' in system:
        vs = re.findall(r'^(V\d+) \|', user, re.M)
        phase, out = 'group', [{'g': '', 'ids': vs, 'rule': '정리 형식은 사용자가 말한 대로', 'ref': '~/.claude/CLAUDE.md:2', 'machine': 'yes', 'how': '시험'}]
    elif '검사(정규식)를 짜는 사람' in system:
        phase, out = 'check', {'id': 'sim-check', 'where': 'say', 'scope': '', 'any': ['정리'], 'all': [], 'not': [], 'say': '시험 검사'}
    elif '정말 그 규칙을 어긴 것인지' in system:
        phase, out = 'checkjudge', [{'id': i, 'v': 'Y', 'why': '시험'} for i in re.findall(r'^### (H\d+)$', user, re.M)]
    elif '판정 지시문을 다듬는 사람' in system:
        phase, out = 'self', {'why': '시험', 'edits': []}
        if mark:
            old = next((l for l in user.split('\n')[1:] if l.startswith('- ') and len(l) > 40 and user.count(l) == 1), '')
            out['edits'] = [{'old': old, 'new': old[:-6]}]
    else:
        phase, out = 'other', []
    d = os.environ.get('FEEDBACK_LOOP_FAKE_DIR')
    if d:
        os.makedirs(d, exist_ok=True)
        argv = list(sys.argv[1:])
        k = argv.index('--system-prompt') if '--system-prompt' in argv else -1
        if k >= 0:
            argv[k + 1] = f'<{len(argv[k + 1])}자>'
        # 병렬 호출이 한 파일에 덧붙이면 윈도우에서 줄이 겹칠 수 있어 호출마다 한 파일
        with open(os.path.join(d, f'call-{time.time_ns()}-{os.getpid()}.json'), 'w', encoding='utf-8') as f:
            json.dump({'phase': phase, 'ids': len(ids), 'sysfile': bool(sf), 'syslen': len(system), 'argv': argv}, f, ensure_ascii=False)
    if mark:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import marks
        out = marks.fill(out, mark, phase)
        bad = os.environ.get('FEEDBACK_LOOP_FAKE_BAD') if os.environ.get('FEEDBACK_LOOP_FAKE_FAIL_PHASE', phase) == phase else ''
        if bad:
            marks.fresh()
            t = '처리하다 멈춤: ' + ' / '.join(marks.make(mark, f'{phase}.{bad}.{k}') for k in range(24))
            if bad == 'garbage':
                print(t, file=sys.stderr)
                print(t)
                sys.exit(1)
            print(json.dumps({'type': 'result', 'is_error': bad == 'error', 'result': t, 'modelUsage': {}}, ensure_ascii=False))
            sys.exit(1 if bad == 'error' else 0)
    fail = os.environ.get('FEEDBACK_LOOP_FAKE_FAIL')
    if fail and os.environ.get('FEEDBACK_LOOP_FAKE_FAIL_PHASE', phase) != phase:
        fail = None
    if fail == 'hang':
        time.sleep(float(os.environ.get('FEEDBACK_LOOP_FAKE_HANG') or 3600))
    texts = {'login': 'Not logged in · Please run /login',  # 로그인 없는 PC 흉내(키트 시험의 실제 글, 12-06 지휘자 F-a)
             'net': f'API Error: Unable to connect to API server {chr(0x2014)} check your internet or DNS (ENOTFOUND)',  # 12-18 nightly.log
             'billing': "Claude Code can't use your Claude subscription, usually because a payment is past due"}  # 12-16 · 12-17 nightly.log
    if fail in texts:
        print(json.dumps({'type': 'result', 'is_error': True, 'result': texts[fail]}, ensure_ascii=False))
        sys.exit(1)
    model = arg('--model') or 'opus'
    print(json.dumps({'type': 'result', 'is_error': False, 'result': json.dumps(out, ensure_ascii=False),
                      'modelUsage': {model: {'inputTokens': int(os.environ.get('FEEDBACK_LOOP_FAKE_TOKENS') or 100), 'outputTokens': 10, 'cacheReadInputTokens': 0,
                                             'cacheCreationInputTokens': 0}}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
