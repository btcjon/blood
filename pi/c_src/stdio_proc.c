#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

/*
 * Minimal POSIX subprocess stdio pipe shim for blood-codex.
 * Spawns an official external process (e.g. `codex app-server` or `codex exec --json`)
 * with piped stdin, stdout, and stderr.
 *
 * argv_flat: NUL-separated argument strings concatenated together.
 * argv_len:  byte length of argv_flat (last byte should be '\0').
 * cwd:       optional NUL-terminated working directory (empty string to inherit).
 * out_fds:   int32_t[3] receiving [stdin_write_fd, stdout_read_fd, stderr_read_fd].
 *
 * Returns child pid (>0) on success, or -errno on failure.
 */
int64_t bc_spawn(const uint8_t *argv_flat, uint64_t argv_len, const uint8_t *cwd, uint64_t cwd_len, int32_t *out_fds) {
    if (!argv_flat || argv_len == 0 || !out_fds) {
        return -EINVAL;
    }

    /* Count NUL-terminated arguments. */
    size_t argc = 0;
    size_t i = 0;
    while (i < argv_len) {
        if (argv_flat[i] == 0) {
            argc++;
        }
        i++;
    }
    if (argc == 0 || argv_flat[argv_len - 1] != 0) {
        return -EINVAL;
    }

    char *copy = (char *)malloc((size_t)argv_len);
    char **argv = (char **)calloc(argc + 1, sizeof(char *));
    char *cwd_c = NULL;
    if (cwd && cwd_len > 0) {
        cwd_c = (char *)malloc((size_t)cwd_len + 1);
        if (!cwd_c) {
            free(copy);
            free(argv);
            return -ENOMEM;
        }
        memcpy(cwd_c, cwd, (size_t)cwd_len);
        cwd_c[cwd_len] = '\0';
    }
    if (!copy || !argv) {
        free(copy);
        free(argv);
        free(cwd_c);
        return -ENOMEM;
    }
    memcpy(copy, argv_flat, (size_t)argv_len);

    size_t idx = 0;
    size_t pos = 0;
    while (pos < argv_len && idx < argc) {
        argv[idx++] = copy + pos;
        size_t slen = strlen(copy + pos);
        pos += slen + 1;
    }
    argv[idx] = NULL;

    int in_pipe[2] = {-1, -1};
    int out_pipe[2] = {-1, -1};
    int err_pipe[2] = {-1, -1};

    if (pipe(in_pipe) != 0 || pipe(out_pipe) != 0 || pipe(err_pipe) != 0) {
        int saved = errno;
        if (in_pipe[0] >= 0) close(in_pipe[0]);
        if (in_pipe[1] >= 0) close(in_pipe[1]);
        if (out_pipe[0] >= 0) close(out_pipe[0]);
        if (out_pipe[1] >= 0) close(out_pipe[1]);
        if (err_pipe[0] >= 0) close(err_pipe[0]);
        if (err_pipe[1] >= 0) close(err_pipe[1]);
        free(copy);
        free(argv);
        free(cwd_c);
        return -saved;
    }

    fcntl(in_pipe[1], F_SETFD, FD_CLOEXEC);
    fcntl(out_pipe[0], F_SETFD, FD_CLOEXEC);
    fcntl(err_pipe[0], F_SETFD, FD_CLOEXEC);

    pid_t pid = fork();
    if (pid < 0) {
        int saved = errno;
        close(in_pipe[0]); close(in_pipe[1]);
        close(out_pipe[0]); close(out_pipe[1]);
        close(err_pipe[0]); close(err_pipe[1]);
        free(copy);
        free(argv);
        free(cwd_c);
        return -saved;
    }

    if (pid == 0) {
        dup2(in_pipe[0], STDIN_FILENO);
        dup2(out_pipe[1], STDOUT_FILENO);
        dup2(err_pipe[1], STDERR_FILENO);

        close(in_pipe[0]); close(in_pipe[1]);
        close(out_pipe[0]); close(out_pipe[1]);
        close(err_pipe[0]); close(err_pipe[1]);

        if (cwd_c && cwd_c[0] != '\0') {
            if (chdir(cwd_c) != 0) {
                _exit(126);
            }
        }

        execvp(argv[0], argv);
        _exit(127);
    }

    close(in_pipe[0]);
    close(out_pipe[1]);
    close(err_pipe[1]);
    free(copy);
    free(argv);
    free(cwd_c);

    out_fds[0] = (int32_t)in_pipe[1];
    out_fds[1] = (int32_t)out_pipe[0];
    out_fds[2] = (int32_t)err_pipe[0];

    return (int64_t)pid;
}

/*
 * Polls `fd` for readability up to `timeout_ms` (-1 = infinite, 0 = non-blocking),
 * then reads up to `cap` bytes into `buf`.
 *
 * Returns:
 *   > 0  number of bytes read
 *     0  timeout (no data ready yet)
 *    -1  EOF
 *    -2  error
 */
int64_t bc_read_fd(int32_t fd, uint8_t *buf, uint64_t cap, int32_t timeout_ms) {
    if (fd < 0 || !buf || cap == 0) {
        return -2;
    }
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLIN | POLLHUP | POLLERR;
    pfd.revents = 0;

    int rc;
    do {
        rc = poll(&pfd, 1, timeout_ms);
    } while (rc < 0 && errno == EINTR);

    if (rc == 0) {
        return 0;
    }
    if (rc < 0) {
        return -2;
    }

    ssize_t n;
    do {
        n = read(fd, buf, (size_t)cap);
    } while (n < 0 && errno == EINTR);

    if (n > 0) {
        return (int64_t)n;
    }
    if (n == 0) {
        return -1;
    }
    return -2;
}

/*
 * Writes all `len` bytes from `buf` to `fd`.
 * Returns 0 on success, -1 on failure.
 */
int32_t bc_write_fd(int32_t fd, const uint8_t *buf, uint64_t len) {
    if (fd < 0) {
        return -1;
    }
    uint64_t off = 0;
    while (off < len) {
        ssize_t n;
        do {
            n = write(fd, buf + off, (size_t)(len - off));
        } while (n < 0 && errno == EINTR);
        if (n <= 0) {
            return -1;
        }
        off += (uint64_t)n;
    }
    return 0;
}

int32_t bc_close_fd(int32_t fd) {
    if (fd < 0) {
        return 0;
    }
    return close(fd);
}

/*
 * Sends `sig` (if > 0) to `pid` and waits for it to exit.
 * Returns exit code (>= 0), or -signal if killed by signal, or -1 on error.
 */
int32_t bc_kill_wait(int64_t pid, int32_t sig) {
    if (pid <= 0) {
        return -1;
    }
    if (sig > 0) {
        kill((pid_t)pid, sig);
    }
    int status = 0;
    pid_t r = 0;
    /* Bounded wait after initial signal (e.g. SIGTERM), then escalate to SIGKILL. */
    for (int i = 0; i < 75; i++) {
        do {
            r = waitpid((pid_t)pid, &status, WNOHANG);
        } while (r < 0 && errno == EINTR);
        if (r != 0) {
            break;
        }
        struct timespec ts;
        ts.tv_sec = 0;
        ts.tv_nsec = 20000000L; /* 20ms */
        nanosleep(&ts, NULL);
    }
    if (r == 0 && sig != SIGKILL) {
        kill((pid_t)pid, SIGKILL);
        for (int i = 0; i < 50; i++) {
            do {
                r = waitpid((pid_t)pid, &status, WNOHANG);
            } while (r < 0 && errno == EINTR);
            if (r != 0) {
                break;
            }
            struct timespec ts;
            ts.tv_sec = 0;
            ts.tv_nsec = 20000000L; /* 20ms */
            nanosleep(&ts, NULL);
        }
    }
    if (r <= 0) {
        return -1;
    }
    if (WIFEXITED(status)) {
        return WEXITSTATUS(status);
    }
    if (WIFSIGNALED(status)) {
        return -WTERMSIG(status);
    }
    return -1;
}

/*
 * Non-blocking check for whether `pid` has exited.
 * Returns:
 *   0           still running
 *   1000 + code exited with `code` (0..255)
 *   -signal     killed by signal
 *   -1          error
 */
int32_t bc_poll_exit(int64_t pid) {
    if (pid <= 0) {
        return -1;
    }
    int status = 0;
    pid_t r = waitpid((pid_t)pid, &status, WNOHANG);
    if (r == 0) {
        return 0;
    }
    if (r < 0) {
        return -1;
    }
    if (WIFEXITED(status)) {
        return 1000 + WEXITSTATUS(status);
    }
    if (WIFSIGNALED(status)) {
        return -WTERMSIG(status);
    }
    return -1;
}

/*
 * Writes the actual process current working directory (via POSIX getcwd) into `buf`.
 * Returns byte length (>= 0) on success, or -1 on error.
 */
int64_t bc_getcwd(uint8_t *buf, uint64_t cap) {
    if (!buf || cap == 0) {
        return -1;
    }
    if (!getcwd((char *)buf, (size_t)cap)) {
        return -1;
    }
    return (int64_t)strlen((const char *)buf);
}

/* Canonical form of an existing path into `buf`. Returns its length, or -1. */
int64_t bc_realpath(const uint8_t *path, uint64_t path_len, uint8_t *buf, uint64_t cap) {
    char in[PATH_MAX], out[PATH_MAX];
    if (!path || !buf || path_len >= sizeof(in)) {
        return -1;
    }
    memcpy(in, path, (size_t)path_len);
    in[path_len] = '\0';
    if (!realpath(in, out)) {
        return -1;
    }
    size_t n = strlen(out);
    if (n > cap) {
        return -1;
    }
    memcpy(buf, out, n);
    return (int64_t)n;
}

static volatile sig_atomic_t bc_group = 0;

static void bc_kill_group(int sig) {
    if (bc_group > 0) {
        kill(-(pid_t)bc_group, SIGKILL);
    }
    signal(sig, SIG_DFL);
    raise(sig);
}

/*
 * Runs argv in cwd with stdin closed and stdout+stderr written to a new file
 * under $TMPDIR, whose path is stored in path_out. env_flat is NUL-separated
 * "K=V" (set) or "K" (unset). timeout_ms <= 0 waits forever.
 * Returns the exit code (128+signal when killed), -1 on timeout, -2 when the
 * command cannot start, -3 when the output file cannot be made.
 */
int64_t bc_exec(const uint8_t *argv_flat, uint64_t argv_len, const uint8_t *cwd, uint64_t cwd_len,
                const uint8_t *env_flat, uint64_t env_len, int64_t timeout_ms, uint8_t *path_out, uint64_t path_cap) {
    char *args = (char *)malloc((size_t)argv_len + 1);
    char *envs = (char *)malloc((size_t)env_len + 1);
    char *dir = (char *)malloc((size_t)cwd_len + 1);
    char **argv = (char **)calloc((size_t)argv_len + 1, sizeof(char *));
    if (!args || !envs || !dir || !argv) {
        free(args); free(envs); free(dir); free(argv);
        return -2;
    }
    memcpy(args, argv_flat, (size_t)argv_len);
    args[argv_len] = '\0';
    memcpy(envs, env_flat, (size_t)env_len);
    envs[env_len] = '\0';
    memcpy(dir, cwd, (size_t)cwd_len);
    dir[cwd_len] = '\0';
    size_t argc = 0;
    for (size_t pos = 0; pos < argv_len; pos += strlen(args + pos) + 1) {
        argv[argc++] = args + pos;
    }

    const char *tmp = getenv("TMPDIR");
    char path[PATH_MAX];
    snprintf(path, sizeof(path), "%s%spi-bash-XXXXXX.log", tmp && *tmp ? tmp : "/tmp",
             tmp && *tmp && tmp[strlen(tmp) - 1] == '/' ? "" : "/");
    int out = mkstemps(path, 4);
    int64_t result = -3;
    if (out >= 0 && strlen(path) < path_cap) {
        memcpy(path_out, path, strlen(path) + 1);
        fcntl(out, F_SETFD, FD_CLOEXEC);
        pid_t pid = fork();
        if (pid == 0) {
            setpgid(0, 0);
            int null = open("/dev/null", O_RDONLY);
            dup2(null, STDIN_FILENO);
            dup2(out, STDOUT_FILENO);
            dup2(out, STDERR_FILENO);
            for (size_t pos = 0; pos < env_len; pos += strlen(envs + pos) + 1) {
                char *entry = envs + pos;
                char *eq = strchr(entry, '=');
                if (eq) {
                    *eq = '\0';
                    setenv(entry, eq + 1, 1);
                    *eq = '=';
                } else {
                    unsetenv(entry);
                }
            }
            if (dir[0] && chdir(dir) != 0) {
                _exit(126);
            }
            execvp(argv[0], argv);
            _exit(127);
        }
        result = -2;
        if (pid > 0) {
            setpgid(pid, pid);
            bc_group = pid;
            void (*old_int)(int) = signal(SIGINT, bc_kill_group);
            void (*old_term)(int) = signal(SIGTERM, bc_kill_group);
            void (*old_hup)(int) = signal(SIGHUP, bc_kill_group);
            int status = 0, timed_out = 0;
            int64_t waited_us = 0, step_us = 200;
            for (;;) {
                pid_t r = waitpid(pid, &status, timeout_ms > 0 ? WNOHANG : 0);
                if (r == pid) break;
                if (r < 0 && errno != EINTR) break;
                if (timeout_ms > 0 && waited_us >= timeout_ms * 1000) {
                    timed_out = 1;
                    kill(-pid, SIGKILL);
                    while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
                    break;
                }
                usleep((useconds_t)step_us);
                waited_us += step_us;
                if (step_us < 20000) step_us *= 2;
            }
            bc_group = 0;
            signal(SIGINT, old_int);
            signal(SIGTERM, old_term);
            signal(SIGHUP, old_hup);
            if (timed_out) result = -1;
            else if (WIFEXITED(status)) result = WEXITSTATUS(status);
            else if (WIFSIGNALED(status)) result = 128 + WTERMSIG(status);
        }
    }
    if (out >= 0) close(out);
    free(args); free(envs); free(dir); free(argv);
    return result;
}

/*
 * Copies the last `cap` bytes of the file into buf and fills stats with
 * [lines, bytes, length of the last line]. Deletes the file when the whole
 * output fits the limits (max_lines, max_bytes). Returns the bytes copied.
 */
int64_t bc_tail(const uint8_t *path, uint64_t path_len, uint8_t *buf, uint64_t cap, int64_t max_lines,
                int64_t max_bytes, int64_t *stats) {
    char name[PATH_MAX];
    if (path_len >= sizeof(name)) return -1;
    memcpy(name, path, (size_t)path_len);
    name[path_len] = '\0';
    FILE *f = fopen(name, "rb");
    if (!f) return -1;
    unsigned char chunk[65536];
    int64_t lines = 0, bytes = 0, line = 0, last_line = 0;
    int open_line = 0;
    size_t n;
    while ((n = fread(chunk, 1, sizeof(chunk), f)) > 0) {
        for (size_t i = 0; i < n; i++) {
            if (chunk[i] == '\n') {
                lines++;
                last_line = line;
                line = 0;
                open_line = 0;
            } else {
                line++;
                open_line = 1;
            }
        }
        bytes += (int64_t)n;
    }
    if (open_line) {
        lines++;
        last_line = line;
    }
    int64_t take = bytes < (int64_t)cap ? bytes : (int64_t)cap;
    int64_t got = 0;
    if (take > 0 && fseeko(f, (off_t)(bytes - take), SEEK_SET) == 0) {
        got = (int64_t)fread(buf, 1, (size_t)take, f);
    }
    fclose(f);
    if (lines <= max_lines && bytes <= max_bytes) unlink(name);
    stats[0] = lines;
    stats[1] = bytes;
    stats[2] = last_line;
    return got;
}

/* Small process-wide string store: live MCP connections survive between calls. */
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>

#define BC_KV_MAX 256
static struct { char *key; char *val; } bc_kv[BC_KV_MAX];
static struct { int64_t pid; int in_fd; } bc_kept[BC_KV_MAX];

static int bc_kv_find(const uint8_t *key, uint64_t len) {
    for (int i = 0; i < BC_KV_MAX; i++)
        if (bc_kv[i].key && strlen(bc_kv[i].key) == len && memcmp(bc_kv[i].key, key, len) == 0) return i;
    return -1;
}

/* An empty value removes the key. */
int32_t bc_kv_set(const uint8_t *key, uint64_t key_len, const uint8_t *val, uint64_t val_len) {
    int i = bc_kv_find(key, key_len);
    if (i >= 0) {
        free(bc_kv[i].val);
        bc_kv[i].val = NULL;
        if (val_len == 0) { free(bc_kv[i].key); bc_kv[i].key = NULL; return 0; }
    } else {
        if (val_len == 0) return 0;
        for (i = 0; i < BC_KV_MAX && bc_kv[i].key; i++) {}
        if (i == BC_KV_MAX) return -1;
        bc_kv[i].key = strndup((const char *)key, key_len);
    }
    bc_kv[i].val = strndup((const char *)val, val_len);
    return 0;
}

int64_t bc_kv_get(const uint8_t *key, uint64_t key_len, uint8_t *buf, uint64_t cap) {
    int i = bc_kv_find(key, key_len);
    if (i < 0) return 0;
    size_t n = strlen(bc_kv[i].val);
    if (n > cap) return -1;
    memcpy(buf, bc_kv[i].val, n);
    return (int64_t)n;
}

static void bc_stop_kept(void) {
    for (int i = 0; i < BC_KV_MAX; i++) {
        if (bc_kept[i].pid <= 0) continue;
        close(bc_kept[i].in_fd);
        kill((pid_t)bc_kept[i].pid, SIGTERM);
        bc_kept[i].pid = 0;
    }
}

/* Servers kept running are stopped when pi exits. */
int32_t bc_keep(int64_t pid, int32_t in_fd) {
    static int hooked = 0;
    if (!hooked) { atexit(bc_stop_kept); hooked = 1; }
    for (int i = 0; i < BC_KV_MAX; i++)
        if (bc_kept[i].pid <= 0) { bc_kept[i].pid = pid; bc_kept[i].in_fd = in_fd; return 0; }
    return -1;
}

int32_t bc_forget(int64_t pid) {
    for (int i = 0; i < BC_KV_MAX; i++)
        if (bc_kept[i].pid == pid) bc_kept[i].pid = 0;
    return 0;
}

/* Loopback listener for an OAuth redirect; returns the fd and stores the port. */
int64_t bc_listen(int64_t port, int32_t *out_port) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -errno;
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof addr);
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons((uint16_t)port);
    socklen_t len = sizeof addr;
    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) != 0 || listen(fd, 4) != 0
        || getsockname(fd, (struct sockaddr *)&addr, &len) != 0) {
        int saved = errno;
        close(fd);
        return -saved;
    }
    fcntl(fd, F_SETFD, FD_CLOEXEC);
    out_port[0] = ntohs(addr.sin_port);
    return fd;
}

/* One redirect request (its target) or a URL pasted on the terminal; 0 on timeout. */
int64_t bc_await_redirect(int32_t fd, int64_t timeout_ms, uint8_t *buf, uint64_t cap) {
    struct pollfd fds[2] = {{fd, POLLIN, 0}, {0, POLLIN, 0}};
    int n = poll(fds, isatty(0) ? 2 : 1, (int)timeout_ms);
    if (n <= 0) return 0;
    char req[8192];
    if (fds[1].revents & POLLIN) {
        ssize_t got = read(0, req, sizeof req - 1);
        if (got <= 0) return 0;
        while (got > 0 && (req[got - 1] == '\n' || req[got - 1] == '\r')) got--;
        if ((uint64_t)got > cap) return 0;
        memcpy(buf, req, (size_t)got);
        return got;
    }
    int client = accept(fd, NULL, NULL);
    if (client < 0) return 0;
    ssize_t got = 0;
    struct pollfd one = {client, POLLIN, 0};
    while (got < (ssize_t)sizeof req - 1 && poll(&one, 1, 2000) > 0) {
        ssize_t r = read(client, req + got, sizeof req - 1 - (size_t)got);
        if (r <= 0) break;
        got += r;
        req[got] = 0;
        if (strstr(req, "\r\n\r\n")) break;
    }
    req[got < 0 ? 0 : got] = 0;
    const char *page = "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n"
                       "<p>Signed in to the MCP server. You may now close this page.</p>";
    ssize_t ignored = write(client, page, strlen(page));
    (void)ignored;
    close(client);
    char *start = strchr(req, ' ');
    if (!start) return 0;
    start++;
    char *end = strchr(start, ' ');
    if (!end || (uint64_t)(end - start) > cap) return 0;
    memcpy(buf, start, (size_t)(end - start));
    return (int64_t)(end - start);
}

int64_t bc_now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* Theme colors: pi's okhsl() and oklch() (Bjorn Ottosson's OkLab, as pi-tui uses it). */
#include <ctype.h>
#include <math.h>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static const double bc_to_rgb[3][3] = {
    {4.0767416360759583, -3.3077115392580629, 0.2309699031821043},
    {-1.2684379732850315, 2.6097573492876882, -0.341319376002657},
    {-0.0041960761386756, -0.7034186179359362, 1.7076146940746117}};
static const double bc_to_lms[3][3] = {
    {1, 0.3963377773761749, 0.2158037573099136},
    {1, -0.1055613458156586, -0.0638541728258133},
    {1, -0.0894841775298119, -1.2914855480194092}};

static void bc_slopes(double a, double b, double k[3]) {
    for (int i = 0; i < 3; i++) k[i] = bc_to_lms[i][1] * a + bc_to_lms[i][2] * b;
}

static void bc_linear(double L, double a, double b, double out[3]) {
    double lms[3];
    for (int i = 0; i < 3; i++) {
        double v = bc_to_lms[i][0] * L + bc_to_lms[i][1] * a + bc_to_lms[i][2] * b;
        lms[i] = v * v * v;
    }
    for (int i = 0; i < 3; i++)
        out[i] = bc_to_rgb[i][0] * lms[0] + bc_to_rgb[i][1] * lms[1] + bc_to_rgb[i][2] * lms[2];
}

static int64_t bc_pack(const double linear[3]) {
    int64_t out = 0;
    for (int i = 0; i < 3; i++) {
        double v = linear[i] > 0.0031308 ? 1.055 * pow(linear[i], 1 / 2.4) - 0.055 : 12.92 * linear[i];
        v = v < 0 ? 0 : v > 1 ? 1 : v;
        out = out * 256 + (int64_t)floor(v * 255 + 0.5);
    }
    return out;
}

static double bc_max_saturation(double a, double b) {
    static const double fit[3][5] = {
        {1.19086277, 1.76576728, 0.59662641, 0.75515197, 0.56771245},
        {0.73956515, -0.45954404, 0.08285427, 0.12541073, -0.14503204},
        {1.35733652, -0.00915799, -1.1513021, -0.50559606, 0.00692167}};
    int ch = -1.8817031 * a - 0.80936501 * b > 1 ? 0 : 1.8144408 * a - 1.19445267 * b > 1 ? 1 : 2;
    const double *k = fit[ch], *w = bc_to_rgb[ch];
    double s = k[0] + k[1] * a + k[2] * b + k[3] * a * a + k[4] * a * b, slope[3];
    bc_slopes(a, b, slope);
    double f = 0, f1 = 0, f2 = 0;
    for (int i = 0; i < 3; i++) {
        double base = 1 + s * slope[i];
        f += w[i] * base * base * base;
        f1 += w[i] * 3 * slope[i] * base * base;
        f2 += w[i] * 6 * slope[i] * slope[i] * base;
    }
    return s - f * f1 / (f1 * f1 - 0.5 * f * f2);
}

static double bc_max_chroma(double a, double b, double L, double cl, double cc) {
    if (L <= cl) return cc * L / cl;
    double t = cc * (L - 1) / (cl - 1), slope[3], cube[3], first[3], second[3], best = 1.7976931348623157e308;
    bc_slopes(a, b, slope);
    for (int i = 0; i < 3; i++) {
        double v = L + t * slope[i];
        cube[i] = v * v * v;
        first[i] = 3 * slope[i] * v * v;
        second[i] = 6 * slope[i] * slope[i] * v;
    }
    for (int r = 0; r < 3; r++) {
        const double *w = bc_to_rgb[r];
        double f = w[0] * cube[0] + w[1] * cube[1] + w[2] * cube[2] - 1;
        double f1 = w[0] * first[0] + w[1] * first[1] + w[2] * first[2];
        double f2 = w[0] * second[0] + w[1] * second[1] + w[2] * second[2];
        double u = f1 / (f1 * f1 - 0.5 * f * f2);
        if (u >= 0 && -f * u < best) best = -f * u;
    }
    return t + best;
}

static int64_t bc_okhsl(double hue, double s, double l) {
    double L = (l * l + 0.206 * l) / ((1.206 / 1.03) * (l + 0.03)), a = 0, b = 0, linear[3];
    if (L > 0 && L < 1 && s > 0) {
        double angle = 2 * M_PI * fmod(fmod(hue, 360) + 360, 360) / 360;
        double x = cos(angle), y = sin(angle);
        double sat = bc_max_saturation(x, y), peak[3];
        bc_linear(1, sat * x, sat * y, peak);
        double top = peak[0] > peak[1] ? peak[0] : peak[1];
        if (peak[2] > top) top = peak[2];
        double cl = cbrt(1 / top), cc = cl * sat;
        double cmax = bc_max_chroma(x, y, L, cl, cc);
        double low = L * (cc / cl), high = (1 - L) * (cc / (1 - cl));
        double k = cmax / (low < high ? low : high);
        double mid_s = 0.11516993 + 1 / (7.4477897 + 4.1590124 * y + x * (-2.19557347 + 1.75198401 * y
            + x * (-2.13704948 - 10.02301043 * y + x * (-4.24894561 + 5.38770819 * y + 4.69891013 * x))));
        double mid_t = 0.11239642 + 1 / (1.6132032 - 0.68124379 * y + x * (0.40370612 + 0.90148123 * y
            + x * (-0.27087943 + 0.6122399 * y + x * (0.00299215 - 0.45399568 * y - 0.14661872 * x))));
        double cmid = 0.9 * k * sqrt(sqrt(1 / (1 / pow(L * mid_s, 4) + 1 / pow((1 - L) * mid_t, 4))));
        double c0 = sqrt(1 / (1 / pow(L * 0.4, 2) + 1 / pow((1 - L) * 0.8, 2)));
        double chroma;
        if (s < 0.8) {
            double t = 1.25 * s, k1 = 0.8 * c0;
            chroma = t * k1 / (1 - (1 - k1 / cmid) * t);
        } else {
            double t = 5 * (s - 0.8), k1 = 0.2 * cmid * cmid * 1.25 * 1.25 / c0;
            chroma = cmid + t * k1 / (1 - (1 - k1 / (cmax - cmid)) * t);
        }
        a = chroma * x;
        b = chroma * y;
    }
    bc_linear(L, a, b, linear);
    return bc_pack(linear);
}

static int bc_in_gamut(const double v[3]) {
    for (int i = 0; i < 3; i++)
        if (v[i] < -1e-7 || v[i] > 1 + 1e-7) return 0;
    return 1;
}

static int64_t bc_oklch(double l, double c, double h) {
    double x = cos(h * M_PI / 180), y = sin(h * M_PI / 180), linear[3], trial[3];
    bc_linear(l, c * x, c * y, linear);
    if (bc_in_gamut(linear)) return bc_pack(linear);
    double low = 0, high = c;
    bc_linear(l, 0, 0, linear);
    for (int i = 0; i < 20; i++) {
        double mid = (low + high) / 2;
        bc_linear(l, mid * x, mid * y, trial);
        if (bc_in_gamut(trial)) {
            low = mid;
            memcpy(linear, trial, sizeof linear);
        } else {
            high = mid;
        }
    }
    return bc_pack(linear);
}

/* "okhsl(h s l)" or "oklch(l c h)" as 0xRRGGBB, or -1. */
int64_t bc_color(const uint8_t *text, uint64_t len) {
    char buf[128], *p, *end;
    if (len >= sizeof buf) return -1;
    for (uint64_t i = 0; i < len; i++) buf[i] = (char)tolower(text[i]);
    buf[len] = 0;
    int hsl = strncmp(buf, "okhsl(", 6) == 0;
    if (!hsl && strncmp(buf, "oklch(", 6) != 0) return -1;
    double v[3];
    p = buf + 6;
    for (int i = 0; i < 3; i++) {
        v[i] = strtod(p, &end);
        if (end == p) return -1;
        p = end;
        if (*p == '%') {
            v[i] /= 100;
            p++;
        }
        if (strncmp(p, "deg", 3) == 0) p += 3;
    }
    while (*p == ' ') p++;
    if (strcmp(p, ")") != 0) return -1;
    if (hsl) return v[1] < 0 || v[1] > 1 || v[2] < 0 || v[2] > 1 ? -1 : bc_okhsl(v[0], v[1], v[2]);
    return v[0] < 0 || v[0] > 1 || v[1] < 0 ? -1 : bc_oklch(v[0], v[1], v[2]);
}
