import Foundation
import SwiftUI
import AppKit

enum Tab: String, Hashable, CaseIterable {
    case today, records, flows, reports, ask   // 프로젝트 · 사람 · 조직·주제·시스템 메뉴는 없앰(쓰지 않아서). 이름 사전은 뒷단에 계속 쌓음
    // 흐름(11-08): 여러 회의에 걸친 일 단위(flows/*.md, 파이프라인 flow.py 가 Claude 판단으로 묶음)
    var title: String {
        switch self {
        case .today: return "할 일"
        case .records: return "기록"
        case .flows: return "흐름"
        case .reports: return "리포트"
        case .ask: return "물어보기"
        }
    }
    var icon: String {
        switch self {
        case .today: return "checklist"
        case .records: return "waveform"
        case .flows: return "point.3.connected.trianglepath.dotted"
        case .reports: return "doc.text"
        case .ask: return "bubble.left.and.text.bubble.right"
        }
    }
}

/// 저장소(~/VoiceArchive)를 읽고, 사용자가 고친 것(할 일 · 화자 이름)을 파이프라인 규칙대로 쓴다.
final class Store: ObservableObject {
    static let shared = Store()
    static var launchedAtLogin: Bool { CommandLine.arguments.contains("--login") }

    let kb: URL
    let agentState: URL
    let fm = FileManager.default

    @Published var tab: Tab = .today
    @Published var records: [Record] = []
    @Published var selectedRecordID: String?
    @Published var seek: SeekRequest?
    @Published var todos: [TodoItem] = []
    @Published var todoMeta: [String: TodoMeta] = [:]
    @Published var order: [String] = []          // 사용자가 끌어서 정한 할 일 순서 (todo/order.json, 앱만 씀)
    @Published var showDetail = UserDefaults.standard.bool(forKey: "todoDetail") {
        didSet { UserDefaults.standard.set(showDetail, forKey: "todoDetail") }
    }
    @Published var entities: [EntityPage] = []
    @Published var reports: [ReportFile] = []
    @Published var selectedReport: String?
    @Published var flows: [FlowPage] = []
    @Published var selectedFlow: String?
    @Published var status = PipelineStatus()
    @Published var toast: String?
    @Published var askDraft = ""
    @Published var recordQuery = ""
    @Published var loaded = false

    private var recordCache: [String: (Date, Record)] = [:]   // io 큐에서만
    private var recordStamp: [String: Date] = [:]
    private var todoStamp: Date?
    private var stateDue: [String: String] = [:]               // .state.json 의 기한 (다시 열 때 기한 살리기)
    private var entityStamp = ""
    private var reportStamp = ""
    private var flowStamp = ""
    private let io = DispatchQueue(label: "voicearchive.io", qos: .userInitiated)
    private var timer: Timer?
    private var toastWork: DispatchWorkItem?

    static func arg(_ name: String) -> String? {
        let a = CommandLine.arguments
        guard let i = a.firstIndex(of: name), i + 1 < a.count else { return nil }
        return a[i + 1]
    }

    init() {
        let home = FileManager.default.homeDirectoryForCurrentUser
        func path(_ s: String) -> URL { URL(fileURLWithPath: (s as NSString).expandingTildeInPath).standardizedFileURL }
        kb = Store.arg("--kb").map(path) ?? home.appendingPathComponent("VoiceArchive")
        agentState = Store.arg("--state").map(path) ?? home.appendingPathComponent("Agents/voice-archive/state")
        if let t = Store.arg("--tab").flatMap(Tab.init(rawValue:)) { tab = t }      // 시험·캡처용
        if let q = Store.arg("--query") { recordQuery = q }
        refresh(force: true)
        timer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.refresh(force: false) }
    }

    func url(_ rel: String) -> URL { kb.appendingPathComponent(rel) }

    // ── 다시 읽기 (3초마다, 바뀐 것만) ──────────────────────────
    func refresh(force: Bool) {
        io.async { [self] in
            loadRecords(force: force)
            loadTodos(force: force)
            loadEntities(force: force)
            loadReports(force: force)
            loadFlows(force: force)
            let st = readStatus()
            DispatchQueue.main.async {
                if st != self.status { self.status = st }
                if !self.loaded { self.loaded = true }
            }
        }
    }

    private func mtime(_ u: URL) -> Date? {
        (try? u.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
    }

    private func loadRecords(force: Bool) {
        let dir = url(".va/records")
        let files = (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
        var stamp: [String: Date] = [:]
        for f in files where f.pathExtension == "json" { stamp[f.lastPathComponent] = mtime(f) ?? .distantPast }
        if !force && stamp == recordStamp { return }
        var out: [Record] = []
        for (name, d) in stamp {
            if let c = recordCache[name], c.0 == d { out.append(c.1); continue }
            if let r = Parse.record(dir.appendingPathComponent(name)) { recordCache[name] = (d, r); out.append(r) }
        }
        recordCache = recordCache.filter { stamp[$0.key] != nil }
        recordStamp = stamp
        out.sort { $0.date != $1.date ? $0.date > $1.date : $0.id > $1.id }
        DispatchQueue.main.async {
            self.records = out
            if self.selectedRecordID == nil || !out.contains(where: { $0.id == self.selectedRecordID }) {
                self.selectedRecordID = out.first?.id
            }
        }
    }

    private func loadTodos(force: Bool) {
        let md = url("todo/todo.md")
        let st = url("todo/.state.json")
        let d = [mtime(md), mtime(st)].compactMap { $0 }.max()
        if !force && d == todoStamp { return }
        todoStamp = d
        let text = (try? String(contentsOf: md, encoding: .utf8)) ?? ""
        var due: [String: String] = [:]
        var meta: [String: TodoMeta] = [:]
        if let data = try? Data(contentsOf: st), let o = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
           let items = o["items"] as? [String: [String: Any]] {
            for (k, v) in items {
                if let x = v["due"] as? String { due[k] = x }
                var m = TodoMeta()
                m.created = v["created"] as? String; m.requestedBy = v["requested_by"] as? String
                m.type = v["type"] as? String; m.mentions = v["mentions"] as? Int ?? 1; m.source = v["source"] as? String
                m.evidence = ((v["evidence"] as? [[String: Any]]) ?? []).compactMap { e in
                    guard let r = e["record"] as? String else { return nil }
                    return (record: r, ts: e["ts"] as? String, date: e["date"] as? String)
                }
                meta[k] = m
            }
        }
        stateDue = due
        let items = Parse.todos(text)
        let ord = ((try? Data(contentsOf: url("todo/order.json"))).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String] }) ?? []
        DispatchQueue.main.async { self.todos = items; self.todoMeta = meta; if ord != self.order { self.order = ord } }
    }

    private func loadEntities(force: Bool) {
        var pages: [EntityPage] = []
        var stamp = ""
        for folder in ["projects", "people", "orgs", "topics", "systems"] {
            let dir = url(folder)
            let files = (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
            for f in files where f.pathExtension == "md" {
                let m = mtime(f) ?? .distantPast
                stamp += "\(f.lastPathComponent)\(m.timeIntervalSince1970);"
                let base = f.deletingPathExtension().lastPathComponent
                let fmx = Parse.frontMatter((try? String(contentsOf: f, encoding: .utf8)) ?? "")
                let name = Parse.unquote(fmx["name"]) ?? base
                let aliases = (Parse.unquote(fmx["aliases"]) ?? "").replacingOccurrences(of: "[\\[\\]\"]", with: "", options: .regularExpression)
                    .split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
                pages.append(EntityPage(rel: "\(folder)/\(base)", folder: folder, name: name, aliases: aliases, mtime: m))
            }
        }
        if !force && stamp == entityStamp { return }
        entityStamp = stamp
        pages.sort { $0.mtime != $1.mtime ? $0.mtime > $1.mtime : $0.name < $1.name }
        DispatchQueue.main.async { self.entities = pages }
    }

    private func loadReports(force: Bool) {
        var out: [ReportFile] = []
        let dirs = [(url("todo/리포트"), "할 일"), (agentState.deletingLastPathComponent().appendingPathComponent("reports"), "주간 점검")]
        for (dir, kind) in dirs {
            for f in (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? [] where f.pathExtension == "md" {
                let base = f.deletingPathExtension().lastPathComponent
                let day = Parse.first(#"(\d{4}-\d\d-\d\d)"#, in: base) ?? base
                out.append(ReportFile(path: f.path, title: "\(kind) 리포트", date: day))
            }
        }
        out.sort { $0.date != $1.date ? $0.date > $1.date : $0.title < $1.title }
        let stamp = out.map { $0.path }.joined(separator: "|")
        if !force && stamp == reportStamp { return }
        reportStamp = stamp
        DispatchQueue.main.async {
            self.reports = out
            if self.selectedReport == nil { self.selectedReport = out.first?.path }
        }
    }

    private func loadFlows(force: Bool) {
        let dir = url("flows")
        let files = ((try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.contentModificationDateKey])) ?? [])
            .filter { $0.pathExtension == "md" }
        let stamp = files.map { "\($0.lastPathComponent)\((mtime($0) ?? .distantPast).timeIntervalSince1970)" }.sorted().joined(separator: ";")
        if !force && stamp == flowStamp { return }
        flowStamp = stamp
        var out: [FlowPage] = []
        for f in files {
            let fmx = Parse.frontMatter((try? String(contentsOf: f, encoding: .utf8)) ?? "")
            let recs = (Parse.unquote(fmx["records"]) ?? "").replacingOccurrences(of: "[\\[\\]\"]", with: "", options: .regularExpression)
                .split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
            out.append(FlowPage(path: f.path, fid: Parse.unquote(fmx["id"]) ?? "", name: Parse.unquote(fmx["name"]) ?? f.deletingPathExtension().lastPathComponent,
                                status: Parse.unquote(fmx["status"]) ?? "진행", updated: Parse.unquote(fmx["updated"]) ?? "",
                                state: Parse.unquote(fmx["state"]) ?? "", sensitive: Parse.unquote(fmx["sensitive"]) ?? "없음", records: recs))
        }
        out.sort { $0.updated != $1.updated ? $0.updated > $1.updated : $0.name < $1.name }
        DispatchQueue.main.async {
            self.flows = out
            if self.selectedFlow == nil || !out.contains(where: { $0.path == self.selectedFlow }) { self.selectedFlow = out.first?.path }
        }
    }

    /// 이 기록이 들어간 흐름(기록 화면 머리의 칩)
    func flows(of recordID: String) -> [FlowPage] { flows.filter { $0.records.contains(recordID) } }

    func openFlow(_ path: String) {
        tab = .flows
        selectedFlow = path
    }

    private func readStatus() -> PipelineStatus {
        var st = PipelineStatus()
        st.installed = fm.fileExists(atPath: agentState.path)
        st.processing = fm.fileExists(atPath: agentState.appendingPathComponent("lock").path)
        let last = agentState.appendingPathComponent("last-check")
        if let s = try? String(contentsOf: last, encoding: .utf8), let t = Double(s.trimmingCharacters(in: .whitespacesAndNewlines)) {
            st.lastCheck = Date(timeIntervalSince1970: t)
        }
        let log = agentState.appendingPathComponent("run.log")
        if let h = try? FileHandle(forReadingFrom: log) {
            let size = (try? h.seekToEnd()) ?? 0
            try? h.seek(toOffset: size > 200_000 ? size - 200_000 : 0)
            let tail = String(decoding: h.readDataToEndOfFile(), as: UTF8.self)
            try? h.close()
            let today = Fmt.today
            for line in tail.split(separator: "\n") where line.hasPrefix(today) {
                if line.contains(" 처리 ") { st.todayDone += 1 }
                if line.contains(" 실패 ") { st.todayFailed += 1 }
            }
        }
        let failed = (try? fm.contentsOfDirectory(atPath: url("inbox/failed").path)) ?? []
        st.failedTotal = failed.filter { $0.hasSuffix(".log") }.count
        return st
    }

    // ── 열기 (링크 · 근거 버튼) ────────────────────────────────
    func open(_ link: URL) {
        guard link.scheme == "va", let c = URLComponents(url: link, resolvingAgainstBaseURL: false) else { return }
        let q = c.queryItems ?? []
        openPath(q.first { $0.name == "p" }?.value ?? "", ts: q.first { $0.name == "t" }?.value)
    }

    func openPath(_ raw: String, ts: String?) {
        var p = raw.trimmingCharacters(in: .whitespaces)
        if p.hasSuffix(".md") { p.removeLast(3) }
        if let h = p.firstIndex(of: "#") { p = String(p[..<h]) }
        if p.hasPrefix("records/") || p.range(of: #"^\d{4}-\d\d-\d\d-\d{4}"#, options: .regularExpression) != nil {
            openRecord((p as NSString).lastPathComponent, ts: ts)
            return
        }
        if p.hasPrefix("flows/") {                    // 업무 흐름 페이지
            let full = url(p + ".md").path
            if let f = flows.first(where: { $0.path == full || $0.name == (p as NSString).lastPathComponent }) { openFlow(f.path) }
            else { flash("흐름을 찾지 못했어요: \(p)") }
            return
        }
        // 사람 · 프로젝트 같은 이름 페이지는 앱에서 열지 않는다(메뉴 없앰). 링크도 글자로만 보인다(Markdown.linkify)
    }

    func record(id: String) -> Record? {
        if let r = records.first(where: { $0.id == id }) { return r }
        // Claude 답에 "2026-11-04-1030-….md" 처럼 줄여 쓴 경로
        let stem = id.replacingOccurrences(of: "…", with: "").replacingOccurrences(of: "...", with: "")
        return stem.count >= 15 ? records.first(where: { $0.id.hasPrefix(stem) }) : nil
    }

    func openRecord(_ id: String, ts: String?, play: Bool = true) {
        guard let r = record(id: id) else { flash("기록을 찾지 못했어요: \(id)"); return }
        tab = .records
        if !recordQuery.isEmpty { recordQuery = "" }
        selectedRecordID = r.id
        if let t = Fmt.seconds(ts) { seek = SeekRequest(recordID: r.id, t: t, play: play) }
    }

    func title(for idOrPath: String) -> String? {
        let id = (idOrPath.replacingOccurrences(of: ".md", with: "") as NSString).lastPathComponent
        if let r = record(id: id) { return r.title }
        return entities.first(where: { $0.rel == idOrPath.replacingOccurrences(of: ".md", with: "") })?.name
    }

    func readText(_ rel: String) -> String {
        (try? String(contentsOf: url(rel.hasSuffix(".md") ? rel : rel + ".md"), encoding: .utf8)) ?? ""
    }

    func flash(_ msg: String) {
        toastWork?.cancel()
        toast = msg
        let w = DispatchWorkItem { [weak self] in self?.toast = nil }
        toastWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.5, execute: w)
    }

    // ── 쓰기: 파이프라인 잠금을 잡고 ───────────────────────────
    private func withPipelineLock(_ body: () -> Void) {
        let lock = agentState.appendingPathComponent("lock")
        guard fm.fileExists(atPath: agentState.path) else { body(); return }
        var got = false, told = false
        let until = Date().addingTimeInterval(600)
        while Date() < until {
            if (try? fm.createDirectory(at: lock, withIntermediateDirectories: false)) != nil { got = true; break }
            if !told { told = true; DispatchQueue.main.async { self.flash("정리 작업 중이에요. 끝나는 대로 저장할게요…") } }
            Thread.sleep(forTimeInterval: 1)
        }
        body()
        if got { try? fm.removeItem(at: lock) }
    }

    private func editTodoFile(_ change: @escaping ([String]) -> [String]?, done: String) {
        io.async { [self] in
            let md = url("todo/todo.md")
            var ok = false
            withPipelineLock {
                let text = (try? String(contentsOf: md, encoding: .utf8)) ?? "# 내 할 일\n"
                guard let new = change(text.components(separatedBy: "\n")) else { return }
                try? fm.createDirectory(at: md.deletingLastPathComponent(), withIntermediateDirectories: true)
                ok = (try? new.joined(separator: "\n").write(to: md, atomically: true, encoding: .utf8)) != nil
            }
            loadTodos(force: true)
            DispatchQueue.main.async { self.flash(ok ? done : "저장하지 못했어요. 목록이 그 사이 바뀌었으니 다시 해 주세요") }
        }
    }

    private static func lineIndex(_ lines: [String], _ it: TodoItem) -> Int? {
        if it.lineIndex < lines.count, lines[it.lineIndex] == it.rawLine { return it.lineIndex }
        if !it.isNew { return lines.firstIndex { $0.contains("<!-- \(it.id) -->") } }
        return lines.firstIndex(of: it.rawLine)
    }

    private func line(text: String, done: Bool, due: String?, id: String?) -> String {
        "- [\(done ? "x" : " ")] \(text)" + (due.map { " 📅 \($0)" } ?? "") + (id.map { " <!-- \($0) -->" } ?? "")
    }

    func toggle(_ it: TodoItem) {
        if let i = todos.firstIndex(where: { $0.id == it.id }) { todos[i].done.toggle() }
        let reopen = it.done
        let due = it.due ?? stateDue[it.id]
        editTodoFile({ [self] lines in
            guard let i = Store.lineIndex(lines, it) else { return nil }
            var out = lines
            if reopen {      // 끝난 줄을 다시 열 때는 기한을 살려서 쓴다(안 그러면 기한이 지워짐)
                out[i] = line(text: it.text, done: false, due: due, id: it.isNew ? nil : it.id)
            } else {
                var l = out[i]
                l.replaceSubrange(l.startIndex..<l.index(l.startIndex, offsetBy: 5), with: "- [x]")
                out[i] = l
            }
            return out
        }, done: reopen ? "다시 열었어요" : "끝냈어요 ✓  1분 안에 정리에 반영돼요")
    }

    func update(_ it: TodoItem, text: String, due: String?) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        editTodoFile({ [self] lines in
            guard let i = Store.lineIndex(lines, it) else { return nil }
            var out = lines
            out[i] = line(text: t, done: it.done, due: due, id: it.isNew ? nil : it.id)
            return out
        }, done: "고쳤어요. 내가 고친 문구·기한이 계속 우선이에요")
    }

    func remove(_ it: TodoItem) {
        todos.removeAll { $0.id == it.id }
        editTodoFile({ lines in
            guard let i = Store.lineIndex(lines, it) else { return nil }
            var out = lines; out.remove(at: i); return out
        }, done: "지웠어요 (안 하기로 한 일로 기록돼요)")
    }

    func add(text: String, due: String?) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        editTodoFile({ [self] lines in
            var out = lines
            while let l = out.last, l.trimmingCharacters(in: .whitespaces).isEmpty { out.removeLast() }
            let lastHead = out.last(where: { $0.hasPrefix("## ") })
            // 프로젝트 제목 아래에 붙으면 그 프로젝트로 들어가므로, 항상 "기타" 아래에 적는다
            if lastHead != "## 기타" && lastHead != "## 최근 끝남" { out += ["", "## 기타"] }
            out.append(line(text: t, done: false, due: due, id: nil))
            return out
        }, done: "추가했어요")
    }

    // ── 화자 이름 고치기: 기록 머리말 speakers 만 바꾼다 ─────────
    func rename(record r: Record, label: String, to name: String) {
        let n = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !n.isEmpty else { return }
        if let i = records.firstIndex(where: { $0.id == r.id }), let j = records[i].speakers.firstIndex(where: { $0.label == label }) {
            records[i].speakers[j].name = n; records[i].speakers[j].confidence = "확정"; records[i].speakers[j].basis = "사용자 수정"
        }
        let md = url(r.mdPath)
        io.async { [self] in
            var ok = false
            withPipelineLock {
                guard let text = try? String(contentsOf: md, encoding: .utf8) else { return }
                var lines = text.components(separatedBy: "\n")
                guard lines.first == "---", let end = lines.dropFirst().firstIndex(of: "---"),
                      let i = lines[1..<end].firstIndex(where: { $0.hasPrefix("speakers: ") }) else { return }
                let json = String(lines[i].dropFirst("speakers: ".count))
                var cur: [String: String] = [:]
                if let o = (try? JSONSerialization.jsonObject(with: Data(json.utf8))) as? [String: Any] {
                    for (k, v) in o { cur[k] = (v as? String) ?? ((v as? [String: Any])?["name"] as? String) ?? "미상" }
                }
                cur[label] = n
                func q(_ s: String) -> String {
                    "\"" + s.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"") + "\""
                }
                lines[i] = "speakers: {" + cur.keys.sorted().map { "\(q($0)): \(q(cur[$0]!))" }.joined(separator: ", ") + "}"
                ok = (try? lines.joined(separator: "\n").write(to: md, atomically: true, encoding: .utf8)) != nil
            }
            DispatchQueue.main.async {
                self.flash(ok ? "\(label) = \(n) 로 고쳤어요. 1분 안에 목소리를 배우고 지난 기록까지 고쳐요" : "기록 문서를 고치지 못했어요")
            }
        }
    }

    // ── 지금 확인: launchd 처리 작업을 바로 한 번 ───────────────
    func checkNow() {
        // 아이폰이면 음성 메모 받기(voicememo)도 같이 깨운다. 등록되지 않았으면(안드로이드) 조용히 넘어간다
        let uid = getuid()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", "launchctl kickstart gui/\(uid)/com.user.agents.voice-archive.voicememo 2>/dev/null && sleep 3; launchctl kickstart gui/\(uid)/com.user.agents.voice-archive.process"]
        do { try p.run(); flash("새 녹음을 지금 확인해요") } catch { flash("확인 작업을 시작하지 못했어요") }
    }

    func reveal(_ rel: String) {
        NSWorkspace.shared.activateFileViewerSelecting([url(rel)])
    }

    // ── 할 일 순서 (끌어서 바꾸기) ─────────────────────────────
    /// 열린 할 일: 사용자가 정한 순서. 아직 순서에 없는 새 할 일은 맨 위(기한 빠른 것부터)
    var orderedOpen: [TodoItem] {
        let open = todos.filter { !$0.done }
        let pos = Dictionary(uniqueKeysWithValues: order.enumerated().map { ($1, $0) })
        let fresh = open.filter { pos[$0.id] == nil }.sorted { a, b in
            let pa = ["높음": 0, "보통": 1, "낮음": 2][a.priority] ?? 1, pb = ["높음": 0, "보통": 1, "낮음": 2][b.priority] ?? 1
            return (a.due ?? "9999") != (b.due ?? "9999") ? (a.due ?? "9999") < (b.due ?? "9999") : pa < pb
        }
        return fresh + open.filter { pos[$0.id] != nil }.sorted { pos[$0.id]! < pos[$1.id]! }
    }

    func move(from: IndexSet, to: Int) {
        var ids = orderedOpen.map { $0.id }
        ids.move(fromOffsets: from, toOffset: to)
        saveOrder(ids)
    }

    /// 기한 묶음 하나 안에서 순서 바꾸기: 그 묶음이 차지한 자리에 새 순서대로 다시 넣는다(다른 묶음 순서는 그대로)
    func moveInGroup(_ group: [String], from: IndexSet, to: Int) {
        var g = group; g.move(fromOffsets: from, toOffset: to)
        var all = orderedOpen.map { $0.id }
        let members = Set(group)
        let slots = all.indices.filter { members.contains(all[$0]) }
        guard slots.count == g.count else { return }
        for (k, i) in slots.enumerated() { all[i] = g[k] }
        saveOrder(all)
    }

    private func saveOrder(_ ids: [String]) {
        order = ids
        if let d = try? JSONSerialization.data(withJSONObject: ids, options: [.prettyPrinted]) {
            try? fm.createDirectory(at: url("todo"), withIntermediateDirectories: true)
            try? d.write(to: url("todo/order.json"))
        }
    }

    /// 할 일의 근거: 기록 제목 · 시각 · 그 시각의 말
    func evidence(_ it: TodoItem) -> [(title: String, ts: String?, quote: String?, recordID: String)] {
        var ev = todoMeta[it.id]?.evidence ?? []
        if ev.isEmpty, let p = it.evidencePath { ev = [(record: (p as NSString).lastPathComponent, ts: it.evidenceTs, date: nil)] }
        return ev.reversed().prefix(3).compactMap { e in
            guard let r = record(id: e.record) else { return nil }
            var quote: String?
            if let t = Fmt.seconds(e.ts), let u = r.utts.last(where: { $0.s <= t + 1 }) { quote = "\(r.speakerName(u.spk)): \(u.t)" }
            return (title: r.title, ts: e.ts, quote: quote, recordID: r.id)
        }
    }

    // ── 계산 ────────────────────────────────────────────────
    var openTodos: [TodoItem] { todos.filter { !$0.done } }
    var urgentTodos: [TodoItem] {
        openTodos.filter { t in
            if let d = t.due, let n = Fmt.daysFromToday(d) { return n <= 0 }
            return false
        }
    }
}
