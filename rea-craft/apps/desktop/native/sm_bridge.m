#import <AppKit/AppKit.h>
#import <Foundation/Foundation.h>
#import <ServiceManagement/ServiceManagement.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

static NSString *const kBrcAgentLabel = @"org.blood-rea-craft.upstream-agent";
static NSString *const kBrcAgentPlistName = @"org.blood-rea-craft.upstream-agent.plist";
static const NSInteger kBrcIntervalSecs = 604800;

static void brc_write_buf(char *out, size_t cap, NSString *text) {
    if (!out || cap == 0) return;
    const char *utf8 = text ? [text UTF8String] : "";
    if (!utf8) utf8 = "";
    size_t len = strlen(utf8);
    if (len >= cap) len = cap - 1;
    memcpy(out, utf8, len);
    out[len] = '\0';
}

static NSString *brc_gui_domain(void) {
    return [NSString stringWithFormat:@"gui/%u", (unsigned int)getuid()];
}

static NSString *brc_job_target(void) {
    return [NSString stringWithFormat:@"%@/%@", brc_gui_domain(), kBrcAgentLabel];
}

static NSString *brc_user_agents_dir(void) {
    return [NSHomeDirectory() stringByAppendingPathComponent:@"Library/LaunchAgents"];
}

static NSString *brc_user_plist_path(void) {
    return [brc_user_agents_dir() stringByAppendingPathComponent:kBrcAgentPlistName];
}

static NSString *brc_log_path(void) {
    return [[NSHomeDirectory() stringByAppendingPathComponent:@"Library/Logs"] stringByAppendingPathComponent:@"blood-rea-craft-upstream-agent.log"];
}

static NSString *brc_helper_abs_path(void) {
    NSURL *bundleURL = [NSBundle mainBundle].bundleURL;
    NSString *p = [[bundleURL.path stringByAppendingPathComponent:@"Contents/Resources/blood-rea-craft-upstream-helper"] stringByStandardizingPath];
    if ([[NSFileManager defaultManager] isExecutableFileAtPath:p]) {
        return p;
    }
    NSString *fallback = [NSHomeDirectory() stringByAppendingPathComponent:@"Projects/blood-rea-craft/dist/blood-rea-craft.app/Contents/Resources/blood-rea-craft-upstream-helper"];
    if ([[NSFileManager defaultManager] isExecutableFileAtPath:fallback]) {
        return fallback;
    }
    return p;
}

static int brc_run_launchctl(NSArray<NSString *> *args, NSString **outStr, NSString **errStr) {
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:@"/bin/launchctl"];
    task.arguments = args;
    NSPipe *outPipe = [NSPipe pipe];
    NSPipe *errPipe = [NSPipe pipe];
    task.standardOutput = outPipe;
    task.standardError = errPipe;

    NSError *launchErr = nil;
    if (![task launchAndReturnError:&launchErr]) {
        if (errStr) *errStr = launchErr.localizedDescription ?: @"failed to launch /bin/launchctl";
        return -1;
    }
    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    task.terminationHandler = ^(NSTask *t) {
        (void)t;
        dispatch_semaphore_signal(sem);
    };
    long timedOut = dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 8 * NSEC_PER_SEC));
    if (timedOut != 0) {
        [task terminate];
        if (errStr) *errStr = @"launchctl timed out";
        return -2;
    }
    NSData *outData = [outPipe.fileHandleForReading readDataToEndOfFile];
    NSData *errData = [errPipe.fileHandleForReading readDataToEndOfFile];
    if (outStr) {
        *outStr = outData ? ([[NSString alloc] initWithData:outData encoding:NSUTF8StringEncoding] ?: @"") : @"";
    }
    if (errStr) {
        *errStr = errData ? ([[NSString alloc] initWithData:errData encoding:NSUTF8StringEncoding] ?: @"") : @"";
    }
    return task.terminationStatus;
}

static void brc_unregister_legacy_sm(void) {
    if (@available(macOS 13.0, *)) {
        SMAppService *svc = [SMAppService agentServiceWithPlistName:kBrcAgentPlistName];
        if (svc.status == SMAppServiceStatusEnabled || svc.status == SMAppServiceStatusRequiresApproval) {
            dispatch_semaphore_t sem = dispatch_semaphore_create(0);
            [svc unregisterWithCompletionHandler:^(NSError *e) {
                (void)e;
                dispatch_semaphore_signal(sem);
            }];
            dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC));
        }
    }
}

static NSDictionary *brc_build_agent_plist(NSString *helperPath, NSString *logPath) {
    return @{
        @"Label": kBrcAgentLabel,
        @"ProgramArguments": @[helperPath, @"--check"],
        @"StartInterval": @(kBrcIntervalSecs),
        @"RunAtLoad": @NO,
        @"ProcessType": @"Background",
        @"StandardOutPath": logPath,
        @"StandardErrorPath": logPath,
    };
}

static NSString *brc_trim(NSString *s) {
    return s ? [s stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]] : @"";
}

// Writes scheduler status into out_buf. Returns 0 on success.
int32_t brc_sm_status(char *out_buf, size_t cap) {
    @autoreleasepool {
        NSString *plistPath = brc_user_plist_path();
        BOOL plistExists = [[NSFileManager defaultManager] fileExistsAtPath:plistPath];
        NSString *out = nil;
        NSString *err = nil;
        int rc = brc_run_launchctl(@[@"print", brc_job_target()], &out, &err);

        if (rc == 0 && out) {
            BOOL isLegacySM = [out containsString:@"com.apple.xpc.ServiceManagement"];
            BOOL spawnFailed = [out containsString:@"job state = spawn failed"] || [out containsString:@"OS_REASON_CODESIGNING"];
            BOOL isUserPlist = [out containsString:plistPath];
            if (isLegacySM && !isUserPlist) {
                if (spawnFailed) {
                    brc_write_buf(out_buf, cap, @"legacy SMAppService (spawn failed / OS_REASON_CODESIGNING) — click Enable to switch to user LaunchAgent");
                } else {
                    brc_write_buf(out_buf, cap, @"legacy SMAppService (active) — click Enable to switch to user LaunchAgent");
                }
                return 0;
            }
            if (isUserPlist || plistExists) {
                if (spawnFailed) {
                    brc_write_buf(out_buf, cap, @"enabled (user LaunchAgent, spawn failed)");
                } else {
                    brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"enabled (user LaunchAgent, %lds)", (long)kBrcIntervalSecs]);
                }
                return 0;
            }
            brc_write_buf(out_buf, cap, @"registered (launchd)");
            return 0;
        }

        if (plistExists) {
            brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"installed (not loaded): %@", plistPath]);
            return 0;
        }
        brc_write_buf(out_buf, cap, @"notRegistered");
        return 0;
    }
}

// Writes user LaunchAgent plist (absolute helper path), removes any legacy SMAppService/launchd copy,
// and bootstraps into gui/<uid>. Returns 0 on success, 1 on failure.
int32_t brc_sm_enable(char *out_buf, size_t cap) {
    @autoreleasepool {
        NSFileManager *fm = [NSFileManager defaultManager];
        NSString *helperPath = brc_helper_abs_path();
        if (![fm isExecutableFileAtPath:helperPath]) {
            brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"helper not executable at %@", helperPath]);
            return 1;
        }

        NSString *agentsDir = brc_user_agents_dir();
        NSError *dirErr = nil;
        if (![fm createDirectoryAtPath:agentsDir withIntermediateDirectories:YES attributes:nil error:&dirErr]) {
            brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"failed to create %@: %@", agentsDir, dirErr.localizedDescription]);
            return 1;
        }

        NSString *logPath = brc_log_path();
        [fm createDirectoryAtPath:[logPath stringByDeletingLastPathComponent] withIntermediateDirectories:YES attributes:nil error:nil];

        NSDictionary *plist = brc_build_agent_plist(helperPath, logPath);
        NSError *serErr = nil;
        NSData *plistData = [NSPropertyListSerialization dataWithPropertyList:plist
                                                                       format:NSPropertyListXMLFormat_v1_0
                                                                      options:0
                                                                        error:&serErr];
        if (!plistData) {
            brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"plist serialize error: %@", serErr.localizedDescription]);
            return 1;
        }

        NSString *plistPath = brc_user_plist_path();
        NSError *writeErr = nil;
        if (![plistData writeToFile:plistPath options:NSDataWritingAtomic error:&writeErr]) {
            brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"failed writing %@: %@", plistPath, writeErr.localizedDescription]);
            return 1;
        }

        // Prevent duplicate jobs: remove any legacy SMAppService registration and bootout existing label first.
        brc_unregister_legacy_sm();
        NSString *out = nil;
        NSString *err = nil;
        (void)brc_run_launchctl(@[@"bootout", brc_job_target()], &out, &err);

        int rc = brc_run_launchctl(@[@"bootstrap", brc_gui_domain(), plistPath], &out, &err);
        if (rc != 0) {
            // Try fallback enable if already bootstrapped.
            NSString *detail = brc_trim(err.length ? err : out);
            brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"bootstrap failed (rc=%d): %@ [plist=%@]", rc, detail, plistPath]);
            return 1;
        }
        (void)brc_run_launchctl(@[@"enable", brc_job_target()], &out, &err);
        brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"enabled (user LaunchAgent, %lds)", (long)kBrcIntervalSecs]);
        return 0;
    }
}

// Boots out the LaunchAgent, unregisters any legacy SMAppService entry, and removes the user plist.
int32_t brc_sm_disable(char *out_buf, size_t cap) {
    @autoreleasepool {
        brc_unregister_legacy_sm();
        NSString *out = nil;
        NSString *err = nil;
        (void)brc_run_launchctl(@[@"bootout", brc_job_target()], &out, &err);

        NSString *plistPath = brc_user_plist_path();
        NSFileManager *fm = [NSFileManager defaultManager];
        if ([fm fileExistsAtPath:plistPath]) {
            NSError *rmErr = nil;
            if (![fm removeItemAtPath:plistPath error:&rmErr]) {
                brc_write_buf(out_buf, cap, [NSString stringWithFormat:@"booted out but failed to remove %@: %@", plistPath, rmErr.localizedDescription]);
                return 1;
            }
        }
        brc_write_buf(out_buf, cap, @"notRegistered");
        return 0;
    }
}

int32_t brc_sm_open_login_items(void) {
    @autoreleasepool {
        if (@available(macOS 13.0, *)) {
            [SMAppService openSystemSettingsLoginItems];
            return 0;
        }
        return 1;
    }
}
