import Foundation

// ── 기록 (.va/records/<id>.json 을 읽은 것) ─────────────────────
struct Utt: Identifiable {
    let id: Int
    let s: Double
    let e: Double
    let spk: String
    let t: String
    let suspect: Bool
    let low: String          // 검색용 소문자
}

struct SpeakerInfo: Identifiable {
    var id: String { label }
    let label: String
    var name: String
    var confidence: String   // 확정 · 추정 · 미상
    var basis: String
}

struct Fragment: Identifiable {
    let id: String
    let kind: String         // 결정 · 할 일 · 사실 · 아이디어 · 미결 질문
    let text: String
    let ts: String?
    let who: String?         // 결정한 사람 · 담당
    let due: String?
    let mine: Bool
    let todoID: String?
    let requestedBy: String?
}

struct Record: Identifiable {
    let id: String
    let date: String         // "2026-11-04 10:30"
    let source: String       // 메모 · 회의 · 통화
    let title: String
    let kind: String
    let areas: [String]
    let projects: [String]
    let contact: String?
    let duration: Double
    let audio: String        // 저장소 기준 상대 경로
    var speakers: [SpeakerInfo]
    let summary: [String]
    let fragments: [Fragment]
    let utts: [Utt]
    let sensitive: Bool
    let minutes: String?     // 회의록 (1분 넘는 녹음, Opus 가 양식대로 쓴 글)
    let entityIDs: [String]   // 이 기록과 이어진 엔티티 id (프로젝트·사람·조직…)
    let mdPath: String       // records/2026/11/<id>.md
    let blob: String         // 제목·요약·분류·사람 (검색용 소문자)

    func speaker(_ label: String) -> SpeakerInfo? { speakers.first { $0.label == label } }
    func speakerName(_ label: String) -> String {
        guard let s = speaker(label), s.name != "미상", !s.name.isEmpty else { return label }
        return s.name
    }
    var day: String { String(date.prefix(10)) }
    var time: String { String(date.dropFirst(11).prefix(5)) }
    /// 말한 시간이 전체의 2% 넘는 화자 수 (화자 구분이 잘게 쪼갠 짧은 조각은 빼고 센다)
    var mainSpeakerCount: Int {
        var talk: [String: Double] = [:]
        for u in utts { talk[u.spk, default: 0] += max(0, u.e - u.s) }
        let total = max(talk.values.reduce(0, +), 1)
        return max(1, talk.values.filter { $0 / total >= 0.02 }.count)
    }
    var peopleLine: String {
        let names = speakers.map { $0.name }.filter { $0 != "미상" && !$0.isEmpty }
        let n = mainSpeakerCount
        if names.isEmpty { return "\(n)명" }
        let uniq = Array(NSOrderedSet(array: names)) as? [String] ?? names
        return uniq.joined(separator: ", ") + (n > uniq.count ? " 외 \(n - uniq.count)명" : "")
    }
}

// ── 내 할 일 (todo/todo.md 의 한 줄) ───────────────────────────
struct TodoItem: Identifiable, Equatable {
    let id: String           // t-0004, 아직 정리 전 새 줄은 new-<줄번호>
    var text: String
    var done: Bool
    var due: String?
    var project: String?
    var priority: String     // 높음 · 보통 · 낮음
    var type: String?
    var requestedBy: String?
    var evidencePath: String?
    var evidenceTs: String?
    var ownerGuess: Bool
    var autoDone: Bool
    var canceled: Bool
    var doneAt: String?
    var mentions: Int
    let rawLine: String
    let lineIndex: Int
    let section: String
    var isNew: Bool { id.hasPrefix("new-") }
}

/// 할 일의 근거·이력 (todo/.state.json)
struct TodoMeta {
    var created: String?
    var evidence: [(record: String, ts: String?, date: String?)] = []
    var requestedBy: String?
    var type: String?
    var mentions = 1
    var source: String?
}

// ── 엔티티 페이지 · 리포트 ──────────────────────────────────
struct EntityPage: Identifiable, Hashable {
    var id: String { rel }
    let rel: String          // people/김민기 (확장자 없음)
    let folder: String       // people · projects · orgs · topics · systems
    let name: String
    let aliases: [String]
    let mtime: Date
    var typeKo: String {
        ["people": "사람", "projects": "프로젝트", "orgs": "조직", "topics": "주제", "systems": "시스템"][folder] ?? folder
    }
}

struct ReportFile: Identifiable, Hashable {
    var id: String { path }
    let path: String         // 절대 경로
    let title: String
    let date: String
}

/// 업무 흐름 한 장(flows/<이름>.md 의 머리말). 이름 FlowLayout 은 칩 줄바꿈 배치가 이미 써서 FlowPage
struct FlowPage: Identifiable, Hashable {
    var id: String { path }
    let path: String         // 절대 경로
    let fid: String          // T01
    let name: String
    let status: String       // 진행 · 끝남
    let updated: String      // 2026-11-06 17:31
    let state: String        // 지금 상태 (Claude 가 쓴 두세 문장)
    let sensitive: String    // 없음 · 일부 · 전부
    let records: [String]    // 나온 기록 id
    var done: Bool { status == "끝남" }
}

struct PipelineStatus: Equatable {
    var lastCheck: Date?
    var todayDone = 0
    var todayFailed = 0
    var failedTotal = 0
    var processing = false
    var installed = true
}

struct SeekRequest: Equatable {
    let recordID: String
    let t: Double
    let play: Bool
    let nonce = UUID()
}

// ── 읽기 ────────────────────────────────────────────────────
enum Parse {
    static let sourceKo = ["memo": "메모", "meeting": "회의", "call": "통화"]

    static func num(_ v: Any?) -> Double {
        if let d = v as? Double { return d }
        if let i = v as? Int { return Double(i) }
        if let s = v as? String { return Double(s) ?? 0 }
        return 0
    }

    static func record(_ url: URL) -> Record? {
        guard let data = try? Data(contentsOf: url),
              let o = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return nil }
        let id = o["id"] as? String ?? url.deletingPathExtension().lastPathComponent
        func s(_ k: String) -> String { (o[k] as? String) ?? "" }
        func arr(_ k: String) -> [String] { (o[k] as? [Any])?.compactMap { $0 as? String } ?? [] }

        let sp = (o["speakers"] as? [String: Any]) ?? [:]
        let speakers: [SpeakerInfo] = sp.keys.sorted().map { k in
            if let v = sp[k] as? [String: Any] {
                return SpeakerInfo(label: k, name: v["name"] as? String ?? "미상",
                                   confidence: v["confidence"] as? String ?? "미상", basis: v["basis"] as? String ?? "")
            }
            return SpeakerInfo(label: k, name: (sp[k] as? String) ?? "미상", confidence: "미상", basis: "")
        }
        let utts: [Utt] = ((o["utts"] as? [[String: Any]]) ?? []).enumerated().map { i, u in
            let t = u["t"] as? String ?? ""
            return Utt(id: i, s: num(u["s"]), e: num(u["e"]), spk: u["spk"] as? String ?? "?", t: t,
                       suspect: u["suspect"] as? Bool ?? false, low: t.lowercased())
        }
        func name(_ label: String?) -> String? {
            guard let l = label, !l.isEmpty else { return nil }
            if let s = speakers.first(where: { $0.label == l }), s.name != "미상" { return s.name }
            return l
        }
        var frags: [Fragment] = []
        let kinds: [(String, String)] = [("decisions", "결정"), ("actions", "할 일"), ("facts", "사실"),
                                         ("ideas", "아이디어"), ("open_questions", "미결 질문")]
        for (key, ko) in kinds {
            for (i, f) in ((o[key] as? [[String: Any]]) ?? []).enumerated() {
                let who = key == "decisions" ? name(f["by"] as? String) : (f["owner"] as? String).map { o in o.count <= 2 ? (name(o) ?? o) : o }
                let match = f["match"] as? [String: Any]
                frags.append(Fragment(id: f["id"] as? String ?? "\(key)-\(i)", kind: ko, text: Fmt.nodash(f["text"] as? String ?? ""),
                                      ts: f["ts"] as? String, who: who, due: f["due"] as? String,
                                      mine: f["mine"] as? Bool ?? false, todoID: match?["id"] as? String,
                                      requestedBy: f["requested_by"] as? String))
            }
        }
        let src = s("source")
        let y = String(id.prefix(4)), m = String(id.dropFirst(5).prefix(2))
        let summary = arr("summary").map(Fmt.nodash)
        let projects = arr("projects"), areas = arr("areas")
        let minutes = (o["minutes"] as? String).flatMap { $0.isEmpty ? nil : Fmt.nodash($0) }
        let blob = ([s("title"), s("kind"), s("contact"), minutes ?? ""] + summary + projects + areas + speakers.map { $0.name })
            .joined(separator: " ").lowercased()
        return Record(id: id, date: s("date"), source: sourceKo[src] ?? (src.isEmpty ? "메모" : src), title: s("title").isEmpty ? id : s("title"),
                      kind: s("kind"), areas: areas, projects: projects, contact: o["contact"] as? String,
                      duration: num(o["duration"]), audio: s("audio"), speakers: speakers, summary: summary,
                      fragments: frags, utts: utts, sensitive: o["sensitive"] as? Bool ?? false, minutes: minutes,
                      entityIDs: Array(Set(projects + ((o["entities"] as? [[String: Any]]) ?? []).compactMap { $0["id"] as? String }
                                           + speakers.map { $0.name }.filter { $0 != "미상" && $0 != "나" })),
                      mdPath: "records/\(y)/\(m)/\(id).md", blob: blob)
    }

    // todo.md 한 줄: "- [ ] 문구 📅 2026-11-07 ⏫ #개인 (요청: 김민기) [[records/…|근거]] 00:19 (담당 추정) (언급 2번) <!-- t-0004 -->"
    static let lineRe = try! NSRegularExpression(pattern: #"^- \[( |x|X)\] (.*?)\s*<!-- (t-\d+) -->\s*$"#)
    static let newRe = try! NSRegularExpression(pattern: #"^- \[ \] (.+)$"#)

    static func first(_ pattern: String, in s: String, group: Int = 1) -> String? {
        guard let re = try? NSRegularExpression(pattern: pattern),
              let m = re.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)),
              let r = Range(m.range(at: group), in: s) else { return nil }
        return String(s[r])
    }

    static func coreText(_ rest: String) -> String {
        let markers = [" 📅", " ⏫", " 🔽", " ✅", " #", " (요청", " (자동", " [["]
        var cut = rest.endIndex
        for mk in markers { if let r = rest.range(of: mk), r.lowerBound < cut { cut = r.lowerBound } }
        return String(rest[..<cut]).trimmingCharacters(in: .whitespaces)
    }

    static func todos(_ text: String) -> [TodoItem] {
        var out: [TodoItem] = []
        var section = "기타"
        for (i, line) in text.components(separatedBy: "\n").enumerated() {
            if line.hasPrefix("## ") { section = String(line.dropFirst(3)).trimmingCharacters(in: .whitespaces); continue }
            let ns = NSRange(line.startIndex..., in: line)
            var box = " ", rest = "", tid = ""
            if let m = lineRe.firstMatch(in: line, range: ns) {
                box = String(line[Range(m.range(at: 1), in: line)!])
                rest = String(line[Range(m.range(at: 2), in: line)!])
                tid = String(line[Range(m.range(at: 3), in: line)!])
            } else if let m = newRe.firstMatch(in: line, range: ns), !line.contains("<!--") {
                rest = String(line[Range(m.range(at: 1), in: line)!]); tid = "new-\(i)"
            } else { continue }
            let project = (section == "기타" || section == "최근 끝남") ? nil : section
            let pr = rest.contains("⏫") ? "높음" : (rest.contains("🔽") ? "낮음" : "보통")
            out.append(TodoItem(
                id: tid, text: Fmt.nodash(coreText(rest)), done: box.lowercased() == "x",
                due: first(#"📅 (\d{4}-\d\d-\d\d)"#, in: rest), project: project, priority: pr,
                type: first(#" #(\S+)"#, in: rest), requestedBy: first(#"\(요청: ([^)]+)\)"#, in: rest),
                evidencePath: first(#"\[\[([^|\]]+)\|근거\]\]"#, in: rest),
                evidenceTs: first(#"\|근거\]\]\)?\s*(\d{1,2}:\d\d(?::\d\d)?)"#, in: rest),
                ownerGuess: rest.contains("(담당 추정)"), autoDone: rest.contains("(자동 완료"),
                canceled: rest.contains("(취소)"), doneAt: first(#"✅ (\d{4}-\d\d-\d\d)"#, in: rest),
                mentions: Int(first(#"\(언급 (\d+)번\)"#, in: rest) ?? "1") ?? 1,
                rawLine: line, lineIndex: i, section: section))
        }
        return out
    }

    // 머리말(--- … ---) 의 간단한 키: 값
    static func frontMatter(_ text: String) -> [String: String] {
        var out: [String: String] = [:]
        let lines = text.components(separatedBy: "\n")
        guard lines.first == "---" else { return out }
        for l in lines.dropFirst() {
            if l == "---" { break }
            if let r = l.range(of: ": ") { out[String(l[..<r.lowerBound])] = String(l[r.upperBound...]) }
        }
        return out
    }

    static func unquote(_ s: String?) -> String? {
        guard var s = s?.trimmingCharacters(in: .whitespaces), !s.isEmpty, s != "null" else { return nil }
        if s.hasPrefix("\""), s.hasSuffix("\""), s.count >= 2 { s = String(s.dropFirst().dropLast()) }
        return s
    }
}

// ── 시간 표기 ───────────────────────────────────────────────
enum Fmt {
    /// 긴 줄표(U+2014) · 엔 대시(U+2013)를 보이지 않게 (작성자 규칙). 숫자 사이는 물결, 나머지는 쉼표
    static func nodash(_ s: String) -> String {
        var t = s.replacingOccurrences(of: #"(\d)\s*[\x{2014}\x{2013}]\s*(\d)"#, with: "$1~$2", options: .regularExpression)
        t = t.replacingOccurrences(of: #"\s*[\x{2014}\x{2013}]+\s*"#, with: ", ", options: .regularExpression)
        return t
    }
    static func ts(_ t: Double) -> String {
        let x = Int(t.rounded(.down)), h = x / 3600, m = (x % 3600) / 60, s = x % 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, s) : String(format: "%02d:%02d", m, s)
    }
    static func seconds(_ ts: String?) -> Double? {
        guard let ts = ts else { return nil }
        let p = ts.split(separator: ":").compactMap { Double($0) }
        switch p.count {
        case 2: return p[0] * 60 + p[1]
        case 3: return p[0] * 3600 + p[1] * 60 + p[2]
        default: return nil
        }
    }
    static func duration(_ t: Double) -> String {
        let x = Int(t.rounded()); if x < 60 { return "\(x)초" }
        let h = x / 3600, m = (x % 3600) / 60
        return h > 0 ? "\(h)시간 \(m)분" : "\(m)분"
    }
    static let dayFmt: DateFormatter = { let f = DateFormatter(); f.locale = Locale(identifier: "ko_KR"); f.dateFormat = "yyyy-MM-dd"; return f }()
    static let prettyFmt: DateFormatter = { let f = DateFormatter(); f.locale = Locale(identifier: "ko_KR"); f.dateFormat = "M월 d일 (E)"; return f }()
    static let shortFmt: DateFormatter = { let f = DateFormatter(); f.locale = Locale(identifier: "ko_KR"); f.dateFormat = "M/d (E)"; return f }()
    static var today: String { dayFmt.string(from: Date()) }
    static func date(_ day: String) -> Date? { dayFmt.date(from: day) }
    static func daysFromToday(_ day: String) -> Int? {
        guard let d = date(day), let t = date(today) else { return nil }
        return Calendar.current.dateComponents([.day], from: t, to: d).day
    }
    static func dayHeader(_ day: String) -> String {
        switch daysFromToday(day) {
        case 0: return "오늘"
        case -1: return "어제"
        default: return date(day).map { prettyFmt.string(from: $0) } ?? day
        }
    }
    static func dueLabel(_ due: String) -> String {
        guard let n = daysFromToday(due) else { return due }
        switch n {
        case ..<0: return "\(-n)일 지남"
        case 0: return "오늘"
        case 1: return "내일"
        default: return date(due).map { shortFmt.string(from: $0) } ?? due
        }
    }
    static func ago(_ d: Date?) -> String {
        guard let d = d else { return "기록 없음" }
        let s = Int(-d.timeIntervalSinceNow)
        if s < 60 { return "\(max(s, 0))초 전" }
        if s < 3600 { return "\(s / 60)분 전" }
        if s < 86400 { return "\(s / 3600)시간 전" }
        return "\(s / 86400)일 전"
    }
}

// ── 명령줄 도구(swiftc)만으로 빌드하면 SwiftUI @State 매크로 플러그인이 없어서, 같은 일을 하는 래퍼를 쓴다 ──
import SwiftUI

final class StateBox<Value>: ObservableObject {
    @Published var value: Value
    init(_ v: Value) { value = v }
}

@propertyWrapper
struct LState<Value>: DynamicProperty {
    @StateObject private var box: StateBox<Value>
    init(wrappedValue: Value) { _box = StateObject(wrappedValue: StateBox(wrappedValue)) }
    var wrappedValue: Value {
        get { box.value }
        nonmutating set { box.value = newValue }
    }
    var projectedValue: Binding<Value> { Binding(get: { box.value }, set: { box.value = $0 }) }
}
