import Foundation

/// Orca 에서 지금 고른 Claude 계정 (11-09).
/// 공용 도구 ~/.claude/tools/claude-home --json (60초 캐시)을 claude 를 부를 때마다 묻는다. 앱이 켜질 때 한 번만 정하지 않는다.
/// 처리 작업(tools/va/llm.py account · claude_env)과 같은 규칙.
struct ClaudeAccount: Equatable {
    let home: String
    let isDefault: Bool
    let email: String?
    let org: String?

    private static var userHome: String { FileManager.default.homeDirectoryForCurrentUser.path }
    static var tool: String { userHome + "/.claude/tools/claude-home" }

    /// 도구가 없거나 실패하면 nil(예전처럼 물려받은 환경 그대로, 기본 ~/.claude 계정. 전달 키트에는 이 도구가 없을 수 있다). Orca 를 물으면 몇 초 걸릴 수 있어 메인 스레드에서 부르지 않는다.
    static func current() -> ClaudeAccount? {
        guard FileManager.default.isExecutableFile(atPath: tool) else { return nil }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: tool)
        p.arguments = ["--json"]
        let out = Pipe()
        p.standardOutput = out; p.standardError = FileHandle.nullDevice; p.standardInput = FileHandle.nullDevice
        do { try p.run() } catch { return nil }
        let killer = DispatchWorkItem { if p.isRunning { p.terminate() } }
        DispatchQueue.global().asyncAfter(deadline: .now() + 20, execute: killer)
        let data = out.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit(); killer.cancel()
        guard p.terminationStatus == 0,
              let o = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let home = o["home"] as? String, !home.isEmpty else { return nil }
        return ClaudeAccount(home: home, isDefault: o["default"] as? Bool ?? false, email: o["email"] as? String, org: o["org"] as? String)
    }

    /// claude 자식 환경. Orca 계정이면 CLAUDE_CONFIG_DIR 를 그 폴더로, 개인(기본)이면 비운다
    /// (~/.claude 를 직접 넣으면 다른 키체인 항목을 찾아 로그인이 풀린 것처럼 된다). USER 가 없으면 "Not logged in"(11-09 시험).
    static func env(_ base: [String: String], _ acc: ClaudeAccount?) -> [String: String] {
        var env = base
        if env["HOME"] == nil { env["HOME"] = userHome }
        if env["USER"] == nil { env["USER"] = NSUserName() }
        if env["LOGNAME"] == nil { env["LOGNAME"] = NSUserName() }
        if let a = acc {
            if a.isDefault || a.home == userHome + "/.claude" { env.removeValue(forKey: "CLAUDE_CONFIG_DIR") }
            else { env["CLAUDE_CONFIG_DIR"] = a.home }
        }
        return env
    }

    /// 화면에 작게: "계정 name@example.com · 조직 이름"
    var label: String {
        "계정 " + (email ?? (isDefault ? "개인 기본" : "Orca 계정")) + (org.map { " · \($0)" } ?? "")
    }
}
