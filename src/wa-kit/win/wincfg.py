"""install.ps1 이 부르는 설정 도우미(5.1 의 ConvertTo-Json 은 깊은 값 · 순서를 잃어 파이썬으로 고친다).
  wincfg.py win <설치 폴더> [kb] [remote]          win.json(저장소 위치 · 드라이브 연결 이름). 빈 값은 있던 것을 둔다
  wincfg.py settings <kb 폴더>                     처음이면 settings.json 을 만든다(지금부터의 녹음만, 받아쓰기는 whisper). 있으면 그대로
  wincfg.py desktop-add <설치 폴더> <설정 파일 …>   Claude 데스크톱 연결 work-assistant 를 넣는다(다른 연결 값은 그대로, 고치기 전 .bak 사본)
  wincfg.py desktop-remove <설치 폴더> <설정 파일 …>  이 설치 폴더를 가리키는 연결만 뺀다
다른 연결의 값(키가 있을 수 있다)은 찍지 않는다."""
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path


def read(p):
    """JSON 사전. 파일이 없거나 비었으면 빈 사전, 깨졌으면 None(건드리지 않게)."""
    try:
        text = p.read_text(encoding='utf-8-sig')
    except OSError:
        return {} if not p.exists() else None
    if not text.strip():
        return {}
    try:
        d = json.loads(text)
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def write(p, d, indent=2):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=indent) + '\n', encoding='utf-8')
    os.replace(tmp, p)


def entry(agent):
    agent = Path(agent)
    return {'command': str(agent / 'venv' / 'Scripts' / 'python.exe'), 'args': ['-X', 'utf8', '-I', str(agent / 'tools' / 'mcp_server.py')]}


def same_place(conn, agent):
    """그 연결이 이 설치 폴더의 mcp_server.py 를 가리키나(대소문자 · 빗금 차이는 무시)."""
    if not isinstance(conn, dict):
        return False
    want = os.path.normcase(os.path.normpath(str(Path(agent) / 'tools' / 'mcp_server.py')))
    return any(os.path.normcase(os.path.normpath(str(a))) == want for a in conn.get('args') or [])


def main(a):
    cmd = a[0] if a else ''
    if cmd == 'win':
        p = Path(a[1]) / 'win.json'; d = read(p)
        if d is None:
            d = {}
        for k, v in (('kb', a[2] if len(a) > 2 else ''), ('remote', a[3] if len(a) > 3 else '')):
            if v and v != '-':
                d[k] = v
        d.setdefault('kb', str(Path.home() / 'VoiceArchive'))
        d.setdefault('remote', 'gdrive')
        write(p, d); print(d['kb']); return 0
    if cmd == 'settings':
        p = Path(a[1]) / 'settings.json'
        if p.exists():
            print('settings.json 있음(그대로 둠)'); return 0
        write(p, {'start_after': f'{datetime.now():%Y-%m-%d %H:%M}', 'long_engine': 'whisper', 'history': []}, 1)
        print('settings.json 만듦(지금부터의 녹음만 정리)'); return 0
    if cmd in ('desktop-add', 'desktop-remove'):
        agent, bad = a[1], 0
        for f in a[2:]:
            p = Path(f); d = read(p)
            if d is None:
                print(f'!! 설정 파일을 읽지 못해 건드리지 않음: {p}'); bad = 1; continue
            m = d.get('mcpServers')
            if not isinstance(m, dict):
                m = {}
            if cmd == 'desktop-add':
                if m.get('work-assistant') == entry(agent):
                    print('연결 있음:', p); continue
                m['work-assistant'] = entry(agent); d['mcpServers'] = m
            else:
                mine = [k for k, v in m.items() if same_place(v, agent)]
                if not mine:
                    continue
                for k in mine:
                    m.pop(k)
            if p.exists():
                shutil.copy2(p, p.with_name(p.name + '.bak'))
            write(p, d); print('연결 넣음:' if cmd == 'desktop-add' else '연결 뺌:', p)
        return bad
    print('모르는 명령', cmd); return 2


if __name__ == '__main__':
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
