#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

/*
 * Minimal POSIX subprocess stdio pipe shim for blood-codex.
 * Spawns an official external process (e.g. `codex app-server` or `codex exec --json`)
 * with piped stdin, stdout, and stderr.
 *
 * argv_flat: NUL-separated argument strings concatenated together.
 * argv_len:  byte length of argv_flat (last byte should be '\0').
 * cwd:       optional NUL-terminated working directory (empty string to inherit).
 * flags:     bit 0 = child inherits our stdin, bit 1 = child inherits our stderr
 *            (the matching out_fds entry is then -1).
 * out_fds:   int32_t[3] receiving [stdin_write_fd, stdout_read_fd, stderr_read_fd].
 * A failed chdir/exec is reported as -errno, not as a child that exits 127.
 *
 * Returns child pid (>0) on success, or -errno on failure.
 */
int64_t bc_spawn(const uint8_t *argv_flat, uint64_t argv_len, const uint8_t *cwd, uint64_t cwd_len, int32_t flags, int32_t *out_fds) {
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

    int st_pipe[2] = {-1, -1};
    if (pipe(st_pipe) != 0) {
        int saved = errno;
        close(in_pipe[0]); close(in_pipe[1]);
        close(out_pipe[0]); close(out_pipe[1]);
        close(err_pipe[0]); close(err_pipe[1]);
        free(copy);
        free(argv);
        free(cwd_c);
        return -saved;
    }
    fcntl(st_pipe[0], F_SETFD, FD_CLOEXEC);
    fcntl(st_pipe[1], F_SETFD, FD_CLOEXEC);
    /* A dead child must surface as a write error, not kill us. */
    signal(SIGPIPE, SIG_IGN);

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
        signal(SIGPIPE, SIG_DFL);
        if (!(flags & 1)) dup2(in_pipe[0], STDIN_FILENO);
        dup2(out_pipe[1], STDOUT_FILENO);
        if (!(flags & 2)) dup2(err_pipe[1], STDERR_FILENO);

        close(in_pipe[0]); close(in_pipe[1]);
        close(out_pipe[0]); close(out_pipe[1]);
        close(err_pipe[0]); close(err_pipe[1]);

        if (!cwd_c || cwd_c[0] == '\0' || chdir(cwd_c) == 0) {
            execvp(argv[0], argv);
        }
        int child_errno = errno;
        ssize_t ignored = write(st_pipe[1], &child_errno, sizeof(child_errno));
        (void)ignored;
        _exit(127);
    }

    close(in_pipe[0]);
    close(out_pipe[1]);
    close(err_pipe[1]);
    close(st_pipe[1]);
    free(copy);
    free(argv);
    free(cwd_c);

    int child_errno = 0;
    ssize_t got;
    do {
        got = read(st_pipe[0], &child_errno, sizeof(child_errno));
    } while (got < 0 && errno == EINTR);
    close(st_pipe[0]);
    if (got == (ssize_t)sizeof(child_errno)) {
        close(in_pipe[1]); close(out_pipe[0]); close(err_pipe[0]);
        int status = 0;
        waitpid(pid, &status, 0);
        return -child_errno;
    }
    if (flags & 1) { close(in_pipe[1]); in_pipe[1] = -1; }
    if (flags & 2) { close(err_pipe[0]); err_pipe[0] = -1; }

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
    pid_t r;
    do {
        r = waitpid((pid_t)pid, &status, 0);
    } while (r < 0 && errno == EINTR);
    if (r < 0) {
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
 * Copies the current process working directory via POSIX getcwd() into `buf`.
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

/*
 * Spawns an interactive child process inheriting the parent's stdin/stdout/stderr
 * (e.g. for handing off a session to `codex resume <id> -C <cwd>` after the TUI
 * has exited and restored the terminal).
 *
 * Returns child exit code (>= 0), -signal if killed by signal, or -errno on error.
 */
int32_t bc_run_interactive(const uint8_t *argv_flat, uint64_t argv_len, const uint8_t *cwd, uint64_t cwd_len) {
    if (!argv_flat || argv_len == 0) {
        return -EINVAL;
    }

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
        pos += strlen(copy + pos) + 1;
    }
    argv[idx] = NULL;

    pid_t pid = fork();
    if (pid < 0) {
        int saved = errno;
        free(copy);
        free(argv);
        free(cwd_c);
        return -saved;
    }

    if (pid == 0) {
        if (cwd_c && cwd_c[0] != '\0') {
            if (chdir(cwd_c) != 0) {
                _exit(126);
            }
        }
        execvp(argv[0], argv);
        _exit(127);
    }

    free(copy);
    free(argv);
    free(cwd_c);

    int status = 0;
    pid_t r;
    do {
        r = waitpid(pid, &status, 0);
    } while (r < 0 && errno == EINTR);
    if (r < 0) {
        return -1;
    }
    if (WIFEXITED(status)) {
        return (int32_t)WEXITSTATUS(status);
    }
    if (WIFSIGNALED(status)) {
        return -(int32_t)WTERMSIG(status);
    }
    return -1;
}

/* 1 when fd is a terminal, else 0. */
int32_t bc_isatty(int32_t fd) {
    return isatty(fd) ? 1 : 0;
}

/* 1 when the NUL-free path names a directory, else 0. */
int32_t bc_is_dir(const uint8_t *path, uint64_t len) {
    char buf[4096];
    struct stat st;
    if (!path || len == 0 || len >= sizeof(buf)) return 0;
    memcpy(buf, path, (size_t)len);
    buf[len] = '\0';
    return (stat(buf, &st) == 0 && S_ISDIR(st.st_mode)) ? 1 : 0;
}
