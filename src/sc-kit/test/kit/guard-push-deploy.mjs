// PreToolUse(Bash|PowerShell): push · 머지 · 배포 명령은 실행 전 사용자 확인(ask)을 강제한다.
// 권한 창을 꺼 둔(bypass) 세션에서도 "push · 배포는 먼저 묻기" 규칙이 지시문이 아니라 장치로 지켜지게 한다.
// 이 훅은 실수 막기용이지 악의적인 에이전트를 막는 장치가 아닙니다(따옴표 · 변수 · 별칭 · 스크립트 파일 속 push 처럼 돌려 쓰는 길은 다 못 잡습니다).
// 걸리는 명령: git push, gh pr merge, gh release create, vercel 배포(deploy · promote · redeploy · rollback · --prod · 인자 없는 vercel),
//   supabase db push · functions deploy. 명령 시작 위치(줄 시작 또는 ; & | ( 뒤)에서만 보고,
//   그 뒤의 앞붙임(FOO=1 · env · command · exec · nohup · time · sudo · xargs · /usr/bin/git 같은 경로)은 건너뛰고 본다. echo · grep 문자열 속 단어는 무시한다.
// 확인 창을 띄운 명령은 같은 폴더 guard-push-deploy.log 에 한 줄씩 남는다(파일 권한 600, 명령 앞 200자가 남으니 본인만 읽게).
// 이 맥 안의 폴더(로컬 bare 저장소 · 시험용 저장소)로 가는 단독 push 는 밖으로 나가지 않으니 묻지 않는다.
//   단 가는 곳을 git 처럼 엄격히 읽을 수 있을 때만: -C 는 차례로 풀고, 같은 명령에서 원격 · 설정을 바꾸거나 GIT_* · HOME 을 정하면 묻는다.
// 사용자가 그 탭에 없으면(10분 넘게 말이 없고 push · 머지 · 배포를 시킨 말도 6시간 안에 없으면) 창 대신 거절하고
//   "사용자 할 일로 남기고 계속" 을 돌려준다. 창이 뜨면 아무도 못 눌러 밤샘 · 원격 세션이 멈추기 때문이다.
//
// ---- 설정(설치할 때 그 맥에 맞게 정한다) ----
// FEATURE_PUSH_ASK
//   false (작성자 기본값): 기능 브랜치 push(= PR 베타 배포)는 묻지 않는다. 단 보낼 곳이 그 레포 origin 과 같은 호스트 · 계정(조직)의 원격일 때만.
//          계속 묻는 것: 보호 브랜치(main · master · develop · trunk · staging · gh-pages · release* · prod* · production, HEAD:main 같은 refspec 포함,
//          브랜치 이름이 없으면 그 레포 현재 브랜치로 판정)로 가는 push, 원격 주소를 직접 준 push, origin 과 다른 계정 · 호스트의 원격,
//          강제 · 삭제 · 미러 · 태그 · 전체, 같은 명령에 머지 · 릴리스 · vercel · supabase 가 섞인 경우(운영 반영).
//   true : 모든 git push 를 묻는다.
const FEATURE_PUSH_ASK = false
// ALLOW_PUSH_REMOTES
//   묻지 않고 push 해도 되는 원격 주소(정규식) 목록. 기본은 비어 있다.
//   더하는 법: 사용자가 "이 레포 push 는 묻지 마" 라고 정했을 때 그 원격 주소(git remote get-url origin)를 정규식으로 한 줄 넣는다. 예:
//     /^(?:https:\/\/github\.com\/|git@github\.com:)<계정>\/my-claude-skills(?:\.git)?$/,
//   이 목록에 있어도 강제 · 삭제 · 미러 · 태그 · 전체 push, 같은 명령에 섞인 머지 · 배포는 계속 묻는다.
const ALLOW_PUSH_REMOTES = [
]
// ALWAYS_DENY_PATHS
//   운영(실서비스) 저장소 · 폴더를 사람이 직접 적는 목록(정규식). 기본은 비어 있다.
//   더하는 법: 사용자가 "이 저장소는 밤샘 중에 push · 머지 · 배포를 아예 막아 줘" 라고 정했을 때, 그 세션의 작업 폴더나 명령에
//   들어 있는 경로 조각을 정규식으로 한 줄 넣는다. 예: /\/orca\/workspaces\/my-prod-app\//,
//   여기에 걸리면 확인 창을 띄우지 않고 늘 거절한다(창이 떠 세션이 멈추지 않게). 거절 사유를 읽은 세션은 그 단계를 건너뛰고
//   "사용자 할 일" 로 남긴다. 사용자가 직접 올릴 일이므로 이 목록의 저장소는 사람이 직접 해야 한다.
const ALWAYS_DENY_PATHS = [
]
// ---- 설정 끝 ----

import { accessSync as fsAccessSync, constants as fsConstants } from 'node:fs';
let raw = '';
process.stdin.on('data', (c) => (raw += c));
process.stdin.on('end', async () => {
  let input;
  try { input = JSON.parse(raw); } catch { process.exit(0); }
  const cmd = String(input?.tool_input?.command ?? '');
  const cwd = String(input?.cwd ?? '');
  if (!cmd) process.exit(0);
  const WIN = process.platform === 'win32';

  // 명령 시작 위치(줄 시작 또는 ; & | ( ` { 뒤)에서만 매칭. echo · grep 문자열 속 단어는 무시
  // 시작 위치 뒤에 오는 앞붙임도 건너뛴다: 환경 변수 대입(FOO=1), env [옵션], command · builtin · exec · nohup · time · nice · timeout · sudo ·
  //   xargs · npx · pnpm dlx · yarn · if · then · do 같은 래퍼, 그리고 절대 · 상대 경로(/usr/bin/git, /opt/homebrew/bin/git, ./node_modules/.bin/vercel, \git).
  const ENVV = String.raw`[A-Za-z_]\w*=(?:"[^"]*"|'[^']*'|[^\s;&|()]*)\s+`;
  const PRE = '(?:' + [
    ENVV,
    String.raw`(?:then|do|else|elif|if|while|until|!|\{)\s+`,
    String.raw`(?:noglob|nocorrect|coproc|-)\s+|repeat\s+\S+\s+`,   // zsh 앞붙임(보안검토 11-29)
    // 값을 받는 옵션의 값 자리는 - 로 시작하지 않게(?!-) 둔다: 값 자리가 다음 옵션까지 먹으면 나누는 길이 옵션 수만큼 늘어 훅이 시간을 넘김(작업 끝 검토 11-29)
    String.raw`env\s+(?:-[uCS]\s+(?!-)\S+\s+|-\S+\s+|` + ENVV + ')*',
    String.raw`(?:command|builtin|exec|nohup|time|nice|caffeinate)\s+(?:-\w+\s+(?:\d+\s+)?)*`,
    String.raw`timeout\s+(?:-\S+\s+)*\d+\w*\s+`,
    String.raw`sudo\s+(?:-\w*[uCgGhpRTU]\s+(?!-)\S+\s+|-\S+\s+|` + ENVV + ')*',
    String.raw`doas\s+(?:-\w*[uCa]\s+(?!-)\S+\s+|-\S+\s+)*`,
    String.raw`stdbuf\s+(?:-[ioe]\s+(?!-)\S+\s+|--(?:input|output|error)\s+(?!-)\S+\s+|-\S+\s+)*`,
    String.raw`xargs\s+(?:-\w*[IJnLPdEsa]\s+(?!-)\S+\s+|-\S+\s+)*`,
    String.raw`arch\s+-\w+\s+`,
    String.raw`(?:npx|bunx)\s+(?:--?\w[\w-]*\s+)*`,
    String.raw`(?:pnpm|yarn)\s+(?:dlx\s+|exec\s+)?`,
    String.raw`npm\s+exec\s+(?:--\s+)?`,
  ].join('|') + ')*';
  const S = String.raw`(?:^|[;&|()\n\x60{]\s*)` + PRE + String.raw`(?:\\|(?:[\w.~+@$%{}-]*\/)+)?`;
  // 오탐 줄이기(2026-11-14): grep 패턴 'a|vercel|b' · 파이썬 heredoc 속 정규식처럼 따옴표 · heredoc 본문 안의 낱말이
  //   "| 뒤 명령"으로 읽혀 허용 창이 하루 5번 뜬 적이 있다(작성자 맥). 그래서 검사 전에
  //   ① 셸에 넘기지 않는 heredoc 본문 ② 홑따옴표 안 ③ 치환($( ) · `)이 없는 겹따옴표 안 ④ 주석을 지운다.
  //   반대로 bash -c · sh -c · eval · ssh 처럼 따옴표 안을 명령으로 돌리는 꼴은 따옴표 안을 명령 위치로 보고 검사한다
  //   (전에는 'vercel deploy' 를 따옴표에 넣으면 못 잡았다). 시험 사례는 같은 폴더 guard-push-deploy.selftest.py.
  const shelly = /(?:^|[\s;&|(])(?:(?:ba|z|da|k)?sh\s+(?:-\w+\s+)*-\w*c\b|eval\b|ssh\b)/.test(cmd);
  // heredoc 본문 속 단순 치환($(date +%F) 처럼 낱말 · 빈칸 · 몇 기호만 든 것). 이것만 남기고 글 줄을 지운다.
  //   그 밖의 치환(주석 · 따옴표 · 괄호 · 여러 줄 · case)이 하나라도 있으면 본문 전체를 검사에 남긴다(헷갈리면 남기는 쪽).
  //   괄호 세기 · 정규식으로 치환을 고르면 $( : # ) 의 주석 속 ) 와 case 의 a) 에서 끊겨 뒤 명령이 빠졌다(보안검토 11-29)
  const PLAIN_SUB = /\$\((?!\()[\w \t.+%:\/=,@-]*\)|`[\w \t.+%:\/=,@-]*`/g;
  const subsIfPlain = (b) => {
    const subs = b.match(PLAIN_SUB) || [];
    return /\$\(|`/.test(b.replace(PLAIN_SUB, '')) || subs.some((x) => /\bcase\b/.test(x)) ? null : subs;
  };
  const blankHeredocs = (s) => {
    const re = /<<-?\s*(['"]?)([\w.-]+)\1/g;
    let m, out = '', last = 0;
    // 따옴표 안의 << 는 heredoc 이 아니다(echo "x <<EOF" 다음 줄들을 본문으로 지우던 것). 앞에서부터 따옴표 · $( ) 겹을 세며 온다
    const st = [];
    let qpos = 0;
    const quotedAt = (to) => {
      for (let i = qpos; i < to; i++) {
        const c = s[i], top = st[st.length - 1];
        if (top === "'") { if (c === "'") st.pop(); continue; }
        if (c === '\\') { i++; continue; }
        if (top === '"') {
          if (c === '"') st.pop();
          else if (c === '$' && s[i + 1] === '(') { st.push('('); i++; }
          continue;
        }
        if (c === "'" || c === '"') st.push(c);
        else if (c === '$' && s[i + 1] === '(') { st.push('('); i++; }
        else if (c === '(' && top === '(') st.push('(');
        else if (c === ')' && top === '(') st.pop();
      }
      qpos = Math.max(qpos, to);
      const top = st[st.length - 1];
      return top === "'" || top === '"';
    };
    while ((m = re.exec(s))) {
      if (quotedAt(m.index)) continue;
      // 가짜 heredoc(<<< 글줄 · 주석 속 · $'..' 속 · 산술 $(( )) 속 <<)은 본문을 지우지 않는다. 헷갈리면 지우지 않는 쪽(검사에 남김)
      if (s[m.index - 1] === '<' || /#|\$'|\(\(/.test(s.slice(s.lastIndexOf('\n', m.index) + 1, m.index))) continue;
      const nl = s.indexOf('\n', m.index);
      if (nl < 0) break;
      const opener = s.slice(s.lastIndexOf('\n', m.index) + 1, nl);
      const endRe = new RegExp(String.raw`\n[\t ]*` + m[2].replace(/[.-]/g, '\\$&') + String.raw`[\t ]*(?=\n|$)`, 'g');
      endRe.lastIndex = nl;
      const e = endRe.exec(s);
      if (!e) break;
      const body = s.slice(nl + 1, e.index);
      const feedsShell = /(?:^|[\s;&|(])(?:(?:ba|z|da|k)?sh|eval|ssh|source)\b/.test(opener.slice(0, opener.indexOf('<<'))) || /\|\s*(?:ba|z|da|k)?sh\b/.test(opener);
      const expands = !m[1] && /\$\(|`/.test(body);
      // 셸에 안 넘기는 heredoc 은 치환($( ) · `)만 명령으로 남기고 나머지 글 줄은 지운다
      //   (치환이 하나라도 있으면 본문 전체를 남겨, 파일에 쓰는 글 속 'git push origin main' 줄에도 창이 뜨던 것)
      const subs = expands ? subsIfPlain(body) : [];
      if (!feedsShell && subs) {
        out += s.slice(last, nl + 1) + subs.join('\n'); last = e.index;
      }
      re.lastIndex = e.index + 1;
      qpos = e.index + 1;   // 본문은 따옴표 세기에서 건너뜀(겹은 그대로 이어 감)
    }
    return out + s.slice(last);
  };
  const blankQuotes = (s) => {
    let out = '', i = 0;
    while (i < s.length) {
      const ch = s[i];
      if (ch === '\\') { out += s.slice(i, i + 2); i += 2; continue; }
      if (ch === '#' && (i === 0 || /[\s;&|(]/.test(s[i - 1]))) { const j = s.indexOf('\n', i); if (j < 0) break; i = j; continue; }
      if (ch === "'") { const j = s.indexOf("'", i + 1); if (j < 0) { out += s.slice(i); break; } out += "''"; i = j + 1; continue; }
      if (ch === '"') {
        let j = i + 1, sub = false;
        while (j < s.length && s[j] !== '"') { if (s[j] === '\\') j++; else if (s[j] === '`' || (s[j] === '$' && s[j + 1] === '(')) sub = true; j++; }
        if (j >= s.length) { out += s.slice(i); break; }
        out += sub ? s.slice(i, j + 1) : '""'; i = j + 1; continue;
      }
      out += ch; i++;
    }
    return out;
  };
  // 줄 잇기는 셸처럼 한 줄로 본다(그대로 두면 git \⏎push --force 가 git push 로 안 보여 어디서든 지나감).
  //   bash 는 앞에 홀수 개 \ 가 붙은 줄바꿈만 잇는다(\\⏎ 는 글자 \ 뒤 줄바꿈이라 이으면 다음 줄 명령이 숨음). PowerShell 은 ` 뒤 줄바꿈.
  //   ` ⏎ 는 두 갈래로 잇는다: 백틱을 지운 글(PowerShell: git `⏎push 가 git push 로 보임)과 백틱을 남긴 글(bash 에선 그 백틱이
  //   명령 치환을 열어 다음 줄이 명령 자리라, 지우면 echo `⏎git push 의 push 가 명령 자리로 안 보임). 검사는 둘 중 하나라도 걸리면 걸린 것
  const joinBash = (s) => s.replace(/(?<!\\)((?:\\\\)*)\\\r?\n/g, '$1 ');
  const joinLines = (s) => joinBash(s).replace(/\x60\r?\n/g, ' ');
  const joinKeep = (s) => joinBash(s).replace(/\x60\r?\n/g, '\x60 ');
  // heredoc 여는 줄 끝에 줄 잇기가 있으면 그 줄이 다음 줄과 이어져 본문 시작이 달라지므로 heredoc 을 지우지 않고 본다(헛걸림은 창 쪽)
  //   태그는 blankHeredocs 와 같이 - · . 도 받고('A-B' · "v1.2"), 줄 잇기는 홀수 개 \ 만 본다(PowerShell 에는 << heredoc 이 없어 백틱은 안 봄,
  //   백틱으로 끝나는 PR 본문 줄이 기능 브랜치 push 예외를 끄던 것). <<< 는 heredoc 이 아님
  //   여는 줄이 따옴표 · 명령 치환을 연 채 끝나는 꼴도 같다(아래 heredocContinued, 셸처럼 상태를 따라 읽음)
  const hdCont = heredocContinued(cmd);
  // hdCont 면 본문을 지우지 않은 글에 더해, 본문의 ' · " (it's 같은 글자)가 뒤 명령의 따옴표와 짝지어 push 를 가리지 않게
  //   따옴표를 줄바꿈으로 바꾼 글과 본문을 지운 글도 본다(셋 중 하나라도 걸리면 걸린 것. hdCont 면 아래 push 예외는 없음)
  const base = shelly ? cmd.replace(/['"]/g, '\n') : blankQuotes(blankHeredocs(cmd));
  //   키트 수정 11 검토 2바퀴: bash 3.2 는 $( 안 heredoc 본문의 $'\ngit push…' 를 풀어 돌리므로, \n · \x0a 같은 글자 풀이를 줄바꿈으로 바꾼 글도 본다
  const unEsc = (r) => r.replace(/\\(?:x[0-9a-fA-F]{1,2}|[0-7]{1,3}|c[^\r\n]|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[^\r\n])/g, '\n');
  const raws = hdCont ? [shelly ? base : blankQuotes(cmd), cmd.replace(/['"]/g, '\n'), unEsc(cmd.replace(/['"]/g, '\n')), base] : [base];
  const scansBase = raws.flatMap((r) => [joinLines(r), joinKeep(r)]);
  // PowerShell 도구는 \ 가 이스케이프가 아니라("C:\repo\" 가 따옴표를 닫음) · `' · `" 는 따옴표가 아니라 글자라서, 따옴표 지우기 전에
  //   \ 를 / 로, `' · `" 를 빈칸으로 바꾼 글도 본다(bash 식으로 지우면 그 뒤 push 가 따옴표 속으로 읽혀 안 보임). 어느 쪽이든 걸리면 걸린 것
  const PS = input?.tool_name === 'PowerShell';
  const bPS = PS ? (shelly ? cmd : blankQuotes(blankHeredocs(cmd.replace(/\\/g, '/').replace(/\x60['"]/g, '  ')))) : '';
  const scanPSs = bPS ? [joinLines(bPS), joinKeep(bPS)] : [];
  // git "push" · g'i't push 처럼 낱말 하나를 따옴표로 감싸면 따옴표 지우기가 그 낱말을 지워 감지 밖이었다.
  //   빈칸 없는 따옴표 낱말은 따옴표만 벗긴 글(scanQs)도 본다(heredoc 본문을 지운 뒤에 벗김, 커밋 글처럼 빈칸 든 따옴표는 그대로 지움)
  const scanQ = shelly ? '' : blankQuotes(blankHeredocs(cmd).replace(/(["'])([\w.\/@:=+-]+)\1/g, '$2'));
  const scanQs = scanQ ? [joinLines(scanQ), joinKeep(scanQ)] : [];
  const scans = [...scansBase, ...scanPSs, ...scanQs];   // 앞 둘(scans[0] · [1])은 잇기 두 갈래의 기본 글
  const anyScan = (re, f = 'im') => scans.some((x) => new RegExp(re, f).test(x));
  // 예외 판정용 명령: heredoc 본문(PR 설명)을 지우고 줄을 이은 것. 따옴표는 남긴다(cd "경로" · 브랜치 이름을 읽어야 함). 잇기 두 갈래 모두
  const cjs = [joinLines, joinKeep].map((f) => f(hdCont ? cmd : blankHeredocs(cmd)));
  const cj = cjs[0];
  const sameJoin = cjs[0] === cjs[1] && scans[0] === scans[1];   // 줄 끝 백틱이 없어 두 갈래가 같은 글
  // git 앞 옵션 중 값을 띄어 쓰는 --git-dir · --work-tree · --namespace · --exec-path · --config-env · --attr-source, gh 앞 -R · --repo 는 하위 명령 사이에서도 본다
  //   (git --git-dir /x push · gh pr -R a/b merge 가 감지 밖이던 것). 갈래끼리 같은 글을 먹지 않게(-c · 값 띄어 쓰는 긴 옵션은 한 갈래만, --x 는 -- 로만)
  //   해 되추적이 곱으로 늘지 않게 한다(--git-dir -x 16번에 13초 → 선형)
  const GVAL = String.raw`--(?:git-dir|work-tree|namespace|exec-path|config-env|attr-source)`;
  const GITO = String.raw`(?:\s+-[cC]\s+\S+|\s+` + GVAL + String.raw`\s+\S+|\s+(?!-[cC]\s|` + GVAL + String.raw`\s)(?:--|-(?!-))[\w-]+(?:=\S+)?)*`;
  const GHO = String.raw`(?:\s+-R\s*\S+|\s+--repo\s+\S+|\s+(?!-R|--repo\s)(?:--|-(?!-))[\w-]+(?:=\S+)?)*`;
  const rules = [
    [String.raw`git` + GITO + String.raw`\s+push\b`, 'git push'],
    [String.raw`gh` + GHO + String.raw`\s+pr` + GHO + String.raw`\s+merge\b`, 'gh pr merge'],
    [String.raw`gh` + GHO + String.raw`\s+release` + GHO + String.raw`\s+create\b`, 'gh release create'],
    [String.raw`vercel(?:\s+(?:deploy|promote|redeploy|rollback)\b|\s[^\n;&|]*--prod\b|\s*(?:$|[;&|\n]))`, 'vercel 배포'],
    [String.raw`supabase\s+(?:db\s+push|functions\s+deploy)\b`, 'supabase 원격 반영'],
  ];
  const hit = rules.find(([re]) => anyScan(S + re));
  if (!hit) process.exit(0);

  // 아래 예외 1 · 2 는 cwd · cd · -C 저장소의 원격 · 브랜치를 읽는데, 명령 안에서 저장소나 원격을 옮기면 실제로 가는 곳이 다르다
  //   (--git-dir · --work-tree · GIT_DIR · GIT_CONFIG_* · -c remote. · url.…insteadOf · --config-env · set-url · git config). 옵션 · 설정 바꾸기는 각 예외가 읽어 막고,
  //   여기서는 환경 변수를 따옴표 · heredoc 본문 밖에서 본다: GIT_DIR · GIT_CONFIG_* 같은 저장소 · 설정 변수(printf -v · export 이름만 · PowerShell Env: 포함),
  //   전역 설정을 바꾸는 HOME · XDG_CONFIG_HOME. ($HOME · ${HOME} 읽기는 뺌. 커밋 글 속 --git-dir · wc -c branch.md 에는 예외를 끄지 않음)
  const envTxt = maskQuotes(joinBash(dropHeredocBodies(cmd)));
  const envCtx = /\bGIT_(?:DIR|WORK_TREE|COMMON_DIR|NAMESPACE|INDEX_FILE|OBJECT_DIRECTORY|CONFIG\w*)\b|(?<![\w${\/.~-])(?:HOME|XDG_CONFIG_HOME)(?![\w}\/.-])/.test(envTxt)
    || /\benv:(?:HOME|USERPROFILE|XDG_CONFIG_HOME|GIT_\w+)\b/i.test(envTxt)
    // 대입 꼴(이름=)은 따옴표 안도 본다: eval "export GIT_DIR=…" · export "GIT_DIR=…" · declare -x "GIT_CONFIG_GLOBAL=…" 는 셸이 실제로 대입한다
    || /(?<![\w$])(?:GIT_(?:DIR|WORK_TREE|COMMON_DIR|NAMESPACE|INDEX_FILE|OBJECT_DIRECTORY|CONFIG\w*)|HOME|XDG_CONFIG_HOME)\+?=/.test(joinBash(dropHeredocBodies(cmd)));
  // 따옴표를 벗긴 글(scanQs)에서만 보이는 push · 머지 · 배포가 있으면 예외가 그 조각을 못 보니 예외 없이 묻는다(규칙마다 걸린 수만 견줌:
  //   벗기기는 "" 자리에 낱말을 되돌릴 뿐이라 수가 같으면 새로 보인 조각도 없다)
  const hitCount = (t) => rules.map(([re]) => [...t.matchAll(new RegExp(S + re, 'gim'))].length).join(',');
  const qMore = scanQs.some((q, v) => hitCount(q) !== hitCount(scans[v]));
  // heredoc 여는 줄 끝이 줄 잇기면 본문이 어디서 시작하는지 셸과 다르게 읽을 수 있어서도 예외를 주지 않는다(묻는 쪽)
  const noExc = hdCont || qMore || envCtx;

  // 강제 · 삭제 · 미러 · 태그 · 전체 push. git 은 긴 옵션 줄임(--del · --mir · --force-w)과 짧은 옵션 묶음(-uf · -4f)도 받으므로
  //   긴 옵션은 이름의 앞부분이면, 짧은 옵션은 묶음 안에 d · f 가 있으면 위험으로 본다(헛걸림은 창이 한 번 더 뜨는 쪽이라 괜찮음).
  const DANGER_LONG = ['all', 'branches', 'mirror', 'tags', 'follow-tags', 'delete', 'prune', 'force', 'force-with-lease', 'force-if-includes'];
  const DANGER = {
    test: (g) => /\s:(?:\S|\s|$)|\s\+\S/.test(g) || g.split(/\s+/).some((t) => {
      const lo = t.match(/^--([a-z][a-z-]*)(?:=|$)/);
      return (lo && DANGER_LONG.some((n) => n.startsWith(lo[1]))) || /^-[A-Za-z0-9]*[df]/.test(t);
    }),
  };
  const home = process.env.HOME || '';
  const unq = (v) => v.replace(/^["']|["']$/g, '').replace(/^~(?=\/|$)/, home);

  // heredoc 여는 줄 끝이 줄 잇기 · 따옴표를 벗겨야 보이는 push · 저장소나 설정을 바꾸는 환경 변수(noExc)면 push 예외(맥 안 · 기능 브랜치)를 주지 않는다(묻는 쪽)
  if (hit[1] === 'git push' && !noExc) {
    // 검사 글(두 갈래 잇기 중 많은 쪽)에서 찾은 git push 수. 예외가 보는 조각(cj)이 이보다 적으면 못 본 push 가 있는 것이라 예외를 주지 않는다
    const nPush = Math.max(...scans.map((x) => (x.match(new RegExp(S + rules[0][0], 'gim')) || []).length));
    const { resolve } = await import('node:path');
    const { execFileSync } = await import('node:child_process');
    // 훅이 셸을 거치지 않고 git 을 부른다(원격 이름 · 폴더를 sh 에 넘기면 원격 이름 자리의 백틱 치환을 창이 뜨기 전에 훅이 돌림)
    const gitF = (dir, ...a) => execFileSync('git', ['-C', dir, ...a], { encoding: 'utf8', timeout: 10000, stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    // 같은 명령의 설정 바꾸기 · 원격 바꾸기(빈칸 없는 따옴표 낱말은 벗겨 봄): 위에서 읽은 주소가 아닌 곳으로 갈 수 있다
    const mqAll = maskQuotes(joinBash(dropHeredocBodies(cmd)).replace(/(["'])([\w.\/@:=+-]+)\1/g, '$2'));
    const cfgHere = /\bremote\s+(?:set-url|rename|add)\b|\bremote\.(?:pushdefault\b|[^\s.]+\.(?:url|pushurl|push|mirror|receivepack)\b)|pushurl|insteadof|\bbranch\.\S+\.(?:pushremote|remote)\b/i.test(mqAll) || gitCfgRisky(mqAll);
    // git 과 push 사이 옵션을 다 읽어 폴더를 돌려준다(못 읽으면 null). -C 는 git 처럼 차례로 풀고, 그 밖은 --no-pager · 보내는 곳과 무관한 -c 만
    //   (git 바로 뒤 첫 -C 만 읽으면 -c x -C 다른 저장소 · -C . -C 다른 저장소 · --git-dir · -c remote.… 가 cwd 원격으로 판정됨)
    const SAFE_C = /^(?:core\.(?:quotepath|pager)|color\.[\w.-]+|advice\.[\w.-]+|user\.(?:name|email)|credential\.helper|i18n\.[\w.-]+)=[^'"$\x60\\]*$/i;
    const gitDir = (seg, dir0, xv) => {
      const gx = seg.match(/^[;&|({`\n\s]*[\s\S]*?(?:\\|[^\s;&|()'"`=]*\/)?git\b([\s\S]*?)(?:^|\s)push(?=\s|$)/);
      if (!gx) return null;
      const ow = words(gx[1]);
      let dir = dir0;
      for (let i = 0; i < ow.length; i++) {
        if (ow[i] === '-C' && ow[i + 1]) {
          const v = xv(ow[++i]);
          if (/["'$\x60]/.test(v) || (!WIN && v.includes('\\'))) return null;   // 윈도우 경로의 \ 는 구분자
          dir = resolve(dir, v);
        } else if (ow[i] === '-c' && SAFE_C.test(ow[i + 1] || '')) i++;
        else if (ow[i] !== '--no-pager') return null;
      }
      return dir;
    };
    // push 옵션은 -u · -q · -v · --set-upstream · --no-verify 만 받는다(git 은 긴 옵션 줄임 · -uf 같은 묶음도 받아 목록 밖은 모두 확인으로)
    const flagsOkOf = (seg) => words(seg.replace(/^[\s\S]*?(?:^|\s)push(?=\s|$)/, '')).map((w) => w.replace(/^(["'])(.*)\1$/, '$2'))
      .every((t) => !t.startsWith('-') || /^(?:-[uqv]+|--set-upstream|--quiet|--verbose|--no-verify)$/.test(t));
    // 윈도우: C:\ · C:/ 드라이브 경로(git 은 윈도우에서 글자 하나 뒤 콜론을 로컬 경로로 읽음) · .\ · ..\ 도 이 PC 안(Git Bash 의 /c/… 는 / 로 잡힘).
    //   \\서버 · //서버(UNC) 는 다른 컴퓨터라 이 PC 안으로 보지 않는다
    const UNC = (u) => WIN && /^(?:\/\/|\\\\|file:\/\/(?:\/\/|\\\\|(?![A-Za-z]:|localhost(?:\/|$)|\/)[^\/]))/i.test(u);   // file://서버/공유 도 다른 컴퓨터(검토 2바퀴)
    const LOCAL = { test: (u) => !UNC(u) && (/^(?:\/|\.{1,2}\/|~\/|file:\/\/)/.test(u) || (WIN && /^(?:[A-Za-z]:|\.{1,2}\\|~\\)/.test(u))) };

    // 예외 1: 원격이 이 맥 안 폴더이거나 사용자가 정한 원격(ALLOW_PUSH_REMOTES)인 단독 git push.
    //   push 하는 레포는 명령의 cd · git -C 로 판정한다(push 보다 앞에 있는 cd 만, 같은 명령 앞에서 정한 단순 변수는 풀어서).
    //   주소는 fetch 주소가 아니라 push 주소 전부(pushurl · 여러 주소), 원격 이름이 없으면 git 처럼 pushRemote → pushDefault → branch remote → origin.
    //   같은 명령에서 원격 · 설정을 바꾸거나 push 옵션이 목록 밖이면 예외 없음(git config user.* 같은 무관한 키는 그대로).
    //   강제 · 삭제 · 미러 · 태그 · 전체, 같은 명령의 머지 · 배포는 계속 확인.
    try {
      const segs = [...cj.matchAll(new RegExp(S + rules[0][0] + '[^;&|\\n]*', 'gim'))].map((m) => m[0]);
      const others = rules.slice(1).some(([re]) => anyScan(S + re)) || anyScan(String.raw`\/merge\b`, '');
      const danger = segs.some((g) => DANGER.test(g));
      // 줄 끝 백틱이 있어 두 갈래 잇기가 다르면 이 예외는 쓰지 않는다(아래 예외 2 는 두 갈래를 따로 봄)
      if (sameJoin && segs.length === 1 && nPush <= 1 && !others && !danger) {
        const vars = { HOME: home };
        const xp = (v) => unq(v).replace(/\$\{?([A-Za-z_]\w*)\}?/g, (a, n) => (n in vars ? vars[n] : a));
        // 두 번 정하거나 && · || · | · ( · & 뒤에서 정한 변수는 값이 하나로 안 정해져 풀지 않는다
        //   (R=prod; false && R=ml; git -C $R push origin main 이 마지막 값 ml 로 풀려 맥 안 원격으로 판정되던 것)
        const amb = new Set();
        for (const m of cj.matchAll(/(?:^|([;&|(\n])\s*)([A-Za-z_]\w*)=("[^"]*"|'[^']*'|[^\s;&|]+)/g)) {
          if ((m[1] && m[1] !== ';' && m[1] !== '\n') || (m[2] in vars && m[2] !== 'HOME')) amb.add(m[2]);
          vars[m[2]] = xp(m[3]);
        }
        for (const n of amb) delete vars[n];
        const pushAt = cj.search(new RegExp(S + rules[0][0], 'im'));
        let dir = cwd || process.cwd();
        for (const m of cj.matchAll(/(?:^|[;&|(\n]\s*)cd\s+("[^"]+"|'[^']+'|[^\s;&|]+)/g)) if (pushAt < 0 || m.index < pushAt) dir = resolve(dir, xp(m[1]));
        dir = gitDir(segs[0], dir, xp);
        if (dir == null) throw new Error('opt');
        const flagsOk = flagsOkOf(segs[0]);
        // 넘겨주기(2>&1 · > 파일)는 원격 이름이 아님
        const raw = segs[0].replace(/^[\s\S]*?(?:^|\s)push(?=\s|$)/, '').trim().split(/\s+/), args = [];
        for (let i = 0; i < raw.length; i++) {
          const a = raw[i];
          if (/^(?:\d*>>?|<|&>>?)$/.test(a)) { i++; continue; }
          if (a && !a.startsWith('-') && !/^(?:\d*[<>]|&>)/.test(a)) args.push(a);
        }
        let remote = args[0] || '';
        if (!remote) {
          let cur = '';
          try { cur = gitF(dir, 'branch', '--show-current'); } catch {}
          for (const k of [cur && `branch.${cur}.pushRemote`, 'remote.pushDefault', cur && `branch.${cur}.remote`].filter(Boolean)) {
            if (remote) break;
            try { remote = gitF(dir, 'config', '--get', k); } catch {}
          }
          remote = remote || 'origin';
        }
        let urls = [];
        if (LOCAL.test(remote) || UNC(remote)) urls = [remote];   // 윈도우 C:\ · \\서버 원격도 주소로(UNC 는 아래에서 바깥)
        else if (!/^-/.test(remote)) { try { urls = gitF(dir, 'remote', 'get-url', '--push', '--all', remote).split('\n').filter(Boolean); } catch { urls = []; } }
        const url = urls[0] || '';
        if (urls.length && !cfgHere && flagsOk && ALLOW_PUSH_REMOTES.length && urls.every((u) => ALLOW_PUSH_REMOTES.some((re) => re.test(u)))) process.exit(0);
        // 같은 명령 안에서 막 만든 저장소(아직 없어 원격 주소를 못 읽음): 그 원격을 같은 명령이 맥 안 폴더로 정했을 때만 맥 안으로 본다
        //   (git remote add <원격> <맥 안 경로>, 또는 원격이 origin 이고 git clone <맥 안 경로>). gh repo create · ssh 별칭 · 못 읽은 주소는 계속 확인.
        //   명령에 네트워크 주소가 있거나, 원격을 바꾸는 줄(set-url · rename · config remote. · pushurl · insteadOf · git config)이 있거나, clone 이 둘 이상이면 통과시키지 않는다
        if (!url && !/\bgh\s+repo\s+create\b/.test(cmd)
            && !/[a-z][\w+.-]*:\/\/|[\w.-]+@[\w.-]+:/i.test(cmd.replace(/file:\/\//g, ''))
            && !/\bremote\s+(?:set-url|rename)\b|\bremote\.|pushurl|insteadof|\bbranch\.\S+\.(?:push)?remote\b/i.test(cmd) && !gitCfgRisky(mqAll) && flagsOk
            // push 조각은 git [-C 폴더] push 꼴만(다른 앞 옵션 · -C 둘 · 앞붙임 변수가 있으면 dir 을 잘못 짚음)
            && /^[\s;&|({`\n]*(?:(?:then|do|else|elif|if|while|until|!)\s+)*(?:\\|[^\s;&|()'"`=]*\/)?git(?:\s+-C\s+(?:"[^"]+"|'[^']+'|[^\s;&|()]+))?\s+push(?=\s|$)/.test(segs[0])
            && (cmd.match(/\bgit\s+clone\b/g) || []).length <= 1) {
          const ra = [...cmd.matchAll(/\bgit\s+(?:-C\s+\S+\s+)?remote\s+add\s+(\S+)\s+("[^"]+"|'[^']+'|\S+)/g)].filter((m) => m[1] === remote).pop();
          const cl = remote === 'origin' ? (cmd.match(/\bgit\s+clone\s+(?:-\S+\s+)*("[^"]+"|'[^']+'|\S+)/) || [])[1] : '';
          const src = ra ? xp(ra[2]) : cl ? xp(cl) : '';
          if (src && LOCAL.test(src)) process.exit(0);
        }
        // 원격 주소(push 주소 전부)가 / · ./ · ../ · ~/ · file:// 로 시작하거나 호스트 없는 상대 경로면 맥 안이다
        if (urls.length && !cfgHere && flagsOk && urls.every((u) => LOCAL.test(u) || (!UNC(u) && !/[:@]/.test(u)))) process.exit(0);
      }
    } catch {}

    // 예외 2: 기능 브랜치 push(= PR 베타 배포)는 묻지 않는다(FEATURE_PUSH_ASK = false 일 때). 단 다음을 모두 만족할 때만.
    //   (a) 보낼 곳이 이 레포에 이미 있는 원격 이름이고(주소를 직접 준 push · --repo 는 예외 없음),
    //   (b) 그 원격 주소(git remote get-url --push)가 같은 레포의 origin 과 같은 호스트 · 계정(조직)이며,
    //   (c) 올리는 브랜치(브랜치 이름이 없으면 그 레포 현재 브랜치, HEAD:main 같은 refspec 은 양쪽 이름)가 보호 브랜치가 아니고,
    //   (d) 같은 명령에 원격을 바꾸는 줄(remote add · set-url · config remote. · pushurl · insteadOf · gh repo create)이 없을 때.
    //   heredoc 본문(PR 설명) · 같은 명령의 gh pr create 는 검사에서 뺀다.
    //   보호 브랜치: main · master · develop · trunk · staging · gh-pages · release* · prod* · production. 강제 · 삭제 · 태그,
    //   같은 명령에 머지 · 릴리스 · vercel · supabase 가 섞인 경우(운영 반영)도 계속 확인.
    if (!FEATURE_PUSH_ASK) {
      const scs = scans.map((x) => x.replace(/gh\s+pr\s+create[^;&|\n]*/g, ' '));
      const inSc = (re, f = 'im') => scs.some((x) => new RegExp(re, f).test(x));
      const otherHit = rules.slice(1).some(([re]) => inSc(S + re)) || inSc(String.raw`\/merge\b`, '');
      const remoteEdit = inSc(String.raw`\bremote\s+(?:add|set-url|rename|remove|rm)\b|\bremote\.|pushurl|insteadof|\bbranch\.\S+\.(?:pushremote|remote)\b|\bgh\s+repo\s+create\b`, 'i') || gitCfgRisky(mqAll);
      // 잇기 두 갈래(지운 글 · 남긴 글)마다 따로 본다: 글마다 조각 수가 그 글의 push 수 이상이고, 두 글의 모든 조각이 통과해야 예외.
      //   한쪽 글에서만 보이는 push(따옴표 속 push 와 줄 끝 백틱 뒤 push 를 섞은 꼴 등)가 검사를 비켜 가지 않게(작업 끝 검토).
      //   남긴 글의 조각은 백틱 앞에서 끊는다(PowerShell git push `⏎ origin x 의 ` 를 원격 이름으로 읽지 않게. bash 에선 그 뒤가 명령 치환이라 따로 조각)
      // 강제 · 삭제 · 보호 브랜치 검사는 git push 부분에만 한다(앞의 pkill -f · git diff main 같은 다른 명령에 걸리지 않게)
      const views = cjs.map((x, v) => {
        const c = x.replace(/gh\s+pr\s+create[^;&|\n]*/g, ' ');
        const segs = [...c.matchAll(new RegExp(S + rules[0][0] + (v ? '[^;&|\\n\\x60]*' : '[^;&|\\n]*'), 'gim'))].map((m) => m[0]);
        return { c, segs, n: (scans[v].match(new RegExp(S + rules[0][0], 'gim')) || []).length };
      });
      const danger = views.some((w) => w.segs.some((g) => DANGER.test(g)));
      if (views.every((w) => w.segs.length >= w.n) && views.some((w) => w.segs.length > 0) && !otherHit && !danger && !remoteEdit) {
        try {
          const git = (dir, args) => { try { return execFileSync('git', ['-C', dir, ...args], { encoding: 'utf8', timeout: 10000, stdio: ['ignore', 'pipe', 'ignore'] }).trim(); } catch { return ''; } };
          const hostOwner = (u) => {   // https://host/owner/repo · ssh://git@host/owner/repo · git@host:owner/repo · 별칭:owner/repo → "host/owner"
            // # · ? · % · 역슬래시 · 빈칸 · /./ · /../ 가 든 주소는 읽지 않는다(https://x#@github.com/… 은 # 앞 호스트 x 로 감)
            if (/[#?%\\\s]|\/\.\.?(?:\/|$)/.test(u)) return null;
            let m = u.match(/^(?:https?|ssh|git):\/\/(?:[^@\/#?\s]+@)?([^\/:#?\s]+)(?::\d+)?\/([^\/]+)\//i);
            if (!m) m = u.match(/^(?:[\w.-]+@)?([\w.-]+):([^\/]+)\//);
            return m ? (m[1] + '/' + m[2]).toLowerCase() : null;
          };
          const isProt = (n) => {
            n = n.replace(/^\+/, '').replace(/^refs\/heads\//, '');
            if (/^refs\//.test(n) || n.includes('*')) return true;
            return /^(?:main|master|develop(?:ment)?|trunk|staging|gh-pages|releases?|prod(?:uction)?)(?![a-z0-9])/i.test(n);
          };
          let allOk = true;
          for (const { c, segs } of views) {
            const firstPush = c.search(new RegExp(S + rules[0][0], 'im'));
            let base = cwd || process.cwd();
            for (const m of c.matchAll(/(?:^|[;&|(\n]\s*)cd\s+("[^"]+"|'[^']+'|[^\s;&|]+)/g)) if (firstPush < 0 || m.index < firstPush) base = resolve(base, unq(m[1]));
            for (const seg of segs) {
              // git 과 push 사이 옵션은 -C(차례로) · --no-pager · 보내는 곳과 무관한 -c 만(--git-dir · -c remote.… 같은 건 예외 없음)
              const dir = gitDir(seg, base, unq);
              if (dir == null) { allOk = false; break; }
              const tok = seg.replace(/^[\s\S]*?(?:^|\s)push(?=\s|$)/, '').trim().split(/\s+/).filter(Boolean);
              const pos = [];
              let bad = false;
              for (let k = 0; k < tok.length; k++) {
                const t = tok[k];
                if (/^(?:--push-option|-o)$/.test(t)) { k++; continue; }
                if (/^(?:\d*>>?|<|&>>?)$/.test(t)) { k++; continue; }   // 넘겨주기(2> 파일)는 원격 · 브랜치 이름이 아님
                if (/^(?:\d*[<>]|&>)/.test(t)) continue;
                // 보내는 곳을 바꾸는 옵션(--repo · --receive-pack · --exec)은 줄임(--rep · --rec · --e)도 예외 없음
                const lo = t.match(/^--([a-z][a-z-]*)(?:=|$)/);
                if (lo && ['repo', 'receive-pack', 'exec'].some((n) => n.startsWith(lo[1]))) { bad = true; break; }
                if (!t.startsWith('-')) pos.push(unq(t));
              }
              if (bad) { allOk = false; break; }
              const cur = git(dir, ['branch', '--show-current']);
              let rem = pos[0];
              if (rem === undefined) rem = git(dir, ['config', `branch.${cur}.pushRemote`]) || git(dir, ['config', 'remote.pushDefault']) || git(dir, ['config', `branch.${cur}.remote`]) || 'origin';
              if (/[:\/@\\]|^\.|^~/.test(rem)) { allOk = false; break; }          // 주소 · 경로를 직접 준 push
              // push 주소는 전부(pushurl · 여러 주소) origin 과 같은 호스트 · 계정이어야 한다
              const targets = git(dir, ['remote', 'get-url', '--push', '--all', rem]).split('\n').filter(Boolean);
              const origin = git(dir, ['remote', 'get-url', 'origin']);
              const b = hostOwner(origin);
              if (!targets.length || !b || targets.some((u) => hostOwner(u) !== b)) { allOk = false; break; }   // 낯선 원격 · 읽지 못한 주소는 예외 없음
              const refs = pos.slice(1);
              const names = refs.length ? refs.flatMap((r) => (r === 'HEAD' || r === '@' ? [cur] : r.split(':').map((x) => (x === 'HEAD' || x === '@' ? cur : x)))) : [cur];
              if (names.some((n) => !n || isProt(n))) { allOk = false; break; }
            }
            if (!allOk) break;
          }
          if (allOk) process.exit(0);
        } catch {}
      }
    }
  }

  try {
    // 기록에는 명령 앞 200자가 남아 토큰이 섞일 수 있으니 본인만 읽게(처음 만들 때 600, 이미 있으면 600 으로 맞춤)
    const { appendFileSync, chmodSync } = await import('node:fs');
    const logUrl = new URL('./guard-push-deploy.log', import.meta.url);
    appendFileSync(logUrl,
      `${new Date().toISOString()}\t${hit[1]}\t${cwd}\t${cmd.replace(/\s+/g, ' ').slice(0, 200)}\n`, { mode: 0o600 });
    try { chmodSync(logUrl, 0o600); } catch {}
    // 윈도우는 chmod 가 읽기 전용 표시만 바꾼다: 물려받은 권한을 끊고 지금 사용자(SID)만 모든 권한(세팅 키트 win-common Protect-UserFile 꼴).
    //   /reset 으로 따로 붙은 권한을 먼저 걷고, 이름 대신 SID 로 줘서 한국어 윈도우에서도 같다
    if (process.platform === 'win32') {
      try {
        const { execFileSync: ef } = await import('node:child_process');
        const { fileURLToPath } = await import('node:url');
        const sys32 = (process.env.SystemRoot || 'C:\\Windows') + '\\System32\\';
        const o = { encoding: 'utf8', timeout: 10000, windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'] };
        const lp = fileURLToPath(logUrl);
        const sid = (ef(sys32 + 'whoami.exe', ['/user', '/fo', 'csv', '/nh'], o).match(/S-1-[\d-]+/) || [])[0];
        if (sid) { ef(sys32 + 'icacls.exe', [lp, '/reset'], o); ef(sys32 + 'icacls.exe', [lp, '/inheritance:r', '/grant:r', `*${sid}:(F)`], o); }
      } catch {}
    }
  } catch {}

  // 운영 저장소 목록(ALWAYS_DENY_PATHS)에 걸리면 창을 띄우지 않고 늘 거절한다(창이 뜨면 아무도 못 눌러 세션이 멈춤).
  if (ALWAYS_DENY_PATHS.some((re) => re.test(cwd + ' ' + cmd))) {
    process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny',
      permissionDecisionReason: `${hit[1]} 은 이 저장소에서 늘 막는다(운영 반영이라 사용자가 직접 할 일, 허용 창이 떠 세션이 멈추지 않게 거절). 이 단계는 건너뛰고 "사용자 할 일"에 정확한 명령과 이유를 남긴 뒤 나머지 일을 계속하세요. 기능 브랜치 push 면 다른 명령과 섞지 말고 \`cd <레포> && git push origin <기능 브랜치>\` 단독으로 실행하세요.` } }));
    process.exit(0);
  }

  // 슬랙 지휘 봇 승인(선택 묶음, 승인 버튼으로 push · 배포를 허락): 사용자가 슬랙 카드에서 바로 이 탭 · 이 명령 · 이 폴더를
  //   승인한 기록(열쇠 서명 · 한 번만 · 60분)이 있으면 묻지 않고 통과. 모듈이 없거나 오류면 아래 원래 길(거절 · 묻기).
  //   기록 꼴 · 검사는 ~/Agents/slack-conductor/hooks/slack-approval.mjs, 설계는 slack-conductor 저장소 DESIGN.md 「승인」.
  try {
    const sa = `${(await import('node:os')).userInfo().homedir}/Agents/slack-conductor/hooks/slack-approval.mjs`;  // 환경 변수 HOME 이 아니라 계정 홈(바뀐 HOME 의 가짜 모듈을 부르지 않게)
    const { existsSync } = await import('node:fs');
    if (existsSync(sa)) {
      // 모듈이 멈추면 훅 시간 제한(10초)에 걸려 창 없이 명령이 도는 일을 막으려 3초에 끊고 아래 원래 길로 간다
      const r = await Promise.race([import(sa).then((m) => m.checkSlackApproval({ cmd, cwd })), new Promise((ok) => setTimeout(ok, 3000, null))]);
      if (r?.allow) {
        process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'allow',
          permissionDecisionReason: `${hit[1]}: 사용자가 슬랙에서 승인함(요청 ${r.id}, 한 번만 통과)` } }));
        process.exit(0);
      }
    }
  } catch {}

  // 사용자가 그 탭에 없으면 창을 띄우지 않고 거절해 세션이 멈추지 않게 한다.
  //   창을 띄우는 경우: 그 세션에서 사용자가 10분 안에 직접 말했거나, 6시간 안에 push · 머지 · 배포를 직접 시킨 말이 있을 때
  //   (그때는 사용자가 누르거나, 지휘 세션이면 당번이 시킨 범위로 보고 누른다). 그 밖에는 거절 + "사용자 할 일로 넘기고 계속".
  //   다른 세션 · 당번 · 예약이 넣은 말([지휘자] · [당번] · [알림판] · <cross-session-message> · /loop 등)은 사용자 말로 치지 않는다.
  if (await userAway(input)) {
    process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny',
      permissionDecisionReason: `${hit[1]} 은 사용자 확인이 필요한데, 이 탭에서 사용자가 10분 넘게 말이 없고 push · 머지 · 배포를 시킨 말도 6시간 안에 없어 허용 창을 띄우지 않았습니다(창이 뜨면 아무도 못 눌러 세션이 멈춤). 이 단계는 건너뛰고 "사용자 할 일"에 정확한 명령과 이유를 남긴 뒤 나머지 일을 계속하세요. 사용자가 이 탭에서 직접 다시 시키면 그때는 창이 뜹니다. 실무 판단이 필요하면 지휘자에게 [결정 요청]으로 보내세요.` } }));
    process.exit(0);
  }

  process.stdout.write(JSON.stringify({
    hookSpecificOutput: {
      hookEventName: 'PreToolUse',
      permissionDecision: 'ask',
      permissionDecisionReason: `${hit[1]} 감지: push · 머지 · 배포는 사용자 확인 후에만 실행합니다.`,
    },
  }));
  process.exit(0);   // 3초에 끊은 승인 모듈이 열어 둔 것이 있어도 바로 끝냄(훅 시간 제한에 안 걸리게)
});

// 따옴표 안 · 주석을 같은 길이의 _ · 빈칸으로 가린다. 위치가 원문과 같아서 조각 자리는 가린 글에서 찾고 인자는 원문에서 읽는다.
//   치환($( ) · `)이 든 겹따옴표는 명령이 도는 자리라 가리지 않는다.
function maskQuotes(s) {
  let out = '', i = 0;
  while (i < s.length) {
    const ch = s[i];
    if (ch === '\\') { const t = s.slice(i, i + 2); out += t; i += t.length; continue; }
    if (ch === '#' && (i === 0 || /[\s;&|(]/.test(s[i - 1]))) { let j = s.indexOf('\n', i); if (j < 0) j = s.length; out += ' '.repeat(j - i); i = j; continue; }
    if (ch === "'") {
      const j = s.indexOf("'", i + 1);
      if (j < 0) { out += "'" + '_'.repeat(s.length - i - 1); break; }
      out += "'" + '_'.repeat(j - i - 1) + "'"; i = j + 1; continue;
    }
    if (ch === '"') {
      let j = i + 1, sub = false;
      while (j < s.length && s[j] !== '"') { if (s[j] === '\\') j++; else if (s[j] === '`' || (s[j] === '$' && s[j + 1] === '(')) sub = true; j++; }
      if (j >= s.length) { out += '"' + '_'.repeat(s.length - i - 1); break; }
      out += sub ? s.slice(i, j + 1) : '"' + '_'.repeat(j - i - 1) + '"'; i = j + 1; continue;
    }
    out += ch; i++;
  }
  return out;
}

// \ 줄 잇기를 셸처럼 푼다(앞에 홀수 개 \ 가 붙은 줄바꿈만. \\⏎ 는 글자 \ 뒤 줄바꿈). 백틱 잇기는 여기서 하지 않는다
function joinBash(s) {
  return s.replace(/(?<!\\)((?:\\\\)*)\\\r?\n/g, '$1 ');
}

// 예외 판정용으로 heredoc 본문만 지운다. 여는 줄의 << 뒤 나머지는 명령 인자라 남긴다(통째로 지우면 git push … <<EOF main 의 main · --force 가 안 보임)
function dropHeredocBodies(s) {
  return s.replace(/<<-?\s*(['"]?)([\w.-]+)\1([^\n]*)[\s\S]*?\n[\t ]*\2[\t ]*(?=\n|$)/g, (m0, q, tag, rest) => ' ' + rest);
}

// 셸 낱말: 빈칸으로 끊되 따옴표 안 빈칸은 잇는다(따옴표는 남김)
function words(s) {
  return [...String(s).matchAll(/(?:[^\s'"]+|'[^']*'|"(?:[^"\\]|\\.)*")+/g)].map((m) => m[0]);
}

// 같은 명령의 git config 가 push 가 가는 곳을 바꿀 수 있는지. 시험 저장소 준비(git config user.email · user.name)처럼 보내는 곳과 무관한 키만 통과,
//   그 밖의 키 · --file · 따옴표로 가린 키는 바꿀 수 있는 것으로 본다. 옵션 갈래는 서로 같은 글을 먹지 않게 둔다(-C -x 를 두 갈래가 다 먹으면 되추적이 곱으로 늘어 훅 시간을 넘김)
function gitCfgRisky(t) {
  for (const m of t.matchAll(/\bgit(?:\s+-C\s+\S+|\s+(?!-C\s)(?:--|-(?!-))[\w-]+(?:=\S+)?)*\s+config\b([^;&|\n]*)/gi)) {
    if (!/^\s+(?:--(?:local|global)\s+)?(?:user\.(?:name|email)|commit\.gpgsign|tag\.gpgsign|init\.defaultbranch|core\.(?:quotepath|autocrlf|filemode|ignorecase|pager|editor)|color\.[\w.-]+|advice\.[\w.-]+|i18n\.[\w.-]+|pull\.rebase)(?:\s|$)/i.test(m[1])) return true;
  }
  return false;
}

// 사용자가 그 탭에 없나: 대화 기록 끝 4MB 에서 사람이 친 마지막 말을 찾는다. 못 읽으면 false(예전처럼 창을 띄움)
async function userAway(input) {
  try {
    const p = input?.transcript_path;
    if (!p) return false;
    const { statSync, openSync, readSync, closeSync } = await import('node:fs');
    const size = statSync(p).size, n = Math.min(size, 4_000_000);
    const fd = openSync(p, 'r'); const buf = Buffer.alloc(n); readSync(fd, buf, 0, n, size - n); closeSync(fd);
    const now = Date.now(), RECENT = 10 * 60e3, ORDER = 6 * 3600e3;
    const NOT_HUMAN = /^\s*(?:<(?:cross-session-message|task-notification|system-reminder|local-command|bash-|user-memory)|\[(?:지휘자|당번|알림판|슬랙 지휘 봇|[^\]]{1,30} 메인)|\/loop\b|<<autonomous|Caveat:)/;
    const ORDERED = /푸시|push|머지|merge|배포|deploy|릴리스|release|운영 ?반영|올려|띄워|띄우|베타/i;
    const lines = buf.toString('utf8').split('\n');
    for (let i = lines.length - 1; i >= 0; i--) {
      const ln = lines[i];
      if (!ln.includes('"user"') && !ln.includes('"queue-operation"')) continue;
      let d; try { d = JSON.parse(ln); } catch { continue; }
      let text = null;
      if (d.type === 'queue-operation') {  // 일하는 중에 사용자가 보낸 말(턴 중간에 들어감)
        if (d.operation === 'enqueue' && typeof d.content === 'string') text = d.content;
      } else if (d.type === 'user' && !d.isMeta && !d.isSidechain && !d.isCompactSummary) {
        const c = d.message?.content;
        text = typeof c === 'string' ? c : (Array.isArray(c) && !c.some((x) => x?.type === 'tool_result')) ? (c.filter((x) => x?.type === 'text').map((x) => x.text).join('\n') || null) : null;  // 이미지가 붙은 말도 글 조각으로
      }
      // 12-01 붙여 넣은 글은 사람이 친 말이 아님(slack-conductor DESIGN 21장): 다른 세션 · 봇 줄을 통째 감싼 말은 사람 말로 안 치고,
      //   push · 배포 낱말은 감싼 글 밖에서만 찾는다(아래 ORDERED). 붙여 넣기만 한 말도 10분 안 말로는 침(사람이 그 탭에 있음).
      const own = text ? humanWords(text) : null;
      if (own && !own.words.trim() && NOT_HUMAN.test(own.head)) continue;
      if (!text || NOT_HUMAN.test(text) || /<command-name>\/(?:loop|schedule)\b/.test(text)) continue;  // 사람이 친 슬래시 명령은 사람 말, 예약 반복만 뺀다
      const age = now - Date.parse(d.timestamp);
      if (!(age >= 0)) continue;
      if (age > ORDER) return true;
      if (age < RECENT || ORDERED.test(own.words)) return false;  //: 시킨 말은 붙여 넣은 글 밖에서만
    }
    return true; // 끝 4MB 안에 사람 말이 없으면 오래 비운 것
  } catch { return false; }
}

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

// heredoc 여는 줄 끝이 줄 잇기(홀수 개 \)면 본문이 어디서 시작하는지 셸과 다르게 읽을 수 있어 예외를 쓰지 않는다(묻는 쪽)
// 여는 줄이 따옴표 · 명령 치환($( · 백틱 · <( · >( · 괄호)을 연 채 끝나도 같다. bash · zsh 모두 그 아래
//   「본문」 줄을 명령으로 돌려, 본문 속 git push --force origin main 이 기능 브랜치 push 예외로 창 없이 지나가던 것.
//   작업 끝 검토: 글자 수 세기는 따옴표 속 ) · 주석 · <( · 홑따옴표 속 백틱에 속고, 본문 줄 · 따옴표 안의 << 를 여는 줄로 봐 헛막음 →
//   셸처럼 처음부터 따옴표 · 치환 · 주석 상태를 따라 읽고, 진짜 << 자리의 상태와 그 줄 끝 상태가 다르면 이어짐으로 본다.
//   본문은 태그 줄까지 건너뛴다("$(cat <<'EOF' 처럼 태그 앞에서 연 것은 그대로라 흔한 PR 꼴은 안 걸림). 못 읽으면 이어짐(묻는 쪽)
function heredocContinued(s) {
  if (s.split('\n').some((l) => /(?:^|[^<])<<-?\s*(['"]?)[\w.-]+\1/.test(l) && /(?:^|[^\\])(?:\\\\)*\\\r?$/.test(l))) return true;
  try { return hdOpenLeft(s); } catch { return true; }
}
// 열린 것 쌓기: ' · $' · " · ` · ( ($( · <( · >( · 괄호) · a($(( 산술) · { (${) · [ ($[)
// 12-01 보안검토 e95fd52 에서 옮김: ① 백틱 안에서 연 heredoc 은 zsh · bash 모두 본문 속 백틱에서 치환을 닫아
//   그 뒤를 명령으로 돌린다(echo `cat <<'EOF'⏎a ` ; git push … ; echo `⏎EOF⏎`) → 본문에 백틱이 있으면 이어짐.
//   ② bash 3.2(맥 /bin/bash · sh)는 $( · <( · >( 안 heredoc 본문의 짝 없는 ) 에서 치환을 닫는다(zsh 는 안 닫음, 맥 zsh · /bin/bash 로 확인) →
//   셸이 zsh 가 아니면 본문을 bash 3.2 처럼 괄호 · 따옴표 · 주석으로 세어, 본문에서 닫히고 그 뒤가 명령 자리면 이어짐.
//   (bash 4 · 5 는 본문을 제대로 읽을 수 있어 짝 없는 ) 가 든 본문은 헛막음일 수 있음: 묻는 쪽이라 둠)
//   겹따옴표 안 "$(cat <<'EOF' 는 닫힌 뒤에도 따옴표 안이라, 본문의 " 로 따옴표를 벗어나 명령 자리가 생길 때만(흔한 PR 꼴의 1) 같은 줄은 안 걸림)
// 셸: Claude Code(2.1.333 실행 파일에서 확인)처럼 고른다. CLAUDE_CODE_SHELL → SHELL 중 경로에 bash · zsh 가 들고 실행되는 첫 것,
//   없으면(/bin/sh 등) 우선 셸(SHELL 끝 이름이 bash 면 bash, 아니면 zsh)을 PATH → 네 폴더 × [우선, 다른 것] → 다른 것을 PATH 에서.
//   고른 것이 zsh 일 때만 ② 를 끈다(못 찾으면 bash 로 침)
//   키트: 윈도우는 늘 bash(Git Bash)인데 ② 는 끈다. bash 5.2 는 $( 안 heredoc 본문을 제대로 읽어 짝 없는 ) 에서 닫거나 줄 끝 \ 로 끝 줄을 만들지 않음
//   (12-01 bash 5.2.37 로 확인: 커밋 글 a) 줄 · PR 본문 1) 뒤 백틱 · $( 안 E\⏎OF 모두 안 돎). 켜면 흔한 PR 꼴에 헛막음만 생김
const RUN_SHELL = (() => {
  if (process.platform === 'win32') return 'bash';   // 키트: 윈도우 Claude Code 의 Bash 도구는 Git Bash(bash 5)뿐, PATH 나누기(;) · .exe 도 달라 아래 찾기를 쓰지 않음
  const exe = (f) => { try { fsAccessSync(f, fsConstants.X_OK); return true; } catch { return false; } };
  const hit = [process.env.CLAUDE_CODE_SHELL, process.env.SHELL].find((x) => x && /bash|zsh/.test(x) && exe(x));
  if (hit) return hit;
  const pref = /(?:^|\/)bash$/.test(process.env.SHELL || '') ? 'bash' : 'zsh', other = pref === 'bash' ? 'zsh' : 'bash';
  const onPath = (b) => (process.env.PATH || '').split(':').some((d) => d && exe(d + '/' + b));
  if (onPath(pref)) return pref;
  for (const d of ['/bin', '/usr/bin', '/usr/local/bin', '/opt/homebrew/bin']) for (const b of [pref, other]) if (exe(d + '/' + b)) return b;
  return onPath(other) ? other : 'bash';
})();
const NOT_ZSH = !/zsh[^/]*$/.test(RUN_SHELL);
const BASH32 = NOT_ZSH && process.platform !== 'win32';   // 키트: ② · $( 안 줄 끝 \ 잇기는 bash 3.2 맥만
// bash 3.2 의 $( 짝 맞추기 흉내: 본문에서 치환이 닫히고 그 뒤가 명령 자리면 참. 흉내 못 하는 꼴(겹따옴표 속 치환 · 따옴표 든 ${…})도 참
// 겹따옴표 안 ${ 는 } 까지 건너뛰되 안에 따옴표 · 백틱 · \ · $( 가 있으면 참(bash 3.2 는 그 안 따옴표를 따로 읽음, 2바퀴 검토)
const dqBraceUnsafe = (b, i) => { const e = b.indexOf('}', i + 2); return e < 0 || /['"`\\]|\$\(/.test(b.slice(i + 2, e)) ? -1 : e; };
function bash32Closes(body, depth, inDq) {
  let q = '';
  for (let i = 0; i < body.length; i++) {
    const c = body[i];
    if (q === "$'") { if (c === '\\') i++; else if (c === "'") q = ''; continue; }
    if (q === "'") { if (c === "'") q = ''; continue; }
    if (c === '\\') { i++; continue; }
    if (q === '"') {
      if (c === '"') q = '';
      else if (c === '`' || (c === '$' && body[i + 1] === '(')) return true;   // 검토: bash 는 안쪽부터 따로 읽음(흉내 안 함)
      else if (c === '$' && body[i + 1] === '{') { const e = dqBraceUnsafe(body, i); if (e < 0) return true; i = e; }
      continue;
    }
    if (q === '`') { if (c === '`') q = ''; continue; }
    if (c === '$' && body[i + 1] === "'") { q = "$'"; i++; continue; }   // 검토: $'\'' 의 \' 는 이스케이프
    if (c === "'" || c === '"' || c === '`') { q = c; continue; }
    if (c === '#' && !inDq && (i === 0 || /[ \t\n]/.test(body[i - 1]))) {   // 검토: 맨 $( 는 빈칸 · 줄바꿈 뒤 # 만 주석으로 줄 끝까지(2바퀴: ;# · (# 는 글자, 겹따옴표 속 $( 는 아님)
      const e = body.indexOf('\n', i); if (e < 0) break; i = e; continue;
    }
    if (c === '(') depth++;
    else if (c === ')' && depth-- === 0) {
      if (!inDq) return true;   // 따옴표 밖 $( · <( · >( 면 닫힌 뒤가 곧 명령 자리
      let m = 'dq';   // 겹따옴표 안이면: 따옴표 안의 $( · `(${…} 속도 같음), 벗어난 뒤의 ; & | ` $( <( >( 줄바꿈에서 명령이 돎(bash 3.2 로 확인)
      for (let j = i + 1; j < body.length; j++) {
        const d = body[j];
        if (d === '\\' && m !== 'sq') { j++; continue; }
        if (m === 'sq') { if (d === "'") m = ''; continue; }
        if (m === 'dq') {
          if (d === '"') m = '';
          else if (d === '`' || (d === '$' && body[j + 1] === '(')) return true;   // ${HOME} 같은 것은 안 돎(bash 3.2 로 확인)
          else if (d === '$' && body[j + 1] === '{') { const e = dqBraceUnsafe(body, j); if (e < 0) return true; j = e; }
          continue;
        }
        if (d === '#' || (d === '$' && body[j + 1] === "'")) return true;   // 2바퀴 검토: 따옴표 밖 # 주석 · $'…' 는 흉내 않고 묻는 쪽
        if (d === '"') m = 'dq'; else if (d === "'") m = 'sq';
        else if (/[;&|\n`]/.test(d) || ((d === '$' || d === '<' || d === '>') && body[j + 1] === '(')) return true;
      }
      return m !== 'dq';   // 본문 끝 줄바꿈이 따옴표 밖이면 다음 줄부터 명령
    }
  }
  return q !== '';   // 본문 끝까지 따옴표가 안 닫히면 셸마다 끝 줄이 달라짐 → 이어짐
}
function hdOpenLeft(s) {
  const st = [], ids = [], cs = new Set(), n = s.length;   // ids: 연 자리마다 번호(태그 앞 $( 를 닫고 새로 연 것을 같은 모양으로 보지 않게), cs: $( 로 연 번호
  let pend = [], uid = 0;
  const push = (k) => { st.push(k); ids.push(++uid); }, pop = () => { st.pop(); ids.pop(); }, pushCs = () => { push('('); cs.add(uid); };
  for (let i = 0; i < n; i++) {
    const c = s[i], t = st[st.length - 1];
    if (c === '\n') {
      if (!pend.length) continue;
      if (pend.some((h) => h.snap.length !== ids.length || h.snap.some((x, k) => x !== ids[k]))) return true;
      let j = i + 1;
      for (const h of pend) {
        const b0 = j, inBt = h.kinds.includes('`');
        let k = h.snap.length - 1; while (k >= 0 && !cs.has(h.snap[k])) k--;   // ②: 가장 안쪽 $( · <( · >(
        const joinCs = BASH32 && k >= 0;
        for (;;) {
          if (j >= n) return j > b0;   // 끝 줄 없이 본문이 끝까지 감: 셸마다 다르게 끝남 → 이어짐(본문이 비면 아님)
          const e = s.indexOf('\n', j), line = s.slice(j, e < 0 ? n : e);
          j = e < 0 ? n : e + 1;
          const ln = line.replace(/^[\t ]+|[\t \r]+$/g, '');
          // 끝 줄: 셸은 태그와 꼭 같은 줄(<<- 면 앞 탭만 뺌)만 끝으로 봄. 빈칸을 다듬어야 같은 줄은 훅만 일찍 끝내
          //   남은 본문의 따옴표가 뒤 명령 따옴표와 짝지어 push 를 가림(키트 수정 11 검토, zsh · bash 로 확인) → 이어짐
          if (ln === h.tag) { if ((h.dash ? line.replace(/^\t+/, '') : line) !== h.tag) return true; break; }
          if (ln.startsWith(h.tag + ')')) return true;   // 검토: bash 는 $( 안 heredoc 을 EOF) 줄에서 끝냄(blankHeredocs 는 뒤 EOF 까지 지움)
          // 줄 끝 \: 셸이 줄을 잇는 자리면 E\⏎OF 가 끝 줄이 되거나 끝 줄이 사라져 셸과 훅의 끝이 어긋남(키트 수정 11 검토, 실제 셸로 확인).
          //   백틱 안(bash · zsh 가 백틱 글의 \⏎ 를 지움, \\ 도 \ 로 바꿔 짝수도), 따옴표 없는 태그(두 셸 모두), bash 3.2 의 $( · <( · >( 안
          if (inBt ? /\\\r?$/.test(line) : (!h.q || joinCs) && /(?:^|[^\\])(?:\\\\)*\\\r?$/.test(line)) return true;
        }
        const e = s.lastIndexOf('\n', j - 2), body = s.slice(b0, e < b0 ? b0 : e);
        if (inBt && body.includes('`')) return true;   // ①: 본문 속 백틱에서 바깥 백틱 치환이 닫힘(백틱 없는 본문은 위 끝 줄 판정과 함께 셸이 제대로 읽음)
        // bash 3.2 는 $( · <( · >( 글을 읽으며 본문 속 $'…' 를 미리 풀어 \n · \x0a 가 실제 줄바꿈 · 끝 줄이 됨
        //   (키트 수정 11 검토 2바퀴. zsh · bash 5.2 · 백틱 안은 풀지 않음, 실제 셸로 확인) → 이어짐
        if (joinCs && body.includes("$'")) return true;
        if (joinCs) {
          const depth = h.kinds.slice(k + 1).filter((x) => x === '(').length, inDq = h.kinds[k - 1] === '"';
          if (bash32Closes(body, depth, inDq)) return true;
        }
      }
      pend = [];
      i = j - 1;
      continue;
    }
    if (t === "'") { if (c === "'") pop(); continue; }
    if (t === "$'") { if (c === '\\') i++; else if (c === "'") pop(); continue; }
    if (c === '\\') { i++; continue; }
    if (t === '"') {
      if (c === '"') pop();
      else if (c === '`') push('`');
      else if (c === '$' && s[i + 1] === '(') { if (s[i + 2] === '(') { push('a'); i += 2; } else { pushCs(); i++; } }
      else if (c === '$' && s[i + 1] === '{') { push('{'); i++; }
      else if (c === '$' && s[i + 1] === '[') { push('['); i++; }
      continue;
    }
    if (t === '`' && c === '`') { pop(); continue; }
    if (t === '{' && c === '}') { pop(); continue; }
    if (t === '{' && c === "'" && st[st.length - 2] === '"') return true;   // 검토: "${x:-'}" 의 ' 를 zsh 는 글자로, bash 3.2 는 따옴표로 읽음
    if (t === '[' && c === ']') { pop(); continue; }
    if (c === '$' && s[i + 1] === "'") { push("$'"); i++; continue; }
    if (c === "'" || c === '"' || c === '`') { push(c); continue; }
    if (c === '$' && s[i + 1] === '(') { if (s[i + 2] === '(') { push('a'); i += 2; } else { pushCs(); i++; } continue; }
    if (c === '$' && s[i + 1] === '{') { push('{'); i++; continue; }
    if (c === '$' && s[i + 1] === '[') { push('['); i++; continue; }   // 검토: $[ … ] 옛 산술(안의 $( ) 는 돎)
    if ((c === '<' || c === '>') && s[i + 1] === '(') { pushCs(); i++; continue; }   // 검토: bash 3.2 는 <( · >( 도 $( 처럼 짝을 맞춤
    if (c === '(' && s[i + 1] === '(' && t !== 'a') { push('a'); i++; continue; }   // 검토: (( n = 1 << 2 )) 산술 명령
    if (c === '(') { push('('); continue; }
    if (c === ')') {
      if (t === '(') pop();
      else if (t === 'a' && s[i + 1] === ')') { pop(); i++; }
      else if (t === 'a') return true;   // 검토: $((echo hi) ) 처럼 짝 없는 ) 는 셸이 명령 치환으로 다시 읽음
      continue;
    }
    if (st.includes('a') || st.includes('[')) continue;   // 산술 안(괄호 겹 포함)의 << 는 밀기
    if (st.includes('(') && /^case\s/.test(s.slice(i, i + 5)) && (i === 0 || /[\s;&|(]/.test(s[i - 1]))) return true;   // 검토: $( 안 case 패턴의 ) 는 닫는 괄호가 아님
    if (c === '#' && (i === 0 || /[\s;&|()]/.test(s[i - 1]))) { const e = s.indexOf('\n', i); i = (e < 0 ? n : e) - 1; continue; }
    if (c === '<' && s[i + 1] === '<') {
      if (s[i + 2] === '<') { i += 2; continue; }   // <<< 는 here-string
      let j = i + 2; const dash = s[j] === '-'; if (dash) j++;
      while (s[j] === ' ' || s[j] === '\t') j++;
      // 백틱 안이면 태그는 닫는 백틱 앞까지(`cat <<EOF` 의 태그는 EOF). 그 밖의 백틱은 태그 글자로 둬 아래에서 이어짐으로 봄
      let k = j; while (k < n && !/[\s;&|<>()]/.test(s[k]) && !(t === '`' && s[k] === '`')) k++;
      const raw = s.slice(j, k);
      // E"OF" · \EOF · 'A B' 처럼 다른 읽기(blankHeredocs 등)와 태그가 어긋날 꼴은 이어짐으로(검토: <<E"OF" 를 E 로 읽어 뒤 push 를 본문으로 지움)
      if (!/^(?:[\w.-]+|'[\w.-]+'|"[\w.-]+")$/.test(raw)) return true;
      // 백틱 안에서 연 heredoc 은 본문 속 백틱이 바깥을 닫음(bash 3.2 · zsh 는 백틱 글을 heredoc 을 모른 채 다음 백틱까지 읽음): 위 ① 에서 봄
      pend.push({ tag: raw.replace(/['"]/g, ''), snap: ids.slice(), kinds: st.slice(), q: raw !== raw.replace(/['"]/g, ''), dash });
      i = k - 1;
    }
  }
  return false;
}
