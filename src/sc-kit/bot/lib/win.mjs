// 윈도우 갈래 도움(DESIGN 22장). 맥에서는 부르지 않음
import { win32 } from 'node:path';

// Windows PowerShell 5.1 을 절대 경로로(PATH 의 다른 powershell.exe 를 집지 않게). 글자 읽기(Windows.Media.Ocr)는 5.1 에서만 됨
export function winPowerShell(env = process.env) {
  const root = env.SystemRoot || env.SYSTEMROOT || env.windir || 'C:\\Windows';
  return win32.join(root, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
}
