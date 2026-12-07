"""setup.ps1 이 부르는 작은 도우미(파이썬을 따옴표 든 -c 글로 넘기면 5.1 에서 깨져 파일로 둔다).
  pycheck.py                 쓸 수 있는 파이썬(3.12~3.15, 64비트, 자유 스레드 판 아님)이면 실행 파일 자리를 찍고 0, 아니면 1
  pycheck.py pins a==1 …     그 판이 그대로 깔려 있으면 0
  pycheck.py import          받아쓰기 · 화자 구분에 쓰는 패키지를 불러 판을 찍음
  pycheck.py untar <tar> <폴더>   tar 안 첫 폴더를 <폴더> 이름으로 풂"""
import sys


def main(a):
    if not a:
        import struct
        v = sys.version_info[:2]
        gil = getattr(sys, '_is_gil_enabled', lambda: True)()
        if (3, 12) <= v <= (3, 15) and struct.calcsize('P') == 8 and gil:
            print(sys.executable); return 0
        return 1
    if a[0] == 'pins':
        import importlib.metadata as m
        for p in a[1:]:
            n, v = p.split('==')
            try:
                if m.version(n) != v:
                    return 1
            except m.PackageNotFoundError:
                return 1
        return 0
    if a[0] == 'import':
        import numpy, sherpa_onnx
        print('sherpa-onnx', sherpa_onnx.__version__, 'numpy', numpy.__version__); return 0
    if a[0] == 'untar':
        import os, shutil, tarfile, tempfile
        src, dest = a[1], a[2]
        tmp = tempfile.mkdtemp(dir=os.path.dirname(dest))
        try:
            with tarfile.open(src) as t:
                t.extractall(tmp, filter='data')      # 폴더 밖 경로 · 특수 파일을 막는다
            inner = [d for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d))]
            if len(inner) != 1:
                print('안에 폴더가 하나가 아님', inner); return 1
            os.replace(os.path.join(tmp, inner[0]), dest)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return 0
    print('모르는 명령', a); return 2


if __name__ == '__main__':
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
