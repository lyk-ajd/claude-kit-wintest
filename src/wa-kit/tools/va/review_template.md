# 검토 · 설명 틀 (문서 DS 부품으로)

> `tools/doc-ds/templates.py` 를 `gen.py` 가 MD 로 낸 것. 손으로 고치지 않는다.

## 언제
안을 검토한 결과, 바뀌는 것 설명, 어떻게 동작하는지 설명, 코드 · 기획 리뷰처럼 "이것을 어떻게 볼 것인가" 를 전하는 문서.

## 순서
1. 문서 머리: '검토 · 설명' 표시 · 제목 · 대상 / 기준일 / 판정 칩 · 요청(한 줄 전체)
2. 핵심 결론: 요약 상자, 3줄 이내. 판정과 조건
3. 한눈에: 지금 → 바꾼 뒤 두 상자(흐름). 설명 문서는 단계 흐름으로
4. 검토 항목: 번호 카드 하나에 항목 하나(현황 · 문제 · 제안 칸, 결론 상자), 상태 칩
5. 정할 것: 결정 목록. 줄마다 정할 것 + 근거 · 정할 사람
6. 다음 단계: 표(할 일 · 담당 · 기한)
7. 자세한 설명: 펼치기 막대 안에 용어 · 참고
8. 꼬리말: 기준일 · 만든 방법 한 줄

## 지키는 것
- 판정을 먼저 쓴다(그대로 진행 · 고쳐서 진행 · 보류).
- 검토 항목 칩 낱말은 문제 없음(is-done) · 확인 필요(is-check) · 리스크(is-risk) · 보류(is-hold) 네 가지.
- 설명 문서는 순서가 중요한 것만 흐름(vd-flow)으로, 나머지는 개조식 목록.
- 부품은 문서 DS 의 `vd-*` 와 그 안의 도움 클래스(`k` · `v` · `n` · `sub` · `what` · `why` · `nowrap` · `muted` · `is-*` 등)만 쓴다. 자체 부품(`vr-*` 같은 새 접두사)을 만들지 않는다.
- CSS 만 넣고 끝내지 않는다. 위 순서의 머리 · 요약 상자 · 섹션 부품으로 짜야 DS 를 쓴 것이다.
- 제목은 명사형 25자 안팎, 날짜는 메타로. `page.py --title`, `h1.vd-title`, 게시 제목을 같게.
- 개조식, 결론 먼저. 긴 줄표 · 엔 대시 금지(바깥 출처 제목에 있어도 쉼표 · 물결로 바꾼다. 검사기가 막는다).

## 예시 마크업 (가짜 내용, `<main class="vd-doc">` 부분)
`scripts/page.py --type review` 로 감싸면 완성 페이지가 된다.

```html
<main class="vd-doc">
<div class="vd-eyebrow"><b>검토 · 설명</b><span>예시</span></div>
<header class="vd-head"><h1 class="vd-title">상담 신청 화면 개편안 검토</h1>
<dl class="vd-meta"><div><dt>대상</dt><dd>상담 신청 화면 개편안</dd></div><div><dt>기준일</dt><dd>2026-11-07 (토)</dd></div><div><dt>판정</dt><dd><span class="vd-chip is-check">확인 필요</span></dd></div><div class="wide"><dt>요청</dt><dd>개편안을 이번 달에 내도 되는지 검토</dd></div></dl></header>
<section class="vd-section"><h2 class="vd-section-title">핵심 결론</h2><div class="vd-summary"><ul class="vd-list"><li>개편 방향은 맞음, 이번 달 진행 가능</li><li>전화번호 인증 위치만 고쳐서 진행</li><li>시험 기간 2주 뒤 이탈률로 다시 판단</li></ul></div></section>
<section class="vd-section"><h2 class="vd-section-title">한눈에</h2><div class="vd-flow"><section class="vd-box"><h2 class="vd-section-title">지금</h2><ul class="vd-list"><li>신청 화면 한 장에 입력 칸 9개</li><li>전화번호 확인을 맨 끝에</li></ul></section><span class="arrow" aria-hidden="true">→</span><section class="vd-box"><h2 class="vd-section-title">바꾼 뒤</h2><ul class="vd-list"><li>한 화면에 한 질문, 칸 4개</li><li>전화번호 확인을 맨 앞에</li></ul></section></div></section>
<section class="vd-section"><h2 class="vd-section-title">검토 항목<span class="n">2</span></h2><div class="vd-agenda"><div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">1</span>입력 칸 줄이기 <span class="vd-chip is-done">문제 없음</span></h3><div class="vd-rows"><div class="k">현황</div><div class="v"><ul class="vd-list"><li>칸 9개 중 5개는 상담 뒤에 받아도 되는 정보</li></ul></div><div class="k">제안</div><div class="v"><ul class="vd-list"><li>5개는 상담 중 확인으로 옮김</li></ul></div></div><div class="vd-callout"><span class="k">결론</span><p>그대로 진행</p></div></div><div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">2</span>전화번호 확인 위치 <span class="vd-chip is-risk">리스크</span></h3><div class="vd-rows"><div class="k">현황</div><div class="v"><ul class="vd-list"><li>맨 앞에서 인증하면 시작부터 이탈할 수 있음</li></ul></div><div class="k">문제</div><div class="v"><ul class="vd-list"><li>인증 실패 시 되돌아갈 길이 없음</li></ul></div><div class="k">제안</div><div class="v"><ul class="vd-list"><li>인증은 마지막 단계로 두고 번호만 먼저 받기</li></ul></div></div><div class="vd-callout"><span class="k">결론</span><p>바꾼 뒤 안에서 이 부분만 고쳐서 진행</p></div></div></div></section>
<section class="vd-section"><h2 class="vd-section-title">정할 것<span class="n">1</span></h2><ul class="vd-decisions"><li><span class="what">인증을 마지막 단계로 둘지</span><span class="why">근거: 시작 이탈 위험 · 정할 사람: 기획 담당</span></li></ul></section>
<section class="vd-section"><h2 class="vd-section-title">다음 단계<span class="n">2</span></h2><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>할 일</th><th>담당</th><th>기한</th></tr></thead><tbody><tr><td>인증 위치 고친 시안</td><td class="nowrap" data-label="담당">기획 담당</td><td class="nowrap" data-label="기한">2026-11-10</td></tr><tr><td>2주 시험 뒤 이탈률 비교</td><td class="nowrap" data-label="담당"><span class="muted">미정</span></td><td class="nowrap" data-label="기한"><span class="muted">미정</span></td></tr></tbody></table></div></section>
<details class="vd-details"><summary><span class="t">자세한 설명<span class="hint">용어 2</span></span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary><div class="vd-details-body"><ul class="vd-list"><li>이탈률: 화면에 들어온 사람 중 신청을 끝내지 않은 비율</li><li>한 화면 한 질문: 칸 하나씩 차례로 묻는 방식</li></ul></div></details><div class="vd-foot">예시 검토 문서입니다. 내용은 틀 모양을 보여 주려는 가짜예요.</div>
</main>
```
