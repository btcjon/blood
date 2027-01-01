#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#import <WebKit/WebKit.h>

static const uint64_t kSevenDaysSecs = 604800ULL;
static const NSUInteger kCommitsPerPage = 100;
static const NSUInteger kMaxPagesPerRepo = 5;

@interface BrcCaptureDelegate : NSObject <WKNavigationDelegate>
@property (nonatomic, assign) BOOL done;
@property (nonatomic, assign) int exitCode;
@property (nonatomic, copy) NSString *outPath;
@property (nonatomic, assign) CGFloat width;
@property (nonatomic, assign) CGFloat height;
@end

@implementation BrcCaptureDelegate
- (void)webView:(WKWebView *)webView didFinishNavigation:(WKNavigation *)navigation {
    WKSnapshotConfiguration *cfg = [[WKSnapshotConfiguration alloc] init];
    cfg.rect = CGRectMake(0, 0, self.width, self.height);
    cfg.snapshotWidth = @(self.width);
    [webView takeSnapshotWithConfiguration:cfg completionHandler:^(NSImage *image, NSError *error) {
        if (error || !image) {
            fprintf(stderr, "Capture snapshot failed: %s\n", [error.localizedDescription UTF8String] ?: "nil image");
            self.exitCode = 1;
            self.done = YES;
            return;
        }
        NSData *tiff = [image TIFFRepresentation];
        NSBitmapImageRep *rep = tiff ? [NSBitmapImageRep imageRepWithData:tiff] : nil;
        NSData *png = rep ? [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}] : nil;
        if (!png) {
            fprintf(stderr, "Failed to encode snapshot as PNG\n");
            self.exitCode = 1;
            self.done = YES;
            return;
        }
        NSError *writeErr = nil;
        if (![png writeToFile:self.outPath options:NSDataWritingAtomic error:&writeErr]) {
            fprintf(stderr, "Failed to write PNG %s: %s\n", [self.outPath UTF8String], [writeErr.localizedDescription UTF8String]);
            self.exitCode = 1;
            self.done = YES;
            return;
        }
        long pxW = (long)rep.pixelsWide;
        long pxH = (long)rep.pixelsHigh;
        printf("Captured %s (logical=%.0fx%.0f, pixels=%ldx%ld)\n", [self.outPath UTF8String], self.width, self.height, pxW, pxH);
        self.exitCode = 0;
        self.done = YES;
    }];
}

- (void)webView:(WKWebView *)webView didFailNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    fprintf(stderr, "Navigation failed: %s\n", [error.localizedDescription UTF8String]);
    self.exitCode = 1;
    self.done = YES;
}

- (void)webView:(WKWebView *)webView didFailProvisionalNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    fprintf(stderr, "Provisional navigation failed: %s\n", [error.localizedDescription UTF8String]);
    self.exitCode = 1;
    self.done = YES;
}
@end

static int captureLocalHtml(NSString *htmlPath, NSString *outPath, CGFloat w, CGFloat h) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *absHtml = [[NSURL fileURLWithPath:htmlPath] URLByStandardizingPath].path;
    if (![fm fileExistsAtPath:absHtml]) {
        fprintf(stderr, "Local HTML fixture not found: %s\n", [absHtml UTF8String]);
        return 1;
    }
    NSString *absOut = [[NSURL fileURLWithPath:outPath] URLByStandardizingPath].path;
    NSString *outDir = [absOut stringByDeletingLastPathComponent];
    [fm createDirectoryAtPath:outDir withIntermediateDirectories:YES attributes:nil error:nil];

    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];

    WKWebViewConfiguration *config = [[WKWebViewConfiguration alloc] init];
    config.websiteDataStore = [WKWebsiteDataStore nonPersistentDataStore];
    WKWebView *wv = [[WKWebView alloc] initWithFrame:CGRectMake(0, 0, w, h) configuration:config];
    BrcCaptureDelegate *del = [[BrcCaptureDelegate alloc] init];
    del.outPath = absOut;
    del.width = w;
    del.height = h;
    wv.navigationDelegate = del;

    NSURL *fileURL = [NSURL fileURLWithPath:absHtml];
    NSURL *readDir = [fileURL URLByDeletingLastPathComponent];
    [wv loadFileURL:fileURL allowingReadAccessToURL:readDir];

    NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:15.0];
    while (!del.done && [deadline timeIntervalSinceNow] > 0) {
        [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
    }
    if (!del.done) {
        fprintf(stderr, "Timed out capturing %s\n", [absHtml UTF8String]);
        return 1;
    }
    return del.exitCode;
}

static NSString *isoString(uint64_t epoch) {
    NSISO8601DateFormatter *f = [[NSISO8601DateFormatter alloc] init];
    f.formatOptions = NSISO8601DateFormatWithInternetDateTime;
    return [f stringFromDate:[NSDate dateWithTimeIntervalSince1970:(NSTimeInterval)epoch]];
}

static uint64_t parseISOEpoch(NSString *text) {
    if (!text || text.length == 0) return 0;
    NSISO8601DateFormatter *f = [[NSISO8601DateFormatter alloc] init];
    f.formatOptions = NSISO8601DateFormatWithInternetDateTime;
    NSDate *d = [f dateFromString:text];
    if (!d) return 0;
    NSTimeInterval t = [d timeIntervalSince1970];
    return t > 0 ? (uint64_t)t : 0;
}

static NSString *gSupportDirOverride = nil;

static NSString *supportDir(void) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *dir = gSupportDirOverride;
    if (!dir || dir.length == 0) {
        NSArray<NSURL *> *urls = [fm URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask];
        NSString *base = urls.firstObject.path;
        dir = [base stringByAppendingPathComponent:@"blood-rea-craft"];
    }
    NSError *err = nil;
    if (![fm createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:&err]) {
        fprintf(stderr, "Failed to create support dir %s: %s\n", [dir UTF8String], [err.localizedDescription UTF8String]);
    }
    return dir;
}

static NSString *statePath(void) { return [supportDir() stringByAppendingPathComponent:@"upstream-state.json"]; }
static NSString *reportPath(void) { return [supportDir() stringByAppendingPathComponent:@"upstream-report.md"]; }
static NSString *runningFlagPath(void) { return [supportDir() stringByAppendingPathComponent:@"upstream-check.running"]; }

static NSArray<NSDictionary *> *trackedRepos(void) {
    NSString *apiBase = @"https://api.github.com";
    NSString *webBase = @"https://github.com";
    return @[
        @{
            @"repo": @"morluto/rea",
            @"web_url": [webBase stringByAppendingString:@"/morluto/rea"],
            @"commits_base_url": [apiBase stringByAppendingString:@"/repos/morluto/rea/commits"],
        },
        @{
            @"repo": @"storytold/craft-anything",
            @"web_url": [webBase stringByAppendingString:@"/storytold/craft-anything"],
            @"commits_base_url": [apiBase stringByAppendingString:@"/repos/storytold/craft-anything/commits"],
        },
        @{
            @"repo": @"forgoneops/blood-craft-anything",
            @"web_url": [webBase stringByAppendingString:@"/forgoneops/blood-craft-anything"],
            @"commits_base_url": [apiBase stringByAppendingString:@"/repos/forgoneops/blood-craft-anything/commits"],
        },
    ];
}

static NSMutableDictionary *defaultState(void) {
    NSMutableArray *repos = [NSMutableArray array];
    for (NSDictionary *t in trackedRepos()) {
        [repos addObject:[@{
            @"repo": t[@"repo"],
            @"web_url": t[@"web_url"],
            @"head_sha": @"",
            @"checked_at": @"",
            @"checked_epoch": @0,
            @"last_status": @"pending",
            @"history_status": @"pending",
            @"last_error": @"",
        } mutableCopy]];
    }
    return [@{
        @"schema_version": @1,
        @"interval_secs": @(kSevenDaysSecs),
        @"last_check_at": @"",
        @"last_check_epoch": @0,
        @"next_check_at": @"",
        @"next_check_epoch": @0,
        @"last_run_summary": @"Not checked yet.",
        @"repos": repos,
        @"candidates": [NSMutableArray array],
    } mutableCopy];
}

static void seedFromWatchIfNeeded(NSMutableDictionary *state, NSString *explicitSeed) {
    NSMutableArray<NSString *> *paths = [NSMutableArray array];
    if (explicitSeed && explicitSeed.length > 0) [paths addObject:explicitSeed];
    NSString *exe = [[NSProcessInfo processInfo] arguments].firstObject;
    NSString *bundleSeed = [[exe stringByDeletingLastPathComponent] stringByAppendingPathComponent:@"upstream-watch.json"];
    [paths addObject:bundleSeed];
    NSString *cwdSeed = [[[NSFileManager defaultManager] currentDirectoryPath] stringByAppendingPathComponent:@"upstream-watch.json"];
    [paths addObject:cwdSeed];

    for (NSString *p in paths) {
        NSData *data = [NSData dataWithContentsOfFile:p];
        if (!data) continue;
        NSDictionary *obj = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![obj isKindOfClass:[NSDictionary class]]) continue;
        NSDictionary *seedRepos = obj[@"repositories"];
        if (![seedRepos isKindOfClass:[NSDictionary class]]) continue;

        NSMutableArray *repos = state[@"repos"];
        for (NSMutableDictionary *r in repos) {
            NSString *name = r[@"repo"];
            NSString *head = r[@"head_sha"];
            if (head.length == 0 && [seedRepos[name] isKindOfClass:[NSDictionary class]]) {
                NSDictionary *entry = seedRepos[name];
                if ([entry[@"head"] isKindOfClass:[NSString class]]) {
                    r[@"head_sha"] = entry[@"head"];
                }
                NSString *cat = r[@"checked_at"];
                if (cat.length == 0 && [entry[@"checked_at"] isKindOfClass:[NSString class]]) {
                    r[@"checked_at"] = entry[@"checked_at"];
                    r[@"checked_epoch"] = @(parseISOEpoch(entry[@"checked_at"]));
                }
            }
        }
        return;
    }
}

static NSMutableDictionary *loadState(NSString *seedPath) {
    NSMutableDictionary *st = defaultState();
    NSData *data = [NSData dataWithContentsOfFile:statePath()];
    if (data) {
        id obj = [NSJSONSerialization JSONObjectWithData:data options:NSJSONReadingMutableContainers error:nil];
        if ([obj isKindOfClass:[NSMutableDictionary class]]) {
            st = (NSMutableDictionary *)obj;
        }
    }
    // Existing installations retain their cursors when another repository is added.
    NSMutableArray *rows = st[@"repos"];
    for (NSDictionary *entry in defaultState()[@"repos"]) {
        if (![[rows valueForKey:@"repo"] containsObject:entry[@"repo"]]) {
            [rows addObject:[entry mutableCopy]];
        }
    }
    seedFromWatchIfNeeded(st, seedPath);
    return st;
}

static NSString *renderReport(NSDictionary *state) {
    NSMutableArray<NSString *> *lines = [NSMutableArray array];
    [lines addObject:@"# blood-rea-craft Upstream Feature Review"];
    [lines addObject:@""];
    NSString *lastAt = state[@"last_check_at"];
    NSString *nextAt = state[@"next_check_at"];
    [lines addObject:[NSString stringWithFormat:@"- Last check: %@", lastAt.length ? lastAt : @"never"]];
    [lines addObject:[NSString stringWithFormat:@"- Next check: %@", nextAt.length ? nextAt : @"due now"]];
    [lines addObject:[NSString stringWithFormat:@"- Interval: 7 days (%@s)", state[@"interval_secs"]]];
    [lines addObject:[NSString stringWithFormat:@"- Summary: %@", state[@"last_run_summary"]]];
    [lines addObject:@""];
    [lines addObject:@"## Repositories"];
    [lines addObject:@""];
    for (NSDictionary *r in state[@"repos"]) {
        NSString *hist = r[@"history_status"];
        if (![hist isKindOfClass:[NSString class]] || hist.length == 0) hist = @"unknown";
        [lines addObject:[NSString stringWithFormat:@"- **%@** (`%@`, history=`%@`) cursor=`%@` %@", r[@"repo"], r[@"last_status"], hist, r[@"head_sha"], r[@"web_url"]]];
        NSString *err = r[@"last_error"];
        if (err.length > 0) {
            [lines addObject:[NSString stringWithFormat:@"  - Error: %@", err]];
        }
    }
    [lines addObject:@""];
    [lines addObject:@"## Unverified Commit-Title Leads (Informational Only)"];
    [lines addObject:@""];
    [lines addObject:@"These entries are unverified leads matched from public commit titles using whole-term keyword rules. A commit title alone does not establish that a user-facing feature exists, is complete, or fits this project; inspect the linked commit directly before acting. Obvious test, build, docs, and maintenance-only entries are filtered out."];
    [lines addObject:@""];
    NSArray *cands = state[@"candidates"];
    if (cands.count == 0) {
        [lines addObject:@"(none yet)"];
    } else {
        for (NSDictionary *c in cands) {
            [lines addObject:[NSString stringWithFormat:@"- [unverified lead | %@] **%@** `%@`: %@ (%@)", c[@"category"], c[@"repo"], c[@"sha"], c[@"title"], c[@"url"]]];
        }
    }
    return [[lines componentsJoinedByString:@"\n"] stringByAppendingString:@"\n"];
}

static BOOL saveState(NSDictionary *state, NSError **outErr) {
    NSData *json = [NSJSONSerialization dataWithJSONObject:state options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:outErr];
    if (!json) return NO;
    if (![json writeToFile:statePath() options:NSDataWritingAtomic error:outErr]) return NO;
    NSData *md = [renderReport(state) dataUsingEncoding:NSUTF8StringEncoding];
    return [md writeToFile:reportPath() options:NSDataWritingAtomic error:outErr];
}

static BOOL brcIsWordChar(unichar ch) {
    return (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9');
}

static BOOL hasWholeTerm(NSString *lower, NSString *term) {
    if (!lower.length || !term.length) return NO;
    NSUInteger searchLoc = 0;
    NSUInteger len = lower.length;
    while (searchLoc < len) {
        NSRange r = [lower rangeOfString:term options:0 range:NSMakeRange(searchLoc, len - searchLoc)];
        if (r.location == NSNotFound) return NO;
        BOOL leftOk = (r.location == 0) || !brcIsWordChar([lower characterAtIndex:r.location - 1]);
        NSUInteger end = NSMaxRange(r);
        BOOL rightOk = (end == len) || !brcIsWordChar([lower characterAtIndex:end]);
        if (leftOk && rightOk) return YES;
        searchLoc = r.location + 1;
    }
    return NO;
}

static BOOL hasAnyWholeTerm(NSString *lower, NSArray<NSString *> *terms) {
    for (NSString *t in terms) {
        if (hasWholeTerm(lower, t)) return YES;
    }
    return NO;
}

static BOOL hasMaintenancePrefix(NSString *lower) {
    NSArray<NSString *> *prefixes = @[
        @"test:", @"test(", @"tests:", @"tests(",
        @"chore:", @"chore(", @"ci:", @"ci(",
        @"build:", @"build(", @"docs:", @"docs(", @"doc:", @"doc(",
        @"style:", @"style(", @"lint:", @"lint(",
        @"deps:", @"deps(", @"bump:", @"bump(",
        @"release:", @"release(", @"merge ", @"revert "
    ];
    for (NSString *p in prefixes) {
        if ([lower hasPrefix:p]) return YES;
    }
    return NO;
}

static NSString *classifyCandidate(NSString *message) {
    NSString *first = [[message componentsSeparatedByString:@"\n"] firstObject] ?: message;
    NSString *trimmed = [first stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    NSString *lower = [trimmed lowercaseString];
    if (!lower.length) return nil;

    // Out-of-scope security/offensive terms (whole-term match).
    NSArray<NSString *> *blocked = @[@"exploit", @"bypass", @"crack", @"keygen", @"payload", @"intrusion", @"malware", @"ransomware", @"anti-debug", @"cryptanalysis", @"drm", @"piracy", @"offensive"];
    if (hasAnyWholeTerm(lower, blocked)) return nil;

    BOOL isFeatPrefix = [lower hasPrefix:@"feat:"] || [lower hasPrefix:@"feat("];

    // Filter obvious test/build/docs/maintenance-only entries.
    if (!isFeatPrefix && hasMaintenancePrefix(lower)) return nil;

    NSArray<NSString *> *maintPhrases = @[
        @"unit test", @"unit tests", @"integration test", @"integration tests",
        @"regression test", @"regression tests", @"smoke test", @"smoke tests",
        @"fixture", @"fixtures", @"lockfile", @"dependabot", @"github actions",
        @"ci pipeline", @"typo", @"typos", @"whitespace", @"clippy",
        @"formatter", @"formatting", @"bump version", @"update readme",
        @"update docs", @"cargo.toml", @"cargo.lock", @"package.lock",
        @"makefile", @"unused import"
    ];
    if (!isFeatPrefix && hasAnyWholeTerm(lower, maintPhrases)) return nil;

    // Whole-term matching only (avoids substring false positives like 'ui' in 'build'/'guide', 'diff' in 'different', 'elf' in 'self').
    if (hasAnyWholeTerm(lower, @[@"visual", @"screenshot", @"screenshots", @"pixel", @"pixels", @"pixel-diff", @"visual-diff", @"render", @"rendering", @"layout", @"ui", @"gui"])) return @"visual";
    if (hasAnyWholeTerm(lower, @[@"evidence", @"unknown", @"unknowns", @"snapshot", @"snapshots", @"parity", @"provenance", @"sqlite", @"export", @"import"])) return @"evidence";
    if (hasAnyWholeTerm(lower, @[@"workbench", @"desktop", @"panel", @"panels", @"cli", @"mcp", @"workflow"])) return @"workbench";
    if (hasAnyWholeTerm(lower, @[@"inspect", @"inspection", @"metadata", @"header", @"headers", @"manifest", @"archive", @"schema", @"parser", @"mach-o", @"elf", @"wasm", @"png"])) return @"inspection";
    return nil;
}

static NSMutableArray *dedupeCandidates(NSArray *existing, NSArray *incoming) {
    NSMutableArray *out = [NSMutableArray array];
    NSMutableSet *seenIDs = [NSMutableSet set];
    NSMutableSet *seenURLs = [NSMutableSet set];
    NSMutableArray *combined = [NSMutableArray arrayWithArray:incoming];
    [combined addObjectsFromArray:existing];
    for (NSDictionary *item in combined) {
        NSString *cid = item[@"id"] ?: @"";
        NSString *url = item[@"url"] ?: @"";
        if ([seenIDs containsObject:cid] || (url.length > 0 && [seenURLs containsObject:url])) continue;
        [seenIDs addObject:cid];
        if (url.length > 0) [seenURLs addObject:url];
        [out addObject:item];
        if (out.count >= 200) break;
    }
    return out;
}

static NSDictionary *fetchCommitsPageHTTP(NSString *urlStr, NSString *repo) {
    NSURL *url = [NSURL URLWithString:urlStr];
    if (!url) return @{@"ok": @NO, @"error": [NSString stringWithFormat:@"Invalid API URL for %@", repo]};

    NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:url cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:15];
    [req setValue:@"application/vnd.github+json" forHTTPHeaderField:@"Accept"];
    [req setValue:@"2022-11-28" forHTTPHeaderField:@"X-GitHub-Api-Version"];
    [req setValue:@"blood-rea-craft-upstream-watch/0.4.0" forHTTPHeaderField:@"User-Agent"];

    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    __block NSData *respData = nil;
    __block NSHTTPURLResponse *httpResp = nil;
    __block NSError *respErr = nil;

    NSURLSessionDataTask *task = [[NSURLSession sharedSession] dataTaskWithRequest:req completionHandler:^(NSData *data, NSURLResponse *resp, NSError *err) {
        respData = data;
        httpResp = [resp isKindOfClass:[NSHTTPURLResponse class]] ? (NSHTTPURLResponse *)resp : nil;
        respErr = err;
        dispatch_semaphore_signal(sem);
    }];
    [task resume];
    long timedOut = dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 20 * NSEC_PER_SEC));
    if (timedOut != 0) {
        [task cancel];
        return @{@"ok": @NO, @"error": [NSString stringWithFormat:@"Timed out fetching %@", repo]};
    }
    if (respErr) {
        return @{@"ok": @NO, @"error": [NSString stringWithFormat:@"Network error for %@: %@", repo, respErr.localizedDescription]};
    }
    NSInteger code = httpResp ? httpResp.statusCode : 0;
    if (code == 429 || (code == 403 && [[httpResp valueForHTTPHeaderField:@"X-RateLimit-Remaining"] isEqualToString:@"0"])) {
        NSString *retryAfter = [httpResp valueForHTTPHeaderField:@"Retry-After"];
        NSString *resetAt = [httpResp valueForHTTPHeaderField:@"X-RateLimit-Reset"];
        NSString *hint = retryAfter.length ? [NSString stringWithFormat:@"retry-after=%@s", retryAfter] : (resetAt.length ? [NSString stringWithFormat:@"reset=%@", resetAt] : @"rate limited");
        return @{@"ok": @NO, @"rate_limited": @YES, @"error": [NSString stringWithFormat:@"GitHub rate limit (HTTP %ld, %@) fetching %@", (long)code, hint, repo]};
    }
    if (!httpResp || code < 200 || code >= 300 || !respData) {
        return @{@"ok": @NO, @"error": [NSString stringWithFormat:@"HTTP %ld fetching %@", (long)code, repo]};
    }
    id parsed = [NSJSONSerialization JSONObjectWithData:respData options:0 error:nil];
    if (![parsed isKindOfClass:[NSArray class]]) {
        return @{@"ok": @NO, @"error": [NSString stringWithFormat:@"Invalid JSON from GitHub for %@", repo]};
    }
    return @{@"ok": @YES, @"commits": (NSArray *)parsed};
}

// Bounded pagination collector. Never sets advance_cursor=YES when a prior cursor was
// not found, a page failed/rate-limited, or history ended without matching previousHead.
static NSDictionary *collectRepoCommitsPaginated(
    NSString *repo,
    NSString *baseURL,
    NSString *previousHead,
    NSUInteger perPage,
    NSUInteger maxPages,
    NSDictionary *(^pageFetcher)(NSString *urlStr)
) {
    if (perPage == 0) perPage = kCommitsPerPage;
    if (maxPages == 0) maxPages = kMaxPagesPerRepo;
    BOOL isBaseline = (previousHead == nil || previousHead.length == 0);
    NSString *newHead = nil;
    BOOL foundCursor = NO;
    NSMutableArray *items = [NSMutableArray array];
    NSUInteger pagesFetched = 0;
    NSUInteger commitsScanned = 0;

    for (NSUInteger page = 1; page <= maxPages; page++) {
        NSString *pageURL = [NSString stringWithFormat:@"%@?per_page=%lu&page=%lu", baseURL, (unsigned long)perPage, (unsigned long)page];
        NSDictionary *res = pageFetcher(pageURL);
        if (![res[@"ok"] boolValue]) {
            NSString *baseErr = res[@"error"] ?: @"Page fetch failed";
            NSString *err = [NSString stringWithFormat:@"page %lu/%lu failed (cursor preserved): %@", (unsigned long)page, (unsigned long)maxPages, baseErr];
            return @{
                @"ok": @NO,
                @"advance_cursor": @NO,
                @"history_status": @"incomplete",
                @"items": @[],
                @"pages_fetched": @(pagesFetched),
                @"commits_scanned": @(commitsScanned),
                @"error": err,
            };
        }
        pagesFetched++;
        NSArray *commits = res[@"commits"];
        if (![commits isKindOfClass:[NSArray class]] || commits.count == 0) {
            if (page == 1) {
                return @{
                    @"ok": @NO,
                    @"advance_cursor": @NO,
                    @"history_status": @"incomplete",
                    @"items": @[],
                    @"pages_fetched": @(pagesFetched),
                    @"commits_scanned": @(commitsScanned),
                    @"error": [NSString stringWithFormat:@"No commits returned for %@", repo],
                };
            }
            // Reached end of available history without finding previousHead -> possible history rewrite.
            break;
        }

        if (newHead == nil) {
            newHead = commits.firstObject[@"sha"] ?: @"";
            if (newHead.length == 0) {
                return @{
                    @"ok": @NO,
                    @"advance_cursor": @NO,
                    @"history_status": @"incomplete",
                    @"items": @[],
                    @"pages_fetched": @(pagesFetched),
                    @"commits_scanned": @(commitsScanned),
                    @"error": [NSString stringWithFormat:@"Missing head SHA for %@", repo],
                };
            }
        }

        for (NSDictionary *c in commits) {
            NSString *sha = [c[@"sha"] isKindOfClass:[NSString class]] ? c[@"sha"] : @"";
            if (!isBaseline && [sha isEqualToString:previousHead]) {
                foundCursor = YES;
                break;
            }
            commitsScanned++;
            NSDictionary *commitObj = c[@"commit"];
            NSString *msg = [commitObj[@"message"] isKindOfClass:[NSString class]] ? commitObj[@"message"] : @"";
            NSString *title = [[msg componentsSeparatedByString:@"\n"] firstObject] ?: msg;
            NSString *cat = classifyCandidate(title);
            if (!cat) continue;
            NSString *shortSHA = sha.length > 7 ? [sha substringToIndex:7] : sha;
            NSString *dateStr = @"";
            if ([commitObj[@"author"] isKindOfClass:[NSDictionary class]] && [commitObj[@"author"][@"date"] isKindOfClass:[NSString class]]) {
                dateStr = commitObj[@"author"][@"date"];
            }
            NSString *htmlURL = [c[@"html_url"] isKindOfClass:[NSString class]] ? c[@"html_url"] : @"";
            [items addObject:@{
                @"id": [NSString stringWithFormat:@"%@@%@", repo, shortSHA],
                @"repo": repo,
                @"sha": shortSHA,
                @"title": title,
                @"category": cat,
                @"status": @"unverified_lead",
                @"basis": @"commit_title_keyword_match",
                @"committed_at": dateStr,
                @"url": htmlURL,
            }];
        }

        if (isBaseline || foundCursor) {
            break;
        }
        if (commits.count < perPage) {
            // Short page: end of repository history reached without finding previousHead.
            break;
        }
    }

    if (isBaseline) {
        return @{
            @"ok": @YES,
            @"advance_cursor": @YES,
            @"history_status": @"initial_baseline",
            @"head": newHead,
            @"items": items,
            @"pages_fetched": @(pagesFetched),
            @"commits_scanned": @(commitsScanned),
        };
    }

    if (!foundCursor) {
        NSString *shortPrev = previousHead.length > 7 ? [previousHead substringToIndex:7] : previousHead;
        return @{
            @"ok": @NO,
            @"advance_cursor": @NO,
            @"history_status": @"cursor_not_found",
            @"items": @[],
            @"pages_fetched": @(pagesFetched),
            @"commits_scanned": @(commitsScanned),
            @"error": [NSString stringWithFormat:@"Prior cursor %@ not reached after %lu page(s) (%lu commits scanned); possible history rewrite or >%lu commits — cursor preserved", shortPrev, (unsigned long)pagesFetched, (unsigned long)commitsScanned, (unsigned long)(maxPages * perPage)],
        };
    }

    return @{
        @"ok": @YES,
        @"advance_cursor": @YES,
        @"history_status": @"complete",
        @"head": newHead,
        @"items": items,
        @"pages_fetched": @(pagesFetched),
        @"commits_scanned": @(commitsScanned),
    };
}

static NSDictionary *fetchRepoCommits(NSDictionary *target, NSString *previousHead) {
    NSString *repo = target[@"repo"];
    NSString *baseURL = target[@"commits_base_url"];
    return collectRepoCommitsPaginated(repo, baseURL, previousHead, kCommitsPerPage, kMaxPagesPerRepo, ^NSDictionary *(NSString *urlStr) {
        return fetchCommitsPageHTTP(urlStr, repo);
    });
}

static int runCheck(BOOL force, NSString *seedPath) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *flag = runningFlagPath();
    [@"running" writeToFile:flag atomically:YES encoding:NSUTF8StringEncoding error:nil];

    NSMutableDictionary *state = loadState(seedPath);
    uint64_t now = (uint64_t)MAX(0, [[NSDate date] timeIntervalSince1970]);
    NSString *nowISO = isoString(now);
    uint64_t lastEpoch = [state[@"last_check_epoch"] unsignedLongLongValue];
    BOOL due = (lastEpoch == 0) || (now >= lastEpoch && (now - lastEpoch) >= kSevenDaysSecs);
    if (!force && !due) {
        [fm removeItemAtPath:flag error:nil];
        return 0;
    }

    int okCount = 0;
    int errCount = 0;
    NSMutableArray *newItems = [NSMutableArray array];
    NSArray<NSDictionary *> *targets = trackedRepos();
    NSMutableArray *repos = state[@"repos"];

    for (NSMutableDictionary *r in repos) {
        NSString *name = r[@"repo"];
        NSDictionary *target = nil;
        for (NSDictionary *t in targets) {
            if ([t[@"repo"] isEqualToString:name]) { target = t; break; }
        }
        if (!target) continue;
        NSDictionary *res = fetchRepoCommits(target, r[@"head_sha"] ?: @"");
        if ([res[@"ok"] boolValue] && [res[@"advance_cursor"] boolValue]) {
            r[@"head_sha"] = res[@"head"];
            r[@"checked_at"] = nowISO;
            r[@"checked_epoch"] = @(now);
            NSString *hist = res[@"history_status"] ?: @"complete";
            r[@"history_status"] = hist;
            r[@"last_status"] = [hist isEqualToString:@"initial_baseline"] ? @"baseline" : @"ok";
            r[@"last_error"] = @"";
            [newItems addObjectsFromArray:res[@"items"]];
            okCount++;
        } else {
            NSString *hist = res[@"history_status"] ?: @"incomplete";
            r[@"history_status"] = hist;
            r[@"last_status"] = [hist isEqualToString:@"cursor_not_found"] ? @"cursor_not_found" : @"error";
            r[@"last_error"] = res[@"error"] ?: @"Fetch failed";
            errCount++;
        }
    }

    state[@"candidates"] = dedupeCandidates(state[@"candidates"] ?: @[], newItems);
    if (okCount > 0) {
        state[@"last_check_at"] = nowISO;
        state[@"last_check_epoch"] = @(now);
        state[@"next_check_epoch"] = @(now + kSevenDaysSecs);
        state[@"next_check_at"] = isoString(now + kSevenDaysSecs);
    }
    NSString *summary = [NSString stringWithFormat:@"%d succeeded, %d failed, %lu unverified lead(s) (commit titles only).", okCount, errCount, (unsigned long)[state[@"candidates"] count]];
    state[@"last_run_summary"] = summary;

    NSError *saveErr = nil;
    BOOL saved = saveState(state, &saveErr);
    [fm removeItemAtPath:flag error:nil];
    if (!saved) {
        fprintf(stderr, "Failed to persist upstream state: %s\n", [saveErr.localizedDescription UTF8String]);
        return 2;
    }
    printf("%s\n", [summary UTF8String]);
    return errCount == 0 ? 0 : 1;
}

static int spawnAsync(BOOL force, NSString *seedPath) {
    NSString *exe = [[NSProcessInfo processInfo] arguments].firstObject;
    [@"running" writeToFile:runningFlagPath() atomically:YES encoding:NSUTF8StringEncoding error:nil];
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:exe];
    NSMutableArray<NSString *> *args = [NSMutableArray arrayWithObject:@"--check"];
    if (force) [args addObject:@"--force"];
    if (seedPath.length > 0) {
        [args addObject:@"--seed"];
        [args addObject:seedPath];
    }
    task.arguments = args;
    task.standardOutput = [NSFileHandle fileHandleWithNullDevice];
    task.standardError = [NSFileHandle fileHandleWithNullDevice];
    NSError *err = nil;
    if (![task launchAndReturnError:&err]) {
        [[NSFileManager defaultManager] removeItemAtPath:runningFlagPath() error:nil];
        fprintf(stderr, "Failed to spawn background check: %s\n", [err.localizedDescription UTF8String]);
        return 1;
    }
    return 0;
}

#ifndef BRC_HELPER_TEST
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSMutableArray<NSString *> *args = [NSMutableArray array];
        for (int i = 1; i < argc; i++) [args addObject:[NSString stringWithUTF8String:argv[i]]];

        NSString *seedPath = nil;
        NSUInteger seedIdx = [args indexOfObject:@"--seed"];
        if (seedIdx != NSNotFound && seedIdx + 1 < args.count) {
            seedPath = args[seedIdx + 1];
            [args removeObjectsInRange:NSMakeRange(seedIdx, 2)];
        }
        NSUInteger supIdx = [args indexOfObject:@"--support-dir"];
        if (supIdx != NSNotFound && supIdx + 1 < args.count) {
            gSupportDirOverride = args[supIdx + 1];
            [args removeObjectsInRange:NSMakeRange(supIdx, 2)];
        }

        NSString *cmd = args.firstObject ?: @"--check";
        if ([cmd isEqualToString:@"--check"]) {
            return runCheck([args containsObject:@"--force"], seedPath);
        } else if ([cmd isEqualToString:@"--check-async"]) {
            return spawnAsync([args containsObject:@"--force"], seedPath);
        } else if ([cmd isEqualToString:@"--capture-html"]) {
            if (args.count < 3) {
                fprintf(stderr, "Usage: --capture-html <local.html> <out.png> [width] [height]\n");
                return 2;
            }
            CGFloat w = args.count >= 4 ? [args[3] doubleValue] : 800.0;
            CGFloat h = args.count >= 5 ? [args[4] doubleValue] : 600.0;
            if (w <= 0) w = 800.0;
            if (h <= 0) h = 600.0;
            return captureLocalHtml(args[1], args[2], w, h);
        } else if ([cmd isEqualToString:@"--open-url"]) {
            if (args.count < 2) return 1;
            NSURL *u = [NSURL URLWithString:args[1]];
            if (!u || ![u.scheme isEqualToString:@"https"] || ![u.host isEqualToString:@"github.com"]) {
                fprintf(stderr, "Refusing to open non-GitHub URL\n");
                return 1;
            }
            [[NSWorkspace sharedWorkspace] openURL:u];
            return 0;
        }
        fprintf(stderr, "Usage: blood-rea-craft-upstream-helper [--check [--force]] [--check-async [--force]] [--capture-html HTML PNG [W] [H]] [--open-url URL] [--seed PATH] [--support-dir PATH]\n");
        return 2;
    }
}
#endif
