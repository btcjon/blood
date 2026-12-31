/*
 * Child processes for stdio MCP servers. Adapted from c_src/stdio_proc.c, with
 * what a long-lived, untrusted server needs: every write and read has a
 * deadline, stderr is drained while we wait (a chatty server cannot block on a
 * full pipe), a closed pipe never raises SIGPIPE, and each server has its own
 * process group so closing it also ends whatever it spawned.
 *
 * A server is named by a slot number. All symbols are prefixed bm_.
 */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

extern char **environ;

#define BM_SLOTS 128
#define BM_LINE_MAX (16u * 1024u * 1024u)
#define BM_ERR_TAIL 2048u
#define BM_SLICE_MS 50

typedef struct {
    int used;
    pid_t pid;
    int in, out, err;
    char *buf; /* unread stdout */
    size_t len, cap, scanned;
    size_t line; /* length of the line bm_wait reported */
    size_t skip; /* bytes bm_take consumes, newline included */
    int eof;
    char tail[BM_ERR_TAIL];
    size_t tail_len;
} bm_slot;

static bm_slot bm_slots[BM_SLOTS];
static pthread_mutex_t bm_lock = PTHREAD_MUTEX_INITIALIZER;

int64_t bm_now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void bm_close_one(int *fd) {
    if (*fd >= 0) close(*fd);
    *fd = -1;
}

static bm_slot *bm_get(int64_t id) {
    if (id < 0 || id >= BM_SLOTS || !bm_slots[id].used) return NULL;
    return &bm_slots[id];
}

/* The variables a server inherits; the rest of our environment (API keys,
 * tokens) stays with us. The same list Codex uses. */
static const char *const bm_inherited[] = {
    "HOME", "LOGNAME", "PATH", "SHELL", "USER", "__CF_USER_TEXT_ENCODING",
    "LANG", "LC_ALL", "TERM", "TMPDIR", "TZ",
};
#define BM_INHERITED (sizeof(bm_inherited) / sizeof(bm_inherited[0]))

static int bm_same_name(const char *a, const char *b) {
    while (*a && *a != '=' && *a == *b) {
        a++;
        b++;
    }
    return (*a == '=' || !*a) && (*b == '=' || !*b);
}

/* Splits `n` bytes of NUL-terminated strings; returns a NULL-ended vector. */
static char **bm_split(char *flat, size_t n, size_t *count, size_t extra) {
    size_t c = 0;
    for (size_t i = 0; i < n; i++) c += flat[i] == 0;
    char **v = calloc(c + extra + 1, sizeof(char *));
    if (!v) return NULL;
    size_t pos = 0;
    for (size_t i = 0; i < c; i++) {
        v[i] = flat + pos;
        pos += strlen(flat + pos) + 1;
    }
    *count = c;
    return v;
}

static int bm_pipe(int p[2]) {
    if (pipe(p) != 0) return -1;
    fcntl(p[0], F_SETFD, FD_CLOEXEC);
    fcntl(p[1], F_SETFD, FD_CLOEXEC);
    return 0;
}

/*
 * argv and env are NUL-terminated strings laid end to end. env entries are
 * "KEY=VALUE" and override the inherited ones. Returns a slot, or -errno
 * (including a failed chdir or exec, which the child reports back).
 */
int64_t bm_spawn(const uint8_t *argv_flat, uint64_t argv_len, const uint8_t *env_flat, uint64_t env_len,
                 const uint8_t *cwd, uint64_t cwd_len) {
    if (!argv_flat || argv_len == 0 || argv_flat[argv_len - 1] != 0) return -EINVAL;
    if (env_len > 0 && env_flat[env_len - 1] != 0) return -EINVAL;

    int64_t id = -1;
    pthread_mutex_lock(&bm_lock);
    for (int i = 0; i < BM_SLOTS; i++) {
        if (!bm_slots[i].used) {
            memset(&bm_slots[i], 0, sizeof(bm_slot));
            bm_slots[i].used = 1;
            bm_slots[i].pid = -1;
            bm_slots[i].in = bm_slots[i].out = bm_slots[i].err = -1;
            id = i;
            break;
        }
    }
    pthread_mutex_unlock(&bm_lock);
    if (id < 0) return -EMFILE;

    int64_t result = -ENOMEM;
    char *args = malloc(argv_len);
    char *envs = malloc(env_len + 1);
    char *dir = malloc(cwd_len + 1);
    char **argv = NULL, **envp = NULL;
    char *inherited[BM_INHERITED] = {0};
    int in[2] = {-1, -1}, out[2] = {-1, -1}, err[2] = {-1, -1}, status[2] = {-1, -1};
    if (!args || !envs || !dir) goto done;
    memcpy(args, argv_flat, argv_len);
    if (env_len) memcpy(envs, env_flat, env_len);
    if (cwd_len) memcpy(dir, cwd, cwd_len);
    dir[cwd_len] = 0;

    size_t argc = 0, envc = 0;
    argv = bm_split(args, argv_len, &argc, 0);
    envp = bm_split(envs, env_len, &envc, BM_INHERITED);
    if (!argv || !envp) goto done;
    for (size_t k = 0; k < BM_INHERITED; k++) {
        const char *value = getenv(bm_inherited[k]);
        if (!value) continue;
        int set = 0;
        for (size_t i = 0; i < envc; i++) set |= bm_same_name(envp[i], bm_inherited[k]);
        if (set) continue;
        size_t n = strlen(bm_inherited[k]) + strlen(value) + 2;
        inherited[k] = malloc(n);
        if (!inherited[k]) goto done;
        snprintf(inherited[k], n, "%s=%s", bm_inherited[k], value);
        envp[envc++] = inherited[k];
    }
    envp[envc] = NULL;

    if (bm_pipe(in) || bm_pipe(out) || bm_pipe(err) || bm_pipe(status)) {
        result = -errno;
        goto done;
    }
    pid_t pid = fork();
    if (pid < 0) {
        result = -errno;
        goto done;
    }
    if (pid == 0) {
        setpgid(0, 0);
        signal(SIGPIPE, SIG_DFL);
        dup2(in[0], STDIN_FILENO);
        dup2(out[1], STDOUT_FILENO);
        dup2(err[1], STDERR_FILENO);
        if (!dir[0] || chdir(dir) == 0) {
            environ = envp;
            execvp(argv[0], argv);
        }
        int e = errno;
        ssize_t ignored = write(status[1], &e, sizeof(e));
        (void)ignored;
        _exit(127);
    }
    setpgid(pid, pid);
    bm_close_one(&status[1]);
    int child_errno = 0;
    ssize_t n;
    do {
        n = read(status[0], &child_errno, sizeof(child_errno));
    } while (n < 0 && errno == EINTR);
    if (n > 0) {
        while (waitpid(pid, NULL, 0) < 0 && errno == EINTR) {}
        result = -(child_errno ? child_errno : ENOENT);
        goto done;
    }

    bm_slot *s = &bm_slots[id];
    s->pid = pid;
    s->in = in[1];
    s->out = out[0];
    s->err = err[0];
    in[1] = out[0] = err[0] = -1;
    fcntl(s->in, F_SETFL, fcntl(s->in, F_GETFL) | O_NONBLOCK);
    fcntl(s->out, F_SETFL, fcntl(s->out, F_GETFL) | O_NONBLOCK);
    fcntl(s->err, F_SETFL, fcntl(s->err, F_GETFL) | O_NONBLOCK);
#ifdef F_SETNOSIGPIPE
    fcntl(s->in, F_SETNOSIGPIPE, 1);
#else
    signal(SIGPIPE, SIG_IGN);
#endif
    result = id;

done:
    bm_close_one(&in[0]);
    bm_close_one(&in[1]);
    bm_close_one(&out[0]);
    bm_close_one(&out[1]);
    bm_close_one(&err[0]);
    bm_close_one(&err[1]);
    bm_close_one(&status[0]);
    bm_close_one(&status[1]);
    for (size_t k = 0; k < BM_INHERITED; k++) free(inherited[k]);
    free(argv);
    free(envp);
    free(args);
    free(envs);
    free(dir);
    if (result < 0) bm_slots[id].used = 0;
    return result;
}

static void bm_drain_err(bm_slot *s) {
    char chunk[4096];
    /* Bounded, so a server flooding stderr cannot hold us here. */
    for (int round = 0; round < 16 && s->err >= 0; round++) {
        ssize_t n = read(s->err, chunk, sizeof(chunk));
        if (n == 0) bm_close_one(&s->err);
        if (n <= 0) return;
        size_t got = (size_t)n;
        const char *from = chunk;
        if (got > BM_ERR_TAIL) {
            from += got - BM_ERR_TAIL;
            got = BM_ERR_TAIL;
        }
        if (s->tail_len + got > BM_ERR_TAIL) {
            size_t drop = s->tail_len + got - BM_ERR_TAIL;
            memmove(s->tail, s->tail + drop, s->tail_len - drop);
            s->tail_len -= drop;
        }
        memcpy(s->tail + s->tail_len, from, got);
        s->tail_len += got;
    }
}

/* One read from stdout into the buffer: 1 read something, 0 nothing, -3 too long. */
static int bm_fill(bm_slot *s) {
    if (s->out < 0) return 0;
    if (s->cap - s->len < 4096) {
        if (s->len >= BM_LINE_MAX) return -3;
        size_t cap = s->cap ? s->cap * 2 : 8192;
        char *grown = realloc(s->buf, cap);
        if (!grown) return -3;
        s->buf = grown;
        s->cap = cap;
    }
    ssize_t n = read(s->out, s->buf + s->len, s->cap - s->len);
    if (n > 0) {
        s->len += (size_t)n;
        return 1;
    }
    if (n == 0 || (errno != EAGAIN && errno != EINTR)) s->eof = 1;
    return 0;
}

static int bm_exited(bm_slot *s) {
    siginfo_t info;
    memset(&info, 0, sizeof(info));
    /* WNOWAIT: bm_close reaps, so the pid cannot be reused before the group kill. */
    if (waitid(P_PID, (id_t)s->pid, &info, WEXITED | WNOHANG | WNOWAIT) != 0) return 1;
    return info.si_pid != 0;
}

/* Writes all of data: 0 done, -1 timed out, -2 the server is gone. */
int64_t bm_send(int64_t id, const uint8_t *data, uint64_t len, int64_t timeout_ms) {
    bm_slot *s = bm_get(id);
    if (!s || s->in < 0) return -2;
    int64_t deadline = bm_now_ms() + timeout_ms;
    uint64_t off = 0;
    while (off < len) {
        ssize_t n = write(s->in, data + off, len - off);
        if (n > 0) {
            off += (uint64_t)n;
            continue;
        }
        if (n < 0 && errno != EAGAIN && errno != EINTR) return -2;
        if (bm_now_ms() >= deadline) return -1;
        /* Keep reading meanwhile: the server may be blocked writing to us. */
        struct pollfd p[3] = {{s->in, POLLOUT, 0}, {s->eof ? -1 : s->out, POLLIN, 0}, {s->err, POLLIN, 0}};
        poll(p, 3, BM_SLICE_MS);
        if (p[1].revents && bm_fill(s) == -3) return -2;
        if (p[2].revents) bm_drain_err(s);
    }
    return 0;
}

/*
 * Waits for one line of stdout and returns its length (bm_take copies it).
 * -1 timed out, -2 the server is gone, -3 the line is too long.
 */
int64_t bm_wait(int64_t id, int64_t timeout_ms) {
    bm_slot *s = bm_get(id);
    if (!s) return -2;
    int64_t deadline = bm_now_ms() + timeout_ms;
    int last = 0;
    for (;;) {
        char *nl = s->len > s->scanned ? memchr(s->buf + s->scanned, '\n', s->len - s->scanned) : NULL;
        if (nl) {
            size_t n = (size_t)(nl - s->buf);
            s->skip = n + 1;
            while (n > 0 && s->buf[n - 1] == '\r') n--;
            if (n == 0) { /* blank line */
                memmove(s->buf, s->buf + s->skip, s->len - s->skip);
                s->len -= s->skip;
                s->scanned = 0;
                continue;
            }
            s->line = n;
            return (int64_t)n;
        }
        s->scanned = s->len;
        if (s->eof) return -2;
        if (last) return -1;
        int64_t left = deadline - bm_now_ms();
        if (left <= 0) {
            left = 0;
            last = 1; /* one more look at what already arrived */
        }
        struct pollfd p[2] = {{s->out, POLLIN, 0}, {s->err, POLLIN, 0}};
        int rc = poll(p, 2, left > BM_SLICE_MS ? BM_SLICE_MS : (int)left);
        if (p[1].revents) bm_drain_err(s);
        if (rc > 0 && p[0].revents) {
            if (bm_fill(s) == -3) return -3;
            last = last && s->len <= s->scanned;
        } else if (bm_exited(s)) {
            /* Gone, though something it started may still hold the pipe. */
            if (bm_fill(s) != 1) s->eof = 1;
        }
    }
}

int64_t bm_take(int64_t id, uint8_t *out, uint64_t cap) {
    bm_slot *s = bm_get(id);
    if (!s || !s->skip || cap < s->line) return -1;
    size_t n = s->line;
    memcpy(out, s->buf, n);
    memmove(s->buf, s->buf + s->skip, s->len - s->skip);
    s->len -= s->skip;
    s->skip = s->line = s->scanned = 0;
    return (int64_t)n;
}

/* The last bytes the server wrote to stderr. */
int64_t bm_stderr(int64_t id, uint8_t *out, uint64_t cap) {
    bm_slot *s = bm_get(id);
    if (!s) return 0;
    bm_drain_err(s);
    size_t n = s->tail_len < cap ? s->tail_len : cap;
    memcpy(out, s->tail + (s->tail_len - n), n);
    return (int64_t)n;
}

static int bm_wait_exit(bm_slot *s, int ms) {
    int64_t deadline = bm_now_ms() + ms;
    while (!bm_exited(s)) {
        if (bm_now_ms() >= deadline) return 0;
        bm_drain_err(s);
        struct timespec ts = {0, 10000000L};
        nanosleep(&ts, NULL);
    }
    return 1;
}

/* Closes stdin, then TERM and KILL to the server's process group, and reaps. */
int32_t bm_close(int64_t id) {
    bm_slot *s = bm_get(id);
    if (!s) return 0;
    bm_close_one(&s->in);
    if (!bm_wait_exit(s, 500)) {
        kill(-s->pid, SIGTERM);
        bm_wait_exit(s, 500);
    }
    kill(-s->pid, SIGKILL);
    kill(s->pid, SIGKILL);
    /* Bounded: a process stuck in the kernel must not hang us. */
    for (int i = 0; i < 100; i++) {
        pid_t r = waitpid(s->pid, NULL, WNOHANG);
        if (r > 0 || (r < 0 && errno != EINTR)) break;
        struct timespec ts = {0, 10000000L};
        nanosleep(&ts, NULL);
    }
    bm_close_one(&s->out);
    bm_close_one(&s->err);
    free(s->buf);
    s->buf = NULL;
    pthread_mutex_lock(&bm_lock);
    s->used = 0;
    pthread_mutex_unlock(&bm_lock);
    return 0;
}
