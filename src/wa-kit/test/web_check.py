"""화면 서버(tools/va/web.py) 시험. 기록이 하나 이상 처리된 시험용 저장소(VA_KB) · 상태(VA_STATE)에서만 돌린다. 줄 꼴: 통과 | 이름 | 내용
  python -X utf8 -I test\\web_check.py        맥 앱이 하던 일을 하나씩 HTTP 로 해 보고 파일이 바뀌었는지 본다"""
import hashlib, hmac, http.client, json, os, re, subprocess, sys, time, urllib.parse
from pathlib import Path

ROOT = Path(os.environ.get('VA_TEST_ROOT') or Path(__file__).resolve().parents[1])      # 설치본을 시험할 때는 그 폴더
sys.path.insert(0, str(ROOT / 'tools'))
KB, STATE = Path(os.environ['VA_KB']), Path(os.environ['VA_STATE'])
assert KB != Path.home() / 'VoiceArchive' and 'VoiceArchive' not in KB.name, '진짜 저장소에는 시험하지 않는다'
import va_win                                                  # noqa: E402

os.environ['VA_QUIET'] = '1'
ok = bad = 0


def check(name, cond, detail=''):
    global ok, bad
    ok, bad = ok + bool(cond), bad + (not cond)
    print(f"{'통과' if cond else '실패'} | 화면: {name} | {str(detail)[:200] if not cond or detail else ''}", flush=True)


def req(method, path, body=None, token=None, headers=None, host=None):
    i = json.loads((STATE / 'app.json').read_text(encoding='utf-8'))
    c = http.client.HTTPConnection(i['host'], i['port'], timeout=60)
    h = dict(headers or {})
    if token is None:
        h['X-VA-Token'] = i['token']
    elif token:
        h['X-VA-Token'] = token
    if host:
        h['Host'] = host
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    c.request(method, path, data, h)
    r = c.getresponse(); raw = r.read()
    return r.status, dict(r.getheaders()), raw


def api(path, body=None):
    st, _, raw = req('POST' if body is not None else 'GET', path, body)
    try:
        return st, json.loads(raw)
    except ValueError:
        return st, raw


def todo_text():
    return (KB / 'todo/todo.md').read_text(encoding='utf-8')


def wait(fn, sec=15):
    end = time.time() + sec
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return fn()


def open_todo(text):
    return next((t for t in api('/api/todos')[1]['open'] if t['text'] == text), None)


def main():
    cmd = [sys.executable, '-X', 'utf8', '-I', str(ROOT / 'tools' / 'va_win.py')]
    p = subprocess.Popen([*cmd, 'app'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from va import web
    try:
        me = wait(web.alive, 30)
        url = web.open_url() if me else None
        check('서버가 뜨고 주소에는 열쇠 대신 한 번짜리 표만', url and '/#k=' in url and me['token'] not in url, '' if url else '안 뜸')
        if not url:
            return
        tk = url.split('#k=')[1]
        enter = lambda t: req('POST', '/api/enter', {'ticket': t}, token='')
        st, _, raw = enter(tk)
        check('표를 열쇠로 바꿈', st == 200 and json.loads(raw)['token'] == me['token'])
        n, end, mac = tk.split('.')
        old = f"{n}.{int(time.time()) - 5}"
        old += '.' + web.sign(me['token'], 'open:%s:%s:%s' % (web.at(me), *old.split('.')))
        other = web.ticket({**me, 'port': me['port'] + 1})
        check('두 번째 · 지난 · 꾸민 · 다른 포트의 표는 안 됨', [enter(t)[0] for t in (tk, old, f'{n}x.{end}.{mac}', f'{n}.{int(end) + 9}.{mac}', other, '', 'a')] == [401] * 7)
        # 다른 프로그램이 앞 포트를 잡고 진짜 서버로 넘겨도(중계 · 리다이렉트) 열쇠 · 표가 나가지 않음
        import http.server, threading
        seen = []

        class Relay(http.server.BaseHTTPRequestHandler):
            mode = 'relay'

            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append((self.path, dict(self.headers)))
                if self.mode == 'relay':
                    body = req('GET', self.path, token='')[2]
                    self.send_response(200); self.end_headers(); self.wfile.write(body)
                else:
                    self.send_response(302); self.send_header('Location', f"http://{web.at(me)}{self.path}"); self.end_headers()
        bad_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Relay); threading.Thread(target=bad_srv.serve_forever, daemon=True).start()
        info, web.info = web.info, lambda: {**me, 'host': '127.0.0.1', 'port': bad_srv.server_address[1]}
        got = [bool(web.alive())]
        Relay.mode = 'redirect'; got.append(bool(web.open_url())); got.append(web.stop())
        bad_srv.shutdown()
        # 그 포트를 HTTP 가 아닌 프로그램이 잡아도 죽지 않음
        import socket
        raw_srv = socket.create_server(('127.0.0.1', 0)); answers = [b'SSH-2.0-x\r\n', b'HTTP/1.1 200 OK\r\nContent-Length: 99\r\n\r\n{', b'HTTP/1.1 200 OK\r\n\r\n' + b'[' * 200000, b'']

        def raw_loop():
            for a in answers:
                c = raw_srv.accept()[0]; c.recv(2000)
                try:
                    c.sendall(a)
                except OSError:
                    pass
                c.close()
        threading.Thread(target=raw_loop, daemon=True).start()
        web.info = lambda: {**me, 'host': '127.0.0.1', 'port': raw_srv.getsockname()[1]}
        odd = [web.alive() for _ in answers]; raw_srv.close(); web.info = info
        check('그 포트의 깨진 답에도 죽지 않음', odd == [None] * 4, odd)
        check('앞 포트를 잡은 다른 프로그램(중계 · 리다이렉트)에는 열쇠가 안 나감', got == [False] * 3 and len(seen) == 3 and me['token'] not in repr(seen), (got, [p for p, _ in seen]))
        os.environ['http_proxy'] = 'http://127.0.0.1:9'
        check('시스템 프록시로 나가지 않음', bool(web.alive())); os.environ.pop('http_proxy')
        # 보안
        st, h, raw = req('GET', '/', token='')
        page = raw.decode('utf-8')
        check('페이지에 CSP 와 번호(nonce)', st == 200 and "default-src 'none'" in h.get('Content-Security-Policy', '') and '__NONCE__' not in page)
        check('페이지에 바깥 주소 없음', not re.search(r'(?:src|href)=["\']https?://', page))
        check('열쇠 없으면 자료 안 줌', req('GET', '/api/todos', token='')[0] == 401 and req('GET', '/api/todos', token='x' * 48)[0] == 401)
        check('다른 Host 거절(DNS 되돌리기)', [req('GET', '/api/todos', host=x)[0] for x in ('evil.example:1', f"localhost:{me['port']}", f"127.0.0.1:{me['port'] + 1}")] == [403] * 3)
        check('다른 출처 POST 거절', req('POST', '/api/todo', {'op': 'add', 'text': 'x'}, headers={'Origin': 'https://evil.example'})[0] == 403)
        check('없는 주소 404', api('/api/none')[0] == 404)
        # 기록
        st, rs = api('/api/records')
        check('기록 목록', st == 200 and rs and rs[0]['source'] in ('회의', '메모', '통화'), rs[:1])
        rid = rs[0]['id']
        st, r = api('/api/record?id=' + urllib.parse.quote(rid))
        check('기록 하나(화자 · 요약 · 항목 · 전문)', st == 200 and r['utts'] and r['speakers'] and r['summary'] and r['fragments'])
        check('회의록이 함께 옴', bool(r.get('minutes')))
        check('흐름 칩', r['flows'] == ['협력사 연동'], r['flows'])
        word = next((w for u in r['utts'] for w in u['t'].split() if len(w) >= 2), '')
        st, hit = api('/api/records?q=' + urllib.parse.quote(word))
        check('전문 검색과 시각', hit and hit[0]['hits'] and re.match(r'\d\d:\d\d', hit[0]['hits'][0]['t']), word)
        check('없는 말 검색은 0건', api('/api/records?q=' + urllib.parse.quote('없는낱말가나다'))[1] == [])
        check('밖의 기록 이름은 못 읽음', api('/api/record?id=' + urllib.parse.quote('../../settings'))[0] == 404)
        # 음성
        a = f"/audio?id={urllib.parse.quote(rid)}&k={r['audio_key']}"
        st, h, raw = req('GET', a, token='', headers={'Range': 'bytes=0-99'})
        check('음성 일부 받기(구간 이동)', st == 206 and len(raw) == 100 and h['Content-Range'].startswith('bytes 0-99/'), (st, len(raw)))
        st, h, raw = req('GET', a, token='', headers={'Range': 'bytes=-50'})
        check('음성 끝부분 받기', st == 206 and len(raw) == 50)
        check('음성 열쇠가 다르면 거절', req('GET', a[:-3] + 'abc', token='')[0] == 401)
        # 글
        st, t = api('/api/text?kind=minutes&id=' + urllib.parse.quote(rid))
        check('회의록 복사 글', t['text'].startswith('# ') and '틀릴 수 있어요' in t['text'] and t['name'].endswith('회의록.md'))
        check('전문 포함 회의록', '## 전문' in api('/api/text?kind=full&id=' + urllib.parse.quote(rid))[1]['text'])
        check('전문만', re.search(r'(?m)^\[\d\d:\d\d\] ', api('/api/text?kind=transcript&id=' + urllib.parse.quote(rid))[1]['text']))
        st, s = api('/api/share', {'id': rid})
        check('공유용 HTML 만들기', st == 200 and Path(s['path']).is_file() and '<html' in Path(s['path']).read_text(encoding='utf-8')[:400].lower(), s)
        check('탐색기에서 보기(기록 파일)', api('/api/reveal', {'id': rid})[1].get('path', '').endswith('.md'))
        check('받은 녹음 · 실패 폴더 열기', all(Path(api('/api/reveal', {'what': w})[1]['path']).is_dir() for w in ('inbox', 'failed')))
        # 할 일
        st, d = api('/api/todos')
        check('녹음에서 나온 할 일과 근거', d['open'] and any(t['evidence'] and t['evidence'][0]['quote'] for t in d['open']), d['open'][:1])
        st, x = api('/api/todo', {'op': 'add', 'text': '계약서 <b>검토</b> --> 끝내기', 'due': '2026-12-31'})
        check('할 일 추가', x.get('result') == 'saved' and '- [ ] 계약서 <b>검토</b> 끝내기 📅 2026-12-31' in todo_text().replace('  ', ' '), x)
        t = open_todo('계약서 <b>검토</b> 끝내기') or next((t for t in api('/api/todos')[1]['open'] if '계약서' in t['text']), None)
        check('추가한 할 일이 목록에(제목 "기타")', t and t['due'] == '2026-12-31' and t['project'] is None, t)
        st, x = api('/api/todo', {'op': 'update', 'id': t['id'], 'raw': t['raw'], 'text': '계약서 검토 끝내기', 'due': '2027-01-05'})
        check('문구 · 기한 고치기', x['result'] == 'saved' and '계약서 검토 끝내기 📅 2027-01-05' in todo_text(), x)
        t = open_todo('계약서 검토 끝내기')
        st, x = api('/api/todo', {'op': 'update', 'id': t['id'], 'raw': t['raw'], 'text': t['text'], 'due': None})
        check('기한 없애기', '계약서 검토 끝내기\n' in todo_text() + '\n', x)
        t = open_todo('계약서 검토 끝내기')
        api('/api/todo', {'op': 'done', 'id': t['id'], 'raw': t['raw']})
        check('끝냄', '- [x] 계약서 검토 끝내기' in todo_text())
        rec_todo = next(t for t in api('/api/todos')[1]['open'] if t['id'].startswith('t-'))
        api('/api/todo', {'op': 'done', 'id': rec_todo['id'], 'raw': rec_todo['raw']})
        done = next(t for t in api('/api/todos')[1]['done'] if t['id'] == rec_todo['id'])
        st, x = api('/api/todo', {'op': 'reopen', 'id': done['id'], 'raw': done['raw'], 'text': done['text'], 'due': done['due'] or done['state_due']})
        back = next((t for t in api('/api/todos')[1]['open'] if t['id'] == rec_todo['id']), None)
        check('끝낸 일 다시 열기(기한 살림)', back and back['due'] == rec_todo['due'], (x, back and back['due'], rec_todo['due']))
        ids = [t['id'] for t in api('/api/todos')[1]['open']]
        api('/api/todo', {'op': 'order', 'ids': ids[::-1]})
        check('순서 저장(todo/order.json)', json.loads((KB / 'todo/order.json').read_text(encoding='utf-8')) == ids[::-1])
        check('없는 할 일은 저장 못 했다고 알림', api('/api/todo', {'op': 'done', 'id': 't-9999', 'raw': 'x'})[1].get('result') == 'lost')
        check('빈 할 일 거절', api('/api/todo', {'op': 'add', 'text': '  '})[0] == 400)
        # 처리 중에 고치기: 잠금을 쥔 동안 줄에 두었다가 풀리면 저장
        lock = va_win.Lock(); assert lock.take(wait=5)
        (STATE / 'running.json').write_text(json.dumps({'cmd': 'process', 'at': time.time()}), encoding='utf-8')
        st, x = api('/api/todo', {'op': 'add', 'text': '처리 중에 적은 일'})
        check('처리 중 고침은 기다림', x['result'] == 'queued' and '처리 중에 적은 일' not in todo_text(), x)
        check('기다리는 고침도 화면에는 보임', bool(open_todo('처리 중에 적은 일')) and api('/api/todos')[1]['waiting'] == 1)
        check('처리 중 표시', api('/api/status')[1]['busy'] is True)
        lock.free(); (STATE / 'running.json').unlink()
        check('처리가 끝나면 저장', wait(lambda: '처리 중에 적은 일' in todo_text()))
        check('처리 중 표시 꺼짐', api('/api/status')[1]['busy'] is False)
        t = open_todo('처리 중에 적은 일')
        api('/api/todo', {'op': 'remove', 'id': t['id'], 'raw': t['raw']})
        check('지우기', '처리 중에 적은 일' not in todo_text())
        # 화자 이름
        lab = r['main'][-1]
        st, x = api('/api/rename', {'id': rid, 'label': lab, 'name': '박가람'})
        md = (KB / r['md']).read_text(encoding='utf-8')
        check('화자 이름 고치기(기록 머리말)', x.get('result') == 'saved' and re.search(r'(?m)^speakers: .*"%s": "박가람"' % re.escape(lab), md), x)
        check('없는 화자는 거절', api('/api/rename', {'id': rid, 'label': 'ZZ', 'name': '가'})[0] == 400)
        (KB / 'people').mkdir(exist_ok=True)
        (KB / 'people/시험이.md').write_text('---\nname: "시험이"\n---\n', encoding='utf-8')
        names = api('/api/record?id=' + urllib.parse.quote(rid))[1].get('people')
        check('화자 이름 제안(저장소의 사람, 나는 뺌)', names and names[0] == '시험이' and '나' not in names and len(names) <= 4, names)
        (KB / 'people/시험이.md').unlink()
        # 흐름 · 리포트 · 상태
        st, f = api('/api/flows')
        check('흐름 목록 · 글', f and f[0]['name'] == '협력사 연동' and api('/api/flow?name=' + urllib.parse.quote('협력사 연동'))[1]['body'], f)
        rep = api('/api/reports')[1]
        check('할 일 리포트 목록', isinstance(rep, list) and all(api('/api/report?kind=%s&date=%s' % (urllib.parse.quote(x['kind']), x['date']))[1]['text'] for x in rep), rep)
        st, s = api('/api/status')
        check('상태 줄(급한 일 · 오늘 정리 · 실패)', {'urgent', 'done', 'failed', 'last', 'inbox'} <= set(s) and s['done'] >= 1, s)
        # 물어보기
        st, x = api('/api/ask', {'q': '이번 주 할 일은?'})
        v = wait(lambda: (lambda v: v if not v['running'] else None)(api('/api/ask')[1]), 60) or {}
        check('물어보기 답과 근거', x.get('ok') and v.get('history') and 'records/' in v['history'][-1]['a'] and not v['history'][-1]['failed'], v.get('history', [])[-1:])
        check('물어보기 엔진 표시(Opus 5.5 · xhigh)', 'Opus 5.5' in v.get('engine', '') and 'xhigh' in v['engine'], v.get('engine'))
        calls = sorted(Path(os.environ['VA_FAKE_DIR']).glob('call-*-ask.json'))
        c = json.loads(calls[-1].read_text(encoding='utf-8')) if calls else {'args': [], 'text': ''}
        g = c['args']
        check('물어보기는 읽기 도구만 · 격리', '--no-chrome' in g and '--strict-mcp-config' in g and g[g.index('--tools') + 1] == 'Read,Grep,Glob'
              and g[g.index('--setting-sources') + 1] == 'project' and '--no-session-persistence' in g, g)
        check('물어보기 한글 질문이 그대로 감', '질문: 이번 주 할 일은?' in c['text'])
        api('/api/ask', {'q': '느리게 답해 줘'}); time.sleep(1.5)
        t0 = time.time(); api('/api/ask-stop', {})
        v = wait(lambda: (lambda v: v if not v['running'] else None)(api('/api/ask')[1]), 20) or {}
        check('물어보기 멈추기', v.get('history') and v['history'][-1]['failed'] and time.time() - t0 < 15, v.get('history', [])[-1:])
        api('/api/ask-clear', {})
        check('물어보기 대화 지우기', api('/api/ask')[1]['history'] == [])
        st, x = api('/api/check', {})
        check('지금 확인', st == 200 and x.get('msg'))
        check('자세히 보기를 기억', api('/api/pref', {'detail': True})[0] == 200 and api('/api/todos')[1]['detail'] is True)
        # 두 번 안 뜸 · 끄기
        n = subprocess.run([*cmd, 'app'], timeout=60).returncode
        check('두 번째는 뜨지 않음', n == 0 and web.alive() == me)
        check('화면 끄기 단추(맥 앱의 앱 끄기)', '화면 끄기' in page and '/api/quit' in page)
        check('끄기', subprocess.run([*cmd, 'stop-app'], timeout=60, capture_output=True).returncode == 0 and not web.alive())
        check('서버 프로세스 끝남', wait(lambda: p.poll() is not None, 15) is not None and p.poll() is not None)
        p = subprocess.Popen([*cmd, 'app'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        again = wait(web.alive, 30) or {}
        check('다시 켜면 주소 · 포트 · 열쇠가 바뀜', again.get('token') and web.at(again) != web.at(me) and (os.name != 'nt' or again['host'] != me['host']) and again['token'] != me['token'] and req('GET', '/api/todos', token=me['token'])[0] == 401)
        subprocess.run([*cmd, 'stop-app'], timeout=60, capture_output=True)
    finally:
        if p.poll() is None:
            p.kill()
    print(f'합계: 통과 {ok} · 실패 {bad}')


if __name__ == '__main__':
    for st in (sys.stdout, sys.stderr):
        st.reconfigure(encoding='utf-8', errors='replace')
    main()
    sys.exit(1 if bad or not ok else 0)
