// Keep the microphone and system playback on Apple's echo-cancelled I/O path.
// Qt polls a short FIFO so no Python or UI code runs on the audio thread.
import AVFoundation

private final class VoiceInput {
    let engine = AVAudioEngine()
    private let lock = NSLock()
    private var pending = Data()

    func start() throws -> Bool {
        let mic = engine.inputNode
        guard mic.inputFormat(forBus: 0).sampleRate > 0 else { return false }
        try mic.setVoiceProcessingEnabled(true)
        if #available(macOS 14, *) {
            mic.voiceProcessingOtherAudioDuckingConfiguration = .init(
                enableAdvancedDucking: false, duckingLevel: .min)
        }
        let format = mic.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0,
              let mono = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000,
                                       channels: 1, interleaved: true),
              let converter = AVAudioConverter(from: format, to: mono) else { return false }
        mic.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
            let frames = Double(buffer.frameLength) * mono.sampleRate / format.sampleRate
            guard let self, let output = AVAudioPCMBuffer(pcmFormat: mono,
                    frameCapacity: AVAudioFrameCount(frames.rounded(.up)) + 32) else { return }
            var supplied = false
            let result = converter.convert(to: output, error: nil) { _, status in
                if supplied { status.pointee = .noDataNow; return nil }
                supplied = true
                status.pointee = .haveData
                return buffer
            }
            guard result != .error, let samples = output.int16ChannelData else { return }
            let bytes = Int(output.frameLength) * 2
            self.lock.lock()
            self.pending.append(Data(bytes: samples[0], count: bytes))
            if self.pending.count > 32000 { self.pending.removeFirst(self.pending.count - 32000) }
            self.lock.unlock()
        }
        try engine.start()
        return true
    }

    func read(_ destination: UnsafeMutablePointer<UInt8>, _ capacity: Int) -> Int {
        guard engine.isRunning else { return -1 }
        lock.lock()
        defer { lock.unlock() }
        let length = min(capacity, pending.count)
        pending.copyBytes(to: destination, count: length)
        pending.removeFirst(length)
        return length
    }
}

@_cdecl("ba_input_open")
public func openInput() -> UnsafeMutableRawPointer? {
    let input = VoiceInput()
    guard (try? input.start()) == true else { return nil }
    return Unmanaged.passRetained(input).toOpaque()
}

@_cdecl("ba_input_read")
public func readInput(_ handle: UnsafeMutableRawPointer, _ bytes: UnsafeMutablePointer<UInt8>,
                      _ capacity: Int) -> Int {
    Unmanaged<VoiceInput>.fromOpaque(handle).takeUnretainedValue().read(bytes, capacity)
}

@_cdecl("ba_input_close")
public func closeInput(_ handle: UnsafeMutableRawPointer) {
    let input = Unmanaged<VoiceInput>.fromOpaque(handle).takeRetainedValue()
    input.engine.stop()
    input.engine.inputNode.removeTap(onBus: 0)
}
