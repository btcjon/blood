/* Run a command in its own process group, on a pipe or a pseudo-terminal. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <pty.h>
#else
#include <util.h>
#endif

static char **bx_split(const uint8_t *flat, uint64_t len, char **copy_out) {
    size_t n = 0;
    for (uint64_t i = 0; i < len; i++) if (flat[i] == 0) n++;
    char *copy = malloc(len + 1);
    char **v = calloc(n + 1, sizeof(char *));
    if (!copy || !v) { free(copy); free(v); return NULL; }
    memcpy(copy, flat, len);
    copy[len] = 0;
    size_t idx = 0;
    for (uint64_t pos = 0; pos < len && idx < n; pos += strlen(copy + pos) + 1) v[idx++] = copy + pos;
    *copy_out = copy;
    return v;
}

/* tty: 0 pipes with no input, 1 a terminal, 2 pipes with input.
   out_fds[0] = write end for stdin (-1 without input), out_fds[1] = output. */
int64_t bx_spawn(const uint8_t *argv_flat, uint64_t argv_len, const uint8_t *cwd, uint64_t cwd_len,
                 const uint8_t *env_flat, uint64_t env_len, int32_t tty, int32_t *out_fds) {
    char *copy = NULL, *env_copy = NULL, cwd_c[4096];
    if (!argv_len || cwd_len >= sizeof(cwd_c)) return -EINVAL;
    char **argv = bx_split(argv_flat, argv_len, &copy);
    char **env = env_len ? bx_split(env_flat, env_len, &env_copy) : NULL;
    if (!argv) return -ENOMEM;
    memcpy(cwd_c, cwd, cwd_len);
    cwd_c[cwd_len] = 0;

    int feed[2] = {-1, -1};
    int piped = tty == 2;
    if (piped) tty = 0;
    int out[2] = {-1, -1}, master = -1, slave = -1, st[2];
    if (tty) {
        struct winsize ws = {24, 120, 0, 0};
        if (openpty(&master, &slave, NULL, NULL, &ws) != 0) return -errno;
        fcntl(master, F_SETFD, FD_CLOEXEC);
    } else if (pipe(out) != 0) {
        return -errno;
    }
    if (piped) {
        if (pipe(feed) != 0) return -errno;
        fcntl(feed[1], F_SETFD, FD_CLOEXEC);
    }
    if (pipe(st) != 0) return -errno;
    fcntl(st[0], F_SETFD, FD_CLOEXEC);
    fcntl(st[1], F_SETFD, FD_CLOEXEC);
    if (!tty) fcntl(out[0], F_SETFD, FD_CLOEXEC);
    signal(SIGPIPE, SIG_IGN);

    pid_t pid = fork();
    if (pid < 0) return -errno;
    if (pid == 0) {
        signal(SIGPIPE, SIG_DFL);
        setsid();
        if (tty) {
            ioctl(slave, TIOCSCTTY, 0);
            dup2(slave, 0); dup2(slave, 1); dup2(slave, 2);
            if (slave > 2) close(slave);
        } else {
            int devnull = piped ? feed[0] : open("/dev/null", O_RDONLY);
            dup2(devnull, 0); dup2(out[1], 1); dup2(out[1], 2);
            if (devnull > 2) close(devnull);
            if (out[1] > 2) close(out[1]);
        }
        if (env) for (char **e = env; *e; e++) putenv(*e);
        if (!cwd_c[0] || chdir(cwd_c) == 0) execvp(argv[0], argv);
        int err = errno;
        ssize_t ignored = write(st[1], &err, sizeof(err));
        (void)ignored;
        _exit(127);
    }
    close(st[1]);
    if (piped) close(feed[0]);
    if (tty) close(slave); else close(out[1]);
    free(argv); free(copy); free(env); free(env_copy);
    int err = 0;
    ssize_t got;
    do got = read(st[0], &err, sizeof(err)); while (got < 0 && errno == EINTR);
    close(st[0]);
    if (got == (ssize_t)sizeof(err)) {
        close(tty ? master : out[0]);
        waitpid(pid, NULL, 0);
        return -err;
    }
    out_fds[0] = tty ? dup(master) : feed[1];
    if (tty) fcntl(out_fds[0], F_SETFD, FD_CLOEXEC);
    out_fds[1] = tty ? master : out[0];
    return pid;
}

/* >0 bytes, 0 timeout, -1 end. */
int64_t bx_read(int32_t fd, uint8_t *buf, uint64_t cap, int32_t timeout_ms) {
    struct pollfd p = {fd, POLLIN, 0};
    int rc;
    do rc = poll(&p, 1, timeout_ms); while (rc < 0 && errno == EINTR);
    if (rc == 0) return 0;
    if (rc < 0) return -1;
    ssize_t n;
    do n = read(fd, buf, cap); while (n < 0 && errno == EINTR);
    return n > 0 ? n : -1;
}

int32_t bx_write(int32_t fd, const uint8_t *buf, uint64_t len) {
    uint64_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, len - off);
        if (n <= 0) { if (errno == EINTR) continue; return -1; }
        off += n;
    }
    return 0;
}

int32_t bx_close(int32_t fd) { return fd < 0 ? 0 : close(fd); }

/* -1000 while running, else the exit code (128 + signal when killed). */
int32_t bx_exit(int64_t pid) {
    int status = 0;
    pid_t r = waitpid((pid_t)pid, &status, WNOHANG);
    if (r == 0) return -1000;
    if (r < 0) return -1;
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    return 128 + WTERMSIG(status);
}

void bx_kill(int64_t pid, int32_t sig) {
    if (pid > 1) { kill(-(pid_t)pid, sig); kill((pid_t)pid, sig); }
}

/* Length of the variable's value copied into buf, or -1 when unset or too long. */
int64_t bx_getenv(const uint8_t *name, int64_t name_len, uint8_t *buf, int64_t cap) {
    char key[256];
    if (name_len <= 0 || name_len >= (int64_t)sizeof key) return -1;
    memcpy(key, name, (size_t)name_len);
    key[name_len] = 0;
    const char *value = getenv(key);
    if (!value) return -1;
    int64_t n = (int64_t)strlen(value);
    if (n > cap) return -1;
    memcpy(buf, value, (size_t)n);
    return n;
}

int32_t bx_isatty(int32_t fd) { return isatty(fd) ? 1 : 0; }

int64_t bx_getcwd(uint8_t *buf, int64_t cap) {
    if (!getcwd((char *)buf, (size_t)cap)) return -1;
    return (int64_t)strlen((char *)buf);
}

/* Replaces this process, keeping the terminal. Returns only on failure. */
int32_t bx_exec(const uint8_t *argv_flat, uint64_t argv_len) {
    char *copy = NULL;
    char **argv = bx_split(argv_flat, argv_len, &copy);
    if (!argv || !argv[0]) return -1;
    execvp(argv[0], argv);
    return -errno;
}
