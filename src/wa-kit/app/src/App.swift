import SwiftUI
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationWillFinishLaunching(_ n: Notification) {
        // 이미 떠 있으면 그 앱을 앞으로 내고 끝낸다 (로그인 실행 + 직접 실행이 겹칠 때)
        let me = ProcessInfo.processInfo.processIdentifier
        if !CommandLine.arguments.contains("--kb"),          // 시험 저장소로 띄울 때는 설치본과 같이 떠도 된다
           let id = Bundle.main.bundleIdentifier,
           let other = NSRunningApplication.runningApplications(withBundleIdentifier: id).first(where: { $0.processIdentifier != me }) {
            other.activate()
            exit(0)
        }
    }
    func applicationDidFinishLaunching(_ n: Notification) {
        // 로그인 자동 실행이면 창은 닫고 Dock·메뉴 막대에만 둔다 (Dock 아이콘을 누르면 열림)
        guard Store.launchedAtLogin else { return }
        for d in [0.2, 0.8] {
            DispatchQueue.main.asyncAfter(deadline: .now() + d) {
                NSApp.windows.filter { $0.isVisible && $0.canBecomeMain }.forEach { $0.close() }
            }
        }
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    // Dock 아이콘을 눌렀는데 창이 없으면(로그인 때 창 없이 떴거나 창을 닫았을 때) 창을 연다
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { NotificationCenter.default.post(name: .openMainWindow, object: nil) }
        return true
    }
}

extension Notification.Name { static let openMainWindow = Notification.Name("openMainWindow") }

/// 메뉴 막대 아이콘: 늘 살아 있는 뷰라서 "창 열기" 알림을 여기서 받는다
struct MenuBarLabel: View {
    @ObservedObject var store: Store
    @Environment(\.openWindow) var openWindow
    var body: some View {
        let n = store.urgentTodos.count
        HStack(spacing: 2) {
            Image(systemName: n > 0 ? "waveform.badge.exclamationmark" : "waveform")
            if n > 0 { Text("\(n)") }
        }
        .onReceive(NotificationCenter.default.publisher(for: .openMainWindow)) { _ in
            openWindow(id: "main"); NSApp.activate(ignoringOtherApps: true)
        }
    }
}

@main
struct VoiceArchiveApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject private var store = Store.shared
    @StateObject private var player = Player.shared
    @StateObject private var asker = Asker.shared

    var body: some Scene {
        Window("업무 비서", id: "main") {
            RootView()
                .environmentObject(store).environmentObject(player).environmentObject(asker)
                .frame(minWidth: 960, minHeight: 600)
        }
        .defaultSize(width: 1240, height: 800)
        .defaultLaunchBehavior(Store.launchedAtLogin ? .suppressed : .presented)
        .commands {
            CommandGroup(after: .sidebar) {
                Button("오늘 할 일") { store.tab = .today }.keyboardShortcut("1")
                Button("기록") { store.tab = .records }.keyboardShortcut("2")
                Button("물어보기") { store.tab = .ask }.keyboardShortcut("3")
                Divider()
                Button("새 녹음 지금 확인") { store.checkNow() }.keyboardShortcut("r")
            }
        }

        MenuBarExtra {
            MenuBarView().environmentObject(store).environmentObject(player).environmentObject(asker)
        } label: {
            MenuBarLabel(store: store)
        }
        .menuBarExtraStyle(.window)
    }
}
