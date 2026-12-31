#define BRC_HELPER_TEST 1
#import "../upstream-helper.m"
#include <assert.h>

static NSDictionary *makeCommit(NSString *sha, NSString *msg) {
    NSString *repoWeb = trackedRepos()[0][@"web_url"];
    NSString *commitUrl = [NSString stringWithFormat:@"%@/commit/%@", repoWeb, sha];
    return @{
        @"sha": sha,
        @"html_url": commitUrl,
        @"commit": @{
            @"message": msg,
            @"author": @{@"date": @"2026-12-30T12:00:00Z"},
        },
    };
}

int main(void) {
    @autoreleasepool {
        // 1. Initial baseline (no prior cursor) -> fetches page 1 only, marks initial_baseline
        __block NSUInteger calls1 = 0;
        NSDictionary *r1 = collectRepoCommitsPaginated(@"morluto/rea", @"mock-commits", @"", 100, 5, ^NSDictionary *(NSString *url) {
            (void)url;
            calls1++;
            NSMutableArray *arr = [NSMutableArray array];
            for (int i = 0; i < 100; i++) {
                NSString *msg = (i == 0) ? @"Add desktop workbench panel" : @"Update build guide";
                [arr addObject:makeCommit([NSString stringWithFormat:@"sha_b_%03d", i], msg)];
            }
            return @{@"ok": @YES, @"commits": arr};
        });
        assert([r1[@"ok"] boolValue]);
        assert([r1[@"advance_cursor"] boolValue]);
        assert([r1[@"history_status"] isEqualToString:@"initial_baseline"]);
        assert(calls1 == 1);
        assert([r1[@"head"] isEqualToString:@"sha_b_000"]);
        assert([r1[@"items"] count] == 1);
        printf("PASS 1: initial baseline (pages=1, status=initial_baseline, items=1)\n");

        // 2. >100 commits across 2 pages (per_page=100, cursor at index 135)
        __block NSUInteger calls2 = 0;
        NSDictionary *r2 = collectRepoCommitsPaginated(@"morluto/rea", @"mock-commits", @"sha_135", 100, 5, ^NSDictionary *(NSString *url) {
            (void)url;
            calls2++;
            NSMutableArray *arr = [NSMutableArray array];
            int start = (calls2 == 1) ? 0 : 100;
            for (int i = start; i < start + 100; i++) {
                NSString *msg = @"Update build guide"; // false positive, must reject
                if (i == 5) msg = @"test(ui): add screenshot test"; // maintenance, must reject
                if (i == 12) msg = @"feat(ui): improve visual layout"; // must match visual
                if (i == 120) msg = @"Add evidence snapshot export"; // must match evidence
                if (i == 125) msg = @"feat: add exploit bypass panel"; // blocked, must reject
                [arr addObject:makeCommit([NSString stringWithFormat:@"sha_%03d", i], msg)];
            }
            return @{@"ok": @YES, @"commits": arr};
        });
        assert([r2[@"ok"] boolValue]);
        assert([r2[@"advance_cursor"] boolValue]);
        assert([r2[@"history_status"] isEqualToString:@"complete"]);
        assert(calls2 == 2);
        assert([r2[@"commits_scanned"] unsignedIntegerValue] == 135);
        assert([r2[@"head"] isEqualToString:@"sha_000"]);
        assert([r2[@"items"] count] == 2);
        NSDictionary *lead0 = r2[@"items"][0];
        assert([lead0[@"status"] isEqualToString:@"unverified_lead"]);
        assert([lead0[@"basis"] isEqualToString:@"commit_title_keyword_match"]);
        assert([lead0[@"url"] hasPrefix:trackedRepos()[0][@"web_url"]]);
        printf("PASS 2: >100 commits paginated across 2 pages (pages=2, scanned=135, items=2)\n");

        // 3. Up to date (head == previousHead)
        __block NSUInteger calls3 = 0;
        NSDictionary *r3 = collectRepoCommitsPaginated(@"storytold/craft-anything", @"mock-commits", @"sha_cur", 100, 5, ^NSDictionary *(NSString *url) {
            (void)url;
            calls3++;
            return @{@"ok": @YES, @"commits": @[makeCommit(@"sha_cur", @"Add panel")]};
        });
        assert([r3[@"ok"] boolValue]);
        assert([r3[@"advance_cursor"] boolValue]);
        assert([r3[@"history_status"] isEqualToString:@"complete"]);
        assert(calls3 == 1);
        assert([r3[@"commits_scanned"] unsignedIntegerValue] == 0);
        assert([r3[@"items"] count] == 0);
        printf("PASS 3: up to date (pages=1, scanned=0, items=0)\n");

        // 4. Page 2 HTTP failure / rate limit (HTTP 429) preserves cursor
        __block NSUInteger calls4 = 0;
        NSDictionary *r4 = collectRepoCommitsPaginated(@"morluto/rea", @"mock-commits", @"sha_old", 100, 5, ^NSDictionary *(NSString *url) {
            (void)url;
            calls4++;
            if (calls4 == 1) {
                NSMutableArray *arr = [NSMutableArray array];
                for (int i = 0; i < 100; i++) [arr addObject:makeCommit([NSString stringWithFormat:@"sha_p1_%03d", i], @"Add UI panel")];
                return @{@"ok": @YES, @"commits": arr};
            }
            return @{@"ok": @NO, @"rate_limited": @YES, @"error": @"GitHub rate limit (HTTP 429, retry-after=60s) fetching morluto/rea"};
        });
        assert(![r4[@"ok"] boolValue]);
        assert(![r4[@"advance_cursor"] boolValue]);
        assert([r4[@"history_status"] isEqualToString:@"incomplete"]);
        assert([r4[@"items"] count] == 0);
        assert([r4[@"error"] containsString:@"cursor preserved"]);
        assert([r4[@"error"] containsString:@"429"]);
        printf("PASS 4: page 2 rate limit preserves cursor\n");

        // 5. History rewrite / maxPages cap hit preserves cursor
        __block NSUInteger calls5 = 0;
        NSDictionary *r5 = collectRepoCommitsPaginated(@"morluto/rea", @"mock-commits", @"sha_rewritten", 100, 3, ^NSDictionary *(NSString *url) {
            (void)url;
            calls5++;
            NSMutableArray *arr = [NSMutableArray array];
            for (int i = 0; i < 100; i++) [arr addObject:makeCommit([NSString stringWithFormat:@"sha_rw_%lu_%03d", (unsigned long)calls5, i], @"Inspect header metadata")];
            return @{@"ok": @YES, @"commits": arr};
        });
        assert(![r5[@"ok"] boolValue]);
        assert(![r5[@"advance_cursor"] boolValue]);
        assert([r5[@"history_status"] isEqualToString:@"cursor_not_found"]);
        assert(calls5 == 3);
        assert([r5[@"commits_scanned"] unsignedIntegerValue] == 300);
        assert([r5[@"items"] count] == 0);
        printf("PASS 5: history rewrite / maxPages cap preserves cursor (pages=3, scanned=300)\n");

        // 6. Short last page missing cursor preserves cursor
        __block NSUInteger calls6 = 0;
        NSDictionary *r6 = collectRepoCommitsPaginated(@"storytold/craft-anything", @"mock-commits", @"sha_gone", 100, 5, ^NSDictionary *(NSString *url) {
            (void)url;
            calls6++;
            NSMutableArray *arr = [NSMutableArray array];
            for (int i = 0; i < 8; i++) [arr addObject:makeCommit([NSString stringWithFormat:@"sha_end_%02d", i], @"Add snapshot export")];
            return @{@"ok": @YES, @"commits": arr};
        });
        assert(![r6[@"ok"] boolValue]);
        assert(![r6[@"advance_cursor"] boolValue]);
        assert([r6[@"history_status"] isEqualToString:@"cursor_not_found"]);
        assert(calls6 == 1);
        assert([r6[@"items"] count] == 0);
        printf("PASS 6: short last page missing cursor preserves cursor\n");

        // 7. Substring false positives rejected
        assert(classifyCandidate(@"Update build guide") == nil);
        assert(classifyCandidate(@"Fix different error message") == nil);
        assert(classifyCandidate(@"Refactor self check") == nil);
        assert(classifyCandidate(@"Require explicit token") == nil);
        assert(classifyCandidate(@"Formatting cleanup") == nil);
        printf("PASS 7: substring false positives rejected\n");

        // 8. Test / build / docs / maintenance-only commits filtered
        assert(classifyCandidate(@"test(ui): add screenshot test") == nil);
        assert(classifyCandidate(@"build: fix desktop bundle") == nil);
        assert(classifyCandidate(@"chore: bump sqlite dep") == nil);
        assert(classifyCandidate(@"docs: update workbench readme") == nil);
        assert(classifyCandidate(@"Add unit tests for visual diff") == nil);
        assert(classifyCandidate(@"Update Cargo.lock and fixtures") == nil);
        assert(classifyCandidate(@"ci: github actions workflow") == nil);
        printf("PASS 8: maintenance/test/build/docs-only entries filtered\n");

        // 9. Whole-term user-facing leads classified & blocked terms rejected
        assert([classifyCandidate(@"feat(ui): add visual diff panel") isEqualToString:@"visual"]);
        assert([classifyCandidate(@"Add evidence snapshot export") isEqualToString:@"evidence"]);
        assert([classifyCandidate(@"Add desktop workbench tab") isEqualToString:@"workbench"]);
        assert([classifyCandidate(@"Inspect Mach-O header metadata") isEqualToString:@"inspection"]);
        assert(classifyCandidate(@"feat: add exploit bypass panel") == nil);
        printf("PASS 9: whole-term leads classified & blocked terms rejected\n");

        // 10. Report truthfulness, classification limits disclaimer, source links, and incomplete status
        NSString *expectedCommitUrl = [NSString stringWithFormat:@"%@/commit/sha_012", trackedRepos()[0][@"web_url"]];
        NSDictionary *state = @{
            @"last_check_at": @"2026-12-30T12:00:00Z",
            @"next_check_at": @"2027-01-06T12:00:00Z",
            @"interval_secs": @604800,
            @"last_run_summary": @"1 succeeded, 1 failed, 2 unverified lead(s) (commit titles only).",
            @"repos": @[
                @{
                    @"repo": @"morluto/rea",
                    @"last_status": @"ok",
                    @"history_status": @"complete",
                    @"head_sha": @"sha_000",
                    @"web_url": trackedRepos()[0][@"web_url"],
                    @"last_error": @"",
                },
                @{
                    @"repo": @"storytold/craft-anything",
                    @"last_status": @"cursor_not_found",
                    @"history_status": @"cursor_not_found",
                    @"head_sha": @"sha_old",
                    @"web_url": trackedRepos()[1][@"web_url"],
                    @"last_error": @"Prior cursor sha_old not reached; cursor preserved",
                },
            ],
            @"candidates": r2[@"items"],
        };
        NSString *md = renderReport(state);
        assert([md containsString:@"Unverified Commit-Title Leads"]);
        assert([md containsString:@"does not establish that a user-facing feature exists"]);
        assert([md containsString:@"[unverified lead | visual]"]);
        assert([md containsString:@"history=`complete`"]);
        assert([md containsString:@"history=`cursor_not_found`"]);
        assert([md containsString:@"cursor preserved"]);
        assert([md containsString:expectedCommitUrl]);
        printf("PASS 10: report renders unverified leads, limits, links, and incomplete history honestly\n");

        printf("ALL 10 UPSTREAM HELPER FIXTURE TESTS PASSED\n");
    }
    return 0;
}
