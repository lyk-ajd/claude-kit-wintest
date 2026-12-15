#!/usr/bin/env node
// 허용 창 · 질문 창을 슬랙으로 받는 Claude Code PermissionRequest 훅(DESIGN.md 11장).
//
// 전역 settings.json 의 hooks.PermissionRequest 배열에 넣을 줄(지휘자가 사용자 「예」 뒤에 넣음, Orca 줄과 같은 배열에 따로):
//   { "matcher": "*", "hooks": [{ "type": "command", "timeout": 1800,
//       "command": "f=\"$HOME/Agents/slack-conductor/bin/perm-hook\"; [ -x \"$f\" ] && exec \"$f\"; exit 0" }] }
//   설치본이 없으면 아무것도 안 하고 끝. exec 로 이어 Claude Code 가 훅을 멈추면 이 프로세스가 바로 신호를 받음(못 받아도 부모가 사라지면 아래 ppid 로 끝)
//
// 하는 일: Orca 대화 화면 탭이고 봇이 살아 있으면 요청을 state/perms 에 쓰고, 사용자가 슬랙에서 정한 서명된 결정을 기다려
//   allow · deny 를 돌려준다. 그동안 Orca 창도 그대로 떠 있고 먼저 정한 쪽이 이긴다(Orca 에서 먼저 정하면 이 훅은 취소됨).
// 지킬 것: 스스로 허용하는 길 없음. 서명 맞는 결정이 없으면(시간 · 봇 꺼짐 · 열쇠 없음 · 꼴 오류 · 어떤 오류든) 아무것도 찍지 않고 끝
//   (= Orca 창 그대로). 넓히기(updatedPermissions · setMode) 없음, updatedInput 은 질문 창의 답에만.
import { existsSync, readFileSync, realpathSync, unlinkSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { P, KEY_FILE, writeJson, readJson, claim, newId } from '../bot/lib/store.mjs';
import { readKey } from '../bot/lib/approve.mjs';
import { AUTO_WAIT_MS, autoBlocks } from '../bot/lib/voice.mjs';
import { ASK, MAX_INPUT, MAX_REASON, SKIP_TOOLS, askOk, answersHash, answersOk, canon, checkPerm, inputHash, permOk } from '../bot/lib/perm.mjs';

// 기다리는 시간: settings 의 timeout(1800초)보다 짧게(넘으면 Claude Code 가 훅을 죽여 끝맺기를 못 함)
export const WAIT_MS = Number(process.env.SC_PERM_WAIT_MS) || 29 * 60000;
const BEAT_MS = 60000; // 봇 살아 있음 표시가 이보다 오래면 꺼진 것으로 봄
const POLL_MS = Number(process.env.SC_PERM_POLL_MS) || 500;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clean = (s, n) => String(s || '').replace(/[\x00-\x1f\x7f\u2028\u2029]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, n);

// 요청을 쓸지: 쓸 것이면 요청 꼴, 아니면 null(결정 없이 끝)
export function makeRequest(inp, env = process.env, at = Date.now()) {
  const tab = env.ORCA_TERMINAL_HANDLE || '';
  if (!/^term_[0-9A-Za-z-]{6,80}$/.test(tab)) return null; // Orca 탭이 아님
  if (env.CLAUDE_CODE_ENTRYPOINT !== 'cli') return null; // -p(sdk-cli) · SDK 실행: 대화 화면이 없어 슬랙으로 받지 않음(실측)
  if (inp?.hook_event_name !== 'PermissionRequest') return null;
  const tool = String(inp.tool_name || '');
  const input = inp.tool_input;
  if (!tool || SKIP_TOOLS.has(tool) || !input || typeof input !== 'object' || Array.isArray(input)) return null;
  if (canon(input).length > MAX_INPUT) return null;
  if (tool === ASK && !askOk(input)) return null;
  const session = String(inp.session_id || '');
  if (!session || session.length > 200) return null;
  const mode = clean(inp.permission_mode, 40);
  // 승인 생략 모드 허용 창은 Claude Code 가 2분 뒤 저절로 거절하므로 그 전에 끝냄(실측 I8, 그 뒤 누른 결정은 쓰이지 않음)
  const wait = autoBlocks(tool, mode) ? Math.min(WAIT_MS, AUTO_WAIT_MS) : WAIT_MS;
  const q = { id: newId(), tab, session, tool, input, inputHash: inputHash(input), cwd: String(inp.cwd || ''), mode, pid: process.pid, created: at, expires: at + wait };
  // 봇이 받지 않을 꼴(폴더 이름의 뒤집힘 글자 등)이면 쓰지 않고 바로 끝(봇이 카드를 안 띄우는데 29분 기다리지 않게)
  return checkPerm(q) ? null : q;
}

// 봇이 쓴 결정이 이 요청에 맞는지. 맞으면 훅이 찍을 결정, 아니면 null
export function checkDecision(q, d, key, at = Date.now()) {
  if (!d || !permOk(key, d)) return null;
  if (d.id !== q.id || d.session !== q.session || d.tab !== q.tab || d.tool !== q.tool || d.inputHash !== q.inputHash || d.cwd !== q.cwd || d.mode !== q.mode || Number(d.expires) !== q.expires) return null;
  if (!(Number(d.expires) > at) || !Number.isSafeInteger(d.decidedAt)) return null;
  if (d.status === 'allow') {
    if (q.tool === ASK) {
      if (!answersOk(q.input, d.answers) || answersHash(d.answers) !== d.answersHash) return null;
      return { behavior: 'allow', updatedInput: { ...q.input, answers: d.answers } };
    }
    return d.answersHash ? null : { behavior: 'allow' };
  }
  if (d.status === 'deny') {
    const why = clean(d.message, MAX_REASON);
    const head = q.tool === ASK ? '사용자가 슬랙에서 이 질문에 답하지 않고 넘겼어요' : '사용자가 슬랙에서 거절했어요';
    return { behavior: 'deny', message: why ? `${head}. 까닭: ${why}` : `${head}.` };
  }
  return null;
}

async function main() {
  let inp;
  try {
    inp = JSON.parse(readFileSync(0, 'utf8') || '{}');
  } catch {
    return;
  }
  const q = makeRequest(inp);
  if (!q) return;
  // 자리는 설치본이면 늘 고정(store.mjs PINNED: 환경 변수 SC_HOME · SC_KEY_FILE 을 안 따름, 보안검토 L-197). 폴더가 없으면 열쇠도 읽지 않고 끝
  if (!existsSync(P.perms()) || !existsSync(P.permsDone()) || !existsSync(P.permsUsed())) return;
  const key = readKey(KEY_FILE());
  if (!key) return;
  let beat = 0;
  try { beat = Number(readFileSync(P.beat(), 'utf8').trim()); } catch {}
  if (!(Date.now() - beat < BEAT_MS)) return; // 봇이 꺼짐: 기다리지 않고 Orca 창으로
  const f = join(P.perms(), `${q.id}.json`);
  const done = join(P.permsDone(), `${q.id}.json`);
  const used = join(P.permsUsed(), `${q.id}.json`);
  // 끝날 때 요청을 지운다(봇이 「훅이 끝남」을 알고 카드를 닫게). 강제로 죽으면 봇이 pid 로 안다
  const end = () => { try { unlinkSync(f); } catch {} };
  for (const s of ['SIGTERM', 'SIGINT', 'SIGHUP']) process.on(s, () => { end(); process.exit(0); });
  writeJson(f, q);
  try {
    while (Date.now() < q.expires) {
      if (process.ppid === 1) return; // 부른 쪽(Claude Code)이 사라짐
      if (existsSync(done)) {
        // 먼저 옮겨 한 번만 쓰고(두 훅 · 두 번 읽기 막기), 옮긴 것을 읽어 따진다
        if (!claim(done, used)) return;
        const d = checkDecision(q, readJson(used), key);
        if (!d) {
          claim(used, join(P.permsUsed(), `${q.id}.bad`));
          return;
        }
        process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PermissionRequest', decision: d } }));
        return;
      }
      await sleep(POLL_MS);
    }
  } finally {
    end();
  }
}

// 직접 실행됐는지는 실제 경로로 본다(주소 글자 비교는 링크 폴더 · 빈칸 · 한글이 낀 경로에서 안 맞아 훅이 아무 일 없이 끝났음)
const isMain = () => { try { return realpathSync(fileURLToPath(import.meta.url)) === realpathSync(process.argv[1] || ''); } catch { return false; } };
if (isMain()) {
  try {
    await main();
  } catch {
    // 어떤 오류든 결정 없이 끝(Orca 창 그대로)
  }
  process.exit(0);
}
