import SwiftUI
import AppKit

// ── 리포트 ─────────────────────────────────────────────────
struct ReportsPane: View {
    @EnvironmentObject var store: Store
    var body: some View {
        HSplitView {
            List(selection: $store.selectedReport) {
                ForEach(store.reports) { r in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(Fmt.dayHeader(r.date)).font(.body.weight(.medium))
                        Text(r.title).font(.caption).foregroundStyle(.secondary)
                    }.tag(r.path)
                }
            }
            .listStyle(.inset)
            .frame(minWidth: 180, idealWidth: 210, maxWidth: 300)
            Group {
                if let p = store.selectedReport, let text = try? String(contentsOfFile: p, encoding: .utf8) {
                    ScrollView {
                        MDView(text: text).padding(20).frame(maxWidth: 860, alignment: .leading).frame(maxWidth: .infinity)
                    }
                } else {
                    EmptyHint(icon: "doc.text", title: "리포트가 아직 없어요", sub: "매일 아침 08:30 에 할 일 리포트가 생겨요.")
                }
            }
            .frame(minWidth: 420, maxWidth: .infinity, maxHeight: .infinity)
        }
        .navigationTitle("리포트")
    }
}

// ── 업무 흐름 (11-08) ────────────────────────────────────────
// 여러 회의에 걸친 일 하나 = 흐름 하나. 왼쪽 목록(진행 중 · 끝남), 오른쪽 흐름 한 장(flows/<이름>.md). 쓰기는 파이프라인만 한다.
struct WorkFlowsPane: View {
    @EnvironmentObject var store: Store
    var body: some View {
        HSplitView {
            List(selection: $store.selectedFlow) {
                let live = store.flows.filter { !$0.done }, done = store.flows.filter { $0.done }
                Section { ForEach(live) { row($0) } } header: { Text("진행 중 \(live.count)") }
                if !done.isEmpty { Section { ForEach(done) { row($0) } } header: { Text("끝남 \(done.count)") } }
            }
            .listStyle(.sidebar)
            .frame(minWidth: 220, idealWidth: 270, maxWidth: 360)
            Group {
                if let p = store.selectedFlow, let text = try? String(contentsOfFile: p, encoding: .utf8) {
                    ScrollView {
                        MDView(text: WorkFlowsPane.body(text)).padding(20).frame(maxWidth: 860, alignment: .leading).frame(maxWidth: .infinity)
                    }
                } else {
                    EmptyHint(icon: "point.3.connected.trianglepath.dotted", title: "업무 흐름이 아직 없어요",
                              sub: "녹음이 정리되면 Claude 가 결정 · 할 일 · 미결을 여러 회의에 걸친 일 단위로 묶어요.")
                }
            }
            .frame(minWidth: 420, maxWidth: .infinity, maxHeight: .infinity)
        }
        .navigationTitle("흐름")
    }

    func row(_ f: FlowPage) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 6) {
                Text(f.name).font(.body.weight(.medium)).lineLimit(1)
                if f.sensitive == "전부" { Chip(text: "민감", color: .red) }
            }
            Text("기록 \(f.records.count)건 · 마지막 \(Fmt.dayHeader(String(f.updated.prefix(10))))").font(.caption).foregroundStyle(.secondary)
            if !f.state.isEmpty { Text(f.state).font(.caption).foregroundStyle(.secondary).lineLimit(2) }
        }
        .padding(.vertical, 2)
        .tag(f.path)
    }

    /// 머리말(--- … ---)은 빼고 본문만
    static func body(_ text: String) -> String {
        guard text.hasPrefix("---\n"), let r = text.range(of: "\n---\n", range: text.index(text.startIndex, offsetBy: 4)..<text.endIndex) else { return text }
        return String(text[r.upperBound...])
    }
}

// ── 물어보기 ───────────────────────────────────────────────
struct AskView: View {
    @EnvironmentObject var store: Store
    @EnvironmentObject var asker: Asker
    @LState private var tick = Date()
    @LState private var copiedKey = ""          // 방금 복사한 것(q-<id> · a-<id>), 1.5초 "복사했어요"
    @FocusState private var focused: Bool
    let timer = Timer.publish(every: 1, on: .main, in: .common).autoconnect()

    let examples = ["이번 주 내 할 일 알려줘", "최근에 정한 결정 중 아직 안 된 것", "어제 회의에서 나온 이야기 정리", "요즘 가장 많이 나온 프로젝트는?"]

    var body: some View {
        VStack(spacing: 0) {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        if asker.history.isEmpty {
                            VStack(alignment: .leading, spacing: 10) {
                                Text("쌓인 녹음 지식에 물어보세요").font(.title3.bold())
                                Text("Claude 가 ~/VoiceArchive 를 읽기만 해서 답하고, 근거 기록을 붙여요. 근거를 누르면 그 기록의 그 시각으로 가요.")
                                    .foregroundStyle(.secondary)
                                HStack { ForEach(examples, id: \.self) { e in Button(e) { store.askDraft = e } } }.controlSize(.small)
                            }.padding(.top, 30)
                        }
                        ForEach(asker.history) { qa in bubble(qa).id(qa.id) }
                    }
                    .padding(20).frame(maxWidth: 860, alignment: .leading).frame(maxWidth: .infinity)
                }
                .onChange(of: asker.history) { _, h in if let l = h.last { withAnimation { proxy.scrollTo(l.id, anchor: .bottom) } } }
                .onAppear { if let l = asker.history.last { proxy.scrollTo(l.id, anchor: .bottom) } }
            }
            Divider()
            HStack(alignment: .bottom, spacing: 8) {
                ZStack(alignment: .topLeading) {
                    if store.askDraft.isEmpty {
                        Text("예: 접수 화면 개편 회의에서 정한 것과 내 할 일은?  (Enter 보내기 · Shift+Enter 줄바꿈)")
                            .foregroundStyle(.tertiary).padding(.top, 1).padding(.leading, 5).allowsHitTesting(false)
                    }
                    TextEditor(text: $store.askDraft)
                        .font(.body).scrollContentBackground(.hidden).focused($focused)
                        .frame(minHeight: 22, maxHeight: 110).fixedSize(horizontal: false, vertical: true)
                        .onKeyPress(.return, phases: .down) { press in
                            if press.modifiers.contains(.shift) || press.modifiers.contains(.option) { return .ignored }   // 줄바꿈
                            send(); return .handled
                        }
                }
                if asker.running {
                    Button("멈추기") { asker.cancel() }
                } else {
                    Button("보내기", action: send).keyboardShortcut(.return, modifiers: .command)
                        .disabled(store.askDraft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .padding(12).background(.bar)
            .overlay(alignment: .bottomTrailing) {
                Text(asker.engineLabel).font(.caption2).foregroundStyle(.tertiary).padding(.trailing, 14).padding(.bottom, 2)
            }
        }
        .navigationTitle("물어보기")
        .toolbar {
            if !asker.history.isEmpty { Button { asker.clear() } label: { Label("대화 지우기", systemImage: "trash") }.help("물어본 기록 지우기") }
        }
        .onAppear {
            focused = true; asker.refreshAccount()
            if let q = Store.arg("--ask"), !Asker.autoAsked { Asker.autoAsked = true; asker.ask(q) }   // 시험용
        }
        .onReceive(timer) { tick = $0 }
    }

    func send() {
        let q = store.askDraft
        guard !q.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, !asker.running else { return }
        store.askDraft = ""
        asker.ask(q)
    }

    @ViewBuilder func bubble(_ qa: QA) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .center, spacing: 6) {
                Spacer(minLength: 80)
                copyButton("q-\(qa.id)", help: "질문 복사") { MDRender.copy(NSAttributedString(string: qa.q)) }
                Text(qa.q).textSelection(.enabled).padding(10)
                    .background(Color.accentColor.opacity(0.15), in: RoundedRectangle(cornerRadius: 10))
            }
            if qa.a.isEmpty {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("기록을 찾아 읽는 중… \(Int(Date().timeIntervalSince(qa.at)))초").foregroundStyle(.secondary).id(tick)
                }
            } else {
                VStack(alignment: .leading, spacing: 6) {
                    MDView(text: qa.a, compact: true, color: qa.failed ? .systemRed : nil)
                    HStack(spacing: 10) {
                        Text(qa.failed ? "실패" : "\(qa.seconds)초").font(.caption2).foregroundStyle(.tertiary)
                        copyButton("a-\(qa.id)", label: "복사", help: "답 전체 복사(근거 링크는 글자로)") {
                            MDRender.copy(MDRender.cached(qa.a, compact: true, record: nil, color: nil, version: store.records.count,
                                                          title: { store.title(for: $0) }))
                        }
                    }
                }
                .padding(12).frame(maxWidth: .infinity, alignment: .leading)
                .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 10))
            }
        }
    }
}

extension AskView {
    /// 복사 버튼: 누르면 1.5초 동안 "복사했어요"
    func copyButton(_ key: String, label: String? = nil, help: String, _ run: @escaping () -> Void) -> some View {
        Button {
            run(); copiedKey = key
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { if copiedKey == key { copiedKey = "" } }
        } label: {
            let on = copiedKey == key
            if let l = label { Label(on ? "복사했어요" : l, systemImage: on ? "checkmark" : "doc.on.doc").font(.caption) }
            else { Image(systemName: on ? "checkmark" : "doc.on.doc").font(.caption) }
        }
        .buttonStyle(.borderless).foregroundStyle(.secondary).help(help)
    }
}

// ── 메뉴 막대 ──────────────────────────────────────────────
struct MenuBarView: View {
    @EnvironmentObject var store: Store
    @Environment(\.openWindow) var openWindow

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("업무 비서").font(.headline)
                Spacer()
                Circle().fill(store.status.lastCheck.map { -$0.timeIntervalSinceNow < 180 ? Color.green : .orange } ?? .gray)
                    .frame(width: 8, height: 8)
                Text("확인 \(Fmt.ago(store.status.lastCheck))").font(.caption).foregroundStyle(.secondary)
            }
            let urgent = store.urgentTodos
            let shown = urgent.isEmpty ? Array(store.openTodos.filter { $0.priority == "높음" }.prefix(5)) : Array(urgent.prefix(6))
            VStack(alignment: .leading, spacing: 4) {
                Text(urgent.isEmpty ? "중요한 할 일" : "급한 할 일 (오늘·지남)").font(.caption.bold()).foregroundStyle(.secondary)
                if shown.isEmpty { Text("급한 일 없음 👍").font(.callout).foregroundStyle(.secondary) }
                ForEach(shown) { t in TodoRow(item: t, compact: true) }
                Text("열린 할 일 \(store.openTodos.count)개").font(.caption).foregroundStyle(.secondary)
            }
            Divider()
            VStack(alignment: .leading, spacing: 4) {
                Text("최근 기록").font(.caption.bold()).foregroundStyle(.secondary)
                ForEach(store.records.prefix(4)) { r in
                    Button { show(); store.openRecord(r.id, ts: nil, play: false) } label: {
                        HStack(spacing: 6) {
                            Image(systemName: Palette.source(r.source).0).foregroundStyle(Palette.source(r.source).1).frame(width: 14)
                            Text(r.title).lineLimit(1)
                            Spacer()
                            Text(Fmt.dayHeader(r.day) == "오늘" ? r.time : Fmt.dayHeader(r.day)).font(.caption).foregroundStyle(.secondary)
                        }.contentShape(Rectangle())
                    }.buttonStyle(.plain)
                }
                if store.records.isEmpty { Text("아직 없음").font(.callout).foregroundStyle(.secondary) }
            }
            Divider()
            HStack {
                Button("창 열기") { show() }.keyboardShortcut("o")
                Button("물어보기") { show(); store.tab = .ask }
                Spacer()
                Button { store.checkNow() } label: { Image(systemName: "arrow.clockwise") }.help("새 녹음 지금 확인")
                Button { NSApp.terminate(nil) } label: { Image(systemName: "power") }.help("앱 끄기")
            }.controlSize(.small)
        }
        .padding(14).frame(width: 340)
    }

    func show() {
        openWindow(id: "main")
        NSApp.activate(ignoringOtherApps: true)
    }
}
