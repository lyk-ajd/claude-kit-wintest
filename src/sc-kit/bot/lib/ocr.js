// 이미지 속 글자 읽기(맥 내장 Vision, 이 맥 안에서만 읽고 네트워크를 쓰지 않음). osascript -l JavaScript ocr.js <그림 파일>
//   결과 이미지에 손님 개인정보 · 비밀값이 보이면 올리지 않으려고 쓴다(bot/lib/image.mjs). 읽지 못하면 오류로 끝난다(그러면 이미지를 올리지 않음).
//   Vision 은 큰 그림을 줄여 읽어서, 세로 3000px 긴 캡처의 14pt 글자를 놓쳤다(시험에서). 그래서 그림 전체 한 번 + 조각마다 한 번 읽는다.
//   조각: 가로 2400px(넓으면 반씩 겹침, 전화번호 한 줄이 두 조각에 잘려도 한쪽에 통째로 들어가게) · 세로 1000px(200px 겹침).
ObjC.import('Vision');
ObjC.import('AppKit');
function run(argv) {
  const path = argv[0];
  const rep = $.NSBitmapImageRep.imageRepWithContentsOfFile(path);
  if (!rep || rep.isNil()) throw new Error('그림을 열지 못함');
  const W = Number(rep.pixelsWide), H = Number(rep.pixelsHigh);
  if (!(W > 0 && H > 0)) throw new Error('그림 크기를 모름');
  const tiles = [[0, 0, 1, 1]];
  const tw = Math.min(W, 2400), sx = W > tw ? tw / 2 : tw;
  const th = Math.min(H, 1000), sy = H > th ? th - 200 : th;
  if (W > 1200 || H > 1000) {
    for (let y = 0; ; y += sy) {
      const h = Math.min(th, H - y);
      for (let x = 0; ; x += sx) {
        const w = Math.min(tw, W - x);
        tiles.push([x / W, 1 - (y + h) / H, w / W, h / H]); // Vision 좌표는 0~1, 아래가 0
        if (x + w >= W) break;
      }
      if (y + h >= H) break;
    }
  }
  if (tiles.length > 150) throw new Error('그림이 너무 커서 다 읽지 못함');
  const handler = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(path), $({}));
  const reqs = tiles.map(([x, y, w, h]) => {
    const r = $.VNRecognizeTextRequest.alloc.init;
    r.recognitionLevel = 0; // 정확하게
    r.usesLanguageCorrection = false; // 숫자를 말로 고치지 않게
    r.recognitionLanguages = $(['ko-KR', 'en-US']);
    r.regionOfInterest = $.NSMakeRect(x, y, w, h);
    return r;
  });
  const err = Ref();
  if (!handler.performRequestsError($(reqs), err)) throw new Error('글자 읽기 실패');
  const out = [];
  for (const r of reqs) {
    const rs = r.results;
    for (let i = 0; i < rs.count; i++) {
      const c = rs.objectAtIndex(i).topCandidates(1);
      if (c.count) out.push(c.objectAtIndex(0).string.js);
    }
  }
  return out.join('\n');
}
