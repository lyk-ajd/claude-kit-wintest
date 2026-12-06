"""공용 잠금(common.file_lock) 시험: 맥 · 윈도우 둘 다에서 돈다(2026-12-02, 윈도우는 test/ci.ps1 이 부름).

1. 자식 프로세스가 잠금을 쥐고 2초 버티는 동안 부모는 기다려야 한다(1.5초 넘게).
2. 프로세스 넷이 같은 파일에 잠금 안에서 읽고 한 줄 더해 다시 쓰기를 20번씩: 줄이 80개 그대로여야 한다(decide.py 거절 보관과 같은 꼴).
쓰는 법: python3 -I tools/lock_test.py   (통과면 rc 0)
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402


def child_hold(lock, mark):
    with C.file_lock(lock):
        open(mark, 'w').close()
        time.sleep(2)


def child_append(lock, target, tag):
    for k in range(20):
        with C.file_lock(lock):
            lines = open(target, encoding='utf-8').read().splitlines() if os.path.exists(target) else []
            lines.append(f'{tag}-{k}')
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), prefix='.t-')
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines) + '\n')
            os.replace(tmp, target)


def main():
    if len(sys.argv) > 1:
        return child_hold(*sys.argv[2:]) if sys.argv[1] == 'hold' else child_append(*sys.argv[2:])
    me = [sys.executable, '-X', 'utf8', '-I', os.path.abspath(__file__)]
    d = tempfile.mkdtemp(prefix='fl-lock-')
    lock, mark, target = (os.path.join(d, x) for x in ('t.lock', 'held', 'rows.txt'))
    ok = True
    p = subprocess.Popen(me + ['hold', lock, mark])
    t0 = time.time()
    while not os.path.exists(mark) and time.time() - t0 < 30:
        time.sleep(0.05)
    t1 = time.time()
    with C.file_lock(lock):
        waited = time.time() - t1
    p.wait()
    print(f'1. 다른 프로세스가 쥔 동안 기다림 {waited:.1f}초(1.5초 넘어야 통과)')
    ok &= waited > 1.5
    ps = [subprocess.Popen(me + ['append', lock, target, f'p{i}']) for i in range(4)]
    for q in ps:
        q.wait()
    n = len(open(target, encoding='utf-8').read().splitlines())
    print(f'2. 네 프로세스가 20번씩 더한 줄 {n}개(80개여야 통과)')
    ok &= n == 80
    shutil.rmtree(d, ignore_errors=True)
    print('통과' if ok else '실패')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
