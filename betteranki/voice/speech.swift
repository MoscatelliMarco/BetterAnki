import AVFoundation
import Foundation
import Speech

if #available(macOS 26, *) {
    let code = CommandLine.arguments[2]
    let terms = Array(CommandLine.arguments.dropFirst(3))
    let requested = code.isEmpty ? Locale.current : Locale(identifier: code)
    guard let locale = await DictationTranscriber.supportedLocale(equivalentTo: requested) else {
        FileHandle.standardError.write(Data("Apple Speech does not support this language.".utf8))
        exit(1)
    }
    do {
        let transcriber = DictationTranscriber(locale: locale, preset: .shortDictation)
        if let assets = try await AssetInventory.assetInstallationRequest(supporting: [transcriber]) {
            try await assets.downloadAndInstall()
        }
        let audio = try AVAudioFile(forReading: URL(fileURLWithPath: CommandLine.arguments[1]))
        let context = AnalysisContext()
        if !terms.isEmpty {
            context.contextualStrings[.general] = terms
        }
        let analyzer = SpeechAnalyzer(modules: [transcriber])
        try await analyzer.setContext(context)
        let results = Task {
            for try await part in transcriber.results {
                print(String(part.text.characters))
            }
        }
        try await analyzer.start(inputAudioFile: audio, finishAfterFile: true)
        try await results.value
    } catch {
        FileHandle.standardError.write(Data(error.localizedDescription.utf8))
        exit(1)
    }
} else { exit(1) }
