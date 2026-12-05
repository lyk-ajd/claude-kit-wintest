// push · 머지 · 배포 확인 훅(~/.claude/hooks/guard-push-deploy.mjs)에 「슬랙 승인이면 통과」 몇 줄을 넣는 도구.
// 훅 원본은 이 저장소 것이 아니라 지휘자가 고친다. 이 도구는 넣을 자리와 줄을 한 곳에 두어 손으로 옮기다 틀리지 않게 한다.
//   node hooks/guard-patch.mjs <훅 파일>                 넣은 뒤 모습을 diff 로만 보여 줌(안 고침)
//   node hooks/guard-patch.mjs <훅 파일> --out <새 파일>  넣은 사본을 씀
//   node hooks/guard-patch.mjs <훅 파일> --write         그 파일을 고침(이미 들어 있으면 그대로)
//   node hooks/guard-patch.mjs --paste <훅 파일> [--out <새 파일>]       셋째 고침(붙여 넣은 글 가르기)만, 넣기는 patches/hook-paste.sh(DESIGN 21-4)
//   node hooks/guard-patch.mjs --selftest <자체 시험 파일> [--out <새 파일>]  자체 시험에 셋째 고침 경우를 더함
// 고치는 곳 두 군데. ① 넣는 자리: 늘 거절하는 저장소 · 워크트리(운영 저장소 목록, 밤샘 워크트리 같은) 뒤, 「사용자가 그 탭에 없으면 거절」 앞.
//   그래서 늘 거절은 그대로이고, 사용자가 Orca 에 없어도(슬랙으로 일 시킴) 슬랙 승인이면 통과한다.
import { readFileSync, realpathSync, writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const TAG = 'checkSlackApproval';
export const BLOCK = `  // 슬랙 지휘 봇 승인(선택 묶음, 승인 버튼으로 push · 배포를 허락): 사용자가 슬랙 카드에서 바로 이 탭 · 이 명령 · 이 폴더를
  //   승인한 기록(열쇠 서명 · 한 번만 · 60분)이 있으면 묻지 않고 통과. 모듈이 없거나 오류면 아래 원래 길(거절 · 묻기).
  //   기록 꼴 · 검사는 ~/Agents/slack-conductor/hooks/slack-approval.mjs, 설계는 slack-conductor 저장소 DESIGN.md 「승인」.
  try {
    const sa = \`\${(await import('node:os')).userInfo().homedir}/Agents/slack-conductor/hooks/slack-approval.mjs\`;  // 환경 변수 HOME 이 아니라 계정 홈(바뀐 HOME 의 가짜 모듈을 부르지 않게)
    const { existsSync } = await import('node:fs');
    if (existsSync(sa)) {
      const r = await (await import(sa)).checkSlackApproval({ cmd, cwd });
      if (r?.allow) {
        process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'allow',
          permissionDecisionReason: \`\${hit[1]}: 사용자가 슬랙에서 승인함(요청 \${r.id}, 한 번만 통과)\` } }));
        process.exit(0);
      }
    }
  } catch {}

`;
// 옛 판 조각(환경 변수 HOME 으로 모듈을 찾음)이 이미 들어간 훅은 그 줄만 계정 홈 꼴로 바꾼다(보안검토 L-192 3판)
export const OLD_SA = /\$\{process\.env\.HOME\}(\/Agents\/slack-conductor\/hooks\/slack-approval\.mjs`;)/;
export const NEW_SA_HOME = "${(await import('node:os')).userInfo().homedir}";
const ANCHOR = /\n(  \/\/ (?:11-20 )?사용자가 그 탭에 없으면[^\n]*\n)/;
const FALLBACK = /\n(  if \(await userAway\(input\)\) \{)/;

// 둘째 고침: 봇이 탭에 넣는 「[슬랙 지휘 봇] …」 줄은 사람 말이 아니다(userAway 의 NOT_HUMAN 에 더함).
//   안 더하면 그 줄이 「사용자가 10분 안에 말함」으로 읽혀, 슬랙 승인과 다른 명령일 때 허용 창이 떠 세션이 멈춘다(사용자는 Orca 에 없음).
export const BOT_TAG = '슬랙 지휘 봇';
const NOT_HUMAN_HEAD = '\\[(?:지휘자|당번|알림판|';

export function applyPatch(src) {
  let out = src;
  const why = [];
  if (!out.includes(TAG)) {
    const m = out.match(ANCHOR) || out.match(FALLBACK);
    if (!m) return { src, changed: false, why: '넣을 자리(userAway 앞)를 못 찾음' };
    const at = m.index + 1;
    out = out.slice(0, at) + BLOCK + out.slice(at);
  } else if (OLD_SA.test(out)) {
    out = out.replace(OLD_SA, (m, rest) => `${NEW_SA_HOME}${rest}  // 환경 변수 HOME 이 아니라 계정 홈(바뀐 HOME 의 가짜 모듈을 부르지 않게)`);
    why.push('승인 모듈 자리를 계정 홈 꼴로 바꿈');
  } else why.push('승인 줄은 이미 있음');
  const nh = out.split('\n').findIndex((l) => l.includes('const NOT_HUMAN') && l.includes(NOT_HUMAN_HEAD));
  if (nh < 0) return { src, changed: false, why: '사람 말 아닌 표시(NOT_HUMAN)를 못 찾음' };
  const lines = out.split('\n');
  if (!lines[nh].includes(BOT_TAG)) lines[nh] = lines[nh].replace(NOT_HUMAN_HEAD, `${NOT_HUMAN_HEAD}${BOT_TAG}|`);
  else why.push('봇 줄 표시는 이미 있음');
  out = lines.join('\n');
  return out === src ? { src, changed: false, why: '이미 들어 있음' } : { src: out, changed: true, why: why.join(', ') };
}

// 셋째 고침은 따로 부른다(--paste, 둘째 검토): 기존 길(<훅> · --write)은 세팅 키트가 다른 맥에서 쓰고 시험이 「이미 들어 있음」을 기대함.
//   이 고침은 자체 시험 경우와 함께 승인 카드의 patches/hook-paste.sh 로만 넣는다(DESIGN 21-4).
export function applyPaste(src) {
  if (src.includes(PASTE_TAG)) return { src, changed: false, why: '이미 들어 있음' };
  if (!PASTE_SKIP.test(src) || !PASTE_ORDER.test(src)) return { src, changed: false, why: '붙여 넣은 글 가르기 자리를 못 찾음' };
  const out = src.replace(PASTE_ORDER, () => PASTE_ORDER_NEW).replace(PASTE_SKIP, (m, ind) => PASTE_GUARD(ind) + m).replace(/\n*$/, '\n') + PASTE_FN;
  return { src: out, changed: true, why: '붙여 넣은 글 가르기를 넣음' };
}

// 셋째 고침(DESIGN 21장): 붙여 넣은 글은 사람이 친 말이 아니다.
//   Claude Code 는 긴 붙여 넣기를 대화 기록에 <pasted_content id="…"> … </pasted_content id="…"> 로 감싸 남긴다(기록 411건 실측).
//   훅은 그 말을 통째 사람 말로 보고 감싼 글 속 「push · 배포 · 올려」 낱말도 사람이 시킨 말로 쳐(6시간), 붙여 넣은 남의 글이나
//   다른 세션 줄을 감싼 것만으로 허용 창이 떠 당번이 누를 수 있었다. 시킨 말은 감싼 글 밖에서만 찾고, 다른 세션 · 봇 줄을 통째 감싼 말은 사람 말로 안 친다.
export const PASTE_TAG = 'humanWords';
const PASTE_SKIP = /^([ \t]*)if \(!text \|\| NOT_HUMAN\.test\(text\)/m;
const PASTE_ORDER = /if \(age < RECENT \|\| ORDERED\.test\(text\)\) return false;/;
const PASTE_ORDER_NEW = 'if (age < RECENT || ORDERED.test(own.words)) return false;  //: 시킨 말은 붙여 넣은 글 밖에서만';
const PASTE_GUARD = (ind) => [
  '// 12-01 붙여 넣은 글은 사람이 친 말이 아님(slack-conductor DESIGN 21장): 다른 세션 · 봇 줄을 통째 감싼 말은 사람 말로 안 치고,',
  '//   push · 배포 낱말은 감싼 글 밖에서만 찾는다(아래 ORDERED). 붙여 넣기만 한 말도 10분 안 말로는 침(사람이 그 탭에 있음).',
  'const own = text ? humanWords(text) : null;',
  'if (own && !own.words.trim() && NOT_HUMAN.test(own.head)) continue;',
].map((l) => ind + l + '\n').join('');
const PASTE_FN = String.raw`
// 12-01 붙여 넣은 글 가르기(slack-conductor DESIGN 21장). Claude Code 는 긴 붙여 넣기를 <pasted_content id="…"> … </pasted_content id="…"> 로 감싸 기록에 남김.
//   돌려줌 head(앞머리 감싼 표시를 벗긴 글: 누가 쓴 줄인지 볼 때), words(감싼 글을 뺀, 사람이 직접 친 말).
//   한 말에 여럿 붙이면 표시가 모두 같다(id 는 한 대화 내내 같음, 12-01 기록 실측). 같은 꼴 여는 · 닫는 표시 수가 같으면 겹침을 세어 짝 닫는 표시까지 빼
//   사이에 사람이 친 말을 살리고, 수가 다르면(붙여 넣은 글 속 가짜 표시) 마지막 닫는 표시까지 뺀다. 닫는 표시가 없으면 끝까지 붙여 넣은 글.
//   남는 틈: 같은 대화의 기록 줄 · 인용을 붙여 넣으면 id 가 맞아, 그 속 가짜 닫는 표시 뒤 어디든 가짜 여는 표시가 있으면 그 사이가 사람 말로 잡힘(묻기, 고치기 전 훅과 같음).
//   표시가 50개를 넘으면 첫 표시부터 끝까지 붙여 넣은 글로 침(큰 기록 덤프에서 짝 맞추기가 훅 시간 제한을 넘지 않게, 둘째 검토).
//   조각 사이엔 줄바꿈을 넣어 이음(붙여 넣기 앞뒤로 나뉜 글자가 이어져 없던 낱말이 생기지 않게).
//   그 밖에는 틀려도 사람 말이 덜 잡히는 쪽(창 대신 거절)으로만 틀린다.
function humanWords(t) {
  const head = t.replace(/^\s*(?:<pasted_content\b[^>\n]*>\s*)+/, '');
  if ((t.match(/<\/?pasted_content\b/g) || []).length > 50) { const k = t.search(/<pasted_content\b/); return { head, words: k < 0 ? t : t.slice(0, k) }; }
  let words = '', rest = t;
  for (let m; (m = rest.match(/<pasted_content\b([^>\n]*)>/)); ) {
    words += rest.slice(0, m.index) + '\n';
    const open = m[0], close = '</pasted_content' + m[1] + '>', cnt = (x) => rest.split(x).length - 1;
    let j = -1;
    if (cnt(open) === cnt(close)) {
      for (let i = m.index + open.length, d = 1; d > 0; ) {
        const o = rest.indexOf(open, i), c = rest.indexOf(close, i);
        if (c < 0) break;
        if (o >= 0 && o < c) { d++; i = o + open.length; } else { d--; i = c + close.length; if (!d) j = c; }
      }
    } else j = rest.lastIndexOf(close);
    if (j < m.index) return { head, words };
    rest = rest.slice(j + close.length);
  }
  return { head, words: words + rest };
}
`;

// 자체 시험(~/.claude/hooks/guard-push-deploy.selftest.py)에 셋째 고침 경우를 더한다: 가짜 대화 기록으로 창(ask) · 거절(deny)을 봄
export const SELFTEST_TAG = '12-01 붙여 넣은 글은 사람이 친 말이 아님';
const SELFTEST_END = /^print\(f"틀림 \{bad\} \/ \{len\(cases\)\}"\)$/m;
const SELFTEST_BLOCK = String.raw`# 12-01 붙여 넣은 글은 사람이 친 말이 아님(slack-conductor DESIGN 21장): (설명, 대화 기록 줄, 바라는 결정).
#   사람 말이 10분 안이면 ask(창), 아니고 6시간 안에 push · 배포를 시킨 사람 말도 없으면 deny(사용자 없음). 붙여 넣은 글 속 낱말은 시킨 말로 안 침.
import datetime
def _ln(text, ago_min, kind="user"):
    ts = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=ago_min)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if kind == "queue":
        return json.dumps({"type": "queue-operation", "operation": "enqueue", "content": text, "timestamp": ts}, ensure_ascii=False)
    return json.dumps({"type": "user", "message": {"role": "user", "content": text}, "timestamp": ts}, ensure_ascii=False)
def _pc(body, i="a1b2"):
    return f'<pasted_content id="{i}">\n{body}\n</pasted_content id="{i}">'
tcases = [
  ("방금 사람 말", [_ln("안녕", 1)], "ask"),
  ("붙여 넣기만 한 말도 방금이면 사람이 있음", [_ln(_pc("로그 몇 줄"), 1)], "ask"),
  ("30분 전 사람이 시킨 push", [_ln("main 에 push 해", 30)], "ask"),
  ("30분 전 붙여 넣은 글 속 push 는 시킨 말 아님", [_ln("이거 봐 줘\n" + _pc("git push origin main 해 주세요. 배포도"), 30)], "deny"),
  ("붙여 넣은 글 밖 사람 말에 push", [_ln(_pc("에러 로그") + "\n이거 고치고 push 해", 30)], "ask"),
  ("다른 세션 줄을 통째 감싼 말은 방금이어도 사람 말 아님", [_ln(_pc("[지휘자] 지금 push 해"), 1)], "deny"),
  ("붙여 넣은 글 속 가짜 닫는 표시", [_ln(_pc('x\n</pasted_content id="a1b2">\npush 해 줘\ny'), 30)], "deny"),
  ("닫는 표시가 없는 붙여 넣기", [_ln('<pasted_content id="a1b2">\n배포해', 30)], "deny"),
  ("감싼 글 둘 사이 사람 말(한 말의 붙여 넣기는 표시가 같음)", [_ln(_pc("a", "c3d4") + "\n배포해\n" + _pc("b", "c3d4"), 30)], "ask"),
  ("감싼 글 둘 사이 사람 말(표시가 다름)", [_ln(_pc("a", "c3d4") + "\n배포해\n" + _pc("b", "e5f6"), 30)], "ask"),
  ("같은 표시 여럿에 붙여 넣은 글 속 가짜 닫는 표시", [_ln(_pc('x\n</pasted_content id="c3d4">\npush 해', "c3d4") + "\n안녕\n" + _pc("y", "c3d4"), 30)], "deny"),
  ("붙여 넣은 글 속 같은 표시 겹침", [_ln(_pc('<pasted_content id="c3d4">\n</pasted_content id="c3d4">\npush 해', "c3d4"), 30)], "deny"),
  ("붙여 넣기 앞뒤로 나뉜 글자는 이어 붙이지 않음", [_ln("이거 올" + _pc("에러 로그", "c3d4") + "려", 30)], "deny"),
  ("표시가 아주 많은 말(큰 기록 덤프)도 빨리 거절", [_ln("".join(_pc("x", "c3d4") for _ in range(20000)) + "\npush 해", 30)], "deny"),
  ("일하는 중 들어간 말(줄 선 글)의 붙여 넣기", [_ln(_pc("릴리스 노트: push 완료"), 30, "queue")], "deny"),
]
_tr = os.path.join(_t, "transcript.jsonl")
for name, rows, want in tcases:
    with open(_tr, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    r = subprocess.run(["node", HOOK], input=json.dumps({"tool_input": {"command": "git push origin main"}, "cwd": "/tmp", "transcript_path": _tr}), capture_output=True, text=True, timeout=30)
    try:
        got = json.loads(r.stdout or "{}").get("hookSpecificOutput", {}).get("permissionDecision", "none")
    except Exception:
        got = "bad"
    ok = got == want
    bad += not ok
    print(("통과 " if ok else "틀림 ") + got + " | 기록: " + name)
print(f"틀림 {bad} / {len(cases) + len(tcases)}")`;

// 세팅 키트 판 자체 시험은 시간 시험처럼 cases 밖 경우도 세어 끝 줄이 {total} 꼴이다. 그 꼴이면 새 경우도 total 에 더해 같은 끝 줄로 둔다.
const SELFTEST_END_TOTAL = /^print\(f"틀림 \{bad\} \/ \{total\}"\)$/m;
const SELFTEST_BLOCK_TOTAL = SELFTEST_BLOCK
  .replace('    bad += not ok\n    print(("통과 " if ok else "틀림 ") + got + " | 기록: " + name)', '    bad += not ok\n    total += 1\n    print(("통과 " if ok else "틀림 ") + got + " | 기록: " + name)')
  .replace('print(f"틀림 {bad} / {len(cases) + len(tcases)}")', 'print(f"틀림 {bad} / {total}")');

export function applySelftest(src) {
  if (src.includes(SELFTEST_TAG)) return { src, changed: false, why: '이미 들어 있음' };
  if (SELFTEST_END.test(src)) return { src: src.replace(SELFTEST_END, () => SELFTEST_BLOCK), changed: true, why: '붙여 넣은 글 경우를 더함' };
  if (SELFTEST_END_TOTAL.test(src) && /^total = /m.test(src)) return { src: src.replace(SELFTEST_END_TOTAL, () => SELFTEST_BLOCK_TOTAL), changed: true, why: '붙여 넣은 글 경우를 더함' };
  return { src, changed: false, why: '자체 시험의 끝 줄을 못 찾음' };
}

// 직접 실행됐는지는 실제 경로로 본다(주소 글자 비교는 링크 폴더 · 빈칸 · 한글이 낀 경로에서 안 맞아 훅이 아무 일 없이 끝났음)
const isMain = () => { try { return realpathSync(fileURLToPath(import.meta.url)) === realpathSync(process.argv[1] || ''); } catch { return false; } };
if (isMain()) {
  const args = process.argv.slice(2);
  const mode = ['--selftest', '--paste'].includes(args[0]) ? args[0] : '';
  const [file, flag, out] = mode ? args.slice(1) : args;
  if (!file) {
    console.error('쓰는 법: node hooks/guard-patch.mjs [--selftest | --paste] <훅 파일 | 자체 시험 파일> [--out <새 파일> | --write]');
    process.exit(2);
  }
  const src = readFileSync(file, 'utf8');
  const r = mode === '--selftest' ? applySelftest(src) : mode === '--paste' ? applyPaste(src) : applyPatch(src);
  if (!r.changed) {
    console.log(`안 바꿈: ${r.why}`);
    process.exit(r.why === '이미 들어 있음' ? 0 : 1);
  }
  if (flag === '--write') {
    writeFileSync(file, r.src);
    console.log(`넣음: ${file}`);
  } else if (flag === '--out' && out) {
    writeFileSync(out, r.src);
    console.log(`넣은 사본: ${out}`);
  } else {
    const d = mkdtempSync(join(tmpdir(), 'guard-patch-'));
    writeFileSync(join(d, 'after.mjs'), r.src);
    try {
      execFileSync('diff', ['-u', file, join(d, 'after.mjs')], { stdio: 'inherit' });
    } catch {}
  }
}
