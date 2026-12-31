"""A small terminal emulator and PTY driver for the screen tests."""
import fcntl, os, pty, re, select, struct, termios, time, unicodedata

ROWS, COLS = 34, 110


class Screen:
    def __init__(self):
        self.g = [[" "] * COLS for _ in range(ROWS)]
        self.r = self.c = 0
        self.buf = ""

    def feed(self, data):
        self.buf += data
        while self.buf:
            ch = self.buf[0]
            if ch == "\x1b":
                m = re.match(r"\x1b\[([?>=<]?)([0-9;:]*)([ -/]*)([@-~])|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1bP.*?\x1b\\|\x1b_.*?\x1b\\|\x1b[ #()][0-9A-Za-z]|\x1b[^\[\]P_ #()]", self.buf, re.S)
                if not m:
                    if len(self.buf) > 4000:
                        self.buf = self.buf[1:]; continue
                    return
                self.buf = self.buf[m.end():]
                if m.group(4) and not m.group(1):
                    self.csi(m.group(2), m.group(4))
                continue
            self.buf = self.buf[1:]
            if ch == "\r": self.c = 0
            elif ch == "\n": self.down()
            elif ch == "\b": self.c = max(0, self.c - 1)
            elif ch >= " ":
                w = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
                if unicodedata.combining(ch): continue
                if self.c + w > COLS: self.c = 0; self.down()
                self.g[self.r][self.c] = ch
                if w == 2: self.g[self.r][self.c + 1] = ""
                self.c += w

    def down(self):
        if self.r == ROWS - 1:
            self.g.pop(0); self.g.append([" "] * COLS)
        else:
            self.r += 1

    def csi(self, args, f):
        a = [int(x) if x.isdigit() else 0 for x in re.split("[;:]", args)] if args else []
        n = a[0] if a and a[0] else 1
        if f in "Hf":
            self.r = min(ROWS, (a[0] if a and a[0] else 1)) - 1
            self.c = min(COLS, (a[1] if len(a) > 1 and a[1] else 1)) - 1
        elif f == "A": self.r = max(0, self.r - n)
        elif f == "B": self.r = min(ROWS - 1, self.r + n)
        elif f == "C": self.c = min(COLS - 1, self.c + n)
        elif f == "D": self.c = max(0, self.c - n)
        elif f == "G": self.c = min(COLS, n) - 1
        elif f == "d": self.r = min(ROWS, n) - 1
        elif f == "J":
            mode = a[0] if a else 0
            if mode >= 2: self.g = [[" "] * COLS for _ in range(ROWS)]
            else:
                self.g[self.r][self.c:] = [" "] * (COLS - self.c)
                for i in range(self.r + 1, ROWS): self.g[i] = [" "] * COLS
        elif f == "K":
            mode = a[0] if a else 0
            if mode == 0: self.g[self.r][self.c:] = [" "] * (COLS - self.c)
            elif mode == 2: self.g[self.r] = [" "] * COLS
            else: self.g[self.r][:self.c + 1] = [" "] * (self.c + 1)
        elif f == "X":
            end = min(COLS, self.c + n)
            self.g[self.r][self.c:end] = [" "] * (end - self.c)

    def text(self):
        return "\n".join("".join(row).rstrip() for row in self.g)


class Term:
    def __init__(self, argv, env, cwd):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(cwd)
            os.execve(argv[0], argv, env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        self.screen, self.tail = Screen(), b""

    def pump(self, secs):
        end = time.time() + secs
        while time.time() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    return
                if b"\x1b[6n" in data: os.write(self.fd, b"\x1b[%d;%dR" % (self.screen.r + 1, self.screen.c + 1))
                if b"\x1b[c" in data: os.write(self.fd, b"\x1b[?62;22c")
                data = self.tail + data
                try:
                    text, self.tail = data.decode(), b""
                except UnicodeDecodeError as e:
                    text, self.tail = data[:e.start].decode(errors="replace"), data[e.start:]
                self.screen.feed(text)

    def send(self, keys, wait=1.0, label=None):
        os.write(self.fd, keys.encode())
        self.pump(wait)
        if label: self.show(label)

    def show(self, label):
        print(f"===== {label} =====\n{self.screen.text()}")

    def close(self):
        try:
            os.kill(self.pid, 9); os.waitpid(self.pid, 0)
        except OSError:
            pass
