// 시험용 가짜 claude: 화면에 답과 빈 입력 칸을 그리고 기다린다. --vt 면 VT 출력 모드를 켠다(진짜 claude 와 같음).
// --sid <번호> 면 진짜처럼 ~/.claude/sessions/<pid>.json 을 적는다(--busy 면 일하는 중).
// --draft 는 입력 칸에 쓰다 만 글, --dialog 는 선택 창, --child 는 뒤에서 도는 셸을 하나 띄운다.
using System; using System.Diagnostics; using System.IO; using System.Runtime.InteropServices; using System.Threading;
class Stub {
  [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int n);
  [DllImport("kernel32.dll")] static extern bool GetConsoleMode(IntPtr h, out uint m);
  [DllImport("kernel32.dll")] static extern bool SetConsoleMode(IntPtr h, uint m);
  static void Main(string[] a) {
    string all = " " + string.Join(" ", a) + " ";
    Console.OutputEncoding = new System.Text.UTF8Encoding(false);
    if (all.Contains(" --vt ")) { IntPtr h = GetStdHandle(-11); uint m; if (GetConsoleMode(h, out m)) SetConsoleMode(h, m | 4); }
    int i = Array.IndexOf(a, "--sid");
    if (i >= 0) {
      string d = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".claude", "sessions");
      Directory.CreateDirectory(d);
      int pid = Process.GetCurrentProcess().Id;
      long ms = (long)(DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalMilliseconds;
      File.WriteAllText(Path.Combine(d, pid + ".json"), "{\"pid\":" + pid + ",\"sessionId\":\"" + a[i + 1] + "\",\"startedAt\":" + ms
        + ",\"status\":\"" + (all.Contains(" --busy ") ? "busy" : "idle") + "\"}");
    }
    if (all.Contains(" --child ")) Process.Start(new ProcessStartInfo("powershell.exe", "-NoProfile -Command Start-Sleep -Seconds 900") { UseShellExecute = false, CreateNoWindow = true });
    Console.WriteLine("  stub answer done");
    Console.WriteLine(new string('\u2500', 40));
    if (all.Contains(" --dialog ")) {
      Console.WriteLine(" This session belongs to another account (old@example.com).");
      Console.WriteLine(" > 1. Exit Claude Code");
      Console.WriteLine("   2. Copy to new@example.com and continue");
      Console.WriteLine(" Enter to confirm");
    } else {
      Console.WriteLine(all.Contains(" --draft ") ? "> half written text" : "> ");
      Console.WriteLine(new string('\u2500', 40));
      Console.WriteLine("  ? for shortcuts");
    }
    Thread.Sleep(900 * 1000);
  }
}
