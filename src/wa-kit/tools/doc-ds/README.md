# 보이스 아카이브 문서 DS

회의록 공유 파일 · 문서형 아티팩트의 디자인 시스템. 원본은 `gen.py` 하나다.

- 출처: 작성자가 쓰던 디자인 시스템의 토큰(색 · radius · 타이포)과 Pretendard. 문서용 어두운 화면 값 · 상태 칩 색 · 문서 부품(`vd-*`)은 이 DS 가 더했다.
- `python3 tools/doc-ds/gen.py <폴더> tools/va/doc_ds.css [<doc-ds 스킬 폴더>]`: 디자인 시스템 파일(`<폴더>/project/…`, 부품 미리 보기 `components/*/preview.html`)과 정리 작업이 쓰는 `tools/va/doc_ds.css` · `doc_ds_guide.md` · `minutes_template.md` · `report_template.md` · `review_template.md` 를 함께 만든다. 스킬 폴더를 주면 그 `references/` 에도 사본을 둔다.
- 회의록 HTML(`tools/va/minutes.py` `to_html`)은 `doc_ds.css` + Pretendard 로 그린다. 글꼴은 처음 한 번 jsDelivr(`pretendard@1.3.9` npm 배포본)에서 받아 `state/fonts/` 에 두고 파일 안에 넣는다. 못 받으면 시스템 글꼴.
- 로고(선택): `tools/va/logo.svg` 에 자기 SVG 를 두면 회의록 HTML 머리와 부품 카드에 들어간다. 없으면 뺀다(키트 기본).

## 모양을 바꿀 때
회의록 공유 HTML 의 작성자 기본값은 양식 B(결론 먼저) + 문서 DS 4판이다.
- 4판 구성: 로고 자리, 섹션 제목 16px 과 항목 수, 내 할 일 먼저와 흐린 미정, 참석 이름 칩, 펼치기 막대, 번호 안건 카드와 결론 상자.
- 회의록 화면만 고치지 말고 DS 도 같이 고친다. 회의록 HTML 모양을 손볼 때는 아래를 한 번에 한다.
  - `tools/va/minutes.py` 마크업
  - `tools/doc-ds/gen.py` BUNDLE_CSS(생성하면 `tools/va/doc_ds.css`)
  - 부품 카드와 README
- 화면 확인은 세 가지로 한다: 넓은 화면, 폰 390px, 어두운 화면(`data-theme="dark"`).
- 그다음 `zsh run.sh regress`(회의록 틀 MD 가 최신인지도 본다) → 설치 → `va share <기록 id>` 로 다시 만들어 브라우저에서 연다.
- 이 맥에 doc-ds 스킬이 따로 깔려 있으면 그 스킬은 자기 `references/` 가 원본이다. 이 생성기로 덮어쓰지 말고, 바꾸고 싶으면 두 곳을 같이 고친다.
