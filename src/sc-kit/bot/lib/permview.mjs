// 허용 창 · 질문 카드와 모달 꼴(DESIGN.md 11장). 카드 값만 받아 슬랙 블록을 만드는 순수 함수들.
// 카드 글은 전역 알림 양식을 따른다:
//   첫 줄 멘션 + 굵은 한 문장(무엇을 해도 되는지) → 상황 → 마감 시각 작은 글 → 입력 전문 → 버튼(굵은 칸 이름 없이)
import { maskSecrets } from './text.mjs';
import { ASK, HIDDEN } from './perm.mjs';
import { wantOf } from './voice.mjs';

const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const cut = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + '…' : String(s));
const section = (text) => ({ type: 'section', text: { type: 'mrkdwn', text } });
const context = (text) => ({ type: 'context', elements: [{ type: 'mrkdwn', text }] });
const plain = (text, n = 75) => ({ type: 'plain_text', text: cut(text, n) });

const TOOL_NAME = {
  Bash: '명령 실행', Edit: '파일 고치기', MultiEdit: '파일 고치기', Write: '파일 쓰기', NotebookEdit: '노트북 고치기', Read: '파일 읽기',
  WebFetch: '웹 페이지 가져오기', WebSearch: '웹 검색', Glob: '파일 찾기', Grep: '글 찾기', Task: '하위 에이전트', Agent: '하위 에이전트', Skill: '스킬', AskUserQuestion: '고르기 질문',
};
export const toolName = (t) => TOOL_NAME[t] || (String(t).startsWith('mcp__') ? `외부 도구(${String(t).split('__').slice(1).join(' · ')})` : String(t));
export const kindOf = (tool) => (tool === ASK ? '질문' : '허용 창');

// 입력 전문을 칸마다 글로(요약 없음). 글자 칸은 그대로, 나머지는 JSON. 자주 보는 칸을 앞에
const ORDER = ['command', 'file_path', 'path', 'url', 'pattern', 'old_string', 'new_string', 'content', 'edits', 'prompt', 'query', 'description'];
export function inputText(input) {
  const keys = Object.keys(input || {}).sort((a, b) => ((ORDER.indexOf(a) + 1) || 99) - ((ORDER.indexOf(b) + 1) || 99));
  return keys.map((k) => { const v = input[k]; return `[${k}]\n${typeof v === 'string' ? v : JSON.stringify(v, null, 2)}`; }).join('\n\n');
}

// 코드 블록 조각: 슬랙이 꾸밈을 넣지 않게 ``` 안에, & < > 는 바꿔 멘션 · 링크가 살아나지 않게. 한 칸 3000자 안
export const CHUNK = 2900;
export const MAX_CHUNKS = 10;
const fenceOf = (s) => '```' + esc(s) + '```';
// 바꾼 뒤 길이를 한 글자씩 더해 간다(긴 입력에서 칸마다 다시 바꾸지 않게, 셋째 검토). max 칸을 채우면 거기서 멈춤
const escLen = (ch) => (ch === '&' ? 5 : ch === '<' || ch === '>' ? 4 : ch.length);
export function chunksOf(text, max = Infinity) {
  const out = [];
  let cur = '';
  let len = 6;
  for (const ch of String(text)) {
    const l = escLen(ch);
    if (len + l > CHUNK) {
      out.push(cur);
      if (out.length >= max) return out;
      cur = '';
      len = 6;
    }
    cur += ch;
    len += l;
  }
  if (cur || !out.length) out.push(cur);
  return out;
}
// 카드에 실을 입력 꼴: { chunks, masked, fenced, full, why }. why 가 있으면 「허용」을 뺀다(보인 것과 실제가 같다고 할 수 없음):
//   가린 자리에 기호 · 빈칸이 든 것(가림 속에 명령이 숨을 수 있음, 첫 검토. 글자 · 숫자만인 토큰 · 이메일 가림은 허용 가능),
//   ``` (셸 · 코드를 돌리는 도구에서는 명령 치환이라 ''' 로 바꿔 보이면 뜻이 달라짐. 파일 쓰기 · 고치기의 ``` 는 글 속 코드 블록이라 막지 않음, 셋째 검토 · 둘째 바퀴)
//   이름이 비밀값인 칸(password · token 등, 이름 · 번호 칸은 뺌)은 값을 통째로 가리고, 값에 기호 · 빈칸이 들었으면 허용을 막음
//   비밀값(토큰 · 키 · 이름 붙은 비밀번호 · 비밀값 칸)이 걸리면 입력 내용을 아예 싣지 않고 「허용」도 뺌(보안검토 r2: 가림이 빗나가도 슬랙에 안 가게).
//   이메일 · 휴대폰 번호 같은 개인정보 가림은 그 자리만 가린 꼴로 보임
const SECRET_KEY = /(?:^|[_-])(?:pass|pwd)$|passw(?:or)?d|secret|token|api[_-]?key|private[_-]?key|credential/i;
const NOT_SECRET_KEY = /(?:id|ids|name|names|arn|path|file|count|ttl|type)$/i;
const FILE_TOOLS = new Set(['Write', 'Edit', 'MultiEdit', 'NotebookEdit']);
const PLAIN_VALUE = /^[0-9A-Za-z_.+@-]*$/;
const SECRET_TAG = /«가림:(?:비밀값|열쇠|승인 열쇠)/;
const STRIPPED = '(비밀값으로 보이는 글자가 있어 내용을 뺐어요)';
export function viewOf(input, tool = '') {
  const secretField = (k, v) => SECRET_KEY.test(k) && !NOT_SECRET_KEY.test(k) && typeof v === 'string' && v;
  const shownInput = Object.fromEntries(Object.entries(input || {}).map(([k, v]) => [k, secretField(k, v) ? '«가림:비밀값 칸»' : v]));
  const hidden = Object.keys(shownInput).filter((k) => shownInput[k] !== input[k]);
  const hiddenField = hidden.length;
  const fieldUnsafe = hidden.some((k) => !PLAIN_VALUE.test(input[k]));
  const raw = inputText(input);
  const fenced = raw.includes('```');
  const text0 = inputText(shownInput);
  const m = maskSecrets(fenced ? text0.replace(/```/g, "'''") : text0);
  const all = chunksOf(m.text, MAX_CHUNKS + 1);
  if (hiddenField || SECRET_TAG.test(m.text)) return { chunks: [], masked: m.n + hiddenField, fenced: false, full: true, why: '비밀값으로 보이는 글자가 든', stripped: true, text: STRIPPED };
  const why = m.unsafe || fieldUnsafe ? '가린 자리에 기호 · 빈칸이 든' : fenced && !FILE_TOOLS.has(tool) ? '``` 가 들어 있는' : HIDDEN.test(raw) ? '보이지 않는 글자가 들어 있는' : '';
  return { chunks: all.slice(0, MAX_CHUNKS), masked: m.n + hiddenField, fenced, full: all.length <= MAX_CHUNKS, why, text: m.text };
}
// 질문 창의 보이는 글자(질문 · 머리 · 선택지 · 설명)도 비밀값 · 개인정보는 가림. 답과 서명은 원래 선택지 이름으로(첫 검토)
export const shown = (s) => maskSecrets(String(s ?? '')).text;
// 선택지 이름에 가린 곳이 있으면 무엇을 고르는지 알 수 없어(가린 뒤 똑같아 보일 수 있음) 고르기 버튼 · 답 고르기 창을 뺌(둘째 바퀴)
export const askMasked = (qs) => (qs || []).some((q) => q.options.some((o) => shown(o.label) !== o.label));

// 카드. c = { id, tool, label, tabTitle, cwd, until(「15:20」), view, questions, fileNote, decided }
// 명령 앞부분 한 줄(가린 꼴에서, 60자). 줄 안 코드 칸이 깨지지 않게 ` 는 ' 로
export function cmdHead(chunk) {
  const l = String(chunk || '').split('\n').map((x) => x.trim()).find((x) => x && !/^\[[\w ]+\]$/.test(x)) || ''; // 「[command]」 같은 칸 이름 줄은 건너뜀
  const t = l.replace(/`/g, "'");
  return esc(t.length > 60 ? `${t.slice(0, 59)}…` : t); // 자른 뒤 바꿈(&amp; 가운데서 잘리지 않게)
}
export function permBlocks(c, { owner = '', closed = '', mention = true } = {}) {
  const who = `「${esc(c.tabTitle || '이름 모를')}」 세션`;
  // 지휘자 탭 답과 같은 꼴: 첫 줄은 멘션 + 굵은 한 문장,
  //   「*종류* · 스레드 이름」 · 「답하는 법」 · 「자세한 내용」 같은 굵은 칸 이름 없이. 스레드 이름은 뿌리 글에 있음
  const m = mention && owner ? `<@${owner}> ` : '';
  const b = [];
  if (c.tool === ASK) {
    b.push(section(`${m}*${who}이 고르기 질문을 했어요.*\n고른 답이 그 세션에 바로 가요.`));
    for (const q of c.questions || []) {
      const opts = q.options.map((o, i) => `${i + 1}. *${esc(shown(o.label))}*${o.description ? `: ${esc(cut(shown(o.description), 300))}` : ''}`).join('\n');
      b.push(section(cut(`${q.header ? `\`${esc(cut(shown(q.header), 30))}\` ` : ''}*${esc(shown(q.question))}*${q.multiSelect ? '  _여럿 고르기_' : ''}\n${opts}`, 2990)));
    }
  } else {
    // 읽는 사람에 맞춘 꼴(DESIGN 13): 무엇을 해도 되는지 쉬운 말 한 줄 → 세션이 적은 설명(그 세션의 말임을 밝힘) → 마감 시각 작은 글 → 줄 긋고 실제 입력 전부
    //   첫 줄은 「「탭」 탭이 명령을 실행하려고 해요: `앞부분`」, 그 아래 「결정 답이 아님」(허용 카드를 결정 글의 답으로 알고 누름)
    const aim = c.aim ? `\n${c.tool === 'Bash' ? '세션이 적은 설명' : '대상'}: ${esc(c.aim)}` : '';
    const tab = `「${esc(c.tabTitle || '이름 모를')}」 탭`;
    const head = c.tool === 'Bash' ? cmdHead(c.view?.chunks?.[0]) : '';
    // 여러 줄 명령이면 첫 줄만 보이니 「외 n줄」을 붙임(첫 줄이 명령 전부처럼 보이지 않게, 작업 끝 검토)
    const more = head ? Math.max(0, String(c.input?.command || '').split('\n').filter((l) => l.trim()).length - 1) : 0;
    b.push(section(`${m}*${tab}이 ${esc(wantOf(c.tool))}${head ? `:* \`${head}\`${more ? ` _외 ${more}줄_` : ''}` : '.*'}${aim}\n_지휘자가 물은 결정의 답이 아니에요._\n_이 ${c.tool === 'Bash' ? '명령' : '일'} 한 번을 해도 되는지만 정해요._`)); // 한 줄 한 문장
  }
  const canAllow = c.tool === ASK || (!c.view.why && (c.view.full || c.fileOk));
  const noPick = c.tool === ASK && askMasked(c.questions);
  const when = c.auto
    ? `이 창은 Claude Code 가 2분 뒤 저절로 거절해요. ${c.until} 쯤까지 답해 주세요.`
    : `${c.until} 까지 답이 없으면 이 카드는 닫히고, 그 뒤에는 Orca 창에서만 정할 수 있어요.`;
  if (!closed) {
    // 단추가 다 있으면 마감 시각만 작은 글 한 줄, 단추를 뺐으면 왜 뺐는지 한 줄을 앞에(머리말 없이)
    const how = c.tool === ASK
      ? noPick
        ? '선택지에 비밀값 · 개인정보로 보이는 글자가 있어 가렸어요. 무엇을 고르는지 알 수 없어 고르기 단추는 뺐어요. 「직접 쓰기」로 답하거나 「답 안 함」을 눌러 주세요.'
        : ''
      : canAllow
        ? ''
        : c.view.stripped
          ? '입력에 비밀값으로 보이는 글자가 있어 내용을 슬랙에 싣지 않았고 「허용」 단추도 뺐어요. 「거절」하거나 Orca 에서 보고 정해 주세요.'
          : `${c.view.why ? `${c.view.why} 입력이라 보이는 것과 실제가 같다고 할 수 없어서` : '내용을 다 보여 드릴 수 없어서'} 「허용」 단추는 뺐어요. 「거절」하거나 Orca 에서 정해 주세요.`;
    b.push(context(`${how ? `${how} ` : ''}${when} Orca 에서 먼저 정하면 이 카드는 닫혀요.`));
  }
  if (c.tool !== ASK) {
    const dir = String(c.cwd || '').split(process.platform === 'win32' ? /[\\/]/ : '/').filter(Boolean).pop() || '';
    b.push({ type: 'divider' }, context(`${c.view.stripped ? '실제로 할 내용은 싣지 않았어요' : '아래가 실제로 할 내용 전부예요'}${dir ? `(「${esc(dir)}」 폴더에서)` : ''}.`));
    for (const ch of c.view.chunks) b.push(section(fenceOf(ch)));
    const notes = [];
    if (c.view.stripped) notes.push('비밀값으로 보이는 글자가 있어 내용은 싣지 않았어요(Orca 창에서 보세요).');
    else if (c.view.masked) notes.push(`비밀값 · 개인정보로 보이는 ${c.view.masked}곳은 «가림»으로 가려서 보여요(실제 입력에는 그대로 있어요).`);
    if (c.view.fenced) notes.push("입력 속 ``` 는 칸이 깨지지 않게 ''' 로 보여요.");
    if (!c.view.full) notes.push(c.fileNote || '길어서 앞부분만 보여요.');
    if (notes.length) b.push(context(notes.join(' ')));
  }
  if (closed) {
    b.push(context(closed));
    return b;
  }
  const els = [];
  if (c.tool === ASK) {
    const qs = c.questions || [];
    if (noPick) { /* 고르기 없음 */ } else if (qs.length === 1 && !qs[0].multiSelect) qs[0].options.forEach((o, i) => els.push({ type: 'button', action_id: `sc_perm_pick_${i}`, text: plain(`${i + 1}. ${shown(o.label)}`), value: `${c.id}:${i}` }));
    else els.push({ type: 'button', action_id: 'sc_perm_answer', style: 'primary', text: plain('답 고르기'), value: c.id });
    els.push({ type: 'button', action_id: 'sc_perm_write', text: plain('직접 쓰기'), value: c.id });
    els.push({ type: 'button', action_id: 'sc_perm_deny', text: plain('답 안 함'), value: c.id });
  } else {
    if (canAllow) els.push({ type: 'button', action_id: 'sc_perm_allow', style: 'primary', text: plain('허용'), value: c.id, confirm: { title: plain('허용할까요?'), text: plain(`「${c.tabTitle || '세션'}」이 위 내용을 그대로 해요. 이번 한 번만 허용해요.`, 300), confirm: plain('허용'), deny: plain('그만두기') } });
    els.push({ type: 'button', action_id: 'sc_perm_deny', style: 'danger', text: plain('거절'), value: c.id });
  }
  b.push({ type: 'actions', elements: els });
  return b;
}

// 모달: 거절 까닭 · 답 고르기 · 직접 쓰기. private_metadata 에 카드 번호
export function denyModal(c) {
  const ask = c.tool === ASK;
  return {
    type: 'modal', callback_id: 'sc_perm_deny', private_metadata: c.id,
    title: plain(ask ? '답 안 함' : '거절', 24), submit: plain(ask ? '답 안 함' : '거절', 24), close: plain('그만두기', 24),
    blocks: [
      section(`*${esc(cut(c.label, 200))}*`),
      { type: 'input', block_id: 'why', optional: true, label: plain('까닭(세션에 한 줄로 전해요, 없어도 돼요)'), element: { type: 'plain_text_input', action_id: 'v', max_length: 200 } },
    ],
  };
}
export function answerModal(c) {
  const blocks = [section(`*${esc(cut(c.label, 200))}*`)];
  c.questions.forEach((q, qi) => {
    const options = q.options.map((o, oi) => ({ text: plain(`${oi + 1}. ${shown(o.label)}`), value: String(oi), ...(o.description ? { description: plain(shown(o.description)) } : {}) }));
    blocks.push({ type: 'input', block_id: `q${qi}`, label: plain(shown(q.question), 2000), element: q.multiSelect ? { type: 'checkboxes', action_id: 'v', options } : { type: 'radio_buttons', action_id: 'v', options } });
  });
  return { type: 'modal', callback_id: 'sc_perm_answer', private_metadata: c.id, title: plain('답 고르기', 24), submit: plain('보내기', 24), close: plain('그만두기', 24), blocks };
}
export function writeModal(c) {
  const blocks = [section(`*${esc(cut(c.label, 200))}*`)];
  c.questions.forEach((q, qi) => blocks.push({ type: 'input', block_id: `q${qi}`, label: plain(shown(q.question), 2000), element: { type: 'plain_text_input', action_id: 'v', max_length: 500 } }));
  return { type: 'modal', callback_id: 'sc_perm_write', private_metadata: c.id, title: plain('직접 쓰기', 24), submit: plain('보내기', 24), close: plain('그만두기', 24), blocks };
}
// 모달에서 받은 값 → answers(질문 문장 → 답). 꼴이 어긋나면 null
export function answersFrom(c, callback, values) {
  const out = {};
  for (const [qi, q] of c.questions.entries()) {
    const v = values?.[`q${qi}`]?.v;
    if (!v) return null;
    if (callback === 'sc_perm_write') {
      const t = String(v.value || '').replace(/[\x00-\x1f\x7f]/g, ' ').trim();
      if (!t || t.length > 500) return null;
      out[q.question] = t;
    } else if (q.multiSelect) {
      const picks = (v.selected_options || []).map((o) => q.options[Number(o.value)]?.label);
      if (!picks.length || picks.some((x) => typeof x !== 'string')) return null;
      out[q.question] = picks.join(', ');
    } else {
      const l = q.options[Number(v.selected_option?.value)]?.label;
      if (typeof l !== 'string') return null;
      out[q.question] = l;
    }
  }
  return out;
}
