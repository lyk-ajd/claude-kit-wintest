import SwiftUI

struct RootView: View {
    @EnvironmentObject var store: Store

    var body: some View {
        NavigationSplitView {
            List(selection: Binding(get: { store.tab }, set: { if let t = $0 { store.tab = t } })) {
                Section {
                    row(.today, badge: store.openTodos.count, urgent: !store.urgentTodos.isEmpty)
                    row(.records, badge: store.records.filter { $0.day == Fmt.today }.count)
                    row(.flows, badge: 0)
                    row(.ask, badge: 0)
                }
            }
            .listStyle(.sidebar)
            .safeAreaInset(edge: .bottom) { StatusFooter() }
            .navigationSplitViewColumnWidth(min: 190, ideal: 210, max: 260)
        } detail: {
            Group {
                switch store.tab {
                case .today: TodayView()
                case .records: RecordsPane()
                case .flows: WorkFlowsPane()
                case .reports: ReportsPane()
                case .ask: AskView()
                }
            }
            .overlay(alignment: .bottom) { ToastView() }
        }
        .environment(\.openURL, OpenURLAction { url in
            if url.scheme == "va" { store.open(url); return .handled }
            return .systemAction
        })
    }

    func row(_ t: Tab, badge: Int, urgent: Bool = false) -> some View {
        Label(t.title, systemImage: t.icon)
            .badge(badge > 0 ? Text("\(badge)").foregroundStyle(urgent ? .red : .secondary) : nil)
            .tag(t)
    }
}

struct StatusFooter: View {
    @EnvironmentObject var store: Store
    @LState private var tick = Date()
    let timer = Timer.publish(every: 5, on: .main, in: .common).autoconnect()

    var color: Color {
        guard store.status.installed, let d = store.status.lastCheck else { return .gray }
        let s = -d.timeIntervalSinceNow
        return s < 180 ? .green : (s < 900 ? .orange : .red)
    }

    var body: some View {
        let st = store.status
        VStack(alignment: .leading, spacing: 4) {
            Divider()
            HStack(spacing: 6) {
                Circle().fill(color).frame(width: 8, height: 8)
                Text(st.processing ? "정리하는 중…" : (!st.installed ? "자동 처리 꺼짐" : (st.lastCheck == nil ? "확인 시각 모름" : "확인 \(Fmt.ago(st.lastCheck))")))
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button { store.checkNow() } label: { Image(systemName: "arrow.clockwise") }
                    .buttonStyle(.borderless).help("새 녹음을 지금 확인 (보통은 1분마다 저절로)")
            }
            HStack(spacing: 8) {
                Text("오늘 정리 \(st.todayDone)건").font(.caption2).foregroundStyle(.secondary)
                if st.failedTotal > 0 {
                    Button { store.reveal("inbox/failed") } label: {
                        Label("실패 \(st.failedTotal)", systemImage: "exclamationmark.triangle.fill").font(.caption2)
                    }.buttonStyle(.borderless).foregroundStyle(.orange).help("처리하지 못한 녹음 폴더 열기")
                }
            }
        }
        .padding(.horizontal, 12).padding(.bottom, 8)
        .id(tick)
        .onReceive(timer) { tick = $0 }
    }
}

struct ToastView: View {
    @EnvironmentObject var store: Store
    var body: some View {
        if let t = store.toast {
            Text(t).font(.callout).padding(.horizontal, 14).padding(.vertical, 8)
                .background(.regularMaterial, in: Capsule()).shadow(radius: 4).padding(.bottom, 18)
                .transition(.move(edge: .bottom).combined(with: .opacity))
                .animation(.easeOut, value: store.toast)
        }
    }
}

// 작은 표시들
struct Chip: View {
    let text: String
    var color: Color = .secondary
    var body: some View {
        Text(text).font(.caption).lineLimit(1)
            .padding(.horizontal, 6).padding(.vertical, 1)
            .background(color.opacity(0.13), in: Capsule())
            .foregroundStyle(color)
    }
}

enum Palette {
    static let speakers: [Color] = [.blue, .orange, .green, .purple, .pink, .teal, .brown, .indigo]
    static func speaker(_ label: String) -> Color {
        guard let c = label.unicodeScalars.first?.value, c >= 65 else { return .gray }
        return speakers[Int(c - 65) % speakers.count]
    }
    static func source(_ s: String) -> (String, Color) {
        switch s {
        case "통화": return ("phone.fill", .green)
        case "회의": return ("person.3.fill", .blue)
        default: return ("mic.fill", .orange)
        }
    }
    static func confidence(_ c: String) -> Color { c == "확정" ? .green : (c == "추정" ? .orange : .gray) }
}

struct EmptyHint: View {
    let icon: String
    let title: String
    let sub: String
    var body: some View {
        VStack(spacing: 8) {
            Image(systemName: icon).font(.system(size: 34)).foregroundStyle(.tertiary)
            Text(title).font(.headline)
            Text(sub).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }.frame(maxWidth: .infinity, maxHeight: .infinity).padding()
    }
}

/// 넘치면 다음 줄로 내리는 배치 (화자·분류 칩)
struct FlowLayout: Layout {
    var spacing: CGFloat = 6
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let maxW = proposal.width ?? .infinity
        var x: CGFloat = 0, y: CGFloat = 0, rowH: CGFloat = 0, w: CGFloat = 0
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if x > 0 && x + s.width > maxW { x = 0; y += rowH + spacing; rowH = 0 }
            x += s.width + spacing; rowH = max(rowH, s.height); w = max(w, x - spacing)
        }
        return CGSize(width: maxW.isFinite ? maxW : w, height: y + rowH)
    }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = b.minX, y = b.minY, rowH: CGFloat = 0
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if x > b.minX && x + s.width > b.maxX { x = b.minX; y += rowH + spacing; rowH = 0 }
            v.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(s))
            x += s.width + spacing; rowH = max(rowH, s.height)
        }
    }
}
