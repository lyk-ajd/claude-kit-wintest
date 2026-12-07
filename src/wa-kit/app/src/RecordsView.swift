import SwiftUI
import AppKit

struct SearchHit: Identifiable {
    var id: String { record.id }
    let record: Record
    let utts: [Utt]
}

struct RecordsPane: View {
    @EnvironmentObject var store: Store
    @LState private var source = "전체"
    @LState private var hits: [SearchHit] = []

    var filtered: [Record] {
        store.records.filter { source == "전체" || $0.source == source }
    }

    var body: some View {
        HSplitView {
            VStack(spacing: 0) {
                VStack(spacing: 8) {
                    HStack(spacing: 6) {
                        Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                        TextField("제목·요약·전문 검색", text: $store.recordQuery).textFieldStyle(.plain)
                        if !store.recordQuery.isEmpty {
                            Button { store.recordQuery = "" } label: { Image(systemName: "xmark.circle.fill") }
                                .buttonStyle(.plain).foregroundStyle(.secondary)
                        }
                    }
                    .padding(7).background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 7))
                    Picker("", selection: $source) {
                        ForEach(["전체", "메모", "회의", "통화"], id: \.self) { Text($0) }
                    }.pickerStyle(.segmented).labelsHidden()
                }.padding(10)
                Divider()
                if store.records.isEmpty && store.loaded {
                    EmptyHint(icon: "waveform", title: "아직 기록이 없어요", sub: "폰에서 녹음을 멈추면 1~2분 뒤 여기에 생겨요.")
                } else if !store.recordQuery.isEmpty {
                    searchList
                } else {
                    recordList
                }
            }
            .frame(minWidth: 280, idealWidth: 330, maxWidth: 460)

            Group {
                if let id = store.selectedRecordID, let r = store.records.first(where: { $0.id == id }) {
                    RecordDetail(record: r).id(r.id)
                } else {
                    EmptyHint(icon: "doc.text", title: "기록을 고르세요", sub: "")
                }
            }
            .frame(minWidth: 480, maxWidth: .infinity, maxHeight: .infinity)
        }
        .task(id: store.recordQuery + source + "\(store.records.count)") {
            let q = store.recordQuery.trimmingCharacters(in: .whitespaces).lowercased()
            guard !q.isEmpty else { hits = []; return }
            try? await Task.sleep(nanoseconds: 200_000_000)
            let recs = filtered
            let words = q.split(separator: " ").map(String.init)
            hits = recs.compactMap { r in
                let us = r.utts.filter { u in words.allSatisfy { w in u.low.contains(w) } }
                let blobHit = words.allSatisfy { w in r.blob.contains(w) }
                guard !us.isEmpty || blobHit else { return nil }
                return SearchHit(record: r, utts: Array(us.prefix(3)))
            }
        }
        .navigationTitle("기록")
    }

    var recordList: some View {
        let byDay = Dictionary(grouping: filtered, by: { $0.day })
        return List(selection: $store.selectedRecordID) {
            ForEach(byDay.keys.sorted(by: >), id: \.self) { day in
                Section(Fmt.dayHeader(day)) {
                    ForEach(byDay[day]!) { r in RecordRow(record: r).tag(r.id) }
                }
            }
        }.listStyle(.inset)
    }

    var searchList: some View {
        List(selection: $store.selectedRecordID) {
            Section("\(hits.count)건") {
                ForEach(hits) { h in
                    VStack(alignment: .leading, spacing: 4) {
                        RecordRow(record: h.record)
                        ForEach(h.utts) { u in
                            Button { store.openRecord(h.record.id, ts: Fmt.ts(u.s)) } label: {
                                HStack(alignment: .firstTextBaseline, spacing: 6) {
                                    Text(Fmt.ts(u.s)).font(.caption.monospacedDigit()).foregroundStyle(.tint)
                                    Text("\(h.record.speakerName(u.spk)): \(u.t)").font(.caption).lineLimit(2)
                                        .foregroundStyle(.secondary)
                                }
                            }.buttonStyle(.plain).padding(.leading, 26)
                        }
                    }.tag(h.record.id)
                }
            }
        }.listStyle(.inset)
    }
}

struct RecordRow: View {
    let record: Record
    var body: some View {
        let (icon, color) = Palette.source(record.source)
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: icon).foregroundStyle(color).frame(width: 18).padding(.top, 2)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 4) {
                    Text(record.title).font(.body.weight(.medium)).lineLimit(2)
                    if record.sensitive { Image(systemName: "lock.fill").font(.caption).foregroundStyle(.secondary) }
                }
                HStack(spacing: 6) {
                    Text("\(record.time) · \(Fmt.duration(record.duration)) · \(record.peopleLine)")
                        .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                if !record.projects.isEmpty {
                    HStack(spacing: 4) { ForEach(record.projects.prefix(3), id: \.self) { Chip(text: $0, color: .blue) } }
                }
            }
        }.padding(.vertical, 3)
    }
}

struct RecordDetail: View {
    @EnvironmentObject var store: Store
    @EnvironmentObject var player: Player
    let record: Record
    @LState private var follow = true
    @LState private var copied = false
    @LState private var pane = ""          // 회의록 · 요약 · 전문 (빈 값이면 회의록이 있으면 회의록)

    var audioURL: URL { store.url(record.audio) }
    var mine: Bool { player.recordID == record.id }

    var body: some View {
        VStack(spacing: 0) {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        header
                        Picker("", selection: Binding(get: { currentPane }, set: { pane = $0 })) {
                            if record.minutes != nil { Text("회의록").tag("회의록") }
                            Text("요약 · 항목").tag("요약")
                            Text("전문").tag("전문")
                        }.pickerStyle(.segmented).labelsHidden().frame(maxWidth: 360)
                        switch currentPane {
                        case "회의록":
                            if let m = record.minutes { MDView(text: m) }
                        case "전문":
                            transcript
                        default:
                            summaryCard
                            ForEach(sections, id: \.0) { name, items in fragSection(name, items) }
                            if sections.isEmpty && record.summary.isEmpty { Text("뽑힌 항목이 없어요").foregroundStyle(.secondary) }
                        }
                    }
                    .padding(20)
                    .frame(maxWidth: 860, alignment: .leading)
                    .frame(maxWidth: .infinity)
                }
                .onChange(of: store.seek) { _, s in if s?.recordID == record.id { pane = "전문" }; apply(s, proxy) }
                .onAppear { if store.seek?.recordID == record.id { pane = "전문" }; apply(store.seek, proxy) }
                .onChange(of: currentUtt) { _, id in
                    if follow, player.playing, mine, let id = id { withAnimation { proxy.scrollTo(id, anchor: .center) } }
                }
            }
            Divider()
            PlayerBar(record: record)
        }
    }

    var currentPane: String {
        if pane.isEmpty || (pane == "회의록" && record.minutes == nil) { return record.minutes != nil ? "회의록" : "요약" }
        return pane
    }

    func apply(_ s: SeekRequest?, _ proxy: ScrollViewProxy) {
        guard let s = s, s.recordID == record.id else { return }
        if s.play { player.play(audioURL, recordID: record.id, at: s.t) } else { _ = player.load(audioURL, recordID: record.id); player.seek(s.t) }
        if let u = record.utts.last(where: { $0.s <= s.t + 0.5 }) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { withAnimation { proxy.scrollTo(u.id, anchor: .center) } }
        }
        store.seek = nil
    }

    var currentUtt: Int? {
        guard mine else { return nil }
        return record.utts.last(where: { $0.s <= player.time + 0.05 })?.id
    }

    /// 말한 시간 순으로 많이 말한 화자 (최대 8명, 전체의 2% 미만은 접음)
    var mainSpeakers: [SpeakerInfo] {
        var talk: [String: Double] = [:]
        for u in record.utts { talk[u.spk, default: 0] += max(0, u.e - u.s) }
        let total = max(talk.values.reduce(0, +), 1)
        let sorted = record.speakers.sorted { (talk[$0.label] ?? 0) > (talk[$1.label] ?? 0) }
        let main = sorted.filter { (talk[$0.label] ?? 0) / total >= 0.02 || $0.name != "미상" }
        return Array((main.isEmpty ? sorted : main).prefix(8))
    }

    var sections: [(String, [Fragment])] {
        ["결정", "할 일", "사실", "아이디어", "미결 질문"].compactMap { k in
            let f = record.fragments.filter { $0.kind == k }
            return f.isEmpty ? nil : (k, f)
        }
    }

    var header: some View {
        let (icon, color) = Palette.source(record.source)
        return VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Image(systemName: icon).foregroundStyle(color)
                Text(record.title).font(.title2.bold()).textSelection(.enabled)
                if record.sensitive { Chip(text: "민감", color: .red) }
            }
            HStack(spacing: 8) {
                Text("\(record.source) · \(Fmt.dayHeader(record.day)) \(record.time) · \(Fmt.duration(record.duration))")
                if !record.kind.isEmpty { Text("· \(record.kind)") }
            }.font(.callout).foregroundStyle(.secondary)
            if !(record.projects + record.areas).isEmpty || !store.flows(of: record.id).isEmpty {
                FlowLayout {
                    ForEach(store.flows(of: record.id)) { f in        // 이 기록이 들어간 업무 흐름 → 누르면 흐름 화면
                        Button { store.openFlow(f.path) } label: { Chip(text: "↗ \(f.name)", color: .purple) }.buttonStyle(.plain)
                            .help("업무 흐름: \(f.name)")
                    }
                    ForEach(record.projects, id: \.self) { Chip(text: $0, color: .blue) }
                    ForEach(record.areas, id: \.self) { Chip(text: $0) }
                }
            }
            HStack(alignment: .top, spacing: 6) {
                FlowLayout {
                    ForEach(mainSpeakers) { s in SpeakerChip(record: record, speaker: s) }
                    if record.speakers.count > mainSpeakers.count {
                        Text("외 \(record.speakers.count - mainSpeakers.count)명 (말한 시간 짧음)").font(.caption).foregroundStyle(.secondary)
                            .padding(.vertical, 4)
                    }
                }
                Menu {
                    if record.minutes != nil {
                        Button("Claude 에서 아티팩트로 만들기") { shareToClaude() }
                        Button("공유용 파일 만들기 (브라우저로 열림)") { shareHTML() }
                        Divider()
                    }
                    Button("회의록 복사") { copy(minutes(withTranscript: false)) }
                    Button("회의록 복사 (전문 포함)") { copy(minutes(withTranscript: true)) }
                    Button("회의록 파일로 저장 (.md)…") { saveMinutes() }
                    Divider()
                    Button("전문만 복사") { copyTranscript() }
                } label: { Label(copied ? "복사됨" : "공유", systemImage: "square.and.arrow.up") }
                .fixedSize()
                .help("아티팩트·공유용 파일로 만들거나, 메일·노션·슬랙에 붙여 넣을 회의록 복사")
                Button { store.reveal(record.mdPath) } label: { Label("Finder", systemImage: "folder") }
                    .help("기록 문서를 Finder 에서 보기")
            }.controlSize(.small)
        }
    }

    @ViewBuilder var summaryCard: some View {
        if !record.summary.isEmpty {
                MDView(text: record.summary.map { "- \($0)" }.joined(separator: "\n"))   // 한 덩어리라 여러 줄을 끌어 고를 수 있다(11-08)
                .padding(12).frame(maxWidth: .infinity, alignment: .leading)
                .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 8))
        }
    }

    func fragSection(_ name: String, _ items: [Fragment]) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(name).font(.headline)
            ForEach(items) { f in
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    tsButton(f.ts)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(f.text).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                        HStack(spacing: 6) {
                            if let w = f.who, !w.isEmpty { Text(f.kind == "결정" ? w : "담당 \(w)").font(.caption).foregroundStyle(.secondary) }
                            if let d = f.due { Text("📅 \(d)").font(.caption).foregroundStyle(.secondary) }
                            if let r = f.requestedBy { Text("요청 \(r)").font(.caption).foregroundStyle(.secondary) }
                            if f.mine, let t = f.todoID {
                                Button { store.tab = .today } label: { Chip(text: "내 할 일 \(t)", color: .orange) }.buttonStyle(.plain)
                            }
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder func tsButton(_ ts: String?) -> some View {
        if let ts = ts, let t = Fmt.seconds(ts) {
            Button { player.play(audioURL, recordID: record.id, at: max(0, t - 1)) } label: {
                Text(ts).font(.caption.monospacedDigit())
            }.buttonStyle(.borderless).help("\(ts) 부터 듣기")
        } else {
            Text("     ").font(.caption.monospacedDigit())
        }
    }

    var transcript: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text("전문").font(.headline)
                Text("문장을 누르면 그 시각부터 들려요").font(.caption).foregroundStyle(.secondary)
                Spacer()
                Toggle("재생 따라가기", isOn: $follow).toggleStyle(.checkbox).font(.caption)
            }.padding(.bottom, 4)
            ForEach(record.utts) { u in
                let on = currentUtt == u.id
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(Fmt.ts(u.s)).font(.caption.monospacedDigit()).foregroundStyle(on ? Color.accentColor : .secondary)
                        .frame(width: 44, alignment: .leading)
                    Text(record.speakerName(u.spk)).font(.callout.bold()).foregroundStyle(Palette.speaker(u.spk))
                        .frame(width: 64, alignment: .leading).lineLimit(1)
                    Text(u.t).font(.callout).foregroundStyle(u.suspect ? .secondary : .primary).italic(u.suspect)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                }
                .padding(.vertical, 3).padding(.horizontal, 6)
                .background(on ? Color.accentColor.opacity(0.14) : .clear, in: RoundedRectangle(cornerRadius: 5))
                .contentShape(Rectangle())
                .onTapGesture { player.play(audioURL, recordID: record.id, at: u.s) }
                .help(u.suspect ? "받아쓰기가 의심스러운 구간" : "\(Fmt.ts(u.s)) 부터 듣기")
                .id(u.id)
            }
            if record.utts.isEmpty { Text("받아쓴 문장이 없어요").foregroundStyle(.secondary) }
        }
    }

    /// 기록 → 회의록 (Claude 를 다시 부르지 않고, 이미 정리된 내용을 회의록 모양으로)
    func minutes(withTranscript: Bool) -> String {
        func who(_ n: String?) -> String { guard let n = n, !n.isEmpty else { return "" }; return n.count == 1 ? "화자 \(n)" : n }
        let people = mainSpeakers.map { $0.name == "미상" ? "화자 \($0.label)" : $0.name }
        var L = ["# \(record.title)", "",
                 "- 일시: \(record.date) (\(Fmt.duration(record.duration)))",
                 "- 참석: \(people.joined(separator: ", "))" + (record.speakers.count > mainSpeakers.count ? " 외" : ""),
                 "- 구분: \(record.source)" + (record.kind.isEmpty ? "" : " · \(record.kind)")
                    + (record.projects.isEmpty ? "" : " · " + record.projects.joined(separator: ", ")), ""]
        if let m = record.minutes {          // Opus 회의록이 있으면 그것을 본문으로
            L += [m.replacingOccurrences(of: "### ", with: "## ").replacingOccurrences(of: "#### ", with: "### "), ""]
            if withTranscript { L += ["## 전문"] + record.utts.map { "- [\(Fmt.ts($0.s))] \(record.speakerName($0.spk)): \($0.t)" } + [""] }
            L.append("_받아쓰기·화자 이름은 자동이라 틀릴 수 있어요._")
            return L.joined(separator: "\n")
        }
        if !record.summary.isEmpty { L += ["## 요약"] + record.summary.map { "- \($0)" } + [""] }
        let f = { (k: String) in record.fragments.filter { $0.kind == k } }
        if !f("결정").isEmpty { L += ["## 결정 사항"] + f("결정").map { "- \($0.text)" + (who($0.who).isEmpty ? "" : " (\(who($0.who)))") } + [""] }
        if !f("할 일").isEmpty {
            L += ["## 할 일", "| 할 일 | 담당 | 기한 |", "|---|---|---|"]
            L += f("할 일").map { "| \($0.text) | \(who($0.who).isEmpty ? "미정" : who($0.who)) | \($0.due ?? "-") |" } + [""]
        }
        if !f("미결 질문").isEmpty { L += ["## 미결 질문"] + f("미결 질문").map { "- \($0.text)" } + [""] }
        if !f("사실").isEmpty { L += ["## 참고"] + f("사실").map { "- \($0.text)" } + [""] }
        if !f("아이디어").isEmpty { L += ["## 아이디어"] + f("아이디어").map { "- \($0.text)" } + [""] }
        if withTranscript {
            L += ["## 전문"] + record.utts.map { "- [\(Fmt.ts($0.s))] \(record.speakerName($0.spk)): \($0.t)" } + [""]
        }
        L.append("_받아쓰기·화자 이름은 자동이라 틀릴 수 있어요._")
        return L.joined(separator: "\n")
    }

    /// Claude 데스크톱(내 계정)에서 이 기록의 회의록으로 아티팩트를 만들게 한다. Claude 가 업무 비서 연결(work-assistant)로 기록을 읽는다.
    func shareToClaude() {
        // DS · 회의록 틀은 문구에 넣지 않는다. 업무 비서 연결이 준다(minutes_html: 틀로 그린 완성본, doc_guide: 문서 DS 안내). 원본은 tools/doc-ds/gen.py
        let prompt = "업무 비서(work-assistant 연결)의 minutes_html 로 기록 \(record.id) 회의록을 받아서, 업무 비서 문서 DS · 회의록 틀대로 만든 그 HTML 을 고치지 말고 그대로 HTML 아티팩트로 만들어 줘. Claude Docs 는 쓰지 마."
        NSPasteboard.general.clearContents(); NSPasteboard.general.setString(prompt, forType: .string)
        var c = URLComponents(string: "claude://claude.ai/new")!; c.queryItems = [URLQueryItem(name: "q", value: prompt)]
        if let u = c.url, NSWorkspace.shared.open(u) {
            store.flash("Claude 에 요청을 넣었어요. 안 보이면 입력창에 ⌘V 로 붙여 넣고 보내세요")
        } else {
            NSWorkspace.shared.open(URL(fileURLWithPath: "/Applications/Claude.app"))
            store.flash("Claude 를 열었어요. 입력창에 ⌘V 로 붙여 넣고 보내세요")
        }
    }

    /// 공유용 회의록 HTML 한 파일(~/VoiceArchive/share/)을 만들어 브라우저로 연다. 메일·슬랙에 파일로 보내거나 PDF 로 저장
    func shareHTML() {
        let agent = store.agentState.deletingLastPathComponent()
        let p = Process()
        p.executableURL = agent.appendingPathComponent("venv/bin/python")
        p.arguments = ["-m", "va", "share", record.id]
        p.currentDirectoryURL = agent.appendingPathComponent("tools")
        var env = ProcessInfo.processInfo.environment; env["VA_KB"] = store.kb.path; env["VA_HOME"] = agent.path; env["VA_QUIET"] = "1"
        p.environment = env
        let out = Pipe(); p.standardOutput = out; p.standardError = Pipe()
        DispatchQueue.global().async {
            do { try p.run() } catch { DispatchQueue.main.async { store.flash("공유 파일을 만들지 못했어요") }; return }
            let data = out.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
            let path = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines).components(separatedBy: "\n").last ?? ""
            DispatchQueue.main.async {
                if path.hasSuffix(".html"), FileManager.default.fileExists(atPath: path) {
                    NSWorkspace.shared.open(URL(fileURLWithPath: path))
                    NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                    store.flash("공유용 파일을 만들었어요: share 폴더")
                } else { store.flash("공유 파일을 만들지 못했어요: \(path.prefix(60))") }
            }
        }
    }

    func copy(_ text: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
        copied = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { copied = false }
    }

    func saveMinutes() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "\(record.day) \(record.title) 회의록.md"
        panel.directoryURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Downloads")
        if panel.runModal() == .OK, let url = panel.url {
            try? minutes(withTranscript: false).write(to: url, atomically: true, encoding: .utf8)
            store.flash("저장했어요: \(url.lastPathComponent)")
        }
    }

    func copyTranscript() {
        let head = "\(record.title) (\(record.date) \(record.source))\n\n"
        let body = record.utts.map { "[\(Fmt.ts($0.s))] \(record.speakerName($0.spk)): \($0.t)" }.joined(separator: "\n")
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(head + body, forType: .string)
        copied = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { copied = false }
    }
}

struct SpeakerChip: View {
    @EnvironmentObject var store: Store
    let record: Record
    let speaker: SpeakerInfo
    @LState private var editing = false
    @LState private var name = ""

    var body: some View {
        Button { name = speaker.name == "미상" ? "" : speaker.name; editing = true } label: {
            HStack(spacing: 4) {
                Circle().fill(Palette.speaker(speaker.label)).frame(width: 8, height: 8)
                Text("\(speaker.label) \(speaker.name)").font(.callout)
                Text(speaker.confidence).font(.caption2).foregroundStyle(Palette.confidence(speaker.confidence))
            }
            .padding(.horizontal, 8).padding(.vertical, 3)
            .background(.quaternary.opacity(0.5), in: Capsule())
        }
        .buttonStyle(.plain)
        .help("\(speaker.confidence) · \(speaker.basis)\n눌러서 이름 고치기")
        .popover(isPresented: $editing, arrowEdge: .bottom) {
            VStack(alignment: .leading, spacing: 10) {
                Text("화자 \(speaker.label) 이름").font(.headline)
                Text("지금: \(speaker.name) (\(speaker.confidence) · \(speaker.basis))").font(.caption).foregroundStyle(.secondary)
                TextField("이름 (나 = 내 목소리)", text: $name).textFieldStyle(.roundedBorder).frame(width: 240)
                    .onSubmit(save)
                HStack {
                    Button("나") { name = "나" }
                    ForEach(suggestions, id: \.self) { s in Button(s) { name = s } }
                }.controlSize(.small)
                Text("고치면 이 목소리를 배워서 지난 기록까지 바로잡아요.").font(.caption).foregroundStyle(.secondary)
                HStack { Spacer(); Button("저장", action: save).keyboardShortcut(.defaultAction).disabled(name.trimmingCharacters(in: .whitespaces).isEmpty) }
            }.padding(14)
        }
    }

    var suggestions: [String] {
        Array(store.entities.filter { $0.folder == "people" && $0.name != "나" }.map { $0.name }.prefix(4))
    }

    func save() {
        store.rename(record: record, label: speaker.label, to: name)
        editing = false
    }
}

struct PlayerBar: View {
    @EnvironmentObject var store: Store
    @EnvironmentObject var player: Player
    let record: Record

    var body: some View {
        let mine = player.recordID == record.id
        let url = store.url(record.audio)
        let exists = FileManager.default.fileExists(atPath: url.path)
        HStack(spacing: 12) {
            Button { player.toggle(url, recordID: record.id) } label: {
                Image(systemName: mine && player.playing ? "pause.circle.fill" : "play.circle.fill").font(.system(size: 26))
            }
            .buttonStyle(.plain).foregroundStyle(.tint).disabled(!exists)
            .keyboardShortcut(.space, modifiers: [])
            Text(Fmt.ts(mine ? player.time : 0)).font(.caption.monospacedDigit()).frame(width: 48, alignment: .trailing)
            Slider(value: Binding(get: { mine ? player.time : 0 }, set: { player.seek($0) }),
                   in: 0...max(mine ? player.duration : record.duration, 1))
                .disabled(!mine)
            Text(Fmt.ts(mine ? player.duration : record.duration)).font(.caption.monospacedDigit()).frame(width: 48, alignment: .leading)
            Menu("\(String(format: "%g", player.rate))배") {
                ForEach([0.75, 1.0, 1.25, 1.5, 2.0], id: \.self) { r in Button("\(String(format: "%g", r))배") { player.setRate(Float(r)) } }
            }.menuStyle(.borderlessButton).frame(width: 60)
            if !exists { Text("원본 음성 없음").font(.caption).foregroundStyle(.secondary) }
        }
        .padding(.horizontal, 16).padding(.vertical, 8)
        .background(.bar)
    }
}
