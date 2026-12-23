// 세션을 열 때 이 플러그인이 담은 키트 버전과 이 컴퓨터에 깔린 버전을 견줘, 새 버전이면 한 줄 알린다(토큰은 알릴 때만, 하루 한 번).
// 읽기만 한다: 깔린 것을 바꾸는 일은 사람이 「키트 업데이트해 줘」라고 한 뒤 skills/update 가 한다. 오류가 나도 세션을 막지 않는다.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HOME = os.homedir();
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => { try { return fs.readFileSync(p, 'utf8'); } catch { return ''; } };
// 「10판 수정 40」 → [10, 40]. 못 읽으면 null
export const parse = (s) => { const m = /(\d+)판(?:\s*수정\s*(\d+))?/.exec(s || ''); return m ? [+m[1], +(m[2] || 0)] : null; };
export const newer = (a, b) => a[0] !== b[0] ? a[0] > b[0] : a[1] > b[1];

export function installed(home = HOME) {
  let rec = null;
  try { rec = parse(JSON.parse(read(path.join(home, '.conductor-kit', 'installed.json'))).ver); } catch { /* 기록 없음 */ }
  if (rec) return rec;
  // 설치 기록이 없던 때(10판 수정 18 전)에 깐 컴퓨터: 지휘자 자리 표시나 키트 폴더가 있으면 옛 버전으로 본다
  const old = fs.existsSync(path.join(home, '.claude', 'conductor-project')) || fs.existsSync(path.join(home, 'conductor-kit', 'PROGRESS.md'));
  return old ? [0, 0] : null;
}

function main() {
  // 밤에 도는 `claude -p` · SDK 실행에는 알리지 않는다(볼 사람이 없고, 하루 한 번 몫만 쓴다)
  if (/^sdk/.test(process.env.CLAUDE_CODE_ENTRYPOINT || '')) return;
  const mine = parse(read(path.join(ROOT, 'kit', 'VERSION')));
  const have = installed();
  if (!mine || !have || !newer(mine, have)) return;   // 키트를 안 깐 컴퓨터이거나 이미 새 버전
  const dir = process.env.CLAUDE_PLUGIN_DATA;
  if (dir) {
    const f = path.join(dir, 'told.json');
    const key = `${mine.join('.')} ${new Date().toLocaleDateString('sv-SE')}`;
    if (read(f) === JSON.stringify(key)) return;
    try { fs.mkdirSync(dir, { recursive: true }); fs.writeFileSync(f, JSON.stringify(key)); } catch { /* 못 적으면 다시 알릴 뿐 */ }
  }
  process.stdout.write(JSON.stringify({
    systemMessage: '키트 새 버전이 있어요. 「키트 업데이트해 줘」라고 하시면 깔린 것을 올려 드려요(고치신 것은 그대로 두고, 겹치는 것만 여쭤봐요).',
    hookSpecificOutput: {
      hookEventName: 'SessionStart',
      additionalContext: '[키트] 새 버전이 받아져 있다. 사용자가 키트 업데이트를 해 달라고 할 때만 conductor-kit:update 스킬로 한다. 스스로 시작하지 않는다.',
    },
  }));
}

if (process.argv[1] && fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url))) {
  try { main(); } catch { /* 알림이 틀어져도 세션은 그대로 연다 */ }
}
