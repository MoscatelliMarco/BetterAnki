// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "BetterAnkiTranscriber",
    platforms: [.macOS(.v15)],
    dependencies: [
        .package(
            url: "https://github.com/FluidInference/FluidAudio.git",
            revision: "7e73ea3099706a21cf06e478c4440d1e9cdd0830",
            traits: []
        ),
    ],
    targets: [
        .executableTarget(
            name: "BetterAnkiTranscriber",
            dependencies: [.product(name: "FluidAudio", package: "FluidAudio")]
        ),
    ]
)
