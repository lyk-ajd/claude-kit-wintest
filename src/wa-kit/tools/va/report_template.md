# 보고서 · 분석 틀 (문서 DS 부품으로)

> `tools/doc-ds/templates.py` 를 `gen.py` 가 MD 로 낸 것. 손으로 고치지 않는다.

## 언제
조사 · 분석 · 현황 보고 · 리서치 결과처럼 "무엇을 알아냈고 그래서 어떻게 하나" 를 전하는 문서.

## 순서
1. 문서 머리: '보고서 · 분석' 표시(뒤 span 은 짧은 분류, 예: 리서치 · 현황 · 사업성) · 제목 · 작성일 / 범위 / 근거 수(예: 근거 233 · 출처 73) · 목적(한 줄 전체)
2. 핵심 결론: 요약 상자, 3줄 이내. 결론과 그래서 할 일
3. 판단과 근거: 결정 목록. 줄마다 판단(굵게) + 근거 · 믿을 만한 정도
4. 주제별 분석: 번호 카드 하나에 주제 하나(현황 · 근거 · 해석 칸, 결론 상자), 상태 칩
5. 숫자 비교: 표(있을 때만). 차트 부품은 아직 없다. 그림이 꼭 필요하면 만들지 말고 사용자에게 부품을 제안
6. 리스크 · 확인 필요: 표(내용 · 구분 칩). 확인 방법은 따로 열을 두지 않고 내용 칸 아래 span.sub 줄("확인: …")로 쓴다(긴 글이 두 칸에 나뉘면 폭을 늘려도 깨져 보인다)
7. 다음 행동: 표(할 일 · 담당 · 기한), 빈 값은 흐린 미정
8. 근거 장부 · 조사 방법 · 출처: 문서 맨 끝 펼치기 막대 안에(여러 개 가능). 긴 근거 장부는 펼치기 안 표(내용 · 출처 · 믿을 만한 정도, 번호 없이), 출처는 목록
9. 꼬리말: 누가 · 어떻게 만들었는지, 기준일 한 줄

## 지키는 것
- 결론이 맨 위다. 조사한 순서대로 늘어놓지 않는다.
- 숫자 · 고유명사에는 근거를 붙이고, 확실하지 않으면 "(확인 필요)".
- 본문에는 근거 번호(C1 · S2 같은 것)를 쓰지 않는다. 출처가 필요하면 짧은 출처 이름(예: "11-23 서치콘솔")을 쓰고, 근거 장부는 맨 끝 펼치기 안에. 링크 · 새 클래스는 쓰지 않는다(읽는 사람은 번호가 무엇인지 모르고 찾아보지도 않는다).
- 상태 칩 낱말은 결정 · 보류 · 확인 필요 · 미결 · 리스크 다섯 가지. 사업성 같은 판정은 요약 상자에 글로 쓴다.
- 원문 인용은 따옴표로 그대로 둬도 된다(개조식 예외).
- 부품은 문서 DS 의 `vd-*` 와 그 안의 도움 클래스(`k` · `v` · `n` · `sub` · `what` · `why` · `nowrap` · `muted` · `is-*` 등)만 쓴다. 자체 부품(`vr-*` 같은 새 접두사)을 만들지 않는다.
- CSS 만 넣고 끝내지 않는다. 위 순서의 머리 · 요약 상자 · 섹션 부품으로 짜야 DS 를 쓴 것이다.
- 제목은 명사형 25자 안팎, 날짜는 메타로. `page.py --title`, `h1.vd-title`, 게시 제목을 같게.
- 개조식, 결론 먼저. 긴 줄표 · 엔 대시 금지(바깥 출처 제목에 있어도 쉼표 · 물결로 바꾼다. 검사기가 막는다).

## 예시 마크업 (가짜 내용, `<main class="vd-doc">` 부분)
`scripts/page.py --type report` 로 감싸면 완성 페이지가 된다.

```html
<main class="vd-doc">
<div class="vd-eyebrow"><b>보고서 · 분석</b><span>예시</span></div>
<header class="vd-head"><h1 class="vd-title">상담 신청 감소 원인 분석</h1>
<dl class="vd-meta"><div><dt>작성일</dt><dd>2026-11-07 (토)</dd></div><div><dt>범위</dt><dd>최근 6개월 상담 신청</dd></div><div><dt>근거</dt><dd>내부 지표 3 · 기사 4</dd></div><div class="wide"><dt>목적</dt><dd>상담 신청 감소 원인과 우선 손볼 곳 정리</dd></div></dl></header>
<section class="vd-section"><h2 class="vd-section-title">핵심 결론</h2><div class="vd-summary"><ul class="vd-list"><li>상담 신청 감소는 유입이 아니라 신청 화면 이탈 탓</li><li>9월 신청 화면 개편 시점과 겹침(확인 필요)</li><li>먼저 입력 칸 줄이기, 가격 대응은 보류</li></ul></div></section>
<section class="vd-section"><h2 class="vd-section-title">판단과 근거<span class="n">2</span></h2><ul class="vd-decisions"><li><span class="what">감소 원인은 신청 화면 이탈</span><span class="why">근거: 퍼널 지표, 방문 수는 비슷 · 믿을 만한 정도 높음</span></li><li><span class="what">경쟁사 가격 인하는 주원인 아님</span><span class="why">근거: 감소 시작이 인하보다 한 달 앞섬 · 믿을 만한 정도 중간</span></li></ul></section>
<section class="vd-section"><h2 class="vd-section-title">주제별 분석<span class="n">2</span></h2><div class="vd-agenda"><div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">1</span>유입은 그대로, 신청 화면에서 이탈 <span class="vd-chip is-check">확인 필요</span></h3><div class="vd-rows"><div class="k">현황</div><div class="v"><ul class="vd-list"><li>방문 수는 6개월 동안 비슷</li><li>신청 화면 이탈이 9월부터 늘어남</li></ul></div><div class="k">근거</div><div class="v"><ul class="vd-list"><li>신청 화면 이탈률 38% → 51%(10월 퍼널 지표)</li><li>같은 기간 광고비 변화 없음</li></ul></div><div class="k">해석</div><div class="v"><ul class="vd-list"><li>9월 신청 화면 개편 뒤 입력 칸이 늘어난 것과 시점이 맞음</li></ul></div></div><div class="vd-callout"><span class="k">결론</span><p>원인 후보 1순위는 신청 화면 개편, 칸 수 비교로 확인 필요</p></div></div><div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">2</span>경쟁사 가격 인하 영향은 작음 <span class="vd-chip is-done">결정</span></h3><div class="vd-rows"><div class="k">현황</div><div class="v"><ul class="vd-list"><li>경쟁사 두 곳이 10월에 가격 인하</li></ul></div><div class="k">근거</div><div class="v"><ul class="vd-list"><li>인하 전후 우리 신청 수 차이 없음(10월 1주 대 4주)</li></ul></div><div class="k">해석</div><div class="v"><ul class="vd-list"><li>감소는 9월에 먼저 시작돼 가격 인하보다 앞섬</li></ul></div></div><div class="vd-callout"><span class="k">결론</span><p>가격 대응보다 신청 화면을 먼저 손본다</p></div></div></div></section>
<section class="vd-section"><h2 class="vd-section-title">숫자 비교</h2><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>구분</th><th>8월</th><th>10월</th></tr></thead><tbody><tr><td>방문 수</td><td class="nowrap" data-label="8월">10.2만</td><td class="nowrap" data-label="10월">10.0만</td></tr><tr><td>신청 화면 이탈률</td><td class="nowrap" data-label="8월">38%</td><td class="nowrap" data-label="10월">51%</td></tr></tbody></table></div></section>
<section class="vd-section"><h2 class="vd-section-title">리스크 · 확인 필요<span class="n">2</span></h2><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>내용</th><th>구분</th></tr></thead><tbody><tr><td>개편 전후 입력 칸 수가 정말 늘었는지<span class="sub">확인: 개편 전후 화면 기록을 나란히 놓고 칸 수 세기</span></td><td class="nowrap" data-label="구분"><span class="vd-chip is-check">확인 필요</span></td></tr><tr><td>모바일만의 문제일 가능성<span class="sub">확인: 기기별 이탈률을 8월과 10월로 나눠 보기</span></td><td class="nowrap" data-label="구분"><span class="vd-chip is-risk">리스크</span></td></tr></tbody></table></div></section>
<section class="vd-section"><h2 class="vd-section-title">다음 행동<span class="n">2</span></h2><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>할 일</th><th>담당</th><th>기한</th></tr></thead><tbody><tr><td>신청 화면 입력 칸 수 개편 전후 비교</td><td class="nowrap" data-label="담당">기획 담당</td><td class="nowrap" data-label="기한">2026-11-12</td></tr><tr><td>칸 줄인 시안으로 작은 시험</td><td class="nowrap" data-label="담당"><span class="muted">미정</span></td><td class="nowrap" data-label="기한"><span class="muted">미정</span></td></tr></tbody></table></div></section>
<details class="vd-details"><summary><span class="t">근거 장부<span class="hint">근거 3</span></span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary><div class="vd-details-body"><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>내용</th><th>출처</th><th>믿을 만한 정도</th></tr></thead><tbody><tr><td>방문 수 8월 10.2만, 10월 10.0만</td><td class="nowrap" data-label="출처">내부 퍼널 지표</td><td class="nowrap" data-label="믿을 만한 정도">높음</td></tr><tr><td>신청 화면 이탈률 38% → 51%</td><td class="nowrap" data-label="출처">내부 퍼널 지표</td><td class="nowrap" data-label="믿을 만한 정도">높음</td></tr><tr><td>경쟁사 두 곳 10월 가격 인하</td><td class="nowrap" data-label="출처">각 사 가격 공지</td><td class="nowrap" data-label="믿을 만한 정도">중간</td></tr></tbody></table></div></div></details><details class="vd-details"><summary><span class="t">조사 방법 · 출처<span class="hint">지표 3 · 기사 4</span></span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary><div class="vd-details-body"><ul class="vd-list"><li>내부 퍼널 지표: 2026-05 ~ 2026-10</li><li>경쟁사 가격: 각 사 공지 4건</li></ul></div></details><div class="vd-foot">예시 보고서입니다. 숫자는 틀 모양을 보여 주려는 가짜 값이에요.</div>
</main>
```
