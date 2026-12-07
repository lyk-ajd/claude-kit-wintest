# 회의록 틀 (작성자 기본값: 양식 B 결론 먼저(한 장 브리프) + 문서 DS 4판)

> `tools/doc-ds/gen.py` 가 `tools/va/minutes.py` 로 만든다. 손으로 고치지 않는다.
> 업무 비서의 회의록은 Mac 이 이 틀로 이미 그려 둔다(연결 도구 `minutes_html`, 공유용 파일 `va share`). 그것이 있으면 고치지 말고 그대로 쓴다.
> 아래는 틀을 손으로 따라 만들 때(완성본이 없을 때)의 기준이다. 쪽 바깥은 문서 DS 안내의 "페이지 틀".

## 순서 (양식 B)
1. 문서 머리: 로고(있으면) · '회의록 · 양식 B' · 제목 · 일시 / 길이 / 성격 · 참석 이름 칩(역할은 '역할 보기' 펼치기) · 목적
2. 결론: 요약 상자, 3줄 이내
3. 정한 것: 결정 목록, 줄마다 근거 · 누가
4. 할 일: 표(할 일 · 담당 · 기한), 내 할 일('나') 먼저 · 왼쪽 강조 막대, 빈 값은 흐린 '미정', 섹션 제목에 '내 할 일 k'
5. 확인할 것: 표(구분 칩 · 내용 · 누가 → 누구에게)
6. 안건별 결론: 안건 이름 + 상태 칩 + 결론 한 줄
7. 배경과 안건 상세: 펼치기 막대 안에 배경 목록과 번호 안건 카드(현황 · 문제 · 논점 · 방향 칸, 결론 상자)
8. 꼬리말: 받아쓰기로 자동 정리했다는 한 줄

## 지키는 것
- 회의록에 있는 내용만 쓴다. 지어내거나 줄이거나 덧붙이지 않는다.
- 녹음 시각(분:초) · 화자 라벨(A · B) · 긴 줄표는 쓰지 않는다. 이름을 모르면 역할로.
- 상태 칩 낱말은 결정 · 보류 · 확인 필요 · 미결 · 리스크 다섯 가지.

## 예시 마크업 (가짜 회의, `<main class="vd-doc">` 부분)
```html
<main class="vd-doc"><div class="vd-eyebrow"><b>회의록&nbsp;· 양식 B</b><span>결론 먼저(한 장 브리프)</span></div><header class="vd-head"><h1 class="vd-title">예시: 접수 화면 개편 범위 정리</h1><dl class="vd-meta"><div><dt>일시</dt><dd>2026-11-06 (금) 15:00</dd></div><div><dt>길이</dt><dd>20분</dd></div><div><dt>성격</dt><dd>의사결정</dd></div><div class="wide"><dt>참석</dt><dd><div class="vd-people"><span class="vd-person" title="방향 결정">나</span><span class="vd-person" title="안 보고">기획 담당</span><span class="vd-person">개발 담당</span></div><details class="vd-roles"><summary><span class="closed">역할 보기</span><span class="opened">역할 접기</span></summary><ul class="vd-list"><li><b>나</b> 방향 결정</li><li><b>기획 담당</b> 안 보고</li></ul></details></dd></div><div class="wide"><dt>목적</dt><dd>이번 단계 개발 범위와 담당 확정</dd></div></dl></header>
<section class="vd-section"><h2 class="vd-section-title">결론</h2><div class="vd-summary"><ul class="vd-list"><li>이번 단계는 접수 화면 입력칸 정리까지</li><li>자동 추천은 다음 단계로 미룸</li><li>데이터 이관 담당 미정(확인 필요)</li></ul></div></section>
<section class="vd-section"><h2 class="vd-section-title">정한 것<span class="n">1</span></h2><ul class="vd-decisions"><li><span class="what">이번 단계 범위는 입력칸 정리까지</span><span class="why">근거: 일정 2주 안에 끝낼 수 있는 범위&nbsp;· 나 결정</span></li></ul></section>
<section class="vd-section"><h2 class="vd-section-title">할 일<span class="n">2</span><span class="sub">내 할 일 1</span></h2><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>할 일</th><th>담당</th><th>기한</th></tr></thead><tbody><tr class="is-mine"><td>개발 일정 회신 받기</td><td class="nowrap owner" data-label="담당">나</td><td class="nowrap" data-label="기한"><span class="muted">미정</span></td></tr><tr><td>입력칸 정리안 확정해 공유하기<span class="sub">완료 기준: 정리안 공유 완료</span></td><td class="nowrap owner" data-label="담당">기획 담당</td><td class="nowrap" data-label="기한">2026-11-10</td></tr></tbody></table></div></section>
<section class="vd-section"><h2 class="vd-section-title">확인할 것<span class="n">2</span></h2><div class="vd-table-wrap"><table class="vd-table"><thead><tr><th>구분</th><th>내용</th><th>누가 → 누구에게</th></tr></thead><tbody><tr><td class="nowrap"><span class="vd-chip is-check">확인 필요</span></td><td>데이터 이관 담당 미정</td><td class="nowrap">나 → 개발 담당</td></tr><tr><td class="nowrap"><span class="vd-chip is-risk">리스크</span></td><td>2주 일정이 빠듯함</td><td class="nowrap">개발 담당</td></tr></tbody></table></div></section>
<section class="vd-section"><h2 class="vd-section-title">안건별 결론<span class="n">2</span></h2><ul class="vd-list"><li><b>이번 단계 범위</b> <span class="vd-chip is-done">결정</span><br>입력칸 정리까지만 이번 단계로</li><li><b>자동 추천</b> <span class="vd-chip is-hold">보류</span><br>다음 단계에서 다시 논의</li></ul></section>
<details class="vd-details"><summary><span class="t">배경과 안건 상세<span class="hint">배경 1&nbsp;· 안건 2</span></span><span class="vd-toggle"><span class="closed">펼치기</span><span class="opened">접기</span></span></summary><div class="vd-details-body"><div><h3 class="vd-sub-title">배경</h3><ul class="vd-list"><li>접수팀 요청으로 시작</li></ul></div><div><h3 class="vd-sub-title">안건 상세</h3><div class="vd-agenda"><div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">1</span>이번 단계 범위 <span class="vd-chip is-done">결정</span></h3><div class="vd-rows"><div class="k">현황</div><div class="v"><ul class="vd-list"><li>입력칸이 많아 접수가 느림</li></ul></div><div class="k">문제</div><div class="v"><ul class="vd-list"><li>같은 값을 두 번 입력</li></ul></div><div class="k">방향</div><div class="v"><ul class="vd-list"><li>중복 입력칸 없애기</li></ul></div></div><div class="vd-callout"><span class="k">결론</span><p>입력칸 정리까지만 이번 단계로</p></div></div><div class="vd-item is-card"><h3 class="vd-item-title"><span class="vd-num">2</span>자동 추천 <span class="vd-chip is-hold">보류</span></h3><div class="vd-rows"><div class="k">논점</div><div class="v"><ul class="vd-list"><li>정확도 검증 필요</li></ul></div></div><div class="vd-callout"><span class="k">결론</span><p>다음 단계에서 다시 논의</p></div></div></div></div></div></details>
<div class="vd-foot">녹음 받아쓰기로 자동 정리한 회의록입니다. 이름&#8288;·숫자는 받아쓰기라 틀릴 수 있어요.</div></main>
```
