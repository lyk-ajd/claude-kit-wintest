// PDF 글자 층 읽기 · 쪽을 그림으로 그리기. 맥 내장 PDFKit 만 씀.
//   sc say --file(문서 파일 올리기 전 비밀값 · 개인정보 거르기, 지휘자 미룸)에 쓸 준비물이고 아직 부르는 곳은 없음(DESIGN 15-15 남김).
//   osascript -l JavaScript pdf.js text <파일>                    → {"pages":N,"locked":false,"text":"…"}
//   osascript -l JavaScript pdf.js render <파일> <폴더> <최대 쪽>  → {"pages":N,"files":["…/page-1.png", …]}
ObjC.import('PDFKit');
ObjC.import('AppKit');
function run(argv) {
  const mode = argv[0];
  const file = argv[1];
  const doc = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(file));
  if (!doc || doc.isNil()) throw new Error('PDF 를 열 수 없음');
  if (doc.isLocked) return JSON.stringify({ pages: 0, locked: true });
  const n = Number(doc.pageCount);
  if (mode === 'text') {
    const out = [];
    for (let i = 0; i < n; i++) {
      const s = doc.pageAtIndex(i).string;
      out.push(s && !s.isNil() ? s.js : '');
    }
    return JSON.stringify({ pages: n, locked: false, text: out.join('\n') });
  }
  const dir = argv[2];
  const max = Number(argv[3]) || 0;
  const files = [];
  for (let i = 0; i < Math.min(n, max); i++) {
    const page = doc.pageAtIndex(i);
    const box = page.boundsForBox(0); // 미디어 상자
    const scale = 2; // 작은 글자도 읽게
    const img = page.thumbnailOfSizeForBox($.NSMakeSize(box.size.width * scale, box.size.height * scale), 0);
    const rep = $.NSBitmapImageRep.imageRepWithData(img.TIFFRepresentation);
    const png = rep.representationUsingTypeProperties(4, $({})); // PNG
    const out = `${dir}/page-${i + 1}.png`;
    if (!png.writeToFileAtomically(out, true)) throw new Error('쪽 그림을 못 씀');
    files.push(out);
  }
  return JSON.stringify({ pages: n, files });
}
