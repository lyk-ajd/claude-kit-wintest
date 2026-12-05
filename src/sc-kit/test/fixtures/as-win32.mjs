// 시험 전용: 맥 · 리눅스에서 훅을 윈도우로 여기게 한다(node --import 로만 씀, 봇 · 훅 코드에는 이 길이 없음).
//   윈도우에서는 원래 win32 라 아무것도 바꾸지 않음
if (process.platform !== 'win32') Object.defineProperty(process, 'platform', { value: 'win32' });
