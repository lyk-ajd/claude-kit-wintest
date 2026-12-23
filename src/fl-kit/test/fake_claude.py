"""시험용 가짜 claude -p(모델을 부르지 않음, 2026-12-02). 윈도우 시험(test/ci.ps1)은 test/fake-claude.cmd 로, 맥 시험은 PATH 앞의 claude 로 부른다.

- 받은 것을 FEEDBACK_LOOP_FAKE_DIR/call-*.json 에 호출마다 남긴다(단계 · 인자 · 시스템 글을 파일로 받았는지 · 받은 id 수).
- 지시문 첫머리로 단계를 알아보고, 받은 id 마다 정해 둔 답을 --output-format json 꼴로 낸다.
  1차 거름: 모두 후보 / 확정: 모두 정정 / 원인 · 안: 안 둘(P1 · P2) / 쓸모 판정: 모두 쓸모 있음.
- FEEDBACK_LOOP_FAKE_FAIL=login 이면 로그인 없는 claude 처럼 is_error 답과 끝 코드 1.
  net · billing 은 12-18 · 12-16 실제 실패 글(ENOTFOUND · 결제 밀림)로, hang 은 FEEDBACK_LOOP_FAKE_HANG 초 멈춤(실제 시계 상한 시험, 12-21).
  FEEDBACK_LOOP_FAKE_FAIL_PHASE=verify 처럼 주면 그 단계만 실패(일부 실패 밤 흉내).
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


def main():
    sf = arg('--system-prompt-file')
    system = open(sf, encoding='utf-8').read() if sf else (arg('--system-prompt') or '')
    user = sys.stdin.read()
    ids = list(dict.fromkeys(re.findall(r'^### 메시지 (\S+) \(', user, re.M)))
    if '**후보**를 넓게 골라내는 1차 거름' in system:
        phase, out = 'scan', [{'id': i, 'c': 1} for i in ids]
    elif '**확정**하는 판정자' in system:
        phase, out = 'verify', [{'id': i, 'label': 'Y', 'kind': '정정', 'evidence': '표로 하라고 했잖아',
                                 'claude_did': '표 대신 글로 정리함', 'lesson': '정리 형식을 사용자가 말한 대로 따른다'} for i in ids]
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
                 'old': '', 'new': os.environ.get('FEEDBACK_LOOP_FAKE_NEW') or '- 고친 뒤에는 바뀐 줄을 먼저 보여 준다(시험 안 2)', 'why': '시험 1번', 'directive': '', 'trim': json.loads(os.environ.get('FEEDBACK_LOOP_FAKE_TRIM') or '{}')}],
            'observe': [], 'direction': [], 'again': [], 'memory_done': []}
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
    elif '정답표를 만드는 채점자' in system and ids:
        phase, out = 'grade', [{'id': i, 'label': 'Y', 'kind': '정정', 'sure': '높음', 'reason': '시험'} for i in ids]
    elif '어긴 규칙끼리 묶는 사람' in system:
        vs = re.findall(r'^(V\d+) \|', user, re.M)
        phase, out = 'group', [{'g': '', 'ids': vs, 'rule': '정리 형식은 사용자가 말한 대로', 'ref': '~/.claude/CLAUDE.md:2', 'machine': 'yes', 'how': '시험'}]
    elif '검사(정규식)를 짜는 사람' in system:
        phase, out = 'check', {'id': 'sim-check', 'where': 'say', 'scope': '', 'any': ['정리'], 'all': [], 'not': [], 'say': '시험 검사'}
    elif '정말 그 규칙을 어긴 것인지' in system:
        phase, out = 'checkjudge', [{'id': i, 'v': 'Y', 'why': '시험'} for i in re.findall(r'^### (H\d+)$', user, re.M)]
    elif '판정 지시문을 다듬는 사람' in system:
        phase, out = 'self', {'why': '시험', 'edits': []}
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
                      'modelUsage': {model: {'inputTokens': 100, 'outputTokens': 10, 'cacheReadInputTokens': 0,
                                             'cacheCreationInputTokens': 0}}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
