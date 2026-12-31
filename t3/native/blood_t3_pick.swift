import AppKit
import Foundation

// Native macOS NSOpenPanel multi-select file/folder picker for Blood T3.
// Prints one selected POSIX path per line (UTF-8, preserving spaces and Unicode).
// Exit codes: 0 = selected >=1 item, 2 = user cancelled, 1 = error.

let args = CommandLine.arguments
if args.count >= 2 && args[1] == "--check" {
    let info: [String: Any] = [
        "helper": "blood-t3-pick",
        "supportsFiles": true,
        "supportsDirectories": true,
        "supportsMultiple": true,
        "backend": "NSOpenPanel"
    ]
    if let data = try? JSONSerialization.data(withJSONObject: info, options: []),
       let str = String(data: data, encoding: .utf8) {
        print(str)
    }
    exit(0)
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
app.activate(ignoringOtherApps: true)

let panel = NSOpenPanel()
let folderOnly = args.count >= 3 && args[2] == "--folder"
panel.title = folderOnly ? "Add Project" : "Attach Files or Folders"
panel.prompt = folderOnly ? "Add Project" : "Attach"
panel.canChooseFiles = !folderOnly
panel.canChooseDirectories = true
panel.allowsMultipleSelection = !folderOnly
panel.resolvesAliases = true

if args.count >= 2 {
    let startPath = args[1]
    var isDir: ObjCBool = false
    if FileManager.default.fileExists(atPath: startPath, isDirectory: &isDir), isDir.boolValue {
        panel.directoryURL = URL(fileURLWithPath: startPath, isDirectory: true)
    }
}

let response = panel.runModal()
if response == .OK {
    for url in panel.urls {
        let line = url.path + "\n"
        if let data = line.data(using: .utf8) {
            FileHandle.standardOutput.write(data)
        }
    }
    exit(0)
} else if response == .cancel {
    exit(2)
} else {
    FileHandle.standardError.write("NSOpenPanel failed\n".data(using: .utf8)!)
    exit(1)
}
