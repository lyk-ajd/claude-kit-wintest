#!/usr/bin/env node
// 시험용 가짜 orca. 진짜 Orca 에 닿지 않는다. 상태는 FAKE_ORCA_STATE(JSON), 넣은 줄은 그 옆 sent.jsonl 에 모인다.
//   state = { terminals: [...], screens: { handle: [tail...] }, failSend: false, failList: false, busyAfterSend: false, worktrees: [...](worktree ps) }
//   입력 칸 글(진짜 Orca 의 draft): drafts: { handle: '글' }. 붙여 넣기(ESC[200~ … ESC[201~)는 draft 에 쌓이고 Enter('\r') · Ctrl+U 가 비움
//   (pasteLost: 붙여 넣기가 칸에 안 들어감 · stickyDraft: Enter 뒤에도 남음 · afterEnter: Enter 뒤 그 탭 화면 · afterPaste: 붙여 넣은 뒤 그 탭 화면 ·
//   suggest: { handle: 흐린 제안 글 } · wrapAt: 칸 글을 이 글자 수로 접어 돌려줌). Ctrl+U 는 한 줄씩 지움
//   seq: { handle: [[tail...], ...] } 읽을 때마다 앞에서 하나씩 꺼냄(마지막 하나는 계속), 화면이 읽는 사이에 바뀌는 시험용
//   rotate: 진짜 Orca 처럼 주인 없는 탭(orphaned, ptyId 있음)의 손잡이를 목록을 받을 때마다 새로 주고, 목록에 없는 손잡이로 읽기 · 넣기는
//   terminal_handle_stale 로 막음(12-06 실측). rotateOnCall: 다음 읽기 · 넣기 몇 번 앞에서 손잡이를 한 번 더 바꿈(다른 프로세스가 사이에 목록을
//   받은 것). rotateOnSends: [n, ...] 몇 번째 넣기(send) 앞에서 바꿈(글과 Enter 사이에 바뀌는 시험). 넣은 줄 기록에는 그 탭의 ptyId 를 pty 로
//   같이 적고, 화면은 ptyId 로도 찾음
import { appendFileSync, readFileSync, writeFileSync } from 'node:fs';
const F = process.env.FAKE_ORCA_STATE;
if (!F) { console.error('FAKE_ORCA_STATE 없음'); process.exit(9); }
const st = JSON.parse(readFileSync(F, 'utf8'));
const a = process.argv.slice(2);
const get = (k) => { const i = a.indexOf(k); return i >= 0 ? a[i + 1] : undefined; };
export const IDLE = ['● 앞 대화', '', '─'.repeat(40), '❯ ', '─'.repeat(40), '  ⏵⏵ bypass permissions on (shift+tab to cycle)'];
const out = (o) => process.stdout.write(JSON.stringify(o));
const rot = () => {
  st.rot = (st.rot || 0) + 1;
  for (const t of st.terminals || []) if (t.orphaned && t.ptyId) t.handle = `term_orph${String(st.rot).padStart(4, '0')}-${t.ptyId.replace(/[^0-9A-Za-z]/g, '').slice(-8)}`;
  writeFileSync(F, JSON.stringify(st));
};
const ptyOf = (h) => (st.terminals || []).find((t) => t.handle === h)?.ptyId;
if (st.rotate && a[0] === 'terminal' && (a[1] === 'read' || a[1] === 'send')) {
  if (st.rotateOnCall > 0) { st.rotateOnCall--; rot(); }
  if (a[1] === 'send' && Array.isArray(st.rotateOnSends)) {
    st.sendN = (st.sendN || 0) + 1;
    if (st.rotateOnSends.includes(st.sendN)) rot();
    else writeFileSync(F, JSON.stringify(st));
  }
  if (!(st.terminals || []).some((t) => t.handle === get('--terminal'))) {
    out({ ok: false, error: { code: 'terminal_handle_stale', message: 'Terminal handle is stale(가짜)' } });
    process.exit(1);
  }
}
if (a[0] === 'worktree' && a[1] === 'ps') { out({ result: { worktrees: st.worktrees || [] } }); process.exit(0); }
if (a[0] !== 'terminal') process.exit(2);
if (a[1] === 'list') {
  if (st.failList) { console.error('목록 실패(가짜)'); process.exit(1); }
  if (st.countList) appendFileSync(F.replace(/\.json$/, '.list.jsonl'), '1\n'); // 목록을 몇 번 읽었나(머리 반응 시험)
  if (st.listNoResult) { out({ error: { message: '앱이 꺼져 있음(가짜)' } }); process.exit(0); } // 성공 코드인데 목록이 없는 답
  if (st.rotate) rot();
  out({ result: { terminals: st.terminals || [] } });
}
else if (a[1] === 'read') {
  const h = get('--terminal');
  let tail = (st.screens || {})[h] || (st.screens || {})[ptyOf(h)] || IDLE;
  const q = (st.seq || {})[h];
  if (Array.isArray(q) && q.length) { tail = q.length > 1 ? q.shift() : q[0]; writeFileSync(F, JSON.stringify(st)); }
  let draft = (st.drafts || {})[h] ?? (st.suggest || {})[h];
  // wrapAt: 진짜 Orca 처럼 칸 글을 화면 폭으로 접어 줄바꿈을 넣음(봇 표시도 갈림)
  if (typeof draft === 'string' && st.wrapAt) draft = draft.split('\n').map((l) => l.match(new RegExp(`.{1,${st.wrapAt}}`, 'gu'))?.join('\n') ?? '').join('\n');
  out({ result: { terminal: { source: 'screen', status: 'running', tail, ...(typeof draft === 'string' ? { draft } : {}) } } });
} else if (a[1] === 'send') {
  if (st.failSend) { console.error('보내기 실패(가짜)'); process.exit(1); }
  const h = get('--terminal');
  const text = get('--text') ?? '';
  const enter = a.includes('--enter');
  const E = String.fromCharCode(27);
  const pasted = !enter && text.includes(`${E}[200~`);
  // 붙여 넣기는 감싼 표시를 벗겨 한 글로 남김(시험이 넣은 줄을 그대로 견주게)
  const shown = pasted ? text.split(`${E}[200~`).map((x) => x.split(`${E}[201~`)[0]).join('') : text;
  const segs = pasted ? text.split(`${E}[200~`).slice(1).map((x) => x.split(`${E}[201~`)[0]) : [];
  appendFileSync(F.replace(/\.json$/, '.sent.jsonl'), JSON.stringify({ handle: h, ...(ptyOf(h) ? { pty: ptyOf(h) } : {}), text: shown, enter, ...(pasted ? { paste: true, segs } : {}) }) + '\n');
  st.drafts ||= {};
  // 흐린 다음 말 제안(suggest)은 붙여 넣으면 사라지고 붙인 글만 남음(진짜 탭 276줄이 늘 봇 표시로 시작,). typedDuring: 붙이기 직전 사람이 친 글
  if (pasted && !st.pasteLost) { st.drafts[h] = (st.typedDuring || '') + (st.drafts[h] || '') + shown; delete st.typedDuring; }
  // Ctrl+U: 진짜 Claude Code 처럼 한 번에 한 줄만(바로 앞이 줄바꿈이면 그 줄바꿈만, 아니면 지금 줄 처음까지, 실측). 여러 번은 한 번에 보내도 됨
  const U = String.fromCharCode(21);
  if (text && [...text].every((c) => c === U)) {
    for (let i = 0; i < text.length && st.drafts[h]; i++) {
      const d = st.drafts[h];
      st.drafts[h] = d.endsWith('\n') ? d.slice(0, -1) : d.slice(0, d.lastIndexOf('\n') + 1);
    }
    if (!st.drafts[h]) delete st.drafts[h];
  }
  if (pasted && st.afterPaste) st.screens = { ...(st.screens || {}), [ptyOf(h) || h]: st.afterPaste };
  if (text === '\r' && !st.stickyDraft) delete st.drafts[h];
  if (text === '\r' && st.afterEnter) st.screens = { ...(st.screens || {}), [ptyOf(h) || h]: st.afterEnter };
  if (st.busyAfterSend) st.screens = { ...(st.screens || {}), [ptyOf(h) || h]: ['✻ Working… (esc to interrupt)', ...IDLE] };
  writeFileSync(F, JSON.stringify(st));
  out({ ok: true });
} else process.exit(2);
