// 결과 이미지 확인(sc say --result … --image 와 워커가 같이 씀). 그림 파일인지 · 크기 · 손님 개인정보 · 비밀값이 보이는지.
//   맥 내장 글자 읽기(ocr.js)로 그림 속 글자를 읽어 findPii · findSecret 으로 본다. 못 읽으면 올리지 않는다(막는 쪽으로).
//   윈도우는 내장 Windows.Media.Ocr(ocr-win.ps1, Windows PowerShell 5.1)로 같은 일을 한다(DESIGN 22-5).
//   png · jpg 만 받는다. 움직이는 그림(gif · webp · APNG)은 Vision 이 첫 장면만 읽어 뒤 장면의 개인정보를 놓치므로 받지 않는다(첫 검토).
//   시험(SC_OCR_FAKE=<json 파일>): {"<sha256>": "<읽은 글자>", "fail": ["<sha256>"]} 로 대신한다.
//     오래 걸리는 긴 캡처 흉내는 시험이 globalThis.__ocrGate 에 걸어 둔 약속이 풀릴 때까지 읽기를 끝내지 않는 것으로 한다
//     (시간 간격으로 흉내 내던 판은 느린 PC 에서 흔들림: 윈도우 시험).
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { findPii, findSecret } from './text.mjs';
import { winPowerShell } from './win.mjs';

export const MAX_IMAGES = 10;
export const MAX_IMAGE = 10 * 1024 * 1024;
const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), 'ocr.js');
const SCRIPT_WIN = join(dirname(fileURLToPath(import.meta.url)), 'ocr-win.ps1');
export const sha256 = (b) => createHash('sha256').update(b).digest('hex');

// 앞 바이트로 그림 종류를 본다(이름 · 확장자는 믿지 않음: 비밀 파일을 .png 로 바꿔 올리지 못하게)
export function imageType(b) {
  if (!Buffer.isBuffer(b) || b.length < 12) return '';
  if (b[0] === 0x89 && b.toString('latin1', 1, 4) === 'PNG') {
    const anim = b.indexOf('acTL', 8, 'latin1'); // APNG: 장면 수 덩어리가 첫 그림 데이터(IDAT) 앞에 있음
    const idat = b.indexOf('IDAT', 8, 'latin1');
    return anim >= 0 && (idat < 0 || anim < idat) ? '' : 'png';
  }
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'jpg';
  return '';
}
export const OCR_FAIL = '그림 속 글자를 읽지 못해';

export function ocrText(file) {
  if (process.env.SC_OCR_FAKE) {
    let map = {};
    try { map = JSON.parse(readFileSync(process.env.SC_OCR_FAKE, 'utf8')); } catch {}
    const h = sha256(readFileSync(file));
    const r = (map.fail || []).includes(h) ? { ok: false, why: '가짜 실패' } : { ok: true, text: String(map[h] || '') };
    const gate = globalThis.__ocrGate;
    return new Promise((res) => setTimeout(res, 0)).then(() => gate).then(() => r);
  }
  if (process.platform === 'win32') {
    return new Promise((res) => {
      execFile(winPowerShell(), ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', SCRIPT_WIN, file], { timeout: 90000, maxBuffer: 4 * 1024 * 1024, windowsHide: true, encoding: 'utf8' }, (err, stdout, stderr) => {
        const why = String(stderr || '').trim().split(/\r?\n/)[0] || String(err?.killed ? '시간 넘음' : err?.message || err).split('\n')[0];
        res(err ? { ok: false, why: why.slice(0, 80) } : { ok: true, text: String(stdout || '') });
      });
    });
  }
  if (process.platform !== 'darwin') return Promise.resolve({ ok: false, why: '맥 · 윈도우가 아님' });
  return new Promise((res) => {
    execFile('/usr/bin/osascript', ['-l', 'JavaScript', SCRIPT, file], { timeout: 90000, maxBuffer: 4 * 1024 * 1024 }, (err, stdout) => {
      res(err ? { ok: false, why: String(err.killed ? '시간 넘음' : err.message || err).split('\n')[0].slice(0, 80) } : { ok: true, text: String(stdout || '') });
    });
  });
}

// 그림 한 장 확인. 돌려주는 것: '' 이면 올려도 됨, 아니면 안 되는 까닭(값은 넣지 않음)
export async function checkImage(file, bytes, { name = '' } = {}) {
  const who = name ? `「${name}」` : '이미지';
  if (!imageType(bytes)) return `${who}: 받지 않는 파일(png · jpg 그림만, 움직이는 그림 · gif · webp 는 안 됨)`;
  if (bytes.length > MAX_IMAGE) return `${who}: ${MAX_IMAGE / 1048576}MB 를 넘음`;
  // 확인한 바이트 그대로를 이 프로세스만 아는 임시 파일에 써서 읽는다(읽는 사이에 원래 파일이 바뀌어도 확인한 것과 같은 그림을 읽게)
  const dir = mkdtempSync(join(tmpdir(), 'sc-ocr-'));
  let r;
  try {
    const copy = join(dir, `x.${imageType(bytes)}`);
    writeFileSync(copy, bytes, { mode: 0o600 });
    r = await ocrText(copy);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  if (!r.ok) return `${who}: ${OCR_FAIL} 개인정보가 없는지 확인할 수 없어 올리지 않음(${r.why})`;
  const kind = findPii(r.text);
  if (kind) return `${who}: 그림 속에 손님 개인정보 꼴(${kind})이 보여 올리지 않음. 그 부분을 가리거나 잘라 내고 다시 내세요`;
  if (findSecret(r.text)) return `${who}: 그림 속에 비밀값(토큰 · 키) 꼴이 보여 올리지 않음. 그 부분을 가리거나 잘라 내고 다시 내세요`;
  return '';
}
