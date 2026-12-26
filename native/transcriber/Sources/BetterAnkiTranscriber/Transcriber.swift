import FluidAudio
import Foundation

@main
struct Transcriber {
    static func main() async {
        do {
            try await run()
        } catch {
            let message = (error as NSError).localizedDescription
            FileHandle.standardError.write(Data("FluidAudio: \(message)\n".utf8))
            exit(EXIT_FAILURE)
        }
    }

    @MainActor
    private static func run() async throws {
        AppLogger.minimumLevel = .error
        let args = CommandLine.arguments
        guard args.count == 5, ["install", "recognize"].contains(args[1]) else {
            throw CocoaError(.fileReadInvalidFileName)
        }
        let installing = args[1] == "install"
        let directory = URL(fileURLWithPath: args[3], isDirectory: true)
        let language = args[4]

        if args[2] == "parakeet-ultra" {
            let modelPath = directory.appendingPathComponent(Repo.parakeetUltra.folderName)
            if installing {
                _ = try await AsrModels.download(to: modelPath, version: .ultra)
            }
            let models = try AsrModels.loadLocal(from: modelPath, version: .ultra)
            if !installing {
                let manager = AsrManager(models: models)
                var lastTerms: [String] = []
                try await serve { url, terms in
                    let usable = terms.filter { $0.filter(\.isLetter).count >= 3 }
                    if usable != lastTerms {
                        await manager.setCustomVocabulary(usable.map { CustomVocabularyTerm(text: $0) })
                        lastTerms = usable
                    }
                    var state = TdtDecoderState.make()
                    return try await manager.transcribe(
                        url, decoderState: &state, language: Language(rawValue: language)
                    ).text
                }
            }
        } else {
            let model: CohereAsrConfig.Model
            switch args[2] {
            case "cohere-2":
                model = .transcribe2
            case "cohere-2-nano":
                model = .transcribe2Nano
            default:
                throw CocoaError(.fileReadUnsupportedScheme)
            }
            if installing {
                try await ModelHub.download(model.repo, to: directory, variant: "base")
            }
            let path = directory.appendingPathComponent(model.repo.folderName)
            let models = try await CoherePipeline.loadModels(
                encoderDir: path, decoderDir: path, vocabDir: path, model: model, wordTimestamps: false
            )
            if !installing {
                let pipeline = CoherePipeline()
                try await serve { url, _ in
                    let audio = try AudioConverter().resampleAudioFile(path: url.path)
                    return try await pipeline.transcribeLong(
                        audio: audio, models: models, language: CohereAsrConfig.Language(rawValue: language)
                    ).text
                }
            }
        }
    }

    private struct Request: Decodable {
        let path: String
        let terms: [String]?
    }

    @MainActor
    private static func serve(_ transcribe: (URL, [String]) async throws -> String) async throws {
        let output = FileHandle.standardOutput
        try output.write(contentsOf: Data("ready\n".utf8))
        while let line = readLine() {
            let data = Data(line.utf8)
            let path: String
            let terms: [String]
            if let req = try? JSONDecoder().decode(Request.self, from: data) {
                path = req.path
                terms = req.terms ?? []
            } else {
                path = try JSONDecoder().decode(String.self, from: data)
                terms = []
            }
            let text = try await transcribe(URL(fileURLWithPath: path), terms)
            try output.write(contentsOf: JSONEncoder().encode(text) + Data([10]))
        }
    }
}
