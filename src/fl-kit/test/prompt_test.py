"""알림판 보내기(tools/board-send.py)의 허용 · 선택 창 정규식 시험(2026-12-21, 지휘자).
Claude Code 2.1.353 신뢰 창은 소문자 「is this a project …」이고 머리 「Accessing workspace」가 없다. 옛 문구와 새 문구를 모두 잡고,
보통 화면 글은 잡지 않는지 본다. 상태 파일은 읽거나 쓰지 않는다(모듈을 가져오기만 함).
쓰는 법: python3 -I test/prompt_test.py   (통과면 rc 0)
"""
import importlib.util
import os
import sys

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
spec = importlib.util.spec_from_file_location('board_send', os.path.join(TOOLS, 'board-send.py'))
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)

HIT = {
    '옛 신뢰 창(대문자, 머리 있음)': ' Accessing workspace:\n\n /Users/me/work/proj\n\n Is this a project you created or one you trust?\n\n ❯ 1. Yes, I trust this folder\n   2. No, exit\n',
    '새 신뢰 창(2.1.353, 소문자, 머리 없음)': ' Quick safety check: is this a project you created or one you trust?\n\n /Users/me/work/proj\n\n ❯ 1. Yes, I trust this folder\n   2. No, exit\n\n Enter to confirm · Esc to cancel\n',
    '새 신뢰 창 문장만(선택지 줄 없이)': 'Quick safety check: is this a project you created or one you trust?',
    '옛 신뢰 창 문장만': 'Is this a project you created or one you trust?',
    '허용 창': 'Do you want to proceed?\n❯ 1. Yes\n  2. No',
    '질문 창': 'Enter to select · ↑/↓ to navigate · Esc to cancel',
}
MISS = {
    '보통 입력 상자': '╭────────╮\n│ > 지휘자 │\n╰────────╯\n❯ \n',
    '보통 답 글(trust 낱말만)': '이 폴더를 trust 목록에 넣었습니다. Is this a test?',
}


def main():
    bad = [k for k, t in HIT.items() if not bs.PROMPT.search(t)] + [k for k, t in MISS.items() if bs.PROMPT.search(t)]
    for k in HIT:
        print(('놓침 ' if k in bad else '잡음 ') + k)
    for k in MISS:
        print(('잘못 잡음 ' if k in bad else '안 잡음 ') + k)
    print('통과' if not bad else f'실패 {len(bad)}')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
