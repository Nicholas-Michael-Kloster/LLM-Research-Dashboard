// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "GEM",
    platforms: [
        .macOS(.v13),
    ],
    products: [
        .executable(name: "GEM", targets: ["GEM"]),
    ],
    targets: [
        .executableTarget(
            name: "GEM",
            path: "Sources/GEM",
            linkerSettings: [
                .linkedLibrary("sqlite3"),
            ]
        ),
    ]
)
