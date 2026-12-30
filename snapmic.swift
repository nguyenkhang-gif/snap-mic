// Búng tay = bật/tắt mic của Claude Desktop (Cmd+D). Đọc "submit" ở cuối câu hoặc vỗ tay = gửi.
// Chạy: ./snapmic.sh [start | stop | dry-run | status]
import AVFoundation
import AppKit
import CoreAudio
import SoundAnalysis

// Chỉnh theo mic/phòng của bạn: chạy --dry-run để xem số đo.
let minConfidence = 0.6      // độ chắc của bộ phân loại
let minPeak: Float = 0.08    // tiếng nhỏ hơn mức này bị bỏ qua
let noiseRatio: Float = 6    // phải to gấp mấy lần tiếng nền
// let doubleGap = 0.7       // búng 2 cái = gửi (đã thay bằng chữ "submit")
let cooldown = 0.4           // lờ tiếng động ngay sau một cử chỉ (dội âm)
let submitPause = 1.0        // chữ "submit" phải đứng yên ở cuối ô nhập ngần này giây
let window = 0.5             // cửa sổ phân loại (giây), ngắn nhất Apple cho phép
let sendWindow = 30.0        // chỉ gửi nếu Claude vừa ghi âm trong ngần này giây

let idleLimit = 180.0        // không đụng phím/chuột ngần này giây thì nhả mic

let claudeBundle = "com.anthropic.claudefordesktop"
let focusBundle = claudeBundle // app được đưa lên khi búng tay lúc đang ở app khác (đổi bundle id nếu muốn)

// MARK: - Nhận diện cử chỉ (thuần logic, có selftest)

enum Gesture { case toggle, send }

struct Detector {
    struct Onset { let t: Double; let peak: Float; var label: String? }
    var onsets: [Onset] = []
    var mutedUntil = 0.0

    mutating func hit(_ t: Double, _ peak: Float) {
        if t >= mutedUntil { onsets.append(Onset(t: t, peak: peak)) }
    }

    // Nhãn chỉ gán cho tiếng to nhất trong cửa sổ, để tiếng nói nhỏ cạnh cái búng không thành "búng 2 cái".
    mutating func classify(from: Double, to: Double, label: String) {
        let inside = onsets.indices.filter { onsets[$0].t >= from && onsets[$0].t < to }
        if let i = inside.max(by: { onsets[$0].peak < onsets[$1].peak }) { onsets[i].label = label }
    }

    mutating func decide(now: Double) -> Gesture? {
        onsets.removeAll { $0.label == nil && now - $0.t > window + 0.3 }
        guard onsets.contains(where: { $0.label != nil }) else { return nil }
        let result: Gesture = onsets.contains { $0.label == "clapping" } ? .send : .toggle
        // Bản cũ (búng 2 cái = gửi):
        // if clap || known.dropFirst().contains(where: { $0.t - first.t <= doubleGap }) { .send }
        // else if now - first.t > doubleGap && không còn tiếng chưa nhãn trong khoảng đó { .toggle }
        onsets = []
        mutedUntil = now + cooldown
        return result
    }
}

func endsWithSubmit(_ text: String) -> Bool {
    // Cho phép vài từ đệm sau "submit" (log thật: "Submit." đổi ngay thành "submit. Okay.").
    text.range(of: #"\bsubmit\b([\s\p{P}]+(okay|ok|nha|nhé|đi|ạ))*[\s\p{P}]*$"#,
               options: [.regularExpression, .caseInsensitive]) != nil
}

// Mở mic khi bạn còn ngồi đó (hoặc Claude đang thu): búng từ app khác phải nghe được.
func shouldListen(idle: Double, recording: Bool) -> Bool {
    recording || idle < idleLimit
    // Bản cũ, nhả mic khi Claude khuất: front && (recording || idle < idleLimit)
}

func idleSeconds() -> Double {
    CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: CGEventType(rawValue: ~0)!) // ~0 = mọi loại input
}

func selftest() {
    precondition(shouldListen(idle: 5, recording: false), "đang dùng máy")
    precondition(!shouldListen(idle: idleLimit + 1, recording: false), "rảnh lâu")
    precondition(shouldListen(idle: idleLimit + 1, recording: true), "đang đọc dài")
    func run(_ hits: [(Double, Float, String?)]) -> [Gesture] {
        var d = Detector(), out: [Gesture] = []
        for step in 0..<300 {
            let now = Double(step) * 0.01
            for h in hits where Int((h.0 * 100).rounded()) == step { d.hit(h.0, h.1) }
            // bộ phân loại trả nhãn trễ 0.2s sau tiếng động
            for h in hits where Int((h.0 * 100).rounded()) + 20 == step {
                if let l = h.2 { d.classify(from: h.0 - 0.05, to: h.0 + 0.05, label: l) }
            }
            if let g = d.decide(now: now) { out.append(g) }
        }
        return out
    }
    let s = "finger_snapping", c = "clapping"
    precondition(run([(0.5, 0.3, s)]) == [.toggle], "1 cái búng")
    precondition(run([(0.5, 0.3, s), (1.6, 0.3, s)]) == [.toggle, .toggle], "2 lần búng cách 1s đều được tính")
    precondition(run([(0.5, 0.3, s), (0.8, 0.3, s)]) == [.toggle], "dội âm ngay sau không tính")
    precondition(endsWithSubmit("làm giúp tôi. Submit."), "submit ở cuối")
    precondition(!endsWithSubmit("nút submit bị lỗi") && !endsWithSubmit("resubmit"), "submit giữa câu")
    precondition(run([(0.5, 0.3, c)]) == [.send], "vỗ tay")
    precondition(run([(0.5, 0.3, nil), (1.0, 0.3, nil)]) == [], "tiếng ồn không nhãn")
    precondition(run([(0.5, 0.3, s), (0.8, 0.1, nil)]) == [.toggle], "tiếng nói sau cái búng")
    precondition(run([(0.5, 0.3, c), (0.8, 0.3, c)]) == [.send], "vỗ 2 lần chỉ gửi 1 lần")

    var d = Detector()
    d.hit(0.3, 0.1); d.hit(0.5, 0.4)
    d.classify(from: 0.2, to: 0.7, label: s)
    precondition(d.onsets[0].label == nil && d.onsets[1].label == s, "chỉ gán tiếng to nhất")
    precondition(["submit. Okay.", "Submit đi nha.", "submit nhé\n"].allSatisfy(endsWithSubmit), "từ đệm sau submit")
    precondition(!endsWithSubmit("submit không work."), "còn nói tiếp thì không gửi")
    print("selftest OK")
}

// MARK: - Trạng thái máy

func audioProperty<T>(_ id: AudioObjectID, _ selector: AudioObjectPropertySelector, _ value: inout T) -> Bool {
    var address = AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal,
                                             mElement: kAudioObjectPropertyElementMain)
    var size = UInt32(MemoryLayout<T>.size)
    return withUnsafeMutablePointer(to: &value) { AudioObjectGetPropertyData(id, &address, 0, nil, &size, $0) } == noErr
}

// Các tiến trình của Claude Desktop đang đăng ký với CoreAudio, và có đang thu mic không.
func claudeAudioProcesses() -> [(bundle: String, recording: Bool)] {
    let system = AudioObjectID(kAudioObjectSystemObject)
    var address = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyProcessObjectList,
                                             mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(system, &address, 0, nil, &size) == noErr else { return [] }
    var ids = [AudioObjectID](repeating: 0, count: Int(size) / MemoryLayout<AudioObjectID>.size)
    guard AudioObjectGetPropertyData(system, &address, 0, nil, &size, &ids) == noErr else { return [] }
    return ids.compactMap { id in
        var bundle: Unmanaged<CFString>?
        var running: UInt32 = 0
        guard audioProperty(id, kAudioProcessPropertyBundleID, &bundle),
              let name = bundle?.takeRetainedValue() as String?, name.hasPrefix(claudeBundle),
              audioProperty(id, kAudioProcessPropertyIsRunningInput, &running) else { return nil }
        return (name, running != 0)
    }
}

func claudeIsRecording() -> Bool { claudeAudioProcesses().contains { $0.recording } }

var axEnabled = Set<pid_t>()
func enableAX(_ pid: pid_t) { // Electron chỉ lộ cây AX sau khi bật cờ này (cần ~2s ở lần đầu)
    if axEnabled.insert(pid).inserted {
        AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), "AXManualAccessibility" as CFString, kCFBooleanTrue)
    }
}

// Chữ trong ô đang có con trỏ của Claude; nil nếu con trỏ không ở ô nhập hoặc Claude không ở trên màn hình.
func composerText(of pid: pid_t) -> String? {
    enableAX(pid)
    let app = AXUIElementCreateApplication(pid)
    var element: CFTypeRef?, role: CFTypeRef?, value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(app, kAXFocusedUIElementAttribute as CFString, &element) == .success,
          AXUIElementCopyAttributeValue(element as! AXUIElement, kAXRoleAttribute as CFString, &role) == .success,
          role as? String == kAXTextAreaRole,
          AXUIElementCopyAttributeValue(element as! AXUIElement, kAXValueAttribute as CFString, &value) == .success
    else { return nil }
    return value as? String
}

func press(_ key: CGKeyCode, _ flags: CGEventFlags = []) {
    for down in [true, false] {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)
        event?.flags = flags
        event?.post(tap: .cghidEventTap)
    }
}

// MARK: - Hành động

let keyD: CGKeyCode = 2, keyReturn: CGKeyCode = 36
var lastRecording: Date?

func claudeFrontmost() -> NSRunningApplication? {
    let app = NSWorkspace.shared.frontmostApplication
    return app?.bundleIdentifier == claudeBundle ? app : nil
}

var sending = false // đang chờ chữ để bấm Enter: búng lúc này sẽ bật lại mic

func focusTarget() {
    let open = Process()
    open.executableURL = URL(fileURLWithPath: "/usr/bin/open") // activate() từ app chạy ngầm hay bị macOS lờ
    open.arguments = ["-b", focusBundle]
    try? open.run()
}

func act(_ gesture: Gesture) {
    guard !sending else { return print("  skipped: already sending") }
    switch gesture {
    case .toggle:
        if claudeFrontmost() != nil {
            print("  → Cmd+D (toggle mic)")
            return press(keyD, .maskCommand)
        }
        print("  → bringing \(focusBundle) to the front")
        focusTarget()
        // gọi Claude lên thì bật mic luôn, trừ khi nó đang thu sẵn
        guard focusBundle == claudeBundle, !claudeIsRecording() else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
            guard claudeFrontmost() != nil else { return print("  mic not started: Claude is not in front yet") }
            print("  → Cmd+D (start mic)")
            press(keyD, .maskCommand)
        }
    case .send:
        guard claudeFrontmost() != nil else { return print("  not sending: Claude is not in front") }
        let recording = claudeIsRecording()
        guard recording || (lastRecording.map { -$0.timeIntervalSinceNow < sendWindow } ?? false) else {
            return print("  not sending: no recent recording")
        }
        if recording { press(keyD, .maskCommand) }
        lastRecording = nil // mỗi lần ghi âm chỉ gửi 1 lần
        sending = true
        // shortcut: chờ cố định cho chữ hiện ra, tăng lên nếu bị gửi thiếu chữ.
        DispatchQueue.main.asyncAfter(deadline: .now() + (recording ? 1.5 : 0)) {
            sending = false
            // Enter chỉ khi con trỏ ở ô nhập, để không bấm nhầm nút Allow của hộp xin quyền.
            guard let app = claudeFrontmost(), composerText(of: app.processIdentifier) != nil else {
                return print("  not sending: cursor is not in Claude's input box")
            }
            print("  → Enter (send)")
            press(keyReturn)
        }
    }
}

func setMic(_ on: Bool) {
    guard claudeIsRecording() != on else { return }
    if on || claudeFrontmost() != nil { return act(.toggle) }
    // tắt khi Claude đang khuất: đưa lên rồi mới bấm
    focusTarget()
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
        if claudeFrontmost() != nil, claudeIsRecording() { press(keyD, .maskCommand) }
    }
}

// MARK: - Chữ "submit"

var submitText: String?          // nội dung đang kết thúc bằng "submit"
var submitSince = Date()
var submitted = false

// Claude tự chép giọng nói vào ô nhập, nên chỉ cần đọc ô đó.
var lastSeenState = ""

func watchSubmit(dryRun: Bool) {
    let recent = lastRecording.map { -$0.timeIntervalSinceNow < sendWindow } ?? false // gõ tay thì không gửi
    guard recent || dryRun else { return } // không dùng mic thì không đụng tới cây AX của Claude
    if dryRun {
        let state: String
        if let app = claudeFrontmost() {
            let text = composerText(of: app.processIdentifier)
            state = "mic \(claudeIsRecording() ? "recording" : "off") | " + (text.map { "input: «\($0.suffix(50))»" } ?? "cursor not in the input box")
        } else {
            state = "Claude is not in front"
        }
        if state != lastSeenState { print("[\(state)]"); lastSeenState = state }
    }
    guard let app = claudeFrontmost(), let text = composerText(of: app.processIdentifier), endsWithSubmit(text) else {
        submitText = nil
        submitted = false
        return
    }
    if text != submitText {
        submitText = text
        submitSince = Date()
        print("  saw \"submit\", sending after \(submitPause)s without changes…")
    }
    guard !submitted, recent, -submitSince.timeIntervalSinceNow >= submitPause else { return }
    submitted = true
    print("SEND (heard \"submit\")")
    if !dryRun { act(.send) }
}

// Khởi động lại chính nó (chạy ngầm nên không ai thấy để bật lại).
func restartSelf() -> Never {
    print("Microphone changed, restarting…")
    sleep(1)
    execv(CommandLine.arguments[0], CommandLine.unsafeArgv)
    exit(1) // chỉ tới đây khi chạy bằng `swift snapmic.swift`
}

// MARK: - Nghe mic

final class Listener: NSObject, SNResultsObserving {
    let engine = AVAudioEngine()
    let queue = DispatchQueue(label: "snapmic")
    let dryRun: Bool
    var detector = Detector()
    var analyzer: SNAudioStreamAnalyzer!
    var frames: AVAudioFramePosition = 0
    var noise: Float = 0.005
    var lastOnset = -1.0
    // Chỉ phân loại quanh tiếng động: lúc im lặng không chạy mạng nơ-ron.
    var preroll: [(AVAudioPCMBuffer, AVAudioFramePosition)] = []
    var feedUntil = 0.0
    var fed: AVAudioFramePosition = 0       // số mẫu đã đưa vào bộ phân loại
    var nextReal: AVAudioFramePosition = 0
    var segments: [(from: Double, shift: Double)] = []

    var format: AVAudioFormat?              // chỉ có sau khi start() thành công

    init(dryRun: Bool) { self.dryRun = dryRun }

    // Claude khuất thì nhả mic: đỡ tốn CoreAudio và máy vẫn tự ngủ được.
    func setListening(_ on: Bool) {
        guard let format, on != engine.isRunning else { return }
        if on {
            guard engine.inputNode.outputFormat(forBus: 0) == format else { restartSelf() } // đổi mic lúc đang nghỉ
            do { try engine.start() } catch { return print("Could not reopen the mic:", error) }
        } else {
            engine.stop()
            queue.async { self.preroll = []; self.detector.onsets = []; self.feedUntil = 0 }
        }
        print(on ? "[listening]" : "[idle: mic released]")
    }

    func start() throws {
        let format = engine.inputNode.outputFormat(forBus: 0)
        analyzer = SNAudioStreamAnalyzer(format: format)
        let request = try SNClassifySoundRequest(classifierIdentifier: .version1)
        request.windowDuration = CMTime(seconds: window, preferredTimescale: 16000)
        request.overlapFactor = 0.75
        try analyzer.add(request, withObserver: self)
        // shortcut: installTap bị đánh dấu cũ từ macOS 27 nhưng vẫn chạy; đổi API khi bị gỡ.
        engine.inputNode.installTap(onBus: 0, bufferSize: 4800, format: format) { buffer, _ in
            self.queue.async { self.process(buffer) }
        }
        try engine.start()
        self.format = format
    }

    func process(_ buffer: AVAudioPCMBuffer) {
        guard let samples = buffer.floatChannelData?[0] else { return }
        let rate = buffer.format.sampleRate
        let block = Int(rate / 100), count = Int(buffer.frameLength)
        for start in stride(from: 0, to: count, by: block) {
            var peak: Float = 0
            for i in start..<min(start + block, count) { peak = max(peak, abs(samples[i])) }
            let t = Double(frames + AVAudioFramePosition(start)) / rate
            if peak > max(minPeak, noise * noiseRatio), t - lastOnset > 0.12 {
                lastOnset = t
                let ignored = t < detector.mutedUntil
                detector.hit(t, peak)
                feedUntil = t + window + 0.2
                if dryRun { print(String(format: "sound t=%.2f peak=%.2f%@", t, peak, ignored ? " (ignored)" : "")) }
            }
            noise = noise * 0.98 + min(peak, minPeak) * 0.02
        }
        if Double(frames) / rate < feedUntil {
            for (old, position) in preroll { feed(old, at: position) }
            preroll = []
            feed(buffer, at: frames)
        } else {
            preroll.append((buffer, frames))
            while preroll.reduce(0, { $0 + Int($1.0.frameLength) }) > Int(rate * window) { preroll.removeFirst() }
        }
        frames += AVAudioFramePosition(count)
        if let gesture = detector.decide(now: Double(frames) / rate) {
            print(gesture == .toggle ? "SNAP" : "SEND (clap)")
            if !dryRun { DispatchQueue.main.async { act(gesture) } }
        }
    }

    // Bộ phân loại coi luồng là liền mạch (đã thử: sau quãng ngắt mốc bị lệch), nên đưa mẫu liền nhau và tự quy đổi.
    func feed(_ buffer: AVAudioPCMBuffer, at position: AVAudioFramePosition) {
        let rate = buffer.format.sampleRate
        if position != nextReal || segments.isEmpty {
            segments.append((Double(fed) / rate, Double(position - fed) / rate))
            if segments.count > 8 { segments.removeFirst() }
        }
        analyzer.analyze(buffer, atAudioFramePosition: fed)
        fed += AVAudioFramePosition(buffer.frameLength)
        nextReal = position + AVAudioFramePosition(buffer.frameLength)
    }

    func request(_ request: SNRequest, didProduce result: SNResult) {
        guard let result = result as? SNClassificationResult else { return }
        let best = ["finger_snapping", "clapping"]
            .compactMap { result.classification(forIdentifier: $0) }
            .max { $0.confidence < $1.confidence }
        let start = result.timeRange.start.seconds, end = start + result.timeRange.duration.seconds
        queue.async {
            let shift = self.segments.last { $0.from < end }?.shift ?? 0
            let from = start + shift, to = end + shift
            guard let best, best.confidence >= minConfidence else {
                // Chạy thử: tiếng to mà không nhận ra thì in 3 phỏng đoán đầu (để chỉnh tiếng vỗ tay).
                if self.dryRun, self.detector.onsets.contains(where: { $0.label == nil && $0.t >= from && $0.t < to }) {
                    let guesses = result.classifications.prefix(3).map { String(format: "%@ %.2f", $0.identifier, $0.confidence) }
                    print("    guesses:", guesses.joined(separator: ", "))
                }
                return
            }
            if self.dryRun { print(String(format: "  heard %@ %.2f", best.identifier, best.confidence)) }
            self.detector.classify(from: from, to: to, label: best.identifier)
        }
    }
}

// MARK: - main

let args = CommandLine.arguments.dropFirst()
setvbuf(stdout, nil, _IOLBF, 0)

if args.contains("--selftest") {
    selftest()
    exit(0)
}

if args.contains("--status") {
    print("Accessibility permission:", AXIsProcessTrusted())
    print(String(format: "No keyboard/mouse input: %.1fs (mic released after %.0fs)", idleSeconds(), idleLimit))
    print("Claude audio processes:", claudeAudioProcesses())
    if let app = NSRunningApplication.runningApplications(withBundleIdentifier: claudeBundle).first {
        enableAX(app.processIdentifier)
        Thread.sleep(forTimeInterval: 2) // lần đầu Electron cần ~2s để dựng cây AX
        print("Claude input box:", composerText(of: app.processIdentifier).map { "«\($0.suffix(50))»" }
              ?? "unreadable (Claude must be on screen with the cursor in the input box)")
    }
    exit(0)
}

let dryRun = args.contains("--dry-run")
// Hand Scroll gửi SIGUSR1 mỗi lần thấy giơ 2 ngón: đổi trạng thái mic.
signal(SIGUSR1, SIG_IGN)
let micSignal = DispatchSource.makeSignalSource(signal: SIGUSR1, queue: .main)
micSignal.setEventHandler {
    print("GESTURE: toggle mic")
    if !dryRun { setMic(!claudeIsRecording()) }
}
micSignal.resume()
if !dryRun, !AXIsProcessTrustedWithOptions(["AXTrustedCheckOptionPrompt": true] as CFDictionary) {
    print("Enable Accessibility for your terminal (System Settings → Privacy & Security → Accessibility), then run again.")
    exit(1)
}
let listener = Listener(dryRun: dryRun)
AVCaptureDevice.requestAccess(for: .audio) { granted in
    DispatchQueue.main.async {
        guard granted else { print("No Microphone permission."); exit(1) }
        do { try listener.start() } catch { print("Could not open the mic:", error); exit(1) }
        print(dryRun ? "Listening (dry run, no keys pressed). Ctrl+C to stop." : "Listening. Ctrl+C to stop.")
    }
}
// Đổi mic (cắm tai nghe, AirPods) làm engine dừng.
NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: listener.engine, queue: .main) { _ in
    restartSelf()
}
if dryRun { print("Dry run, NO keys pressed: start the mic yourself (Cmd+D), then say a sentence ending in submit.") }
if dryRun, !AXIsProcessTrusted() { print("No Accessibility permission, so \"submit\" cannot be read.") }
Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { _ in
    // chạy trong app Hand Scroll: app bị buộc thoát thì không được ở lại nghe mic một mình
    if args.contains("--exit-with-parent"), getppid() == 1 { print("Hand Scroll quit, exiting too."); exit(0) }
    let recording = claudeIsRecording()
    if recording { lastRecording = Date() }
    if !dryRun { listener.setListening(shouldListen(idle: idleSeconds(), recording: recording)) } // chạy thử thì nghe luôn, để chỉnh ngưỡng
    watchSubmit(dryRun: dryRun)
}
RunLoop.main.run()
