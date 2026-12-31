import Foundation
import PDFKit

func eprint(_ msg: String) {
    if let data = (msg + "\n").data(using: .utf8) {
        FileHandle.standardError.write(data)
    }
}

let args = CommandLine.arguments
guard args.count >= 3 else {
    eprint("usage: blood-t3-docpreview --pdf-text <path> [max_pages]")
    exit(2)
}

let mode = args[1]
let path = args[2]
guard mode == "--pdf-text" else {
    eprint("unknown mode: \(mode)")
    exit(2)
}

let maxPages = args.count >= 4 ? max(1, Int(args[3]) ?? 3) : 3
let url = URL(fileURLWithPath: path)
guard FileManager.default.fileExists(atPath: url.path) else {
    eprint("PDF file not found: \(path)")
    exit(1)
}

guard let doc = PDFDocument(url: url) else {
    eprint("failed to open PDF document: \(path)")
    exit(1)
}

let totalPages = doc.pageCount
let count = min(totalPages, maxPages)
print("PDF: \(url.lastPathComponent) (\(totalPages) page(s), showing \(count))")
for i in 0..<count {
    guard let page = doc.page(at: i) else { continue }
    let text = (page.string ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    print("\n--- Page \(i + 1) ---")
    if text.isEmpty {
        print("(no extractable text on this page; open Quick Look for visual rendering)")
    } else {
        print(text)
    }
}
