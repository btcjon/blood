import AVFoundation
import Foundation
import Speech

func authLabel(_ status: SFSpeechRecognizerAuthorizationStatus) -> String {
    switch status {
    case .notDetermined: return "notDetermined"
    case .denied: return "denied"
    case .restricted: return "restricted"
    case .authorized: return "authorized"
    @unknown default: return "unknown"
    }
}

func jsonEscape(_ s: String) -> String {
    return s
        .replacingOccurrences(of: "\\", with: "\\\\")
        .replacingOccurrences(of: "\"", with: "\\\"")
        .replacingOccurrences(of: "\n", with: "\\n")
        .replacingOccurrences(of: "\r", with: "\\r")
}

func eprint(_ msg: String) {
    if let data = (msg + "\n").data(using: .utf8) {
        FileHandle.standardError.write(data)
    }
}

func runCheck(localeId: String) -> Int32 {
    let locale = Locale(identifier: localeId)
    let recognizer = SFSpeechRecognizer(locale: locale)
    let available = recognizer?.isAvailable ?? false
    let onDevice = recognizer?.supportsOnDeviceRecognition ?? false
    let auth = authLabel(SFSpeechRecognizer.authorizationStatus())
    let hasMic = AVCaptureDevice.default(for: .audio) != nil
    let out = "{\"locale\":\"\(jsonEscape(localeId))\",\"available\":\(available),\"supportsOnDevice\":\(onDevice),\"speechAuth\":\"\(auth)\",\"hasMicInput\":\(hasMic)}"
    print(out)
    return 0
}

func requestAuthIfNeeded() -> SFSpeechRecognizerAuthorizationStatus {
    let current = SFSpeechRecognizer.authorizationStatus()
    if current != .notDetermined {
        return current
    }
    let sem = DispatchSemaphore(value: 0)
    var result: SFSpeechRecognizerAuthorizationStatus = .notDetermined
    SFSpeechRecognizer.requestAuthorization { status in
        result = status
        sem.signal()
    }
    _ = sem.wait(timeout: .now() + 20)
    return result
}

func transcribeFile(path: String, localeId: String) -> Int32 {
    let url = URL(fileURLWithPath: path)
    guard FileManager.default.fileExists(atPath: url.path) else {
        eprint("audio file not found: \(path)")
        return 1
    }
    let auth = requestAuthIfNeeded()
    guard auth == .authorized else {
        eprint("speech recognition permission not granted (\(authLabel(auth)))")
        return 1
    }
    guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: localeId)), recognizer.isAvailable else {
        eprint("speech recognizer unavailable for locale: \(localeId)")
        return 1
    }

    let request = SFSpeechURLRecognitionRequest(url: url)
    request.shouldReportPartialResults = false
    if recognizer.supportsOnDeviceRecognition {
        request.requiresOnDeviceRecognition = true
    }

    let sem = DispatchSemaphore(value: 0)
    var finalText = ""
    var errMsg: String?

    let task = recognizer.recognitionTask(with: request) { result, error in
        if let error = error {
            errMsg = error.localizedDescription
            sem.signal()
            return
        }
        if let result = result, result.isFinal {
            finalText = result.bestTranscription.formattedString
            sem.signal()
        }
    }

    let waitResult = sem.wait(timeout: .now() + 45)
    if waitResult == .timedOut {
        task.cancel()
        eprint("speech transcription timed out")
        return 1
    }
    if let errMsg = errMsg, finalText.isEmpty {
        eprint("speech transcription failed: \(errMsg)")
        return 1
    }
    print(finalText)
    return 0
}

func recordSeconds(seconds: Int, localeId: String) -> Int32 {
    let clamped = max(1, min(30, seconds))
    let auth = requestAuthIfNeeded()
    guard auth == .authorized else {
        eprint("speech recognition permission not granted (\(authLabel(auth)))")
        return 1
    }
    guard AVCaptureDevice.default(for: .audio) != nil else {
        eprint("no audio input microphone detected")
        return 1
    }
    guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: localeId)), recognizer.isAvailable else {
        eprint("speech recognizer unavailable for locale: \(localeId)")
        return 1
    }

    let audioEngine = AVAudioEngine()
    let request = SFSpeechAudioBufferRecognitionRequest()
    request.shouldReportPartialResults = true
    if recognizer.supportsOnDeviceRecognition {
        request.requiresOnDeviceRecognition = true
    }

    let inputNode = audioEngine.inputNode
    let format = inputNode.outputFormat(forBus: 0)
    inputNode.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
        request.append(buffer)
    }

    do {
        audioEngine.prepare()
        try audioEngine.start()
    } catch {
        inputNode.removeTap(onBus: 0)
        eprint("failed to start AVAudioEngine: \(error.localizedDescription)")
        return 1
    }

    let sem = DispatchSemaphore(value: 0)
    var bestText = ""
    var errMsg: String?

    let task = recognizer.recognitionTask(with: request) { result, error in
        if let result = result {
            bestText = result.bestTranscription.formattedString
            if result.isFinal {
                sem.signal()
                return
            }
        }
        if let error = error {
            errMsg = error.localizedDescription
            sem.signal()
        }
    }

    DispatchQueue.global().asyncAfter(deadline: .now() + .seconds(clamped)) {
        if audioEngine.isRunning {
            audioEngine.stop()
            inputNode.removeTap(onBus: 0)
        }
        request.endAudio()
    }

    let waitResult = sem.wait(timeout: .now() + Double(clamped) + 5.0)
    if audioEngine.isRunning {
        audioEngine.stop()
        inputNode.removeTap(onBus: 0)
    }
    if waitResult == .timedOut {
        task.cancel()
    }
    if bestText.isEmpty, let errMsg = errMsg {
        eprint("dictation failed: \(errMsg)")
        return 1
    }
    print(bestText)
    return 0
}

let args = CommandLine.arguments
guard args.count >= 2 else {
    eprint("usage: blood-t3-voice --check [locale] | --transcribe-file <path> [locale] | --record-seconds <n> [locale]")
    exit(2)
}

switch args[1] {
case "--check":
    let locale = args.count >= 3 ? args[2] : "en-US"
    exit(runCheck(localeId: locale))
case "--transcribe-file":
    guard args.count >= 3 else {
        eprint("usage: blood-t3-voice --transcribe-file <path> [locale]")
        exit(2)
    }
    let locale = args.count >= 4 ? args[3] : "en-US"
    exit(transcribeFile(path: args[2], localeId: locale))
case "--record-seconds":
    guard args.count >= 3, let secs = Int(args[2]) else {
        eprint("usage: blood-t3-voice --record-seconds <seconds> [locale]")
        exit(2)
    }
    let locale = args.count >= 4 ? args[3] : "en-US"
    exit(recordSeconds(seconds: secs, localeId: locale))
default:
    eprint("unknown mode: \(args[1])")
    exit(2)
}
