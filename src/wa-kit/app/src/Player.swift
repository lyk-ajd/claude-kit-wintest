import Foundation
import AVFoundation

/// 기록 음성 재생. 문장을 누르면 그 시각부터.
final class Player: NSObject, ObservableObject, AVAudioPlayerDelegate {
    static let shared = Player()

    @Published var recordID: String?
    @Published var playing = false
    @Published var time: Double = 0
    @Published var duration: Double = 0
    @Published var rate: Float = 1
    @Published var error: String?

    private var p: AVAudioPlayer?
    private var timer: Timer?

    func load(_ url: URL, recordID id: String) -> Bool {
        if recordID == id, p != nil { return true }
        stop()
        guard FileManager.default.fileExists(atPath: url.path) else { error = "원본 음성이 없어요"; recordID = id; return false }
        do {
            let ap = try AVAudioPlayer(contentsOf: url)
            ap.enableRate = true
            ap.rate = rate
            ap.delegate = self
            ap.prepareToPlay()
            p = ap; recordID = id; duration = ap.duration; time = 0; error = nil
            return true
        } catch {
            self.error = "음성을 열지 못했어요"; recordID = id
            return false
        }
    }

    func play(_ url: URL, recordID id: String, at t: Double? = nil) {
        guard load(url, recordID: id), let p = p else { return }
        if let t = t { p.currentTime = max(0, min(t, p.duration - 0.05)); time = p.currentTime }
        p.play(); playing = true
        startTimer()
    }

    func toggle(_ url: URL, recordID id: String) {
        if recordID == id, let p = p, p.isPlaying { p.pause(); playing = false; return }
        play(url, recordID: id)
    }

    func seek(_ t: Double) {
        guard let p = p else { return }
        p.currentTime = max(0, min(t, p.duration)); time = p.currentTime
    }

    func setRate(_ r: Float) {
        rate = r; p?.rate = r
    }

    func stop() {
        p?.stop(); p = nil; playing = false; timer?.invalidate(); timer = nil
    }

    private func startTimer() {
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in
            guard let self = self, let p = self.p else { return }
            self.time = p.currentTime
            if !p.isPlaying && self.playing { self.playing = false }
        }
    }

    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        DispatchQueue.main.async { self.playing = false; self.time = self.duration }
    }
}
