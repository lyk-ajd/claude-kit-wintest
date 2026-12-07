import SwiftUI

/// 할 일: 기한별 묶음(기한 지남 → 오늘 → 내일 → 날짜별 → 기한 없음).
/// 묶음 안에서는 끌어서 순서(우선순위) 바꾸기, 오른쪽 끝 버튼으로 기한 넣기·고치기, 누르면 간단 설명, "자세히"를 켜면 줄 아래에 근거.
struct TodayView: View {
    @EnvironmentObject var store: Store
    @LState private var newText = ""
    @LState private var hasDue = false
    @LState private var due = Date()
    @LState private var showDone = false
    @LState private var editing: TodoItem?

    var body: some View {
        VStack(spacing: 0) {
            header
            Divider()
            if store.todos.isEmpty && store.loaded {
                EmptyHint(icon: "checklist", title: "아직 할 일이 없어요",
                          sub: "녹음에서 \"제가 할게요\", \"~해야지\" 같은 말이 나오면 여기에 저절로 쌓여요.\n위 칸에 직접 적어도 돼요.")
            } else {
                List {
                    ForEach(groups) { g in
                        Section {
                            ForEach(g.items) { t in TodoRow(item: t, onEdit: { editing = t }, inGroup: true).tag(t.id) }
                                .onMove { store.moveInGroup(g.items.map(\.id), from: $0, to: $1) }
                        } header: {
                            HStack(alignment: .firstTextBaseline, spacing: 8) {
                                Text(g.title).font(.headline).foregroundStyle(g.color)
                                if !g.sub.isEmpty { Text(g.sub).font(.subheadline).foregroundStyle(.secondary) }
                                Spacer()
                                Text("\(g.items.count)").font(.subheadline.monospacedDigit()).foregroundStyle(.secondary)
                            }
                            .padding(.top, 6)
                        }
                    }
                    let done = store.todos.filter { $0.done }
                    if !done.isEmpty {
                        Section {
                            if showDone { ForEach(done) { t in TodoRow(item: t, onEdit: { editing = t }) } }
                        } header: {
                            Button { withAnimation { showDone.toggle() } } label: {
                                HStack(spacing: 4) {
                                    Image(systemName: showDone ? "chevron.down" : "chevron.right").font(.caption)
                                    Text("끝난 일 \(done.count)")
                                }.font(.subheadline.bold()).foregroundStyle(.secondary)
                            }.buttonStyle(.plain)
                        }
                    }
                }
                .listStyle(.inset)
            }
        }
        .sheet(item: $editing) { t in TodoEditSheet(item: t) }
        .navigationTitle("할 일")
    }

    var header: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text("할 일").font(.title2.bold())
                Text(Fmt.date(Fmt.today).map { Fmt.prettyFmt.string(from: $0) } ?? Fmt.today).foregroundStyle(.secondary)
                let urgent = store.urgentTodos.count
                if urgent > 0 { Chip(text: "기한 오늘·지남 \(urgent)", color: .red) }
                Spacer()
                Text("\(store.openTodos.count)개").font(.callout).foregroundStyle(.secondary)
                Toggle("자세히", isOn: $store.showDetail).toggleStyle(.switch).controlSize(.small)
                    .help("켜면 줄마다 아래에 근거 회의·시각·그때 한 말이 보여요")
            }
            HStack(spacing: 8) {
                Image(systemName: "plus.circle.fill").foregroundStyle(.tint)
                TextField("할 일 추가 (예: 견적서 보내기)", text: $newText).textFieldStyle(.plain).onSubmit(add)
                Toggle("기한", isOn: $hasDue).toggleStyle(.checkbox)
                DatePicker("", selection: $due, displayedComponents: .date).labelsHidden().disabled(!hasDue).frame(width: 110)
                Button("추가", action: add).disabled(newText.trimmingCharacters(in: .whitespaces).isEmpty)
                    .keyboardShortcut(.defaultAction)
            }
            .padding(8).background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
        }
        .padding(16)
    }

    func add() {
        store.add(text: newText, due: hasDue ? Fmt.dayFmt.string(from: due) : nil)
        newText = ""; hasDue = false
    }

    struct DueGroup: Identifiable {
        let id: String, title: String, sub: String, color: Color, items: [TodoItem]
    }

    /// 열린 할 일을 기한별로. 묶음 안 순서는 사용자가 끌어서 정한 순서(orderedOpen)
    var groups: [DueGroup] {
        var overdue: [TodoItem] = [], none: [TodoItem] = [], byDay: [String: [TodoItem]] = [:]
        for t in store.orderedOpen {
            guard let d = t.due, let n = Fmt.daysFromToday(d) else { none.append(t); continue }
            if n < 0 { overdue.append(t) } else { byDay[d, default: []].append(t) }
        }
        var out: [DueGroup] = []
        if !overdue.isEmpty { out.append(DueGroup(id: "overdue", title: "기한 지남", sub: "", color: .red, items: overdue)) }
        for d in byDay.keys.sorted() {
            let n = Fmt.daysFromToday(d) ?? 99
            let short = Fmt.date(d).map { Fmt.shortFmt.string(from: $0) } ?? d
            out.append(DueGroup(id: d, title: n == 0 ? "오늘" : (n == 1 ? "내일" : short),
                                sub: n <= 1 ? short : (n < 7 ? "\(n)일 뒤" : ""), color: n == 0 ? .orange : .primary, items: byDay[d]!))
        }
        if !none.isEmpty { out.append(DueGroup(id: "none", title: "기한 없음", sub: "", color: .secondary, items: none)) }
        return out
    }
}

struct TodoRow: View {
    @EnvironmentObject var store: Store
    let item: TodoItem
    var onEdit: () -> Void = {}
    var compact = false
    var inGroup = false      // 기한 묶음 안: 기한 글자는 묶음 제목에 있으니 오른쪽은 달력 버튼만(지난 기한은 'N일 지남')
    @LState private var confirmDelete = false
    @LState private var showInfo = false
    @LState private var editDue = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .center, spacing: 10) {
                Button { store.toggle(item) } label: {
                    Image(systemName: item.done ? "checkmark.circle.fill" : "circle")
                        .font(.system(size: compact ? 15 : 17)).foregroundStyle(item.done ? .green : .secondary)
                }.buttonStyle(.plain).help(item.done ? "다시 열기" : "끝냄")
                Text(item.text).strikethrough(item.done).foregroundStyle(item.done ? .secondary : .primary)
                    .font(compact ? .callout : .body).lineLimit(compact ? 1 : 2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                    .onTapGesture { if !compact { showInfo = true } }
                    .popover(isPresented: $showInfo, arrowEdge: .bottom) { TodoInfo(item: item, onEdit: { showInfo = false; onEdit() }) }
                if !item.done { dueChip }
                else if let d = item.doneAt, !compact { Text("✅ \(Fmt.dueLabel(d) == "오늘" ? "오늘" : d)").font(.caption).foregroundStyle(.secondary) }
            }
            if store.showDetail && !compact { detail.padding(.leading, 27) }
        }
        .padding(.vertical, compact ? 1 : 4)
        .contextMenu {
            Button(item.done ? "다시 열기" : "끝냄") { store.toggle(item) }
            Button("자세히 보기") { showInfo = true }
            Button("고치기…") { onEdit() }
            Button("기한 정하기…") { editDue = true }
            Divider()
            Button("지우기 (안 하기로 함)", role: .destructive) { confirmDelete = true }
        }
        .confirmationDialog("이 할 일을 지울까요?", isPresented: $confirmDelete) {
            Button("지우기", role: .destructive) { store.remove(item) }
        } message: { Text("\"\(item.text)\"\n안 하기로 한 일로 기록돼요(되돌리려면 다시 추가).") }
    }

    var dueChip: some View {
        let n = item.due.flatMap { Fmt.daysFromToday($0) } ?? 99
        let iconOnly = inGroup && item.due != nil && n >= 0
        let color: Color = (item.due == nil || iconOnly) ? .secondary : (n < 0 ? .red : (n == 0 ? .orange : (n <= 3 ? .blue : .secondary)))
        return Button { editDue = true } label: {
            HStack(spacing: 3) {
                Image(systemName: "calendar").font(.caption2)
                if !iconOnly { Text(item.due.map { Fmt.dueLabel($0) } ?? "기한").font(.caption.monospacedDigit()) }
            }
            .padding(.horizontal, 7).padding(.vertical, 2)
            .background(color.opacity((item.due == nil || iconOnly) ? 0.08 : 0.14), in: Capsule())
            .foregroundStyle(color)
        }
        .buttonStyle(.plain)
        .help(item.due == nil ? "기한 정하기" : "기한 \(item.due!) · 눌러서 바꾸기")
        .popover(isPresented: $editDue, arrowEdge: .bottom) { DueEditor(item: item) { editDue = false } }
    }

    /// "자세히": 줄 아래 한두 줄, 회색 작은 글씨
    var detail: some View {
        let ev = store.evidence(item)
        let m = store.todoMeta[item.id]
        return VStack(alignment: .leading, spacing: 2) {
            ForEach(Array(ev.prefix(1).enumerated()), id: \.offset) { _, e in
                Button { store.openRecord(e.recordID, ts: e.ts) } label: {
                    HStack(alignment: .firstTextBaseline, spacing: 5) {
                        Image(systemName: "waveform").font(.caption2)
                        Text(e.title).lineLimit(1)
                        if let ts = e.ts { Text(ts).monospacedDigit() }
                        if let q = e.quote { Text("“\(q)”").italic().lineLimit(1) }
                    }.font(.caption).foregroundStyle(.secondary)
                }.buttonStyle(.plain).help("이 회의의 이 시각부터 듣기")
            }
            let bits = [m?.created.map { "생긴 날 \(Fmt.date($0).map { Fmt.shortFmt.string(from: $0) } ?? $0)" },
                        (m?.mentions ?? 1) > 1 ? "언급 \(m!.mentions)번" : nil,
                        item.ownerGuess ? "담당 추정" : nil, item.isNew ? "정리 대기" : nil,
                        item.type.flatMap { $0 == "개인" ? nil : "#\($0)" }].compactMap { $0 }
            if !bits.isEmpty { Text(bits.joined(separator: " · ")).font(.caption2).foregroundStyle(.tertiary) }
        }
    }
}

/// 할 일을 눌렀을 때: 간단 설명
struct TodoInfo: View {
    @EnvironmentObject var store: Store
    let item: TodoItem
    var onEdit: () -> Void

    var body: some View {
        let ev = store.evidence(item)
        let m = store.todoMeta[item.id]
        VStack(alignment: .leading, spacing: 10) {
            Text(item.text).font(.headline).fixedSize(horizontal: false, vertical: true)
            Grid(alignment: .leading, horizontalSpacing: 10, verticalSpacing: 4) {
                row("기한", item.due.map { "\($0) (\(Fmt.dueLabel($0)))" } ?? "없음")
                if let r = item.requestedBy ?? m?.requestedBy { row("요청한 사람", r) }
                if let t = item.type ?? m?.type { row("종류", t) }
                if let c = m?.created { row("생긴 날", c) }
                if (m?.mentions ?? 1) > 1 { row("언급", "\(m!.mentions)번") }
                if item.ownerGuess { row("담당", "나 (추정)") }
            }.font(.callout)
            if !ev.isEmpty {
                Divider()
                Text("근거").font(.caption.bold()).foregroundStyle(.secondary)
                ForEach(Array(ev.enumerated()), id: \.offset) { _, e in
                    Button { store.openRecord(e.recordID, ts: e.ts) } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            HStack(spacing: 6) {
                                Image(systemName: "play.circle").foregroundStyle(.tint)
                                Text(e.title).font(.callout.weight(.medium))
                                if let ts = e.ts { Text(ts).font(.caption.monospacedDigit()).foregroundStyle(.secondary) }
                            }
                            if let q = e.quote { Text("“\(q)”").font(.caption).foregroundStyle(.secondary).italic().lineLimit(3) }
                        }.contentShape(Rectangle())
                    }.buttonStyle(.plain)
                }
            }
            HStack {
                Button("고치기…", action: onEdit)
                Spacer()
                Button(item.done ? "다시 열기" : "끝냄") { store.toggle(item) }.keyboardShortcut(.defaultAction)
            }.controlSize(.small)
        }
        .padding(14).frame(width: 380)
    }

    @ViewBuilder func row(_ k: String, _ v: String) -> some View {
        GridRow { Text(k).foregroundStyle(.secondary); Text(v) }
    }
}

/// 기한 넣기·고치기·없애기
struct DueEditor: View {
    @EnvironmentObject var store: Store
    let item: TodoItem
    var done: () -> Void
    @LState private var date = Date()

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(item.due == nil ? "기한 정하기" : "기한 바꾸기").font(.headline)
            HStack(spacing: 6) {
                ForEach([("오늘", 0), ("내일", 1), ("모레", 2), ("다음 주", 7)], id: \.0) { label, d in
                    Button(label) { set(Calendar.current.date(byAdding: .day, value: d, to: Date())!) }
                }
            }.controlSize(.small)
            DatePicker("", selection: $date, displayedComponents: .date).datePickerStyle(.graphical).labelsHidden()
            HStack {
                if item.due != nil { Button("기한 없애기", role: .destructive) { save(nil) } }
                Spacer()
                Button("저장") { set(date) }.keyboardShortcut(.defaultAction)
            }.controlSize(.small)
        }
        .padding(14).frame(width: 300)
        .onAppear { if let d = item.due.flatMap(Fmt.date) { date = d } }
    }

    func set(_ d: Date) { save(Fmt.dayFmt.string(from: d)) }
    func save(_ due: String?) { store.update(item, text: item.text, due: due); done() }
}

struct TodoEditSheet: View {
    @EnvironmentObject var store: Store
    @Environment(\.dismiss) var dismiss
    let item: TodoItem
    @LState private var text = ""
    @LState private var hasDue = false
    @LState private var due = Date()

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("할 일 고치기").font(.headline)
            TextField("할 일", text: $text, axis: .vertical).textFieldStyle(.roundedBorder).lineLimit(1...4)
            HStack {
                Toggle("기한", isOn: $hasDue).toggleStyle(.checkbox)
                DatePicker("", selection: $due, displayedComponents: .date).labelsHidden().disabled(!hasDue)
                Spacer()
            }
            Text("고친 문구·기한은 다음 정리 때도 그대로 지켜져요.").font(.caption).foregroundStyle(.secondary)
            HStack {
                Spacer()
                Button("취소") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("저장") {
                    store.update(item, text: text, due: hasDue ? Fmt.dayFmt.string(from: due) : nil); dismiss()
                }.keyboardShortcut(.defaultAction).disabled(text.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        }
        .padding(20).frame(width: 440)
        .onAppear {
            text = item.text
            if let d = item.due, let x = Fmt.date(d) { hasDue = true; due = x }
        }
    }
}
