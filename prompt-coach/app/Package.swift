// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "PromptCoach",
    platforms: [.macOS(.v13)],
    targets: [
        .target(name: "CoachCore"),
        .executableTarget(name: "PromptCoach", dependencies: ["CoachCore"]),
        .executableTarget(name: "coachdemo", dependencies: ["CoachCore"]),
        .testTarget(name: "CoachCoreTests", dependencies: ["CoachCore"]),
    ],
    swiftLanguageModes: [.v5]
)
