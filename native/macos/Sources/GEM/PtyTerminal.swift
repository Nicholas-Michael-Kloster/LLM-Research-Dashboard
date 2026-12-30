import Darwin
import Foundation
import SwiftUI

private let _ansiRegex: NSRegularExpression? = try? NSRegularExpression(
    pattern: "\\x1B\\[[0-9;?]*[ -/]*[@-~]|\\x1B\\][^\\x07]*\\x07|\\r",
    options: []
)

private func stripANSI(_ text: String) -> String {
    guard let regex = _ansiRegex else {
        return text
    }
    let range = NSRange(location: 0, length: (text as NSString).length)
    return regex.stringByReplacingMatches(in: text, options: [], range: range, withTemplate: "")
}

public final class PtyShellTabModel: ObservableObject, Identifiable {
    public let id = UUID()
    @Published public var title: String
    @Published public var outputText: String = ""
    @Published public var isAlive: Bool = false

    private var masterFD: Int32 = -1
    private var childPID: pid_t = -1
    private var readSource: DispatchSourceRead?

    public init(title: String = "zsh", sessionDir: String, cwd: String) {
        self.title = title
        startPTY(sessionDir: sessionDir, cwd: cwd)
    }

    deinit {
        terminate()
    }

    private func startPTY(sessionDir: String, cwd: String) {
        let shellPath = ProcessInfo.processInfo.environment["SHELL"] ?? "/bin/zsh"
        let cShell = strdup(shellPath)
        let cArg1 = strdup("-i")
        let cSessionKey = strdup("GEM_SESSION")
        let cSessionVal = strdup(sessionDir)
        let cTermKey = strdup("TERM")
        let cTermVal = strdup("xterm-256color")
        let cCwd = strdup(cwd)
        defer {
            free(cShell)
            free(cArg1)
            free(cSessionKey)
            free(cSessionVal)
            free(cTermKey)
            free(cTermVal)
            free(cCwd)
        }

        var fd: Int32 = -1
        var ws = winsize(ws_row: 30, ws_col: 100, ws_xpixel: 0, ws_ypixel: 0)
        let pid = forkpty(&fd, nil, nil, &ws)
        if pid == 0 {
            if let k = cSessionKey, let v = cSessionVal { setenv(k, v, 1) }
            if let k = cTermKey, let v = cTermVal { setenv(k, v, 1) }
            if let d = cCwd { _ = chdir(d) }
            var argv: [UnsafeMutablePointer<CChar>?] = [cShell, cArg1, nil]
            if let sh = cShell {
                execv(sh, &argv)
            }
            _exit(127)
        } else if pid > 0 {
            self.masterFD = fd
            self.childPID = pid
            self.isAlive = true
            let flags = fcntl(fd, F_GETFL)
            _ = fcntl(fd, F_SETFL, flags | O_NONBLOCK)

            let src = DispatchSource.makeReadSource(fileDescriptor: fd, queue: DispatchQueue.global(qos: .userInteractive))
            src.setEventHandler { [weak self] in
                guard let self = self else { return }
                var buf = [UInt8](repeating: 0, count: 4096)
                let n = Darwin.read(fd, &buf, buf.count)
                if n > 0 {
                    let chunk = String(decoding: buf[0..<n], as: UTF8.self)
                    let clean = stripANSI(chunk)
                    DispatchQueue.main.async {
                        self.outputText += clean
                        if self.outputText.count > 64000 {
                            self.outputText = String(self.outputText.suffix(48000))
                        }
                    }
                } else if n == 0 {
                    src.cancel()
                    DispatchQueue.main.async { self.isAlive = false }
                }
            }
            src.resume()
            self.readSource = src
        }
    }

    public func send(command: String) {
        guard masterFD >= 0 else { return }
        let line = command.hasSuffix("\n") ? command : command + "\n"
        if let data = line.data(using: .utf8) {
            data.withUnsafeBytes { ptr in
                if let base = ptr.baseAddress {
                    _ = Darwin.write(masterFD, base, data.count)
                }
            }
        }
    }

    public func sendInterrupt() {
        guard masterFD >= 0 else { return }
        var ctrlC: UInt8 = 0x03
        _ = Darwin.write(masterFD, &ctrlC, 1)
    }

    public func terminate() {
        readSource?.cancel()
        readSource = nil
        if masterFD >= 0 {
            close(masterFD)
            masterFD = -1
        }
        if childPID > 0 {
            kill(childPID, SIGHUP)
            childPID = -1
        }
        isAlive = false
    }
}

public struct PtyTerminalView: View {
    @ObservedObject var tab: PtyShellTabModel
    @State private var inputLine: String = ""

    public var body: some View {
        VStack(spacing: 4) {
            ScrollViewReader { proxy in
                ScrollView {
                    Text(tab.outputText.isEmpty ? "GEM native macOS PTY ready ($GEM_SESSION exported).\n" : tab.outputText)
                        .font(.system(size: 12, design: .monospaced))
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .textSelection(.enabled)
                        .padding(6)
                        .id("pty_bottom")
                }
                .onChange(of: tab.outputText) { _ in
                    proxy.scrollTo("pty_bottom", anchor: .bottom)
                }
            }
            .background(Color(nsColor: .textBackgroundColor))
            .cornerRadius(4)

            HStack(spacing: 6) {
                Text("$")
                    .font(.system(size: 12, weight: .bold, design: .monospaced))
                    .foregroundColor(.secondary)
                TextField("Run shell, AI agent (claude, gemini, codex, agy), or gem-dashboard...", text: $inputLine)
                    .textFieldStyle(.roundedBorder)
                    .font(.system(size: 12, design: .monospaced))
                    .onSubmit {
                        submitInput()
                    }
                Button("Run") { submitInput() }
                Button("Ctrl-C") { tab.sendInterrupt() }
            }
            .padding(.horizontal, 4)
            .padding(.bottom, 4)
        }
    }

    private func submitInput() {
        let cmd = inputLine
        inputLine = ""
        tab.send(command: cmd)
    }
}
