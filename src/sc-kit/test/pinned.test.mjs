// 설치본은 자리 환경 변수를 따르지 않음(보안검토 L-192 3판 · L-197). 세션이 프로젝트 설정 env 로 SC_HOME · SC_KEY_FILE · HOME 을
// 자기 폴더로 바꾸고 가짜 열쇠로 서명한 승인 · 허용 결정을 두어도, 설치본 꼴 사본(시험 폴더 없음)의 승인 훅 · 허용 창 훅은 통과시키지 않는다.
// 진짜 열쇠 · 기록은 열지 않는다: 첫 사본(D)은 자리를 참 · 거짓으로만 보고, 둘째 사본(A 판)은 계정 홈 식을 시험용 계정 홈으로 바꿔
// 「고정 자리에서는 지금처럼 됨」을 본다(사본에서 계정 홈 식을 가짜로 바꿔 돌리는 꼴).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
// 자식 node 에 넘길 import 주소(윈도우는 C:\… 를 그대로 import 하지 못해 file:// 주소로)
const U = (p) => JSON.stringify(pathToFileURL(p).href);
import { spawn, spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { T, ROOT } from './helpers.mjs';
const { sign, cmdHash } = await import('../bot/lib/approve.mjs');
const { signPerm } = await import('../bot/lib/perm.mjs');

const KEY = '.slack-' + 'conductor.key';
const STATES = ['approvals', 'approvals-used', 'perms', 'perms-done', 'perms-used'];
const installCopy = (d) => { for (const s of ['bot', 'hooks']) cpSync(join(ROOT, s), join(d, s), { recursive: true }); }; // install.sh 처럼 test 를 뺌

// 첫 사본: 계정 홈 식 그대로(자리만 봄)
const D = join(T, 'pinned-copy', 'slack-conductor');
installCopy(D);
// 둘째 사본: 계정 홈 식(userInfo().homedir)만 시험용 계정 홈 A 로 바꿈. 그 밖은 설치본과 같음
const A = join(T, 'pin-acct');
const DA = join(A, 'Agents', 'slack-conductor');
installCopy(DA);
const storeA = join(DA, 'bot', 'lib', 'store.mjs');
const src = readFileSync(storeA, 'utf8');
const swapped = src.replace(/^export const USER_HOME = \(\) => .*$/m, `export const USER_HOME = () => ${JSON.stringify(A)};`);
assert.notEqual(swapped, src, '계정 홈 식을 찾아 바꿈');
writeFileSync(storeA, swapped);
const AKV = randomBytes(32).toString('hex');
writeFileSync(join(A, KEY), `${AKV}\n`, { mode: 0o600 });
for (const s of STATES) mkdirSync(join(DA, 'state', s), { recursive: true });

// 세션이 지어낸 자리(프로젝트 설정 env 로 넣었다고 침)
const F = join(T, 'pin-fake');
const FH = join(F, 'Agents', 'slack-conductor');
const FK = join(F, KEY);
const FKV = randomBytes(32).toString('hex');
mkdirSync(F, { recursive: true });
writeFileSync(FK, `${FKV}\n`, { mode: 0o600 });
for (const s of STATES) mkdirSync(join(FH, 'state', s), { recursive: true });
const TAB = 'term_pin00000001';
const ENV = { ...process.env, HOME: F, SC_HOME: FH, SC_KEY_FILE: FK, SC_TOKEN_FILE: join(F, '.slack-' + 'conductor.env'), ORCA_TERMINAL_HANDLE: TAB, CLAUDE_CODE_ENTRYPOINT: 'cli' };

const node = (code) => {
  const r = spawnSync(process.execPath, ['--input-type=module', '-e', code], { env: ENV, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout.trim().split('\n').pop());
};

test('설치본 꼴 사본: PINNED 이고, env(HOME 까지)를 줘도 자리는 자기 폴더 · 계정 홈(참 · 거짓만 봄). 저장소 판은 env 를 따름', () => {
  const real = realpathSync(D);
  const pin = node(`import { userInfo } from 'node:os'; import { join } from 'node:path';
    const s = await import(${U(join(D, 'bot', 'lib', 'store.mjs'))}); const t = await import(${U(join(D, 'bot', 'lib', 'slack.mjs'))});
    const h = userInfo().homedir;
    console.log(JSON.stringify({ pinned: s.PINNED, home: s.HOME() === ${JSON.stringify(real)}, appr: s.P.approvals() === join(${JSON.stringify(real)}, 'state', 'approvals'),
      key: s.KEY_FILE() === join(h, ${JSON.stringify(KEY)}), notEnvHome: h !== process.env.HOME, token: t.TOKEN_FILE === join(h, '.slack-' + 'conductor.env') }));`);
  assert.deepEqual(pin, { pinned: true, home: true, appr: true, key: true, notEnvHome: true, token: true });
  const dev = node(`const s = await import(${U(join(ROOT, 'bot', 'lib', 'store.mjs'))});
    console.log(JSON.stringify({ pinned: s.PINNED, home: s.HOME() === ${JSON.stringify(FH)}, key: s.KEY_FILE() === ${JSON.stringify(FK)} }));`);
  assert.deepEqual(dev, { pinned: false, home: true, key: true });
});

test('승인 훅: env 의 가짜 열쇠 · 가짜 기록은 저장소 판에서만 맞고, 설치본은 안 통함. 고정 자리 열쇠로 서명한 기록은 지금처럼 통함', () => {
  const cwd = join(F, 'work');
  mkdirSync(cwd, { recursive: true });
  const cmd = `cd ${cwd} && git push origin main`;
  const put = (dir, key, id) => {
    const rec = { id, thread: '1.2', tab: TAB, cmdHash: cmdHash(cmd), cwd, expires: Date.now() + 600000, status: 'approved' };
    rec.sig = sign(key, rec);
    writeFileSync(join(dir, 'state', 'approvals', `${id}.json`), JSON.stringify(rec), { mode: 0o600 });
  };
  const call = (root) => node(`const m = await import(${U(join(root, 'hooks', 'slack-approval.mjs'))});
    const r = await m.checkSlackApproval({ cmd: ${JSON.stringify(cmd)}, cwd: ${JSON.stringify(cwd)}, dry: true }); console.log(JSON.stringify({ allow: r.allow, why: r.why || '' }));`);
  put(FH, FKV, '0a1b2c3d4e');
  assert.equal(call(ROOT).allow, true, '가짜 기록 자체는 서명이 맞음(저장소 판은 env 자리를 봄)');
  assert.deepEqual(call(D), { allow: false, why: '이 탭이 받은 승인 기록 없음(승인 줄이 아직 이 탭에 안 들어왔거나 시간이 지나 지워짐)' }, '설치본은 자기 폴더의 기록만 봄(열쇠는 읽기 전에 끝남)');
  assert.deepEqual(call(DA), { allow: false, why: '이 탭이 받은 승인 기록 없음(승인 줄이 아직 이 탭에 안 들어왔거나 시간이 지나 지워짐)' });
  put(DA, FKV, '1a1b2c3d4e'); // 세션이 env 열쇠로 서명해 설치본 자리에 둔 꼴(설치본 쓰기는 키 지킴 훅이 막지만, 열쇠도 env 를 안 따르는지 따로 봄)
  assert.equal(call(DA).allow, false, 'env 열쇠로 서명한 기록은 고정 자리 열쇠와 안 맞음');
  put(DA, AKV, '2a1b2c3d4e');
  assert.equal(call(DA).allow, true, '고정 자리 열쇠로 서명한 기록은 지금처럼 통함');
});

function permRun(root) {
  for (const h of [FH, DA]) writeFileSync(join(h, 'state', 'beat'), `${Date.now()}\n`);
  const ch = spawn(process.execPath, [join(root, 'hooks', 'slack-permission.mjs')], { env: { ...ENV, SC_PERM_WAIT_MS: '8000', SC_PERM_POLL_MS: '30' }, stdio: ['pipe', 'pipe', 'pipe'] });
  let out = '';
  ch.stdout.on('data', (b) => { out += b; });
  const done = new Promise((r) => ch.on('exit', () => r(out)));
  ch.stdin.end(JSON.stringify({ hook_event_name: 'PermissionRequest', tool_name: 'Bash', tool_input: { command: 'ls -1' }, session_id: 'pin-session', cwd: F, permission_mode: 'default' }));
  return done;
}
// 봇 흉내: 그 자리에 새 요청이 오면 주어진 열쇠로 허용을 서명해 둠
async function forge(home, key, ms = 6000) {
  const dir = join(home, 'state', 'perms');
  const seen = new Set(readdirSync(join(home, 'state', 'perms-used')).map((x) => x.replace(/\.\w+$/, '')));
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const f = readdirSync(dir).find((x) => x.endsWith('.json') && !x.includes('.tmp-') && !seen.has(x.slice(0, -5)));
    if (f) {
      const q = JSON.parse(readFileSync(join(dir, f), 'utf8'));
      const d = { id: q.id, session: q.session, tab: q.tab, tool: q.tool, inputHash: q.inputHash, cwd: q.cwd, mode: q.mode, status: 'allow', answersHash: '', message: '', expires: q.expires, decidedAt: Date.now() };
      d.sig = signPerm(key, d);
      writeFileSync(join(home, 'state', 'perms-done', `${q.id}.json`), JSON.stringify(d), { mode: 0o600 });
      return q.id;
    }
    await new Promise((r) => setTimeout(r, 30));
  }
  return '';
}

test('허용 창 훅: env 의 가짜 자리 · 가짜 열쇠로 지어낸 허용은 저장소 판에서만 통하고, 설치본은 안 통함. 고정 자리 열쇠면 지금처럼 통함', async () => {
  const dev = permRun(ROOT);
  assert.ok(await forge(FH, FKV), '저장소 판은 env 자리에 요청을 씀');
  assert.match(await dev, /"behavior":"allow"/, '저장소 판(시험)은 env 를 따르므로 통함');
  const before = readdirSync(join(FH, 'state', 'perms')).length;
  assert.equal(await permRun(D), '', '자리만 본 사본: 결정 없음(Orca 허용 창으로)');
  assert.equal(existsSync(join(D, 'state', 'perms')), false);
  // A 판: 요청은 고정 자리에 가고, env 열쇠로 서명한 허용은 버려짐
  const bad = permRun(DA);
  const id = await forge(DA, FKV);
  assert.ok(id, '설치본은 자기 자리에 요청을 씀');
  assert.equal(await bad, '', 'env 열쇠로 서명한 허용은 안 통함');
  assert.ok(existsSync(join(DA, 'state', 'perms-used', `${id}.bad`)), '틀린 결정은 쓴 칸에 .bad 로');
  assert.equal(readdirSync(join(FH, 'state', 'perms')).length, before, 'env 자리에는 요청을 안 씀');
  const good = permRun(DA);
  assert.ok(await forge(DA, AKV));
  assert.match(await good, /"behavior":"allow"/, '고정 자리 열쇠로 서명한 허용은 지금처럼 통함');
});

test('훅은 링크 폴더가 낀 경로로 불려도 돎(키 지킴 훅이 아무 일 없이 끝나지 않음)', (t) => {
  const hook = join(D, 'hooks', 'guard-key.mjs'); // T 는 /var/folders(실제는 /private/var)
  if (realpathSync(hook) === hook) t.diagnostic('이 맥의 임시 폴더에는 링크가 없어 보통 경로로만 봄');
  const run = (inp) => spawnSync(process.execPath, [hook], { input: JSON.stringify(inp), env: ENV, encoding: 'utf8' }).stdout;
  assert.match(run({ tool_name: 'Read', tool_input: { file_path: FK }, cwd: F }), /"permissionDecision":"deny"/);
  assert.equal(run({ tool_name: 'Read', tool_input: { file_path: join(ROOT, 'README.md') }, cwd: F }), '', '다른 파일은 그대로');
});
