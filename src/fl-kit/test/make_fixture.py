"""시험용 가짜 홈 만들기(2026-12-02): <홈>/.claude/CLAUDE.md 와 대화 기록 하나(사람 메시지 둘 · Claude 답 둘).
실제 기록은 읽지 않는다. 글은 시험용으로 지어낸 것이다.
쓰는 법: python -X utf8 -I test/make_fixture.py <홈> <날짜 YYYY-MM-DD>
"""
import json
import os
import re
import sys


def main():
    home, day = sys.argv[1], sys.argv[2]
    cl = os.path.join(home, '.claude')
    os.makedirs(cl, exist_ok=True)
    with open(os.path.join(cl, 'CLAUDE.md'), 'w', encoding='utf-8') as f:
        f.write('# 시험 규칙\n\n- 답은 한국어로 쓴다.\n')
    cwd = os.path.join(home, 'work', 'proj')
    os.makedirs(cwd, exist_ok=True)
    proj = os.path.join(cl, 'projects', re.sub(r'[^A-Za-z0-9]', '-', cwd))
    os.makedirs(proj, exist_ok=True)
    sid = '0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b'
    rows = []

    def human(text, ts):
        rows.append({'type': 'user', 'message': {'role': 'user', 'content': text}, 'timestamp': ts, 'cwd': cwd,
                     'sessionId': sid, 'origin': {'kind': 'human'}, 'promptSource': 'typed', 'entrypoint': 'cli'})

    def claude(text, ts):
        rows.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': text}]},
                     'timestamp': ts, 'cwd': cwd, 'sessionId': sid})

    human('지난주 판매 숫자 정리해 줘', f'{day}T02:00:00.000Z')
    claude('지난주 판매는 모두 120건이고 화요일이 가장 많았습니다.', f'{day}T02:00:30.000Z')
    human('그게 아니라 표로 정리하라고 했잖아', f'{day}T02:05:00.000Z')
    claude('표로 다시 정리하겠습니다.', f'{day}T02:05:30.000Z')
    human('왜 또 고친 줄을 안 보여줘', f'{day}T02:10:00.000Z')
    claude('고친 줄을 보여 드리겠습니다.', f'{day}T02:10:30.000Z')
    # 기록 파일은 공백 없는 JSON 줄(common.parse_session 이 '"type":"user"' 글자로 먼저 거름)
    with open(os.path.join(proj, sid + '.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n')
    print(os.path.join(proj, sid + '.jsonl'))


if __name__ == '__main__':
    main()
