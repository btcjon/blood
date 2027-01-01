import AppKit
import Foundation
import ServiceManagement

let agentPlistName = "org.blood-rea-craft.upstream-agent.plist"
let sevenDaysSecs: UInt64 = 604_800
let apiBase = "https://api.github.com"

struct TrackedRepo {
    let repo: String
    let webURL: String
    let commitsURL: String
}

let trackedRepos: [TrackedRepo] = [
    TrackedRepo(
        repo: "morluto/rea",
        webURL: "https://github.com/morluto/rea",
        commitsURL: "\(apiBase)/repos/morluto/rea/commits?per_page=15"
    ),
    TrackedRepo(
        repo: "storytold/craft-anything",
        webURL: "https://github.com/storytold/craft-anything",
        commitsURL: "\(apiBase)/repos/storytold/craft-anything/commits?per_page=15"
    ),
    TrackedRepo(
        repo: "forgoneops/blood-craft-anything",
        webURL: "https://github.com/forgoneops/blood-craft-anything",
        commitsURL: "\(apiBase)/repos/forgoneops/blood-craft-anything/commits?per_page=15"
    ),
]

struct RepoState: Codable {
    var repo: String
    var web_url: String
    var head_sha: String
    var checked_at: String
    var checked_epoch: UInt64
    var last_status: String
    var last_error: String
}

struct UpstreamCandidate: Codable {
    var id: String
    var repo: String
    var sha: String
    var title: String
    var category: String
    var committed_at: String
    var url: String
}

struct UpstreamState: Codable {
    var schema_version: UInt64
    var interval_secs: UInt64
    var last_check_at: String
    var last_check_epoch: UInt64
    var next_check_at: String
    var next_check_epoch: UInt64
    var last_run_summary: String
    var repos: [RepoState]
    var candidates: [UpstreamCandidate]
}

struct SeedFile: Codable {
    struct SeedRepo: Codable {
        var web_url: String
        var head: String
        var checked_at: String
    }
    var repositories: [String: SeedRepo]
}

struct GitHubCommitItem: Codable {
    struct CommitDetail: Codable {
        struct AuthorInfo: Codable {
            var date: String?
        }
        var message: String
        var author: AuthorInfo?
    }
    var sha: String
    var html_url: String
    var commit: CommitDetail
}

func isoString(_ epoch: UInt64) -> String {
    let f = ISO8601DateFormatter()
    f.formatOptions = [.withInternetDateTime]
    return f.string(from: Date(timeIntervalSince1970: TimeInterval(epoch)))
}

func parseISOEpoch(_ text: String) -> UInt64 {
    let f = ISO8601DateFormatter()
    f.formatOptions = [.withInternetDateTime]
    if let d = f.date(from: text) {
        return UInt64(max(0, d.timeIntervalSince1970))
    }
    return 0
}

func supportDir() -> URL {
    let fm = FileManager.default
    let base = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
    let dir = base.appendingPathComponent("blood-rea-craft", isDirectory: true)
    try? fm.createDirectory(at: dir, withIntermediateDirectories: true)
    return dir
}

func stateURL() -> URL { supportDir().appendingPathComponent("upstream-state.json") }
func reportURL() -> URL { supportDir().appendingPathComponent("upstream-report.md") }
func runningFlagURL() -> URL { supportDir().appendingPathComponent("upstream-check.running") }

func defaultState() -> UpstreamState {
    UpstreamState(
        schema_version: 1,
        interval_secs: sevenDaysSecs,
        last_check_at: "",
        last_check_epoch: 0,
        next_check_at: "",
        next_check_epoch: 0,
        last_run_summary: "Not checked yet.",
        repos: trackedRepos.map {
            RepoState(repo: $0.repo, web_url: $0.webURL, head_sha: "", checked_at: "", checked_epoch: 0, last_status: "pending", last_error: "")
        },
        candidates: []
    )
}

func seedFromProjectWatchIfNeeded(_ state: inout UpstreamState, seedPath: String?) {
    var candidates: [URL] = []
    if let p = seedPath, !p.isEmpty {
        candidates.append(URL(fileURLWithPath: p))
    }
    let exeURL = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath()
    let bundleResSeed = exeURL.deletingLastPathComponent().appendingPathComponent("upstream-watch.json")
    candidates.append(bundleResSeed)
    candidates.append(URL(fileURLWithPath: FileManager.default.currentDirectoryPath).appendingPathComponent("upstream-watch.json"))

    for url in candidates {
        guard let data = try? Data(contentsOf: url),
              let seed = try? JSONDecoder().decode(SeedFile.self, from: data) else { continue }
        for i in state.repos.indices {
            let key = state.repos[i].repo
            if state.repos[i].head_sha.isEmpty, let entry = seed.repositories[key] {
                state.repos[i].head_sha = entry.head
                if state.repos[i].checked_at.isEmpty {
                    state.repos[i].checked_at = entry.checked_at
                    state.repos[i].checked_epoch = parseISOEpoch(entry.checked_at)
                }
            }
        }
        return
    }
}

func loadState(seedPath: String?) -> UpstreamState {
    var st = defaultState()
    if let data = try? Data(contentsOf: stateURL()),
       let decoded = try? JSONDecoder().decode(UpstreamState.self, from: data) {
        st = decoded
    }
    seedFromProjectWatchIfNeeded(&st, seedPath: seedPath)
    return st
}

func renderReport(_ state: UpstreamState) -> String {
    var lines: [String] = []
    lines.append("# blood-rea-craft Upstream Feature Review")
    lines.append("")
    lines.append("- Last check: \(state.last_check_at.isEmpty ? "never" : state.last_check_at)")
    lines.append("- Next check: \(state.next_check_at.isEmpty ? "due now" : state.next_check_at)")
    lines.append("- Interval: 7 days (\(state.interval_secs)s)")
    lines.append("- Summary: \(state.last_run_summary)")
    lines.append("")
    lines.append("## Repositories")
    lines.append("")
    for r in state.repos {
        lines.append("- **\(r.repo)** (`\(r.last_status)`) cursor=`\(r.head_sha)` \(r.web_url)")
        if !r.last_error.isEmpty {
            lines.append("  - Error: \(r.last_error)")
        }
    }
    lines.append("")
    lines.append("## Actionable Candidates")
    lines.append("")
    if state.candidates.isEmpty {
        lines.append("(none yet)")
    } else {
        for c in state.candidates {
            lines.append("- [\(c.category)] **\(c.repo)** `\(c.sha)`: \(c.title) (\(c.url))")
        }
    }
    return lines.joined(separator: "\n") + "\n"
}

func saveState(_ state: UpstreamState) throws {
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
    let data = try encoder.encode(state)
    try data.write(to: stateURL(), options: .atomic)
    try renderReport(state).data(using: .utf8)!.write(to: reportURL(), options: .atomic)
}

func classifyCandidate(_ message: String) -> String? {
    let firstLine = message.split(separator: "\n", maxSplits: 1).first.map(String.init) ?? message
    let lower = firstLine.lowercased()
    let blocked = ["exploit", "bypass", "crack", "keygen", "payload", "intrusion", "malware", "ransomware", "anti-debug", "cryptanalysis", "drm", "piracy", "offensive"]
    if blocked.contains(where: { lower.contains($0) }) { return nil }
    if ["visual", "screenshot", "pixel", "diff", "layout", "ui", "render"].contains(where: { lower.contains($0) }) { return "visual" }
    if ["evidence", "unknown", "snapshot", "parity", "provenance", "sqlite", "export", "import"].contains(where: { lower.contains($0) }) { return "evidence" }
    if ["workbench", "desktop", "panel", "cli", "mcp", "workflow", "gui"].contains(where: { lower.contains($0) }) { return "workbench" }
    if ["inspect", "metadata", "header", "manifest", "archive", "schema", "format", "parser", "mach-o", "elf", "wasm", "png"].contains(where: { lower.contains($0) }) { return "inspection" }
    return nil
}

func dedupeCandidates(_ existing: [UpstreamCandidate], _ incoming: [UpstreamCandidate]) -> [UpstreamCandidate] {
    var out: [UpstreamCandidate] = []
    var seenIDs = Set<String>()
    var seenURLs = Set<String>()
    for item in incoming + existing {
        if seenIDs.contains(item.id) || (!item.url.isEmpty && seenURLs.contains(item.url)) { continue }
        seenIDs.insert(item.id)
        if !item.url.isEmpty { seenURLs.insert(item.url) }
        out.append(item)
    }
    return Array(out.prefix(60))
}

func fetchRepoCommits(_ target: TrackedRepo, previousHead: String) -> (head: String, items: [UpstreamCandidate], error: String?) {
    guard let url = URL(string: target.commitsURL) else {
        return ("", [], "Invalid GitHub API URL for \(target.repo)")
    }
    var req = URLRequest(url: url, timeoutInterval: 15)
    req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
    req.setValue("2022-11-28", forHTTPHeaderField: "X-GitHub-Api-Version")
    req.setValue("blood-rea-craft-upstream-watch/0.4.0", forHTTPHeaderField: "User-Agent")

    let sem = DispatchSemaphore(value: 0)
    var fetchedData: Data?
    var fetchedResp: HTTPURLResponse?
    var fetchedErr: Error?

    let task = URLSession.shared.dataTask(with: req) { data, resp, err in
        fetchedData = data
        fetchedResp = resp as? HTTPURLResponse
        fetchedErr = err
        sem.signal()
    }
    task.resume()
    let wait = sem.wait(timeout: .now() + 20)
    if wait == .timedOut {
        task.cancel()
        return ("", [], "Timed out fetching \(target.repo)")
    }
    if let err = fetchedErr {
        return ("", [], "Network error for \(target.repo): \(err.localizedDescription)")
    }
    guard let http = fetchedResp else {
        return ("", [], "No HTTP response for \(target.repo)")
    }
    guard (200..<300).contains(http.statusCode), let data = fetchedData else {
        return ("", [], "HTTP \(http.statusCode) fetching \(target.repo)")
    }
    guard let commits = try? JSONDecoder().decode([GitHubCommitItem].self, from: data) else {
        return ("", [], "Invalid JSON response from GitHub for \(target.repo)")
    }
    guard let head = commits.first?.sha else {
        return ("", [], "No commits returned for \(target.repo)")
    }

    var candidates: [UpstreamCandidate] = []
    for c in commits {
        if !previousHead.isEmpty && c.sha == previousHead { break }
        let title = c.commit.message.split(separator: "\n", maxSplits: 1).first.map(String.init) ?? c.commit.message
        if let cat = classifyCandidate(title) {
            let shortSHA = String(c.sha.prefix(7))
            candidates.append(UpstreamCandidate(
                id: "\(target.repo)@\(shortSHA)",
                repo: target.repo,
                sha: shortSHA,
                title: title,
                category: cat,
                committed_at: c.commit.author?.date ?? "",
                url: c.html_url
            ))
        }
    }
    return (head, candidates, nil)
}

func runCheck(force: Bool, seedPath: String?) -> Int32 {
    let fm = FileManager.default
    let flag = runningFlagURL()
    try? "running".data(using: .utf8)?.write(to: flag, options: .atomic)
    defer { try? fm.removeItem(at: flag) }

    var state = loadState(seedPath: seedPath)
    let now = UInt64(max(0, Date().timeIntervalSince1970))
    let nowISO = isoString(now)
    let due = state.last_check_epoch == 0 || (now >= state.last_check_epoch && (now - state.last_check_epoch) >= sevenDaysSecs)
    if !force && !due {
        return 0
    }

    var okCount = 0
    var errCount = 0
    var newItems: [UpstreamCandidate] = []

    for i in state.repos.indices {
        let repoName = state.repos[i].repo
        guard let target = trackedRepos.first(where: { $0.repo == repoName }) else { continue }
        let prevHead = state.repos[i].head_sha
        let res = fetchRepoCommits(target, previousHead: prevHead)
        if let err = res.error {
            state.repos[i].last_status = "error"
            state.repos[i].last_error = err
            errCount += 1
        } else {
            state.repos[i].head_sha = res.head
            state.repos[i].checked_at = nowISO
            state.repos[i].checked_epoch = now
            state.repos[i].last_status = "ok"
            state.repos[i].last_error = ""
            newItems.append(contentsOf: res.items)
            okCount += 1
        }
    }

    state.candidates = dedupeCandidates(state.candidates, newItems)
    if okCount > 0 {
        state.last_check_at = nowISO
        state.last_check_epoch = now
        state.next_check_epoch = now + sevenDaysSecs
        state.next_check_at = isoString(now + sevenDaysSecs)
    }
    state.last_run_summary = "\(okCount) succeeded, \(errCount) failed, \(state.candidates.count) candidate(s)."
    do {
        try saveState(state)
        print(state.last_run_summary)
        return errCount == 0 ? 0 : 1
    } catch {
        fputs("Failed to persist upstream state: \(error.localizedDescription)\n", stderr)
        return 2
    }
}

func smStatusText(_ s: SMAppService.Status) -> String {
    switch s {
    case .notRegistered: return "notRegistered"
    case .enabled: return "enabled"
    case .requiresApproval: return "requiresApproval"
    case .notFound: return "notFound"
    @unknown default: return "unknown"
    }
}

func spawnAsync(force: Bool, seedPath: String?) -> Int32 {
    let exe = CommandLine.arguments[0]
    try? "running".data(using: .utf8)?.write(to: runningFlagURL(), options: .atomic)
    let p = Process()
    p.executableURL = URL(fileURLWithPath: exe)
    var args = ["--check"]
    if force { args.append("--force") }
    if let sp = seedPath { args.append(contentsOf: ["--seed", sp]) }
    p.arguments = args
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    do {
        try p.run()
        return 0
    } catch {
        try? FileManager.default.removeItem(at: runningFlagURL())
        fputs("Failed to spawn background check: \(error.localizedDescription)\n", stderr)
        return 1
    }
}

var args = Array(CommandLine.arguments.dropFirst())
var seedPath: String? = nil
if let idx = args.firstIndex(of: "--seed"), idx + 1 < args.count {
    seedPath = args[idx + 1]
    args.removeSubrange(idx...(idx + 1))
}

let cmd = args.first ?? "--check"
switch cmd {
case "--check":
    let force = args.contains("--force")
    exit(runCheck(force: force, seedPath: seedPath))
case "--check-async":
    let force = args.contains("--force")
    exit(spawnAsync(force: force, seedPath: seedPath))
case "--sm-status":
    let svc = SMAppService.agent(plistName: agentPlistName)
    print(smStatusText(svc.status))
    exit(0)
case "--sm-enable":
    let svc = SMAppService.agent(plistName: agentPlistName)
    do {
        try svc.register()
        print(smStatusText(svc.status))
        exit(0)
    } catch {
        fputs("SMAppService enable error: \(error.localizedDescription)\n", stderr)
        print(smStatusText(svc.status))
        exit(1)
    }
case "--sm-disable":
    let svc = SMAppService.agent(plistName: agentPlistName)
    let sem = DispatchSemaphore(value: 0)
    var errText: String?
    svc.unregister { error in
        errText = error?.localizedDescription
        sem.signal()
    }
    _ = sem.wait(timeout: .now() + 10)
    if let errText = errText {
        fputs("SMAppService disable error: \(errText)\n", stderr)
        print(smStatusText(svc.status))
        exit(1)
    }
    print(smStatusText(svc.status))
    exit(0)
case "--open-login-items":
    SMAppService.openSystemSettingsLoginItems()
    exit(0)
case "--open-url":
    guard args.count >= 2,
          let u = URL(string: args[1]),
          u.scheme == "https",
          u.host == "github.com" else {
        fputs("Refusing to open non-GitHub URL\n", stderr)
        exit(1)
    }
    NSWorkspace.shared.open(u)
    exit(0)
default:
    fputs("Usage: blood-rea-craft-upstream-helper [--check [--force]] [--check-async [--force]] [--sm-status|--sm-enable|--sm-disable|--open-login-items|--open-url URL] [--seed PATH]\n", stderr)
    exit(2)
}
