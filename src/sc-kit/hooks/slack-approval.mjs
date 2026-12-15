// push · 머지 · 배포 확인 훅(guard-push-deploy.mjs)이 부르는 모듈. 사용자가 슬랙 승인 버튼으로
// 바로 이 탭 · 이 명령 · 이 폴더를 승인한 기록이 있으면 { allow: true, id } 를 돌려주고 그 기록을 다 쓴 것으로 옮긴다(한 번만).
// 기록이 없거나 안 맞으면 { allow: false } 이고 훅은 원래대로(묻기 · 거절) 간다. 어떤 오류든 allow 가 아니다.
//
// 훅에 넣을 줄(설치 안내 · docs/rules-draft.md):
//   const sa = `${userInfo().homedir}/Agents/slack-conductor/hooks/slack-approval.mjs`;   (HOME 환경 변수가 아닌 계정 정보로, 보안검토)
//   if (existsSync(sa)) { const r = await (await import(sa)).checkSlackApproval({ cmd, cwd }); if (r.allow) { …allow… } }
//
// 손으로 시험: node hooks/slack-approval.mjs --cmd '<명령>' --cwd <폴더>   (ORCA_TERMINAL_HANDLE 이 있는 탭에서, 기록을 쓰지 않고 보기만)
import { existsSync, lstatSync, realpathSync, writeFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { P, KEY_FILE, jsonFiles, readJson, claim, ID_RE } from '../bot/lib/store.mjs';
import { matches, readKey } from '../bot/lib/approve.mjs';

const exists = (p) => {
  try { lstatSync(p); return true; } catch { return false; }
};
export async function checkSlackApproval({ cmd, cwd, env = process.env, now = Date.now(), dry = false } = {}) {
  try {
    const tab = env.ORCA_TERMINAL_HANDLE || '';
    if (!tab || !cmd) return { allow: false, why: '탭 번호 또는 명령 없음' };
    const files = jsonFiles(P.approvals());
    const NONE = '이 탭이 받은 승인 기록 없음(승인 줄이 아직 이 탭에 안 들어왔거나 시간이 지나 지워짐)';
    if (!files.length) return { allow: false, why: NONE };
    const key = readKey(KEY_FILE());
    if (!key) return { allow: false, why: '열쇠 파일 없음' };
    // 안 맞는 까닭은 이 탭의 기록 것을 앞세운다(한 작업 탭에서: 이 탭 기록이 아직 없는데 마지막에 본 다른 탭 기록의 「다른 탭의 승인」이 찍혀
    //   탭 번호가 바뀐 줄 알았음. 실제로는 승인 줄이 탭에 닿기 전에 push 를 먼저 돌림, 기록은 줄을 넣을 때 생김)
    let last = '';
    for (const f of files) {
      const rec = readJson(f);
      const why = matches(rec, { cmd, cwd, tab, now, key, session: String(env.CLAUDE_CODE_SESSION_ID || '') });
      //   명령 없는 승인 기록(명령 해시가 빔, 훅은 안 씀)의 「다른 명령의 승인」도 까닭에서 뺌(작업 끝 검토: 명령이 틀린 줄 알고 카드를 다시 냄)
      if (why) { if ((rec?.tab === tab || rec?.alsoTab === tab) && rec?.cmdHash && why !== '서명이 안 맞음') last = why; continue; }
      // 기록 파일 이름은 그 번호와 같아야 한다(쓴 기록을 다른 이름으로 복사해 다시 쓰는 길을 막음, 키트 시험).
      //   번호는 서명 안에 있어 바꿀 수 없고, 워커는 늘 <카드 번호>.json 으로 쓴다
      const id = String(rec.id || '');
      if (!ID_RE.test(id) || basename(f) !== `${id}.json`) { last = '기록 이름이 승인 번호와 다름'; continue; }
      // 한 번만: 쓴 칸에 그 번호의 기록이나 쓴 표시(<번호>.used)가 있으면 쓰지 않는다.
      //   봇이 같은 기록을 다시 만든 경우, 쓴 기록을 승인 칸으로 되돌려 옮긴 경우(그러면 쓴 칸의 기록은 없어지고 표시만 남음) 둘 다.
      //   있는지는 lstat 으로(가리키는 곳이 없는 링크도 「있음」)
      const used = join(P.approvalsUsed(), `${id}.json`);
      const mark = join(P.approvalsUsed(), `${id}.used`);
      if (exists(used) || exists(mark)) { last = '이미 쓴 승인'; continue; }
      if (dry) return { allow: true, id, dry: true };
      // 쓴 표시를 기록을 옮기기 전에 새로 만든다(wx: 이미 있으면 · 링크면 실패, 동시에 도는 훅도 하나만 이김). 못 만들면 막는다(작업 끝 검토:
      //   표시 없이 통과하면 되돌려 옮긴 기록이 다시 통함). 내용은 서명된 만료 시각(워커 정리가 이 시각 뒤에만 지움)
      try {
        writeFileSync(mark, `${Number(rec.expires) || now}\n`, { mode: 0o600, flag: 'wx' });
      } catch (e) {
        last = e?.code === 'EEXIST' ? '이미 쓴 승인' : `쓴 표시를 못 남겨 막음(${e?.code || '오류'})`;
        continue;
      }
      if (!claim(f, used)) { last = '이미 쓴 승인'; continue; }
      return { allow: true, id, thread: rec.thread };
    }
    return { allow: false, why: last || NONE };
  } catch (e) {
    return { allow: false, why: `확인 오류(${String(e?.message || e).slice(0, 80)})` };
  }
}

// 직접 실행됐는지는 실제 경로로 본다(주소 글자 비교는 링크 폴더 · 빈칸 · 한글이 낀 경로에서 안 맞아 훅이 아무 일 없이 끝났음)
const isMain = () => { try { return realpathSync(fileURLToPath(import.meta.url)) === realpathSync(process.argv[1] || ''); } catch { return false; } };
if (isMain()) {
  const a = process.argv.slice(2);
  const get = (k) => { const i = a.indexOf(k); return i >= 0 ? a[i + 1] : undefined; };
  const r = await checkSlackApproval({ cmd: get('--cmd'), cwd: get('--cwd') || process.cwd(), dry: true });
  console.log(JSON.stringify(r));
}
