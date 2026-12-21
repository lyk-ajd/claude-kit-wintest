// 슬랙 호출(의존 패키지 없음, node 22+). 토큰은 ~/.slack-conductor.env 에서 읽고 출력하지 않는다.
// 모든 호출에 시간 상한 20초, 파일 받기는 60초. 429 면 Retry-After 만큼 기다렸다 한 번 더(보류 봇 slack.mjs 꼴).
// 시험(SC_SLACK_MOCK=1): 부른 것을 globalThis.__slackCalls 에 모으고 늘 성공을 돌려준다. 받을 파일은 globalThis.__slackFiles[url].
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { PINNED, USER_HOME } from './store.mjs';

// 설치본은 환경 변수로 자리를 안 바꿈(store.mjs PINNED, 보안검토)
export const TOKEN_FILE = PINNED ? join(USER_HOME(), '.slack-conductor.env') : process.env.SC_TOKEN_FILE || join(homedir(), '.slack-conductor.env');
const MOCK = () => process.env.SC_SLACK_MOCK === '1';

export function readEnvFile(file = TOKEN_FILE) {
  const env = {};
  for (const line of readFileSync(file, 'utf8').split('\n')) {
    const m = line.match(/^(SLACK_[A-Z_]+|SC_[A-Z_]+)=(.+)$/);
    if (m) env[m[1]] = m[2].trim();
  }
  return env;
}

export function tokens() {
  if (MOCK()) return { bot: 'mock', app: 'mock' };
  const env = readEnvFile();
  if (!env.SLACK_BOT_TOKEN || !env.SLACK_APP_TOKEN) throw new Error(`토큰 파일에 SLACK_BOT_TOKEN · SLACK_APP_TOKEN 이 다 있어야 합니다(${TOKEN_FILE}, 넣기: bot/slack/token-save.sh)`);
  return { bot: env.SLACK_BOT_TOKEN, app: env.SLACK_APP_TOKEN };
}

let mockTs = 1732500000; // 슬랙 글 번호 꼴(10자리.6자리)
let mockMicro = 100;
function mockApi(method, args, raw = false) {
  const call = { method, args, ...(raw ? { raw: true } : {}) }; // raw: 지휘자 탭 글이라 쓴 그대로 보냄(꼴 점검에서 뺌)
  (globalThis.__slackCalls ||= []).push(call);
  // 시험용 실패: Set 이면 서버 오류(internal_error), Map 이면 정한 오류 이름
  if (typeof globalThis.__slackFailFn === 'function') {
    const e = globalThis.__slackFailFn(method, args);
    if (e) return { ok: false, error: e };
  }
  // 진짜 슬랙처럼 빈 section 글은 거부(첫 검토: 시험이 이 경우를 못 잡았음)
  if (Array.isArray(args.blocks) && args.blocks.some((b) => b?.type === 'section' && !String(b.text?.text || '').trim())) return { ok: false, error: 'invalid_blocks' };
  const fail = globalThis.__slackFail;
  if (fail?.has?.(method)) return { ok: false, error: (fail.get && fail.get(method)) || 'internal_error' };
  if (method === 'conversations.info') return globalThis.__slackInfoFail ? { ok: false, error: 'ratelimited' } : { ok: true, channel: { id: args.channel, is_private: globalThis.__slackPrivate ?? true } };
  if (method === 'conversations.members') return globalThis.__slackMembersFail ? { ok: false, error: 'ratelimited' } : { ok: true, members: globalThis.__slackMembers || ['UBOT', 'UOWNER0001'] };
  if (method === 'chat.getPermalink') return { ok: true, permalink: `https://example.slack.com/archives/${args.channel}/p${String(args.message_ts).replace('.', '')}` };
  if (method === 'conversations.history') return { ok: true, messages: globalThis.__slackHistory || [] };
  if (method === 'conversations.replies') return { ok: true, messages: (globalThis.__slackReplies || {})[args.ts] || [] };
  if (method === 'files.info') return { ok: true, file: (globalThis.__slackFileInfo || {})[args.file] || null };
  if (method === 'auth.test') return { ok: true, user_id: 'UBOT', team_id: 'T1', user: 'bot' };
  if (method === 'users.info') return { ok: true, user: { id: args.user, name: args.user, profile: { display_name: `이름-${args.user}` } } };
  if (method === 'files.getUploadURLExternal') {
    const id = `F${String(++mockTs).padStart(8, '0')}`;
    return { ok: true, upload_url: `https://files.slack.com/upload/v1/mock-${id}`, file_id: id };
  }
  if (method === 'files.completeUploadExternal') return { ok: true, files: JSON.parse(args.files || '[]') };
  // __slackTsFromClock: 글 번호의 초를 시험 시계(__scNow)에 맞춤(날짜로 가르는 시험, carry.test). 뒷자리는 늘 커지는 수라 겹치지 않음
  const clockTs = globalThis.__slackTsFromClock && typeof globalThis.__scNow === 'function' ? `${Math.floor(globalThis.__scNow() / 1000)}.${String(++mockMicro % 500000).padStart(6, '0')}` : '';
  const out = { ok: true, ts: clockTs || `${++mockTs}.000100`, channel: args.channel };
  call.ts = out.ts; // 시험이 채널 뿌리 글(스레드 이름)을 고친 것인지 가를 수 있게
  return out;
}

// form: 폼 꼴로 보냄(files.getUploadURLExternal · files.completeUploadExternal 은 JSON 몸을 받지 않는다는 보고가 있어 폼으로)
export async function api(method, args = {}, { token, get = false, form = false, raw = false } = {}) {
  if (MOCK()) return mockApi(method, args, raw);
  const tok = token || tokens().bot;
  for (let attempt = 0; attempt < 2; attempt++) {
    let r;
    try {
      if (get) {
        const qs = new URLSearchParams(Object.entries(args).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)]));
        r = await fetch(`https://slack.com/api/${method}?${qs}`, { headers: { authorization: `Bearer ${tok}` }, signal: AbortSignal.timeout(20000) });
      } else if (form) {
        const body = new URLSearchParams(Object.entries(args).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)]));
        r = await fetch(`https://slack.com/api/${method}`, { method: 'POST', headers: { authorization: `Bearer ${tok}` }, body, signal: AbortSignal.timeout(20000) });
      } else {
        r = await fetch(`https://slack.com/api/${method}`, {
          method: 'POST',
          headers: { authorization: `Bearer ${tok}`, 'content-type': 'application/json; charset=utf-8' },
          body: JSON.stringify(args),
          signal: AbortSignal.timeout(20000),
        });
      }
    } catch (e) {
      if (attempt === 0) continue;
      return { ok: false, error: `연결 실패(${e?.name || e})` };
    }
    if (r.status === 429 && attempt === 0) {
      const wait = Math.min(Number(r.headers.get('retry-after') || 5), 60);
      await new Promise((res) => setTimeout(res, wait * 1000));
      continue;
    }
    try {
      return await r.json();
    } catch {
      return { ok: false, error: `http_${r.status}` };
    }
  }
  return { ok: false, error: '다시 시도 실패' };
}

// 슬랙 파일 받기. files.slack.com 만, 봇 토큰을 붙여서, 크기 상한. 로그인 화면(HTML)이 오면 실패로 본다
// (files:read 권한이 없거나 헤더가 빠지면 슬랙은 파일 대신 로그인 HTML 을 준다, 알려진 함정).
export const MAX_FILE = 25 * 1024 * 1024;
export async function download(url, { max = MAX_FILE } = {}) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return { ok: false, why: '주소 꼴이 아님' };
  }
  if (u.protocol !== 'https:' || u.hostname !== 'files.slack.com') return { ok: false, why: `슬랙 파일 주소가 아님(${u.hostname})` };
  if (MOCK()) {
    const f = (globalThis.__slackFiles || {})[url];
    if (!f) return { ok: false, why: 'http_404' };
    if (/text\/html/.test(f.type)) return { ok: false, why: '파일 대신 로그인 화면이 옴(files:read 권한 확인)' };
    if (f.bytes.length > max) return { ok: false, why: '크기 상한 넘음' };
    return { ok: true, type: f.type, bytes: f.bytes };
  }
  let r;
  try {
    r = await fetch(url, { headers: { authorization: `Bearer ${tokens().bot}` }, redirect: 'follow', signal: AbortSignal.timeout(60000) });
  } catch (e) {
    return { ok: false, why: `연결 실패(${e?.name || e})` };
  }
  if (!r.ok) return { ok: false, why: `http_${r.status}` };
  const type = r.headers.get('content-type') || '';
  if (/text\/html/.test(type)) return { ok: false, why: '파일 대신 로그인 화면이 옴(files:read 권한 확인)' };
  const len = Number(r.headers.get('content-length') || 0);
  if (len > max) return { ok: false, why: '크기 상한 넘음' };
  const bytes = Buffer.from(await r.arrayBuffer());
  if (bytes.length > max) return { ok: false, why: '크기 상한 넘음' };
  return { ok: true, type, bytes };
}

// 파일 올리기 둘째 단계: files.getUploadURLExternal 이 준 주소에 바이트를 보낸다(슬랙 파일 서버 주소만, 토큰은 안 붙임).
export async function uploadBytes(url, bytes, name = 'file') {
  let u;
  try {
    u = new URL(url);
  } catch {
    return { ok: false, error: '올릴 주소 꼴이 아님' };
  }
  if (u.protocol !== 'https:' || u.hostname !== 'files.slack.com') return { ok: false, error: `슬랙 파일 주소가 아님(${u.hostname})` };
  if (MOCK()) {
    (globalThis.__slackUploads ||= []).push({ url, name, size: bytes.length });
    const e = typeof globalThis.__slackFailFn === 'function' ? globalThis.__slackFailFn('upload', { url, name }) : '';
    return e ? { ok: false, error: e } : { ok: true };
  }
  const body = new FormData();
  body.append('file', new Blob([bytes]), name);
  try {
    const r = await fetch(url, { method: 'POST', body, signal: AbortSignal.timeout(120000) });
    return r.ok ? { ok: true } : { ok: false, error: `http_${r.status}` };
  } catch (e) {
    return { ok: false, error: `연결 실패(${e?.name || e})` };
  }
}

// 봇 토큰의 권한 목록(점검용): 슬랙은 응답 머리 x-oauth-scopes 에 준다. 못 읽으면 null
export async function scopes() {
  if (MOCK()) return globalThis.__slackScopes || null;
  try {
    const r = await fetch('https://slack.com/api/auth.test', { method: 'POST', headers: { authorization: `Bearer ${tokens().bot}` }, signal: AbortSignal.timeout(20000) });
    const h = r.headers.get('x-oauth-scopes');
    return h ? h.split(',').map((x) => x.trim()).filter(Boolean) : null;
  } catch {
    return null;
  }
}
