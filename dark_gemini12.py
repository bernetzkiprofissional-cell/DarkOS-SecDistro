#!/usr/bin/env python3
"""
DARK GEMINI - autonomous terminal agent powered by Google Gemini.
Runs on Termux, Linux, macOS and Windows PowerShell. Zero dependencies (Python 3.8+).

Run:
  python dark_gemini.py                 first start asks for your AI Studio key
  python dark_gemini.py --auto          never ask (catastrophic commands stay blocked)
  python dark_gemini.py --ask-all       ask before every command / file write
  python dark_gemini.py --resume        continue the last session
  python dark_gemini.py --resume 3      resume session #3 from /history
  python dark_gemini.py --key AIza...   add + activate a key from the command line
  python dark_gemini.py --list-models   models your key can use
  python dark_gemini.py --voice         start with VOICE mode ON (type v anytime to toggle)
  python dark_gemini.py --deep          let the model think longer (slower)
  python dark_gemini.py --no-anim       skip banner animation (faster start)
  python dark_gemini.py --model <id>    use another model for this run

Default mode is SMART: safe work runs without questions, only risky actions ask.
Inside the agent type /help.
"""
import os, sys, re, json, time, shutil, argparse, subprocess, platform, threading, signal, uuid, html
import socket, fnmatch, tempfile, queue
from concurrent.futures import ThreadPoolExecutor
import urllib.request, urllib.error, urllib.parse
from datetime import datetime

VERSION = "4.6"
API = os.environ.get("DARK_GEMINI_API", "https://generativelanguage.googleapis.com/v1beta")
DEFAULT_MODEL = "gemini-3.5-flash-lite"
HOME = os.path.join(os.path.expanduser("~"), ".dark_gemini")
CONF = os.path.join(HOME, "config.json")
SESS_DIR = os.path.join(HOME, "sessions")
MEM_FILE = os.path.join(HOME, "memory.json")
BACKUP_DIR = os.path.join(HOME, "backups")
OLD_CONF = os.path.join(os.path.expanduser("~"), ".gemini_agent.json")
IS_WIN = os.name == "nt"
MAX_OUT = 8000
MAX_STEPS = 40
LIVE_LINES = 60
COMPACT_TOKENS = int(os.environ.get("DG_COMPACT_TOKENS", "60000"))
COMPACT_MSGS = int(os.environ.get("DG_COMPACT_MSGS", "70"))

# ======================================================================
# terminal + red palette
# ======================================================================
def setup_terminal():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if IS_WIN:
        try:
            import ctypes
            k = ctypes.windll.kernel32
            for std in (-11, -12):
                h = k.GetStdHandle(std)
                m = ctypes.c_uint32()
                if k.GetConsoleMode(h, ctypes.byref(m)):
                    k.SetConsoleMode(h, m.value | 0x0004)  # enable ANSI colors
        except Exception:
            pass

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
ANIM = "--no-anim" not in sys.argv and not os.environ.get("DG_NO_ANIM")
RST = "\033[0m"
RED, CRIM, DEEP, DARKR, SHADOW, GREY, TXT, WHITE = 196, 160, 124, 88, 88, 245, 252, 231
RAMP_D = [196, 160, 124, 88, 52]
BAR_RAMP = [88, 124, 160, 196, 203]

try:
    if IS_WIN:
        raise ImportError
    import readline  # noqa: F401
    HAS_RL = True
except ImportError:
    HAS_RL = False

def fg(n):
    return "\033[38;5;%dm" % n

def paint(n, s, bold=False):
    if not COLOR:
        return s
    b = "\033[1m" if bold else ""
    return b + fg(n) + s + RST

def red(s):   return paint(RED, s)
def bred(s):  return paint(RED, s, True)
def crim(s):  return paint(CRIM, s)
def dim(s):   return paint(GREY, s)
def txt(s):   return paint(TXT, s)

def tag(name):
    if not COLOR:
        return "[%s]" % name
    return "\033[1m\033[48;5;160m\033[38;5;231m %s \033[0m" % name

def P(s, n=RED):
    if not COLOR:
        return s
    if HAS_RL:
        return "\001" + fg(n) + "\002" + s + "\001" + RST + "\002"
    return fg(n) + s + RST

def W():
    return min(max(shutil.get_terminal_size((80, 24)).columns, 30), 110)

ANSI_RX = re.compile(r"\033\[[0-9;]*[A-Za-z]")

def vlen(s):
    return len(ANSI_RX.sub("", s))

OUT_LOCK = threading.RLock()

def out(s="", end="\n", clear=True):
    with OUT_LOCK:
        if clear and SPIN.run:
            sys.stdout.write("\r\033[2K")
        sys.stdout.write(s + end)
        sys.stdout.flush()

def hrule(n, ch="─"):
    n = max(0, n)
    if not COLOR:
        return ch * n
    res = []
    for i in range(n):
        res.append(fg(RAMP_D[min(len(RAMP_D) - 1, i * len(RAMP_D) // max(n, 1))]) + ch)
    return "".join(res) + RST

def bar(frac, width):
    frac = max(0.0, min(1.0, frac))
    n = int(frac * width + 0.5)
    if not COLOR:
        return "[" + "#" * n + "-" * (width - n) + "]"
    s = []
    for i in range(width):
        if i < n:
            s.append(fg(BAR_RAMP[min(len(BAR_RAMP) - 1, i * len(BAR_RAMP) // max(width, 1))]) + "█")
        elif i == n and frac < 1.0:
            s.append(fg(DEEP) + "▒")
        else:
            s.append(fg(52) + "░")
    return "".join(s) + RST

def scanner(i, bw):
    """indeterminate 'working' animation: a glowing block sweeping back and forth"""
    period = max(1, 2 * (bw - 1))
    p = i % period
    pos = p if p < bw else period - p
    s = []
    for j in range(bw):
        d = abs(j - pos)
        ch, c = ("█", 203) if d == 0 else ("▓", 196) if d == 1 else ("▒", 160) if d == 2 else ("░", 88) if d == 3 else ("░", 52)
        s.append(fg(c) + ch)
    return "".join(s) + RST

def panel(title, rows, width=None):
    w = width or min(W() - 2, 76)
    out("  " + crim("╭─ ") + bred(title) + " " + hrule(w - 5 - vlen(title)))
    for r in rows:
        out("  " + crim("│ ") + r)
    out("  " + crim("╰") + hrule(w - 2))

# ======================================================================
# real-time spinner / progress bar
# ======================================================================
class Spinner:
    FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    SHADES = [196, 196, 160, 124, 88, 124, 160]

    def __init__(self):
        self.run = False
        self.label = ""
        self.ctx = ""
        self.frac = None
        self.tail = None
        self.t0 = 0.0
        self.th = None

    def start(self, label, frac=None, tail=None):
        self.label, self.frac, self.tail = label, frac, tail
        self.t0 = time.time()
        if not COLOR or self.run:
            return
        self.run = True
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()

    def set(self, label):
        self.label = label

    def stop(self):
        if self.run:
            self.run = False
            if self.th:
                self.th.join(1)
            with OUT_LOCK:
                sys.stdout.write("\r\033[2K")
                sys.stdout.flush()
        self.frac = self.tail = None

    def _loop(self):
        i = 0
        while self.run:
            with OUT_LOCK:
                if not self.run:
                    break
                w = W()
                el = time.time() - self.t0
                frame = fg(self.SHADES[(i // 2) % len(self.SHADES)]) + self.FRAMES[i % len(self.FRAMES)] + RST
                lab = self.label + ((" · " + self.ctx) if self.ctx else "")
                f = None
                if self.frac:
                    try:
                        f = self.frac()
                    except Exception:
                        f = None
                if f is None:
                    bw = max(6, min(14, w // 5))
                    room = max(8, w - bw - 16)
                    line = "  %s %s %s %s" % (frame, txt(lab[:room]), scanner(i, bw), dim("%.1fs" % el))
                else:
                    bw = max(6, min(26, w // 4))
                    tail = self.tail() if self.tail else "%d%%" % int(f * 100)
                    room = max(8, w - bw - len(tail) - 16)
                    line = "  %s %s %s %s %s" % (frame, txt(lab[:room]), bar(f, bw), paint(RED, tail), dim("%.1fs" % el))
                sys.stdout.write("\r\033[2K" + line)
                sys.stdout.flush()
            i += 1
            time.sleep(0.08)

SPIN = Spinner()

# ======================================================================
# banner: ONE line, white, with a red shimmer sweep
# ======================================================================
GLYPHS = {
    "D": ["██████╗ ", "██╔══██╗", "██║  ██║", "██║  ██║", "██████╔╝", "╚═════╝ "],
    "A": [" █████╗ ", "██╔══██╗", "███████║", "██╔══██║", "██║  ██║", "╚═╝  ╚═╝"],
    "R": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║", "╚═╝  ╚═╝"],
    "K": ["██╗  ██╗", "██║ ██╔╝", "█████╔╝ ", "██╔═██╗ ", "██║  ██╗", "╚═╝  ╚═╝"],
    "G": [" ██████╗ ", "██╔════╝ ", "██║  ███╗", "██║   ██║", "╚██████╔╝", " ╚═════╝ "],
    "E": ["███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "███████╗", "╚══════╝"],
    "M": ["███╗   ███╗", "████╗ ████║", "██╔████╔██║", "██║╚██╔╝██║", "██║ ╚═╝ ██║", "╚═╝     ╚═╝"],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "N": ["███╗   ██╗", "████╗  ██║", "██╔██╗ ██║", "██║╚██╗██║", "██║ ╚████║", "╚═╝  ╚═══╝"],
}
CALVIN = {  # compact 3-row font for phone screens
    "D": ["╔╦╗", " ║║", "═╩╝"], "A": ["╔═╗", "╠═╣", "╩ ╩"], "R": ["╦═╗", "╠╦╝", "╩╚═"],
    "K": ["╦╔═", "╠╩╗", "╩ ╩"], "G": ["╔═╗", "║ ╦", "╚═╝"], "E": ["╔═╗", "║╣ ", "╚═╝"],
    "M": ["╔╦╗", "║║║", "╩ ╩"], "I": ["╦", "║", "╩"], "N": ["╔╗╔", "║║║", "╝╚╝"],
}
WHITE_ROWS = [231, 255, 254, 252, 250, 248]

def art_rows(font, rows_n, gap="  ", stacked=False):
    d = ["".join(font[c][r] for c in "DARK") for r in range(rows_n)]
    g = ["".join(font[c][r] for c in "GEMINI") for r in range(rows_n)]
    if not stacked:
        return [d[r] + gap + g[r] for r in range(rows_n)]
    # stacked: DARK on top (centered), GEMINI below -> fits narrower screens
    w = max(len(d[0]), len(g[0]))
    pad = (w - len(d[0])) // 2
    top = [(" " * pad + x).ljust(w) for x in d]
    bot = [x.ljust(w) for x in g]
    return top + bot

def row_color(row, r, hl, big):
    res = []
    for i, ch in enumerate(row):
        if ch == " ":
            res.append(ch)
            continue
        if hl is not None and abs(i - hl) <= 2:
            res.append(fg(203 if abs(i - hl) == 0 else 196 if abs(i - hl) == 1 else 160) + ch)
        elif big:
            res.append(fg(WHITE_ROWS[r % len(WHITE_ROWS)] if ch == "█" else 241) + ch)
        else:
            res.append("\033[1m" + fg(WHITE) + ch)
    return "".join(res) + RST

def draw_rows(rows, indent, hl, big, up):
    with OUT_LOCK:
        if up:
            sys.stdout.write("\033[%dA" % len(rows))
        for r, row in enumerate(rows):
            sys.stdout.write("\r" + " " * indent + row_color(row, r, hl, big) + "\033[K\n")
        sys.stdout.flush()

def pattern_rule(n):
    n = max(0, n)
    chars = "".join("▚▞"[i % 2] for i in range(n))
    if not COLOR:
        return chars
    res = []
    for i, ch in enumerate(chars):
        res.append(fg(RAMP_D[min(len(RAMP_D) - 1, i * len(RAMP_D) // max(n, 1))]) + ch)
    return "".join(res) + RST

def tagline(text, width):
    t = text[:width]
    pad = max(0, (width - len(t)) // 2)
    return " " * pad + (("\033[1m" + fg(RED) + t + RST) if COLOR else t)

def banner():
    cols = W()
    if COLOR:
        sys.stdout.write("\033[2J\033[H\033]0;Dark Gemini\007")
    wide = len(art_rows(GLYPHS, 6)[0]) + 2          # full one-line art + indent
    stack = len(art_rows(GLYPHS, 6, stacked=True)[0]) + 4
    if cols >= wide:
        rows, big = art_rows(GLYPHS, 6), True
    elif cols >= stack:
        rows, big = art_rows(GLYPHS, 6, stacked=True), True
    elif cols >= 32:
        rows, big = art_rows(CALVIN, 3), False
    else:
        rows, big = None, False
    full_tag = "\u2620 DARK GEMINI \u03a9 // AUTONOMOUS AGENT // ARMED \u2620"
    short_tag = "\u2620 DARK GEMINI \u03a9 // ARMED \u2620"
    if rows:
        width = max(len(rows[0]), 30)
        tg = full_tag if width >= len(full_tag) else short_tag
        indent = 2 + (width - len(rows[0])) // 2
    else:
        width, tg, indent = max(20, cols - 4), short_tag, 2
    out("")
    out("  " + pattern_rule(width))
    if rows:
        if COLOR:
            blank = [" " * len(rows[0])] * len(rows)
            draw_rows(blank, indent, None, big, False)
            for hl in (range(-3, len(rows[0]) + 5, 2) if ANIM else ()):   # shimmer sweep
                draw_rows(rows, indent, hl, big, True)
                time.sleep(0.012)
            draw_rows(rows, indent, None, big, True)
        else:
            for r, row in enumerate(rows):
                out(" " * indent + row)
    else:
        out("  " + (("\033[1m" + fg(WHITE) + "D A R K   G E M I N I" + RST) if COLOR else "D A R K   G E M I N I"))
    out("  " + tagline(tg, width))
    out("  " + pattern_rule(width))
    out("  " + dim(("v%s" % VERSION).center(width).rstrip()))
    out("")

# ======================================================================
# machine awareness: OS, hardware, workspace, network
# ======================================================================
def sh(cmd, timeout=4):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace",
                           stdin=subprocess.DEVNULL)
        return (r.stdout or "").strip()
    except Exception:
        return ""

def readf(path, limit=300000):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except Exception:
        return ""

def human(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return ("%.0f %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0

def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("10.255.255.255", 1))   # UDP connect: sends nothing, just picks the route
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return ""

def battery_info():
    base = "/sys/class/power_supply"
    try:
        for d in sorted(os.listdir(base)):
            cap = readf(os.path.join(base, d, "capacity")).strip()
            if cap.isdigit():
                return "%s%% (%s)" % (cap, readf(os.path.join(base, d, "status")).strip() or "?")
    except Exception:
        pass
    if shutil.which("termux-battery-status"):
        try:
            j = json.loads(sh(["termux-battery-status"], 3))
            return "%s%% (%s)" % (j.get("percentage"), j.get("status"))
        except Exception:
            pass
    return ""

def machine_profile():
    p = {}
    sysname = platform.system()
    termux = bool(os.environ.get("TERMUX_VERSION")) or "com.termux" in os.environ.get("PREFIX", "")
    android = termux or "ANDROID_ROOT" in os.environ or os.path.exists("/system/build.prop")
    p["termux"], p["android"] = termux, android
    p["kind"] = "windows" if IS_WIN else "macos" if sysname == "Darwin" else "android" if android else "linux"
    if IS_WIN:
        p["os"] = "Windows %s (build %s)" % (platform.release(), platform.version())
    elif sysname == "Darwin":
        p["os"] = "macOS " + platform.mac_ver()[0]
    else:
        pretty = ""
        for line in readf("/etc/os-release").splitlines():
            if line.startswith("PRETTY_NAME="):
                pretty = line.split("=", 1)[1].strip('"')
        p["os"] = pretty or ("%s %s" % (sysname, platform.release()))
    if android:
        brand = sh(["getprop", "ro.product.manufacturer"])
        model = sh(["getprop", "ro.product.model"])
        p["device"] = ("%s %s" % (brand, model)).strip() or "Android device"
        p["android_ver"] = sh(["getprop", "ro.build.version.release"])
    else:
        p["device"] = platform.node()
    cpu = ""
    ci = readf("/proc/cpuinfo")
    for key in ("model name", "hardware", "processor"):
        for line in ci.splitlines():
            if line.lower().startswith(key) and ":" in line:
                v = line.split(":", 1)[1].strip()
                if v and not v.isdigit():
                    cpu = v
                    break
        if cpu:
            break
    if not cpu and android:
        cpu = sh(["getprop", "ro.soc.model"]) or sh(["getprop", "ro.board.platform"]) or sh(["getprop", "ro.hardware"])
    if not cpu and sysname == "Darwin":
        cpu = sh(["sysctl", "-n", "machdep.cpu.brand_string"])
    if not cpu and IS_WIN:
        cpu = os.environ.get("PROCESSOR_IDENTIFIER", "") or platform.processor()
    p["cpu"] = cpu or platform.processor() or "unknown"
    p["cores"] = os.cpu_count() or 0
    p["arch"] = platform.machine()
    total = avail = 0
    for line in readf("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            total = int(line.split()[1]) * 1024
        elif line.startswith("MemAvailable:"):
            avail = int(line.split()[1]) * 1024
    if IS_WIN:
        try:
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("tp", ctypes.c_ulonglong),
                            ("ap", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
            ms = MS()
            ms.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            total, avail = ms.tp, ms.ap
        except Exception:
            pass
    elif sysname == "Darwin":
        total = int(sh(["sysctl", "-n", "hw.memsize"]) or 0)
    p["ram_total"], p["ram_free"] = total, avail
    try:
        du = shutil.disk_usage(os.getcwd())
        p["disk_total"], p["disk_free"] = du.total, du.free
    except Exception:
        p["disk_total"] = p["disk_free"] = 0
    p["battery"] = battery_info()
    up = readf("/proc/uptime").split()
    p["uptime"] = ("%dh %dm" % (int(float(up[0])) // 3600, int(float(up[0])) % 3600 // 60)) if up else ""
    p["user"] = os.environ.get("USER") or os.environ.get("USERNAME") or ""
    p["home"] = os.path.expanduser("~")
    try:
        if IS_WIN:
            import ctypes
            p["admin"] = bool(ctypes.windll.shell32.IsUserAnAdmin())
        else:
            p["admin"] = os.geteuid() == 0
    except Exception:
        p["admin"] = False
    p["shell"] = ("PowerShell" if (shutil.which("pwsh") or shutil.which("powershell")) else "cmd") if IS_WIN \
        else (os.path.basename(os.environ.get("SHELL", "")) or "sh")
    p["pkg"] = [x for x in ("pkg", "apt", "apt-get", "dnf", "yum", "pacman", "apk", "brew", "winget", "choco", "scoop")
                if shutil.which(x)]
    p["tools"] = [x for x in ("python3", "python", "pip", "git", "node", "npm", "gcc", "clang", "make", "curl", "wget",
                              "ssh", "docker", "java", "go", "rustc", "cargo", "ffmpeg", "termux-api")
                  if shutil.which(x)]
    p["host"] = platform.node()
    p["ip"] = local_ip()
    return p

def profile_text(p):
    ram = ("%s free of %s" % (human(p["ram_free"]), human(p["ram_total"]))) if p["ram_total"] else "unknown"
    L = [
        "OS: %s [%s]%s" % (p["os"], p["kind"], (" · Android %s" % p["android_ver"]) if p.get("android_ver") else ""),
        "Device: %s%s" % (p["device"], " · running inside Termux" if p["termux"] else ""),
        "CPU: %s · %d cores · %s" % (p["cpu"], p["cores"], p["arch"]),
        "RAM: " + ram,
        "Disk (workspace drive): %s free of %s" % (human(p["disk_free"]), human(p["disk_total"])),
    ]
    if p["battery"]:
        L.append("Battery: " + p["battery"])
    if p["uptime"]:
        L.append("Uptime: " + p["uptime"])
    L.append("User: %s%s · home: %s" % (p["user"] or "?", " (ROOT/ADMIN)" if p["admin"] else "", p["home"]))
    L.append("Command shell: %s · hostname: %s · local IP: %s" % (p["shell"], p["host"], p["ip"] or "none"))
    L.append("Package managers: " + (", ".join(p["pkg"]) or "none found"))
    L.append("Tools installed: " + (", ".join(p["tools"]) or "none found"))
    return "\n".join(L)

SKIP_DIRS = {"node_modules", "__pycache__", "venv", "dist", "build", "target"}

def scan_workspace(path, max_files=4000, max_depth=3):
    info = {"files": 0, "dirs": 0, "size": 0, "exts": {}, "truncated": False,
            "git": os.path.isdir(os.path.join(path, ".git"))}
    base = path.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(path):
        depth = root.count(os.sep) - base
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        if depth >= max_depth:
            dirs[:] = []
        info["dirs"] += len(dirs)
        for fn in files:
            if fn.startswith("."):
                continue
            info["files"] += 1
            ext = os.path.splitext(fn)[1].lower() or "(none)"
            info["exts"][ext] = info["exts"].get(ext, 0) + 1
            try:
                info["size"] += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
            if info["files"] >= max_files:
                info["truncated"] = True
                break
        if info["truncated"]:
            break
    return info

def top_listing(path, limit=50):
    items = []
    try:
        for e in sorted(os.scandir(path), key=lambda x: (not x.is_dir(), x.name.lower()))[:limit]:
            if e.is_dir():
                items.append(e.name + "/")
            else:
                try:
                    items.append("%s (%s)" % (e.name, human(e.stat().st_size)))
                except OSError:
                    items.append(e.name)
    except Exception:
        pass
    return items

def workspace_text(path, ws=None):
    ws = ws or scan_workspace(path)
    exts = sorted(ws["exts"].items(), key=lambda kv: -kv[1])[:6]
    L = ["Working directory: " + path,
         "Contents (scan depth 3): %d files in %d folders, %s%s%s" % (
             ws["files"], ws["dirs"], human(ws["size"]), " (partial)" if ws["truncated"] else "",
             " · git repository" if ws["git"] else ""),
         "File types: " + (", ".join("%s x%d" % kv for kv in exts) or "none"),
         "Top level: " + ("; ".join(top_listing(path)) or "(empty)")]
    return "\n".join(L)

# ---- network ----
NETLOG = []

def netlog(host, what, status):
    NETLOG.append((time.time(), host, what, str(status)))
    del NETLOG[:-60]

def host_of(url):
    return urllib.parse.urlparse(url).netloc or url

def split_hp(s):
    s = s.strip()
    if s.startswith("["):
        h, _, p = s[1:].partition("]:")
        return h, p
    if ":" in s:
        h, _, p = s.rpartition(":")
        return h, p
    h, _, p = s.rpartition(".")
    return h, p

def net_connections():
    rows, src, note = [], "", ""
    try:
        if IS_WIN:
            names = {}
            for ln in sh(["tasklist", "/FO", "CSV", "/NH"], 8).splitlines():
                parts = [x.strip('"') for x in ln.split('","')]
                if len(parts) > 1:
                    names[parts[1].strip('"')] = parts[0].strip('"')
            for ln in sh(["netstat", "-ano", "-p", "TCP"], 8).splitlines():
                t = ln.split()
                if len(t) >= 5 and t[0].upper() == "TCP":
                    rows.append({"state": t[3], "local": t[1], "remote": t[2],
                                 "proc": "%s(%s)" % (names.get(t[4], "?"), t[4])})
            src = "netstat"
        elif shutil.which("ss"):
            for ln in sh(["ss", "-tnp"], 6).splitlines()[1:]:
                t = ln.split()
                if len(t) >= 5:
                    m = re.search(r'\(\("([^"]+)",pid=(\d+)', ln)
                    rows.append({"state": t[0], "local": t[3], "remote": t[4],
                                 "proc": ("%s(%s)" % (m.group(1), m.group(2))) if m else ""})
            src = "ss"
        elif shutil.which("netstat"):
            for ln in sh(["netstat", "-an"], 6).splitlines():
                t = ln.split()
                if len(t) >= 6 and t[0].lower().startswith("tcp"):
                    rows.append({"state": t[5], "local": t[3], "remote": t[4], "proc": ""})
            src = "netstat"
        else:
            data = readf("/proc/net/tcp")
            states = {"01": "ESTAB", "0A": "LISTEN", "06": "TIME-WAIT", "08": "CLOSE-WAIT"}
            for ln in data.splitlines()[1:]:
                t = ln.split()
                if len(t) < 4:
                    continue

                def dec(a):
                    ip, port = a.split(":")
                    return "%s:%d" % (socket.inet_ntoa(bytes.fromhex(ip)[::-1]), int(port, 16))
                rows.append({"state": states.get(t[3], t[3]), "local": dec(t[1]), "remote": dec(t[2]), "proc": ""})
            src = "/proc/net/tcp"
    except Exception as e:
        note = "could not read connections: %s" % e
    if not rows and not note:
        note = ("Android blocks apps from listing system-wide connections (needs root/ADB). "
                "Only this agent's own connections are shown." if (os.environ.get("PREFIX", "").find("termux") >= 0
                                                                   or "ANDROID_ROOT" in os.environ)
                else "no active TCP connections found (or listing not permitted)")
    return rows, src, note

def service_name(port):
    try:
        return socket.getservbyport(int(port))
    except Exception:
        return ""

def net_text(rows, src, note, limit=30):
    L = ["Local IP: %s · hostname: %s" % (local_ip() or "none", platform.node())]
    L.append("This agent's recent outbound connections (real log):")
    if not NETLOG:
        L.append("  (none yet)")
    for ts, host, what, st in NETLOG[-12:]:
        L.append("  %s  %s  %s -> %s" % (datetime.fromtimestamp(ts).strftime("%H:%M:%S"), host, what, st))
    est = [r for r in rows if r["state"].upper().startswith("ESTAB")]
    lis = [r for r in rows if r["state"].upper().startswith("LISTEN")]
    L.append("System connections via %s: %d established, %d listening" % (src or "n/a", len(est), len(lis)))
    if note:
        L.append("  note: " + note)
    groups = {}
    for r in est:
        h, p = split_hp(r["remote"])
        key = (h, p, r["proc"])
        groups[key] = groups.get(key, 0) + 1
    for (h, p, proc), n in sorted(groups.items(), key=lambda kv: -kv[1])[:limit]:
        sv = service_name(p) if p.isdigit() else ""
        L.append("  -> %s:%s%s  %s%s" % (h, p, (" (%s)" % sv) if sv else "", proc, ("  x%d" % n) if n > 1 else ""))
    for r in lis[:10]:
        L.append("  listening on %s %s" % (r["local"], r["proc"]))
    return "\n".join(L)

PROFILE = {}
WS = {}

# ======================================================================
# config  (keys + default model)
# ======================================================================
def now_s():
    return datetime.now().strftime("%Y-%m-%d %H:%M")

def load_cfg():
    try:
        with open(CONF, encoding="utf-8") as f:
            c = json.load(f)
    except Exception:
        c = {}
    c.setdefault("keys", [])
    c.setdefault("active", 0)
    c.setdefault("model", DEFAULT_MODEL)
    if not c["keys"] and os.path.exists(OLD_CONF):
        try:
            with open(OLD_CONF, encoding="utf-8") as f:
                k = json.load(f).get("key")
            if k:
                c["keys"].append({"name": "key1", "key": k, "added": now_s()})
                c["active"] = 0
                save_cfg(c)
        except Exception:
            pass
    return c

def save_cfg(c):
    os.makedirs(HOME, exist_ok=True)
    tmp = CONF + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=2)
    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    os.replace(tmp, CONF)

def active_key(cfg):
    if cfg["keys"]:
        i = min(max(cfg["active"], 0), len(cfg["keys"]) - 1)
        return cfg["keys"][i]["key"]
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

def mask(k):
    return k[:6] + "…" + k[-4:] if len(k) > 12 else "…"

# ======================================================================
# Gemini API
# ======================================================================
class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code

def err_msg(e):
    try:
        body = e.read().decode(errors="replace")
    except Exception:
        return str(e)
    try:
        return json.loads(body)["error"]["message"]
    except Exception:
        return body[:400]

def check_key(key):
    req = urllib.request.Request(API + "/models?pageSize=1", headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            r.read()
        netlog(host_of(API), "API key check", 200)
        return True, "ok"
    except urllib.error.HTTPError as e:
        netlog(host_of(API), "API key check", e.code)
        if e.code in (400, 401, 403):
            return False, "Google ne ye key reject kar di (invalid ya disabled): " + err_msg(e)[:120]
        return True, "ok (check inconclusive %d)" % e.code
    except Exception as e:
        netlog(host_of(API), "API key check", "failed")
        return None, str(e)

def countdown(secs, why):
    t0 = time.time()
    SPIN.frac = lambda: max(0.0, 1.0 - (time.time() - t0) / secs)
    SPIN.tail = lambda: "retry %ds" % max(0, int(secs - (time.time() - t0) + 0.99))
    SPIN.label = why
    time.sleep(secs)
    SPIN.frac = SPIN.tail = None

def add_part(parts, p):
    last = parts[-1] if parts else None
    if ("text" in p and not p.get("thought") and last is not None and "text" in last
            and not last.get("thought") and set(last) <= {"text", "thoughtSignature"}):
        last["text"] += p["text"]
        if "thoughtSignature" in p:
            last["thoughtSignature"] = p["thoughtSignature"]
    else:
        parts.append(dict(p))

def stream_generate(cfg, model, payload, on_text):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    url = "%s/models/%s:streamGenerateContent?alt=sse" % (API, model)
    for attempt in range(6):
        key = active_key(cfg)
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": key})
        parts, usage, finish, fb, started = [], {}, None, None, False
        try:
            SPIN.set("connecting to Gemini (%s)" % model)
            with urllib.request.urlopen(req, timeout=120) as r:
                SPIN.set("model is thinking")
                for raw in r:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        ch = json.loads(data)
                    except ValueError:
                        continue
                    started = True
                    if "error" in ch:
                        e = ch["error"]
                        raise ApiError(e.get("code", 0), e.get("message", "stream error"))
                    usage = ch.get("usageMetadata", usage)
                    fb = ch.get("promptFeedback", fb)
                    for cand in ch.get("candidates", []):
                        finish = cand.get("finishReason", finish)
                        for p in (cand.get("content") or {}).get("parts", []):
                            add_part(parts, p)
                            if "functionCall" in p:
                                SPIN.set("model wants to run: " + p["functionCall"].get("name", "tool"))
                            elif p.get("text") and not p.get("thought"):
                                on_text(p["text"])
            netlog(host_of(API), "Gemini stream (%s)" % model, 200)
            return parts, usage, finish, fb
        except urllib.error.HTTPError as e:
            msg = err_msg(e)
            netlog(host_of(API), "Gemini stream", e.code)
            if e.code == 400 and payload.pop("generationConfig", None) is not None:
                # this model rejects the fast-thinking option: remember that for this model, retry without it
                nf = cfg.setdefault("nofast", [])
                if model not in nf:
                    nf.append(model)
                    try:
                        save_cfg(cfg)
                    except Exception:
                        pass
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                continue
            if e.code in (429, 500, 502, 503, 504) and attempt < 5:
                countdown(min(2 * (attempt + 1), 16), "Gemini busy (HTTP %d)" % e.code)
                continue
            raise ApiError(e.code, msg)
        except ApiError:
            raise
        except (urllib.error.URLError, OSError, ValueError) as e:
            netlog(host_of(API), "Gemini stream", "network error")
            if not started and attempt < 5:
                countdown(2 * (attempt + 1), "network problem")
                continue
            raise ApiError(0, "network error: %s" % e)

def generate_once(cfg, model, payload, timeout=90):
    url = "%s/models/%s:generateContent" % (API, model)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for attempt in range(3):
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": active_key(cfg)})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read())
            netlog(host_of(API), "Gemini generate (memory)", 200)
            c = (data.get("candidates") or [{}])[0]
            return "".join(p.get("text", "") for p in (c.get("content") or {}).get("parts", []) if not p.get("thought"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise ApiError(e.code, err_msg(e))
        except (urllib.error.URLError, OSError) as e:
            if attempt < 2:
                time.sleep(2)
                continue
            raise ApiError(0, str(e))

def list_models(cfg):
    req = urllib.request.Request(API + "/models?pageSize=200", headers={"x-goog-api-key": active_key(cfg)})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
        netlog(host_of(API), "list models", 200)
    except urllib.error.HTTPError as e:
        raise ApiError(e.code, err_msg(e))
    return [m["name"].replace("models/", "") for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])]

# ======================================================================
# streaming text renderer
# ======================================================================
class Flow:
    """streams text to the terminal with word-wrap + light markdown (bold, `code`, headings, bullets, code fences)"""

    def __init__(self, prefix, width):
        self.prefix = prefix
        self.width = max(20, width)
        self.col = 0
        self.word = ""
        self.bold = False
        self.code = False
        self.fence = False
        self.head = False
        self.eat_nl = False

    def _w(self, s):
        out(s, end="", clear=False)

    def _sgr(self):
        if not COLOR:
            return ""
        if self.fence:
            return RST + fg(180)
        if self.head:
            return RST + "\033[1m" + fg(RED)
        if self.code:
            return RST + fg(215)
        if self.bold:
            return RST + "\033[1m" + fg(WHITE)
        return RST + fg(TXT)

    def _nl(self):
        self.head = False
        self._w("\n" + self.prefix + self._sgr())
        self.col = 0

    def _style(self, w):
        if self.fence:
            return w
        res = []
        i = 0
        while i < len(w):
            if w.startswith("**", i):
                self.bold = not self.bold
                i += 2
                res.append(self._sgr())
            elif w[i] == "`":
                self.code = not self.code
                i += 1
                res.append(self._sgr())
            else:
                res.append(w[i])
                i += 1
        return "".join(res)

    def _flush(self):
        w = self.word
        self.word = ""
        if not w:
            return
        if w.startswith("```"):
            self.fence = not self.fence
            self.eat_nl = True
            self._w(self._sgr())
            return
        self.eat_nl = False
        if self.col == 0 and not self.fence:
            if w in ("-", "*"):
                w = "•"
            elif set(w) == {"#"}:
                self.head = True
                self._w(self._sgr())
                return
        s = self._style(w)
        n = vlen(s)
        if self.col > 0 and self.col + n > self.width:
            self._nl()
        if n > self.width:
            plain = ANSI_RX.sub("", s)
            while len(plain) > self.width:
                self._w(plain[: self.width])
                plain = plain[self.width:]
                self._nl()
            s, n = plain, len(plain)
        self._w(s)
        self.col += n

    def feed(self, t):
        for ch in t:
            if ch == "\n":
                self._flush()
                self.bold = self.code = False
                if self.eat_nl:
                    self.eat_nl = False
                else:
                    self._nl()
            elif ch in " \t":
                self._flush()
                if self.col < self.width and (self.fence or self.col > 0):
                    self._w(" ")
                    self.col += 1
            else:
                self.word += ch

    def end(self):
        self._flush()
        self.bold = self.code = self.fence = self.head = self.eat_nl = False

# ======================================================================
# API key manager
# ======================================================================
def add_key(cfg, key, replace_active=False):
    key = (key or "").strip().strip('"').strip("'")
    if not key:
        out(red("  ✗ key khali hai"))
        return False
    SPIN.start("verifying key with Google")
    ok, msg = check_key(key)
    SPIN.stop()
    if ok is False:
        out(red("  ✗ " + msg))
        return False
    if ok is None:
        out(dim("  network check nahi ho saka: " + msg[:100]))
        if input(P("  phir bhi save karun? [y/N] ▸ ")).strip().lower() not in ("y", "yes"):
            return False
    for i, k in enumerate(cfg["keys"]):
        if k["key"] == key:
            cfg["active"] = i
            save_cfg(cfg)
            out(red("  ✓ ") + "ye key pehle se saved thi, ab active hai")
            return True
    if replace_active and cfg["keys"]:
        i = min(max(cfg["active"], 0), len(cfg["keys"]) - 1)
        cfg["keys"][i]["key"] = key
        cfg["keys"][i]["added"] = now_s()
    else:
        cfg["keys"].append({"name": "key%d" % (len(cfg["keys"]) + 1), "key": key, "added": now_s()})
        cfg["active"] = len(cfg["keys"]) - 1
    save_cfg(cfg)
    out(red("  ✓ ") + "key saved & active: " + dim(mask(key)))
    return True

def first_run(cfg, replace=False):
    panel("API KEY SETUP", [
        txt("Google AI Studio se free Gemini API key lo:"),
        red("https://aistudio.google.com/apikey"),
        dim("key paste karke Enter dabao. Baad mein /key se badal sakte ho."),
    ])
    while True:
        try:
            k = input(P("  ╰─▸ API key: "))
        except (EOFError, KeyboardInterrupt):
            out("")
            sys.exit(0)
        if add_key(cfg, k, replace_active=replace):
            break

def show_keys(cfg):
    rows = []
    if not cfg["keys"]:
        rows.append(dim("koi key saved nahi. /key add use karo."))
    for i, k in enumerate(cfg["keys"], 1):
        mark = red("●") if i - 1 == cfg["active"] else dim("○")
        rows.append("%s %s  %s  %s  %s" % (mark, txt(str(i)), txt(k.get("name", "")), dim(mask(k["key"])), dim(k.get("added", ""))))
    rows.append(dim("/key add [KEY] · replace [KEY] · use N · remove N"))
    panel("API KEYS", rows)

def key_cmd(cfg, args):
    sub = args[0].lower() if args else "list"
    rest = args[1:]
    if sub in ("list", "ls"):
        show_keys(cfg)
    elif sub == "add":
        k = rest[0] if rest else input(P("  nayi API key ▸ "))
        add_key(cfg, k)
    elif sub in ("replace", "set", "change"):
        k = rest[0] if rest else input(P("  nayi API key (active key replace hogi) ▸ "))
        add_key(cfg, k, replace_active=True)
    elif sub == "use" and rest and rest[0].isdigit():
        n = int(rest[0])
        if 1 <= n <= len(cfg["keys"]):
            cfg["active"] = n - 1
            save_cfg(cfg)
            out(red("  ✓ ") + "active key: " + dim(mask(cfg["keys"][n - 1]["key"])))
        else:
            out(red("  ✗ aisa number nahi hai"))
    elif sub in ("remove", "rm", "delete") and rest and rest[0].isdigit():
        n = int(rest[0])
        if 1 <= n <= len(cfg["keys"]):
            gone = cfg["keys"].pop(n - 1)
            cfg["active"] = max(0, min(cfg["active"], len(cfg["keys"]) - 1))
            save_cfg(cfg)
            out(red("  ✓ ") + "removed " + dim(mask(gone["key"])))
            if not cfg["keys"]:
                out(dim("  ab koi key nahi bachi, /key add se nayi daalo"))
        else:
            out(red("  ✗ aisa number nahi hai"))
    else:
        out(dim("  usage: /key | /key add [KEY] | /key replace [KEY] | /key use N | /key remove N"))

# ======================================================================
# long-term memory (survives sessions) + session summaries
# ======================================================================
def mem_load():
    try:
        with open(MEM_FILE, encoding="utf-8") as f:
            m = json.load(f)
    except Exception:
        m = {}
    m.setdefault("items", [])
    m.setdefault("next", 1)
    return m

def mem_save(m):
    os.makedirs(HOME, exist_ok=True)
    tmp = MEM_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.replace(tmp, MEM_FILE)

def mem_relevant(cwd):
    m = mem_load()
    res = []
    for it in m["items"]:
        sc = it.get("scope", "global")
        if sc == "global" or cwd == sc or cwd.startswith(sc.rstrip(os.sep) + os.sep):
            res.append(it)
    return res

def mem_text(cwd, limit_chars=3000):
    items = mem_relevant(cwd)
    if not items:
        return "(nothing saved yet)"
    lines, total = [], 0
    for it in items[-60:]:
        ln = "- [#%d%s] %s" % (it["id"], "" if it.get("scope", "global") == "global" else " project", it["text"])
        total += len(ln)
        if total > limit_chars:
            lines.append("- ... (more memories exist: use recall)")
            break
        lines.append(ln)
    return "\n".join(lines)

def t_remember(text, scope="global", category=""):
    text = str(text).strip()
    if not text:
        return "ERROR: empty memory"
    m = mem_load()
    sc = os.getcwd() if str(scope).lower().startswith("proj") else "global"
    for it in m["items"]:
        if it["text"].lower() == text.lower() and it.get("scope") == sc:
            return "Already remembered as #%d" % it["id"]
    it = {"id": m["next"], "text": text[:500], "scope": sc, "cat": str(category)[:30], "time": now_s()}
    m["items"].append(it)
    m["next"] += 1
    mem_save(m)
    return "Remembered #%d (%s): %s" % (it["id"], "this project" if sc != "global" else "global", it["text"])

def t_recall(query=""):
    q = [w for w in re.split(r"\W+", str(query).lower()) if w]
    m = mem_load()
    hits = []
    for it in m["items"]:
        low = it["text"].lower()
        score = sum(1 for w in q if w in low) if q else 1
        if score:
            hits.append((score, it))
    hits.sort(key=lambda x: -x[0])
    lines = ["#%d [%s] %s" % (it["id"], it.get("scope", "global"), it["text"]) for _, it in hits[:15]]
    return "\n".join(lines) or "No matching memories."

def t_forget(id):
    m = mem_load()
    n = len(m["items"])
    m["items"] = [it for it in m["items"] if it["id"] != int(id)]
    if len(m["items"]) == n:
        return "No memory with id %s" % id
    mem_save(m)
    return "Forgot memory #%s" % id

def t_search_history(query, limit=5):
    q = [w for w in re.split(r"\W+", str(query).lower()) if len(w) > 1]
    if not q:
        return "ERROR: give a search query"
    hits = []
    for d in list_sessions():
        blob = [d.get("summary", "")]
        for h in d.get("history", []):
            for p in h.get("parts", []):
                if p.get("text") and not p.get("thought"):
                    blob.append(("USER: " if h.get("role") == "user" else "AGENT: ") + p["text"])
        text = "\n".join(blob)
        low = text.lower()
        score = sum(low.count(w) for w in q)
        if score:
            pos = min([low.find(w) for w in q if w in low] or [0])
            snip = " ".join(text[max(0, pos - 80): pos + 220].split())
            hits.append((score, d, snip))
    hits.sort(key=lambda x: -x[0])
    lines = ["[%s] %s (%s): ...%s..." % (datetime.fromtimestamp(d.get("updated", 0)).strftime("%d %b %H:%M"),
                                        d.get("title") or d.get("id"), d.get("id", "")[-9:], s)
             for _, d, s in hits[: int(limit)]]
    return "\n".join(lines) or "Nothing found in saved history."

# ======================================================================
# sessions / history + auto-compaction
# ======================================================================
class Session:
    def __init__(self, model, cwd, sid=None):
        self.id = sid or datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        self.title = ""
        self.created = time.time()
        self.updated = self.created
        self.model = model
        self.cwd = cwd
        self.history = []
        self.summary = ""
        self.last_prompt = 0

    def save(self):
        if not self.history:
            return
        os.makedirs(SESS_DIR, exist_ok=True)
        self.updated = time.time()
        data = {"id": self.id, "title": self.title, "created": self.created, "updated": self.updated,
                "model": self.model, "cwd": self.cwd, "summary": self.summary, "history": self.history}
        path = os.path.join(SESS_DIR, self.id + ".json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)

    @staticmethod
    def from_dict(d):
        s = Session(d.get("model", DEFAULT_MODEL), d.get("cwd", os.getcwd()), d.get("id"))
        s.title = d.get("title", "")
        s.created = d.get("created", time.time())
        s.updated = d.get("updated", s.created)
        s.history = d.get("history", [])
        s.summary = d.get("summary", "")
        return s

def list_sessions():
    rows = []
    if os.path.isdir(SESS_DIR):
        for fn in os.listdir(SESS_DIR):
            if fn.endswith(".json"):
                try:
                    with open(os.path.join(SESS_DIR, fn), encoding="utf-8") as f:
                        rows.append(json.load(f))
                except Exception:
                    pass
    rows.sort(key=lambda d: d.get("updated", 0), reverse=True)
    return rows

def n_msgs(history):
    return sum(1 for h in history if h.get("role") == "user" and any("text" in p for p in h.get("parts", [])))

def show_history(rows, current_id=None):
    out_rows = []
    if not rows:
        out_rows.append(dim("abhi koi saved history nahi."))
    for i, d in enumerate(rows[:30], 1):
        when = datetime.fromtimestamp(d.get("updated", 0)).strftime("%d %b %H:%M")
        mark = red("●") if d.get("id") == current_id else dim("○")
        title = (d.get("title") or "(untitled)")[:40]
        out_rows.append("%s %s  %s  %s %s" % (mark, txt("%2d" % i), dim(when), txt(title),
                                            dim("· %d msgs%s" % (n_msgs(d.get("history", [])), " · summarized" if d.get("summary") else ""))))
    out_rows.append(dim("/resume N · /rename TITLE · /delete N · /search WORDS · /new"))
    panel("HISTORY", out_rows)

def pick(rows, token):
    if token.isdigit() and 1 <= int(token) <= len(rows):
        return rows[int(token) - 1]
    for d in rows:
        if d.get("id", "").startswith(token):
            return d
    return None

def recap(history, limit=6):
    shown = []
    for h in history:
        texts = [p["text"] for p in h.get("parts", []) if p.get("text") and not p.get("thought")]
        if texts:
            shown.append((h.get("role"), " ".join(texts)))
    rows = []
    for role, t in shown[-limit:]:
        t = " ".join(t.split())
        rows.append((red("you   ") + txt(t[:110])) if role == "user" else (crim("dark  ") + dim(t[:110])))
    if rows:
        panel("LAST MESSAGES", rows)

def repair_history(h):
    if h and h[-1].get("role") == "model":
        calls = [p["functionCall"] for p in h[-1].get("parts", []) if "functionCall" in p]
        if calls:
            res = []
            for c in calls:
                fr = {"name": c["name"], "response": {"result": "Interrupted by user before this ran."}}
                if "id" in c:
                    fr["id"] = c["id"]
                res.append({"functionResponse": fr})
            h.append({"role": "user", "parts": res})

def prune_old_results(h, keep=8):
    """shrink huge old tool outputs so the context never bloats (summary keeps the facts)"""
    for e in h[: max(0, len(h) - keep)]:
        for p in e.get("parts", []):
            fr = p.get("functionResponse")
            if fr:
                r = str(fr.get("response", {}).get("result", ""))
                if len(r) > 1500:
                    fr["response"]["result"] = r[:700] + "\n...[old output trimmed]...\n" + r[-300:]

def render_transcript(entries):
    lines = []
    for e in entries:
        for p in e.get("parts", []):
            if p.get("text") and not p.get("thought"):
                lines.append(("USER: " if e.get("role") == "user" else "AGENT: ") + p["text"][:1500])
            elif "functionCall" in p:
                fc = p["functionCall"]
                lines.append("TOOL CALL %s %s" % (fc.get("name"), json.dumps(fc.get("args", {}), ensure_ascii=False)[:300]))
            elif "functionResponse" in p:
                r = str(p["functionResponse"].get("response", {}).get("result", ""))[:300]
                lines.append("TOOL RESULT: " + r.replace("\n", " "))
    return "\n".join(lines)[-60000:]

def compact(sess, cfg, state):
    h = sess.history
    idxs = [i for i, x in enumerate(h) if x.get("role") == "user" and any("text" in p for p in x.get("parts", []))]
    if len(idxs) < 3:
        return False
    cut = idxs[-2]
    old = h[:cut]
    instr = ("You maintain the long-term memory of a terminal AI agent. Merge the PREVIOUS SUMMARY with the NEW TRANSCRIPT "
             "into ONE updated summary. Keep: user goals and preferences, decisions, file paths created or edited, commands "
             "that mattered and their outcomes, errors and fixes, machine facts discovered, unfinished tasks. Drop chit-chat. "
             "Short bullet lines, max 450 words, same language as the user.")
    prompt = "%s\n\nPREVIOUS SUMMARY:\n%s\n\nNEW TRANSCRIPT:\n%s" % (instr, sess.summary or "(none)", render_transcript(old))
    SPIN.start("compacting memory: summarizing %d older messages" % len(old))
    try:
        text = generate_once(cfg, state["model"], {"contents": [{"role": "user", "parts": [{"text": prompt}]}]})
    except ApiError as e:
        SPIN.stop()
        out(dim("  ◈ memory compaction skipped (%s)" % str(e)[:80]))
        return False
    SPIN.stop()
    if not text.strip():
        return False
    sess.summary = text.strip()
    sess.history = h[cut:]
    sess.save()
    out("  " + red("◈ ") + txt("memory compacted: ") + dim("%d old messages -> %d-word summary, last turns kept" % (len(old), len(sess.summary.split()))))
    return True

def maybe_compact(sess, cfg, state):
    if sess.last_prompt >= COMPACT_TOKENS or len(sess.history) > COMPACT_MSGS:
        compact(sess, cfg, state)

# ======================================================================
# safety: hard blocks, smart permissions, backups / undo
# ======================================================================
DANGER = [re.compile(p, re.I) for p in (
    r"\brm\s+-[a-z]*r[a-z]*\s+(-[a-z-]+\s+)*(/|/\*|~|~/|\$HOME)(\s|$|;|&)",
    r"\bmkfs(\.\w+)?\b",
    r"\bdd\s+[^|;]*of=/dev/(sd|nvme|mmcblk|block)",
    r":\(\)\s*\{\s*:\|:&\s*\}\s*;\s*:",
    r"\bFormat-Volume\b",
    r"\bformat\s+[a-z]:",
    r"Remove-Item\s+[^|;]*-Recurse[^|;]*\s[\"']?[a-z]:\\?[\"']?\s*($|;)",
    r"\bchmod\s+-R\s+0?777\s+/(\s|$)",
    r"\b(rd|rmdir)\s+/s\s+(/q\s+)?[a-z]:\\?(\s|$)",
)]

ASK_RX = [(re.compile(p, re.I), why) for p, why in (
    (r"(^|[;&|(]\s*)(sudo|su|doas)\b", "needs admin/root rights"),
    (r"\brm\b[^;&|]*\s-[a-z]*r|\brm\s+--recursive|Remove-Item[^;&|]*-Recurse|\b(rmdir|rd|del)\s+/s", "recursive delete"),
    (r"\b(shutdown|reboot|poweroff|halt|Restart-Computer|Stop-Computer)\b", "shuts down / restarts the device"),
    (r"\b(pkill|killall|taskkill|Stop-Process)\b", "kills running processes"),
    (r"\b(chmod|chown)\s+-R|\bicacls\b[^;&|]*/t", "changes permissions recursively"),
    (r"\bgit\s+(push\s+[^;&|]*(--force|-f)\b|reset\s+--hard|clean\s+-[a-z]*f|checkout\s+--\s+\.)", "destructive git operation"),
    (r"(curl|wget|iwr|Invoke-WebRequest|irm)\b[^|;]*\|\s*(sudo\s+)?(sh|bash|zsh|iex|Invoke-Expression)\b", "runs a downloaded script"),
    (r"\bdd\s+", "raw disk write"),
    (r"\b(iptables|ufw|nft|netsh\s+advfirewall)\b", "changes the firewall"),
    (r"\bsystemctl\s+(stop|disable|mask)|\bservice\s+\S+\s+stop", "stops a system service"),
    (r"\b(apt|apt-get|dnf|yum|pacman|apk)\s+(remove|purge|erase|-R)", "removes system packages"),
    (r"\b(pkg\s+uninstall|brew\s+uninstall|winget\s+uninstall|choco\s+uninstall|scoop\s+uninstall)", "uninstalls software"),
    (r"\breg\s+(delete|add)\b|Remove-ItemProperty|Set-ItemProperty\s+[^;&|]*HK", "edits the Windows registry"),
    (r">\s*/(etc|usr|bin|sbin|boot|sys|dev|system)/|\btee\s+/(etc|usr|bin|sbin|boot)/", "writes into a system folder"),
    (r"\b(diskpart|fdisk|parted|mkswap)\b", "disk partitioning tool"),
    (r"\bcrontab\s+-r\b", "removes all scheduled jobs"),
)]
DISPOSABLE_RX = re.compile(r"\s*rm\s+-[a-z]+\s+(\./)?(node_modules|__pycache__|build|dist|\.cache|\.venv|venv|tmp|temp|\.pytest_cache)/?\s*$", re.I)

if IS_WIN:
    _sr = os.environ.get("SystemRoot", r"C:\Windows").lower()
    PROTECTED = [_sr, r"c:\program files", r"c:\program files (x86)", r"c:\programdata"]
else:
    PROTECTED = ["/etc", "/usr", "/bin", "/sbin", "/boot", "/sys", "/proc", "/dev", "/lib", "/lib64", "/system",
                 "/vendor", "/var/lib", "/System", "/Library", "/private/etc"]

def risky_reason(cmd):
    if DISPOSABLE_RX.match(cmd):
        return ""
    for rx, why in ASK_RX:
        if rx.search(cmd):
            return why
    return ""

def path_reason(path):
    try:
        rp = os.path.realpath(os.path.expanduser(str(path)))
    except Exception:
        return "unreadable path"
    norm = (lambda s: s.lower()) if IS_WIN else (lambda s: s)
    n = norm(rp)
    for pre in PROTECTED:
        pre = norm(pre)
        if n == pre or n.startswith(pre + os.sep):
            return "system folder (%s)" % pre
    for base in (os.path.expanduser("~"), os.getcwd(), tempfile.gettempdir(), "/tmp"):
        b = norm(os.path.realpath(base))
        if n == b or n.startswith(b + os.sep):
            return ""
    return "outside your home folder and workspace"

def assess(name, args, state):
    """returns (verdict, reason): 'auto' | 'ask' | 'block'"""
    mode = state["mode"]
    if name == "self_apply":
        return "ask", "replaces the agent's OWN code (tested first, backup kept, auto-rollback)"
    if name == "termux" and mode != "auto" and str(args.get("action", "")).lower() in TERMUX_SENSITIVE:
        return "ask", "touches private phone data or opens something on the phone"
    if name == "bash":
        cmd = str(args.get("command", ""))
        for rx in DANGER:
            if rx.search(cmd):
                return "block", "catastrophic command (would wipe the system or a disk)"
        if mode == "auto":
            return "auto", ""
        why = risky_reason(cmd)
        if mode == "ask":
            return "ask", why or "ask-all mode"
        return ("ask", why) if why else ("auto", "")
    if name in ("create_file", "str_replace"):
        if mode == "auto":
            return "auto", ""
        why = path_reason(args.get("path", ""))
        if mode == "ask":
            return "ask", why or "ask-all mode"
        return ("ask", why) if why else ("auto", "")
    return "auto", ""

UNDO = []

def backup_file(path):
    ap = os.path.abspath(path)
    if os.path.isfile(ap):
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            b = os.path.join(BACKUP_DIR, "%s_%s" % (datetime.now().strftime("%Y%m%d-%H%M%S-%f"), os.path.basename(ap)))
            shutil.copy2(ap, b)
            UNDO.append((ap, b))
            old = sorted(os.listdir(BACKUP_DIR))
            for fn in old[:-300]:
                try:
                    os.remove(os.path.join(BACKUP_DIR, fn))
                except OSError:
                    pass
            return True
        except Exception:
            return False
    UNDO.append((ap, None))
    return False

def undo_last():
    if not UNDO:
        return "nothing to undo"
    path, b = UNDO.pop()
    if b and os.path.exists(b):
        shutil.copy2(b, path)
        return "restored previous version of " + path
    if os.path.isfile(path):
        os.remove(path)
        return "removed file that the agent had created: " + path
    return "nothing to restore for " + path

# ======================================================================
# tools
# ======================================================================
def clip(s):
    s = s if isinstance(s, str) else str(s)
    return s if len(s) <= MAX_OUT else s[: MAX_OUT // 2] + "\n...[truncated]...\n" + s[-MAX_OUT // 2:]

def kill_tree(p):
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass

def t_bash(command, timeout=120):
    for rx in DANGER:
        if rx.search(command):
            return "BLOCKED: this command looks catastrophic (wipes system/disk). Choose a safer, narrower command."
    if IS_WIN:
        exe = shutil.which("pwsh") or "powershell"
        shell = [exe, "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + command]
        extra = {}
    else:
        shell = ["bash", "-c", command] if shutil.which("bash") else ["sh", "-c", command]
        extra = {"start_new_session": True}
    try:
        p = subprocess.Popen(shell, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             encoding="utf-8", errors="replace", bufsize=1, cwd=os.getcwd(), **extra)
    except FileNotFoundError:
        return "ERROR: shell not found"
    buf, shown = [], [0]
    cut = W() - 8

    def reader():
        for line in p.stdout:
            buf.append(line)
            shown[0] += 1
            if shown[0] == 1:
                out("  " + crim("├─ ") + dim("output"))
            if shown[0] <= LIVE_LINES:
                out("  " + crim("│ ") + dim(line.rstrip()[:cut]))
            elif shown[0] == LIVE_LINES + 1:
                out("  " + crim("│ ") + dim("... (more output hidden, still captured for the agent)"))
    th = threading.Thread(target=reader, daemon=True)
    th.start()
    timed_out = False
    try:
        p.wait(timeout=int(timeout))
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(p)
    except KeyboardInterrupt:
        kill_tree(p)
        raise
    th.join(2)
    body = "".join(buf)
    if timed_out:
        return clip("TIMEOUT after %ss (process killed)\nOUTPUT:\n%s" % (timeout, body))
    return clip("exit_code=%s\nOUTPUT:\n%s" % (p.returncode, body))

def t_create_file(path, content):
    saved = backup_file(path)
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return "Wrote %d chars to %s%s" % (len(content), path, " (previous version backed up)" if saved else "")

def t_view(path, start=None, end=None):
    if os.path.isdir(path):
        res = []
        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
            if root[len(path):].count(os.sep) >= 2:
                dirs[:] = []
            for n in sorted(dirs + files):
                res.append(os.path.join(root, n))
        return clip("\n".join(res[:300]) or "(empty)")
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    s = max(1, int(start or 1))
    e = int(end) if end and int(end) > 0 else len(lines)
    return clip("\n".join("%d\t%s" % (i, l) for i, l in enumerate(lines[s - 1:e], s)))

def t_str_replace(path, old_str, new_str=""):
    with open(path, encoding="utf-8") as f:
        t = f.read()
    n = t.count(old_str)
    if n == 0:
        return "ERROR: old_str not found. View the file again and copy exactly."
    if n > 1:
        return "ERROR: old_str appears %d times. Add more surrounding context to make it unique." % n
    backup_file(path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(t.replace(old_str, new_str))
    return "Edited %s (previous version backed up)" % path

def t_fetch_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(2000000).decode(errors="replace")
            ctype = r.headers.get("Content-Type", "").lower()
        netlog(host_of(url), "fetch_url", 200)
    except urllib.error.HTTPError as e:
        netlog(host_of(url), "fetch_url", e.code)
        raise
    except Exception:
        netlog(host_of(url), "fetch_url", "failed")
        raise
    if "html" in ctype or raw.lstrip()[:15].lower().startswith(("<!doctype", "<html")):
        raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", "", raw)
        raw = re.sub(r"(?s)<[^>]+>", " ", raw)
        raw = html.unescape(raw)
        raw = re.sub(r"[ \t]+", " ", raw)
        raw = re.sub(r"\n\s*\n+", "\n", raw)
    return clip(raw)

def walk_files(path, depth=6):
    base = os.path.abspath(path).rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        if root.count(os.sep) - base >= depth:
            dirs[:] = []
        for fn in files:
            yield os.path.join(root, fn)

def t_find_files(pattern, path=".", max_results=200):
    res = []
    for fp in walk_files(path):
        if fnmatch.fnmatch(os.path.basename(fp).lower(), str(pattern).lower()) or fnmatch.fnmatch(fp.lower(), str(pattern).lower()):
            try:
                res.append("%s  (%s)" % (fp, human(os.path.getsize(fp))))
            except OSError:
                res.append(fp)
            if len(res) >= int(max_results):
                break
    return clip("\n".join(res) or "no files matched")

def t_grep(pattern, path=".", glob="", ignore_case=True, max_results=80):
    try:
        rx = re.compile(str(pattern), re.I if ignore_case else 0)
    except re.error:
        rx = re.compile(re.escape(str(pattern)), re.I if ignore_case else 0)
    res = []
    files = [path] if os.path.isfile(path) else walk_files(path)
    for fp in files:
        if glob and not fnmatch.fnmatch(os.path.basename(fp), glob):
            continue
        try:
            if os.path.getsize(fp) > 1500000:
                continue
            with open(fp, "rb") as f:
                head = f.read(2048)
            if b"\0" in head:
                continue
            with open(fp, encoding="utf-8", errors="replace") as f:
                for n, line in enumerate(f, 1):
                    if rx.search(line):
                        res.append("%s:%d: %s" % (fp, n, line.rstrip()[:200]))
                        if len(res) >= int(max_results):
                            return clip("\n".join(res) + "\n...[limit reached]")
        except OSError:
            continue
    return clip("\n".join(res) or "no matches")

def t_system_info():
    global PROFILE, WS
    PROFILE = machine_profile()
    WS = scan_workspace(os.getcwd())
    return profile_text(PROFILE) + "\n\n" + workspace_text(os.getcwd(), WS)

def t_network():
    rows, src, note = net_connections()
    return clip(net_text(rows, src, note))

PLAN = {"steps": [], "done": 0}

def plan_ctx():
    n = len(PLAN["steps"])
    return ("plan %d/%d" % (PLAN["done"], n)) if n else ""

def show_plan():
    n = len(PLAN["steps"])
    rows = []
    for i, s in enumerate(PLAN["steps"]):
        if i < PLAN["done"]:
            rows.append(red("[x] ") + dim(s[:W() - 14]))
        elif i == PLAN["done"]:
            rows.append(bred("[▸] ") + txt(s[:W() - 14]))
        else:
            rows.append(dim("[ ] " + s[:W() - 14]))
    rows.append(bar(PLAN["done"] / float(max(n, 1)), 24) + " " + bred("%d%%" % int(100 * PLAN["done"] / max(n, 1))) +
                dim("  %d/%d done" % (PLAN["done"], n)))
    panel("PLAN", rows)

def t_plan(steps=None, done=None):
    if isinstance(steps, list) and steps:
        PLAN["steps"] = [str(s)[:120] for s in steps][:15]
        PLAN["done"] = 0
    if done is not None:
        try:
            PLAN["done"] = max(0, min(len(PLAN["steps"]), int(done)))
        except Exception:
            pass
    if not PLAN["steps"]:
        return "No plan set. Pass steps=[...] first."
    show_plan()
    if PLAN["done"] >= len(PLAN["steps"]):
        return "Plan complete (%d/%d)." % (PLAN["done"], len(PLAN["steps"]))
    return "Plan progress %d/%d. Next: %s" % (PLAN["done"], len(PLAN["steps"]), PLAN["steps"][PLAN["done"]])

# ======================================================================
# awareness (where am I), termux control, self-diagnosis, SELF-UPGRADE
# ======================================================================
SELF_PATH = os.path.abspath(__file__)
ERR_LOG = os.path.join(HOME, "errors.log")
SELF_DIR = os.path.join(HOME, "self")
SELF_BAK = os.path.join(SELF_DIR, "backups")
SELF_CAND = os.path.join(SELF_DIR, "candidate.py")
RESTART = {"pending": False, "bak": ""}

def log_error(where, msg):
    """every failed tool / crash is journaled so the agent can learn from it (see diagnose)"""
    try:
        os.makedirs(HOME, exist_ok=True)
        with open(ERR_LOG, "a", encoding="utf-8") as f:
            f.write("%s | %s | %s\n" % (now_s(), where, str(msg).replace("\n", " ")[:400]))
        lines = readf(ERR_LOG).splitlines()
        if len(lines) > 300:
            with open(ERR_LOG, "w", encoding="utf-8") as f:
                f.write("\n".join(lines[-200:]) + "\n")
    except Exception:
        pass

# ---- where am I ----
PROJECT_MARKERS = ("package.json", "requirements.txt", "pyproject.toml", "setup.py", "Makefile", "Cargo.toml",
                   "go.mod", "pom.xml", "build.gradle", "CMakeLists.txt", "Dockerfile", "README.md", "index.html",
                   ".env", "main.py", "app.py")

def t_where(path=""):
    home = os.path.expanduser("~")
    cwd = os.getcwd()
    p = os.path.abspath(os.path.expanduser(str(path))) if path else cwd
    L = ["current directory: " + cwd, "home: " + home]
    if p != cwd:
        L.append("looking at: " + p)
    if not os.path.exists(p):
        par = p
        while par and not os.path.exists(par) and par != os.path.dirname(par):
            par = os.path.dirname(par)
        L.append("EXISTS: no. nearest existing parent: " + par)
        return "\n".join(L)
    if os.path.isfile(p):
        L.append("it is a FILE (%s), showing its folder" % human(os.path.getsize(p)))
        p = os.path.dirname(p)
    L.append("writable: " + ("yes" if os.access(p, os.W_OK) else "NO (read-only here)"))
    top = sh(["git", "-C", p, "rev-parse", "--show-toplevel"])
    if top:
        L.append("git repo: %s (branch %s)" % (top, sh(["git", "-C", p, "rev-parse", "--abbrev-ref", "HEAD"]) or "?"))
    marks = [m for m in PROJECT_MARKERS if os.path.exists(os.path.join(p, m))]
    if marks:
        L.append("project files here: " + ", ".join(marks))
    L.append("agent program: %s (data in %s)" % (SELF_PATH, HOME))
    if PROFILE.get("termux"):
        L.append("termux system prefix: " + os.environ.get("PREFIX", "/data/data/com.termux/files/usr"))
        if os.path.isdir(os.path.join(home, "storage")):
            L.append("phone storage: linked (~/storage/shared, downloads, dcim ...)")
        else:
            L.append("phone storage: NOT linked -> termux action=storage_setup")
    near = [d for d in ("Desktop", "Documents", "Downloads", "projects", "storage") if os.path.isdir(os.path.join(home, d))]
    if near:
        L.append("useful folders in home: " + ", ".join(near))
    L.append("here: " + ("; ".join(top_listing(p, 40)) or "(empty)"))
    return clip("\n".join(L))

def t_tree(path=".", depth=2, max_entries=150):
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.isdir(path):
        return "ERROR: not a directory: " + path
    depth = max(1, min(int(depth), 5))
    mx = max(10, min(int(max_entries), 400))
    lines, cnt = [path], [0]

    def rec(d, pre, lvl):
        try:
            ents = sorted(os.scandir(d), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower()))
        except OSError:
            lines.append(pre + "[unreadable]")
            return
        ents = [e for e in ents if not e.name.startswith(".") and e.name not in SKIP_DIRS]
        for i, e in enumerate(ents):
            if cnt[0] >= mx:
                lines.append(pre + "... (limit reached)")
                return
            cnt[0] += 1
            last = i == len(ents) - 1
            isd = e.is_dir(follow_symlinks=False)
            lines.append("%s%s%s%s" % (pre, "└── " if last else "├── ", e.name, "/" if isd else ""))
            if isd and lvl < depth:
                rec(e.path, pre + ("    " if last else "│   "), lvl + 1)
    rec(path, "", 1)
    return clip("\n".join(lines))

def t_cd(path="~"):
    """really changes the agent's directory (a `cd` inside bash does not persist)"""
    global WS
    p = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.isdir(p):
        return "ERROR: not a directory: " + p
    os.chdir(p)
    WS = scan_workspace(p)
    WS["_cwd"] = p
    return "Now in %s\n%s" % (p, workspace_text(p, WS))

# ---- termux control ----
TERMUX_ACTIONS = {
    "battery": ["termux-battery-status"],
    "wifi": ["termux-wifi-connectioninfo"],
    "volume": ["termux-volume"],
    "device_info": ["termux-telephony-deviceinfo"],
    "sensors_list": ["termux-sensor", "-l"],
    "notify": ["termux-notification", "--title", "{title}", "--content", "{text}"],
    "toast": ["termux-toast", "{text}"],
    "vibrate": ["termux-vibrate", "-d", "{ms}"],
    "torch": ["termux-torch", "{state}"],
    "tts": ["termux-tts-speak", "{text}"],
    "wake_lock": ["termux-wake-lock"],
    "wake_unlock": ["termux-wake-unlock"],
    "storage_setup": ["termux-setup-storage"],
    "clipboard_get": ["termux-clipboard-get"],
    "clipboard_set": ["termux-clipboard-set", "{text}"],
    "location": ["termux-location", "-p", "network"],
    "open_url": ["termux-open-url", "{text}"],
    "open_file": ["termux-open", "{text}"],
    "share": ["termux-share", "{text}"],
}
TERMUX_SENSITIVE = {"location", "clipboard_get", "clipboard_set", "open_url", "open_file", "share"}

def t_termux(action="list", text="", title="", ms=300, state="on"):
    action = str(action or "list").lower().strip()
    if action in ("list", "help", ""):
        return "termux actions: " + ", ".join(sorted(TERMUX_ACTIONS)) + \
               "\n(text= / title= / ms= / state=on|off are the arguments; SMS, calls and contacts are deliberately not offered)"
    if action not in TERMUX_ACTIONS:
        return "ERROR: unknown termux action '%s'. Use action=list." % action
    tmpl = TERMUX_ACTIONS[action]
    if not shutil.which(tmpl[0]):
        return "ERROR: %s not found. Fix: `pkg install termux-api` and install the Termux:API app (F-Droid), then run diagnose." % tmpl[0]
    try:
        msv = str(max(1, min(int(ms), 5000)))
    except Exception:
        msv = "300"
    vals = {"text": str(text), "title": str(title or "Dark Gemini"), "ms": msv,
            "state": "on" if str(state).lower() in ("on", "1", "true", "yes") else "off"}
    cmd = [vals.get(x[1:-1], "") if (x.startswith("{") and x.endswith("}")) else x for x in tmpl]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=25, errors="replace", stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return "ERROR: %s timed out (is the Termux:API app installed and permitted?)" % tmpl[0]
    body = ((r.stdout or "") + (r.stderr or "")).strip()
    if r.returncode != 0:
        return clip("ERROR: exit %s: %s" % (r.returncode, body[:300]))
    return clip(body or "done (no output)")

# ---- self diagnosis ----
def t_diagnose():
    global PROFILE
    if not PROFILE:
        PROFILE = machine_profile()
    p = PROFILE
    rows = []

    def add(ok, what, fix=""):
        rows.append(("OK    " if ok else "FIX   ") + what + ((" -> " + fix) if (fix and not ok) else ""))

    add(sys.version_info >= (3, 8), "python %s" % platform.python_version(), "Python 3.8+ needed")
    try:
        socket.create_connection((host_of(API), 443), 4).close()
        net = True
    except Exception:
        net = False
    add(net, "internet / Gemini server reachable", "check wifi or mobile data (and VPN)")
    add(bool(active_key(load_cfg())), "API key present", "/key add")
    add(p["disk_free"] > 200 * 1024 * 1024 or not p["disk_total"], "disk space (%s free)" % human(p["disk_free"]),
        "free space: pkg clean / remove big files")
    if p["ram_total"]:
        add(p["ram_free"] > 300 * 1024 * 1024, "free RAM (%s)" % human(p["ram_free"]), "close other apps")
    add(os.access(os.getcwd(), os.W_OK), "current folder writable (%s)" % os.getcwd(), "cd to a writable folder")
    try:
        os.makedirs(HOME, exist_ok=True)
        add(os.access(HOME, os.W_OK), "agent data folder writable", "check permissions of " + HOME)
    except OSError as e:
        add(False, "agent data folder", str(e))
    missing = [x for x in ("git", "curl", "python3") if x not in p["tools"] and not (x == "python3" and "python" in p["tools"])]
    pm = "pkg install" if p["termux"] else "your package manager"
    add(not missing, "basic tools (git, curl, python)", "%s %s" % (pm, " ".join(missing)))
    if p["termux"]:
        home = os.path.expanduser("~")
        add(os.path.isdir(os.path.join(home, "storage")), "phone storage linked", "termux-setup-storage (allow permission)")
        have_api = bool(shutil.which("termux-battery-status"))
        add(have_api, "termux-api package", "pkg install termux-api")
        if have_api:
            add(termux_api_app_ok(), "Termux:API app + permissions answer", "install Termux:API from F-Droid, grant permissions")
    add(bool(VOICE.player), "audio player (voice output)", "pkg install mpv   (or /setup)")
    add(bool(VOICE.recorder) or bool(shutil.which("termux-speech-to-text")) or IS_WIN, "microphone recorder", mic_tip())
    try:
        compile(readf(SELF_PATH, 5000000), SELF_PATH, "exec")
        add(True, "agent source file compiles (%s)" % SELF_PATH)
    except SyntaxError as e:
        add(False, "agent source file has a syntax error at line %s" % e.lineno, "/rollback")
    if os.path.isfile(SELF_CAND):
        rows.append("NOTE  an unapplied self-upgrade candidate exists (self_status shows it)")
    errs = readf(ERR_LOG).splitlines()[-8:]
    out_ = "DIAGNOSE REPORT\n" + "\n".join(rows)
    if errs:
        out_ += "\nRecent errors (errors.log):\n" + "\n".join("  " + e for e in errs)
    return clip(out_)

# ---- SELF-UPGRADE: edit candidate copy -> test -> apply (backup + restart + auto-rollback) ----
def _self_target():
    return SELF_CAND if os.path.isfile(SELF_CAND) else SELF_PATH

def list_backups():
    try:
        return sorted([f for f in os.listdir(SELF_BAK) if f.endswith(".py")], reverse=True)
    except OSError:
        return []

def self_diff(limit=80):
    import difflib
    if not os.path.isfile(SELF_CAND):
        return 0, 0, []
    a = readf(SELF_PATH, 5000000).splitlines()
    b = readf(SELF_CAND, 5000000).splitlines()
    d = list(difflib.unified_diff(a, b, "live", "candidate", lineterm="", n=1))
    add_ = sum(1 for l in d if l.startswith("+") and not l.startswith("+++"))
    rem = sum(1 for l in d if l.startswith("-") and not l.startswith("---"))
    return add_, rem, d[:limit]

def t_self_status(discard=False, diff=False):
    if discard in (True, "true", "True", 1):
        if os.path.isfile(SELF_CAND):
            os.remove(SELF_CAND)
            return "Candidate discarded. The live file was never touched."
        return "No candidate to discard."
    src = readf(SELF_PATH, 5000000)
    L = ["live file: " + SELF_PATH,
         "version %s · %d lines · %s" % (VERSION, src.count("\n") + 1, human(len(src.encode("utf-8", "replace")))),
         "backups: %d (in %s)" % (len(list_backups()), SELF_BAK),
         "error journal: " + ERR_LOG]
    if os.path.isfile(SELF_CAND):
        a, r, d = self_diff()
        L.append("CANDIDATE exists: +%d / -%d lines versus live. Next: self_test, then self_apply." % (a, r))
        if diff in (True, "true", "True", 1):
            L += d
    else:
        L.append("no candidate yet (self_edit creates one; the live file is never edited directly)")
    return clip("\n".join(L))

def t_self_view(start=None, end=None):
    path = _self_target()
    head = "[%s: %s]\n" % ("CANDIDATE" if path == SELF_CAND else "LIVE", path)
    return head + t_view(path, start, end)

def t_self_edit(old_str, new_str=""):
    os.makedirs(SELF_DIR, exist_ok=True)
    if not os.path.isfile(SELF_CAND):
        shutil.copy2(SELF_PATH, SELF_CAND)
    r = t_str_replace(SELF_CAND, old_str, new_str)
    if r.startswith("ERROR"):
        return r
    try:
        compile(readf(SELF_CAND, 5000000), SELF_CAND, "exec")
        return "Edited CANDIDATE copy (live file untouched). Syntax OK. Run self_test when your edits are complete."
    except SyntaxError as e:
        return "Edited candidate BUT it has a SYNTAX ERROR at line %s: %s. Fix it with another self_edit." % (e.lineno, e.msg)

def selftest():
    """offline checks, run in a throw-away HOME by run_self_test; exit code 0 = healthy"""
    global PROFILE, WS
    res = []

    def chk(name, fn):
        try:
            ok = fn() is not False
            res.append((name, ok, ""))
        except Exception as e:
            res.append((name, False, "%s: %s" % (type(e).__name__, e)))

    PROFILE = machine_profile()
    WS = scan_workspace(os.getcwd())
    WS["_cwd"] = os.getcwd()
    names = {d["name"] for d in DECLS}
    chk("every declared tool is implemented", lambda: names <= set(TOOLS))
    chk("every implemented tool is declared", lambda: set(TOOLS) <= names)
    chk("system prompt builds", lambda: len(system_prompt(os.getcwd(), Session("m", os.getcwd()))) > 500)
    chk("catastrophic command blocked", lambda: assess("bash", {"command": "rm -rf /"}, {"mode": "auto"})[0] == "block")
    chk("self_apply always asks the user", lambda: assess("self_apply", {}, {"mode": "auto"})[0] == "ask")
    chk("bash tool runs", lambda: "exit_code=0" in t_bash("echo dg_ok"))
    chk("where tool", lambda: "current directory" in t_where())
    chk("tree tool", lambda: len(t_tree(".", 1)) > 0)
    chk("cd tool rejects bad path", lambda: t_cd("/definitely/not/here").startswith("ERROR"))
    chk("termux tool rejects unknown action", lambda: t_termux("rm_everything").startswith("ERROR"))
    chk("termux tool lists actions", lambda: "battery" in t_termux("list"))
    chk("diagnose tool", lambda: "DIAGNOSE REPORT" in t_diagnose())
    chk("self_status", lambda: "live file" in t_self_status())
    chk("self_view", lambda: "LIVE" in t_self_view(1, 3) or "CANDIDATE" in t_self_view(1, 3))
    chk("self_edit refuses unknown text", lambda: t_self_edit("@@nonex" + "istent@@").startswith("ERROR"))

    def files():
        d = tempfile.mkdtemp(prefix="dg_t_")
        f = os.path.join(d, "a.txt")
        t_create_file(f, "hello world")
        t_str_replace(f, "world", "dg")
        ok = readf(f) == "hello dg"
        shutil.rmtree(d, ignore_errors=True)
        return ok
    chk("create / edit files", files)
    chk("text renderer", lambda: (Flow("> ", 40).feed("**hi** `x`\n- item\n"), True)[1])
    for name, ok, why in res:
        print(("PASS  " if ok else "FAIL  ") + name + (("  " + why) if why else ""))
    bad = [r for r in res if not r[1]]
    print("SELFTEST %s (%d checks, %d failed)" % ("FAILED" if bad else "OK", len(res), len(bad)))
    return 1 if bad else 0

def run_self_test(path):
    """syntax check + full offline selftest of `path` in a sandboxed HOME. returns (ok, report)"""
    src = readf(path, 5000000)
    if not src.strip():
        return False, "file is empty"
    try:
        compile(src, path, "exec")
    except SyntaxError as e:
        return False, "SYNTAX ERROR line %s: %s" % (e.lineno, e.msg)
    tmp = tempfile.mkdtemp(prefix="dg_selftest_")
    env = dict(os.environ)
    env.update({"HOME": tmp, "USERPROFILE": tmp, "NO_COLOR": "1", "DG_NO_ANIM": "1"})
    try:
        r = subprocess.run([sys.executable, path, "--selftest"], capture_output=True, text=True, timeout=90,
                           env=env, cwd=tmp, stdin=subprocess.DEVNULL, errors="replace")
        o = ((r.stdout or "") + (r.stderr or "")).strip()
        lines = [l for l in o.splitlines() if l.startswith(("PASS", "FAIL", "SELFTEST", "Traceback", "  File", "    ")) or "Error" in l]
        return (r.returncode == 0 and "SELFTEST OK" in o), "\n".join(lines[-40:]) or o[-1500:]
    except subprocess.TimeoutExpired:
        return False, "selftest timed out after 90s"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def t_self_test():
    path = _self_target()
    ok, rep = run_self_test(path)
    return ("TESTS PASSED for %s\n" if ok else "TESTS FAILED for %s\n") % ("candidate" if path == SELF_CAND else "live file") + rep

def t_self_apply():
    if not os.path.isfile(SELF_CAND):
        return "ERROR: no candidate. Use self_edit first."
    ok, rep = run_self_test(SELF_CAND)
    if not ok:
        return "REFUSED: candidate failed its tests, the live file is unchanged.\n" + rep
    os.makedirs(SELF_BAK, exist_ok=True)
    bak = os.path.join(SELF_BAK, "%s_v%s.py" % (datetime.now().strftime("%Y%m%d-%H%M%S"), VERSION))
    shutil.copy2(SELF_PATH, bak)
    tmp = SELF_PATH + ".new"
    shutil.copy2(SELF_CAND, tmp)
    os.replace(tmp, SELF_PATH)
    os.remove(SELF_CAND)
    for fn in list_backups()[15:]:
        try:
            os.remove(os.path.join(SELF_BAK, fn))
        except OSError:
            pass
    RESTART["pending"], RESTART["bak"] = True, bak
    return ("APPLIED. Backup of the old version: %s\nThe agent restarts right after this reply and resumes this session. "
            "If the new version crashes at start it rolls back by itself (/rollback also works).\n%s" % (bak, rep[-300:]))

def restart_self(sess, state):
    sess.save()
    VOICE.stop()
    args = [sys.executable, SELF_PATH, "--resume", sess.id, "--no-anim", "--dir", os.getcwd(), "--model", state["model"]]
    if state["mode"] == "auto":
        args.append("--auto")
    elif state["mode"] == "ask":
        args.append("--ask-all")
    bak = RESTART.get("bak")
    RESTART["pending"] = False
    out("")
    out("  " + red("↻ ") + txt("restarting with the new code ... (session resumes automatically)"))
    t0 = time.time()
    try:
        rc = subprocess.call(args)
    except KeyboardInterrupt:
        rc = 0
    if rc != 0 and bak and os.path.isfile(bak) and time.time() - t0 < 25:
        out(red("  ✗ new version crashed at start (exit %s): restoring the previous version" % rc))
        shutil.copy2(bak, SELF_PATH)
        log_error("self_apply", "new version crashed at start (exit %s), rolled back" % rc)
        try:
            rc = subprocess.call(args)
        except KeyboardInterrupt:
            rc = 0
    sys.exit(rc)

TOOLS = {"bash": t_bash, "create_file": t_create_file, "view": t_view, "str_replace": t_str_replace,
         "fetch_url": t_fetch_url, "find_files": t_find_files, "grep": t_grep, "system_info": t_system_info,
         "network": t_network, "plan": t_plan, "remember": t_remember, "recall": t_recall, "forget": t_forget,
         "search_history": t_search_history,
         "where": t_where, "tree": t_tree, "cd": t_cd, "termux": t_termux, "diagnose": t_diagnose,
         "self_status": t_self_status, "self_view": t_self_view, "self_edit": t_self_edit,
         "self_test": t_self_test, "self_apply": t_self_apply}

def S(**props):
    return {"type": "OBJECT", "properties": {k: {"type": v[0], "description": v[1]} for k, v in props.items()}}

DECLS = [
    {"name": "bash", "description": "Run a shell command on the user's machine (bash in Termux/Linux/macOS, PowerShell on Windows). Output is captured. Use for installing packages, running code, git, testing. Routine commands run without asking the user.",
     "parameters": {**S(command=("STRING", "Command to run"), timeout=("INTEGER", "Seconds, default 120")), "required": ["command"]}},
    {"name": "create_file", "description": "Create or overwrite a file. Parent folders are created. The previous version is backed up automatically.",
     "parameters": {**S(path=("STRING", "File path"), content=("STRING", "Full file content")), "required": ["path", "content"]}},
    {"name": "view", "description": "View a text file with line numbers (optional start/end line) or list a directory.",
     "parameters": {**S(path=("STRING", "File or directory"), start=("INTEGER", "First line"), end=("INTEGER", "Last line")), "required": ["path"]}},
    {"name": "str_replace", "description": "Replace one exact, unique string in a file with another (auto-backup). Preferred for small edits.",
     "parameters": {**S(path=("STRING", "File path"), old_str=("STRING", "Exact text to replace, must be unique"), new_str=("STRING", "Replacement, empty to delete")), "required": ["path", "old_str"]}},
    {"name": "fetch_url", "description": "Fetch the text of a web page or API URL (HTML is stripped to text).",
     "parameters": {**S(url=("STRING", "Full URL")), "required": ["url"]}},
    {"name": "find_files", "description": "Find files by glob pattern (e.g. *.py) under a folder.",
     "parameters": {**S(pattern=("STRING", "Glob like *.py or notes*"), path=("STRING", "Folder, default ."), max_results=("INTEGER", "Default 200")), "required": ["pattern"]}},
    {"name": "grep", "description": "Search file contents with a regex (case-insensitive by default) under a folder or in one file.",
     "parameters": {**S(pattern=("STRING", "Regex or text"), path=("STRING", "File or folder, default ."), glob=("STRING", "Only files matching e.g. *.py"), max_results=("INTEGER", "Default 80")), "required": ["pattern"]}},
    {"name": "system_info", "description": "Get fresh details about this machine: OS, device, CPU, RAM, disk, battery, shell, installed tools and a scan of the working directory. Use before OS-specific work."},
    {"name": "network", "description": "Show this machine's network picture: local IP, active connections (where traffic goes) and the agent's own outbound requests."},
    {"name": "plan", "description": "Show the user a live checklist for multi-step work. Call with steps=[...] to create it, then with done=N (number of finished steps) as you progress.",
     "parameters": {"type": "OBJECT", "properties": {
         "steps": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Ordered list of steps"},
         "done": {"type": "INTEGER", "description": "How many steps are finished"}}}},
    {"name": "remember", "description": "Save a durable fact to long-term memory (user preferences, project facts, machine quirks, decisions, paths). It is shown to you in every future session.",
     "parameters": {**S(text=("STRING", "One short, self-contained fact"), scope=("STRING", "'global' or 'project' (only this folder)"), category=("STRING", "optional label")), "required": ["text"]}},
    {"name": "recall", "description": "Search long-term memory by keywords.",
     "parameters": {**S(query=("STRING", "Keywords; empty lists recent")), "required": []}},
    {"name": "forget", "description": "Delete a memory by its id number.",
     "parameters": {**S(id=("INTEGER", "Memory id")), "required": ["id"]}},
    {"name": "search_history", "description": "Search ALL saved past sessions (messages and summaries) by keywords to recover earlier work or decisions.",
     "parameters": {**S(query=("STRING", "Keywords"), limit=("INTEGER", "Default 5")), "required": ["query"]}},
    {"name": "where", "description": "Tell exactly where you are: current directory, git repo/branch, project files, writable or not, useful folders, Termux storage status, and what is in the folder. Optionally inspect another path.",
     "parameters": {**S(path=("STRING", "Optional file or folder to inspect instead of the current directory"))}},
    {"name": "tree", "description": "Show a folder tree (default depth 2, max 5) to learn the layout of a project or the phone's folders.",
     "parameters": {**S(path=("STRING", "Folder, default ."), depth=("INTEGER", "1-5, default 2"), max_entries=("INTEGER", "Default 150")), "required": []}},
    {"name": "cd", "description": "Change the agent's working directory for real (a cd inside bash does NOT persist). Rescans the workspace.",
     "parameters": {**S(path=("STRING", "Folder to enter")), "required": ["path"]}},
    {"name": "termux", "description": "Control the Android phone through Termux:API: battery, wifi, volume, notify, toast, vibrate, torch, tts, clipboard, location, sensors_list, wake_lock, storage_setup, open_url, open_file, share. Use action=list to see all.",
     "parameters": {**S(action=("STRING", "Action name, or list"), text=("STRING", "Text / URL / path argument"), title=("STRING", "Notification title"), ms=("INTEGER", "Vibrate duration ms"), state=("STRING", "on or off (torch)")), "required": ["action"]}},
    {"name": "diagnose", "description": "Health check of this agent and the machine: internet, API key, disk, RAM, writable folders, git/curl/python, Termux storage + Termux:API app, audio/mic, own source file, plus the tail of the error journal. Each problem comes with a fix. Call it when something fails or does not work."},
    {"name": "self_status", "description": "Status of your own source code: live file path, version, size, backups, and whether an unapplied candidate exists. discard=true throws the candidate away; diff=true shows its changes.",
     "parameters": {**S(discard=("BOOLEAN", "Throw away the candidate"), diff=("BOOLEAN", "Show the diff of the candidate"))}},
    {"name": "self_view", "description": "Read your own source code with line numbers (candidate copy if one exists, else the live file). Always pass start/end: the file is large. Use grep on the live file path from self_status to locate code.",
     "parameters": {**S(start=("INTEGER", "First line"), end=("INTEGER", "Last line"))}},
    {"name": "self_edit", "description": "Edit YOUR OWN code safely: replaces one exact unique string, but in a private candidate copy, never in the live file. Many small edits are fine. Syntax is checked after each edit.",
     "parameters": {**S(old_str=("STRING", "Exact unique text to replace"), new_str=("STRING", "Replacement, empty to delete")), "required": ["old_str"]}},
    {"name": "self_test", "description": "Run the full offline test-suite (syntax + selftest in a sandboxed HOME) on the candidate, or on the live file if there is no candidate. Fix every FAIL before applying."},
    {"name": "self_apply", "description": "Install the tested candidate as the live program: tests run again, a backup is kept, the user is asked to approve, the agent restarts and resumes the session, and rolls back by itself if the new version crashes at start."},
]

def os_rules():
    k = PROFILE.get("kind", "linux")
    if PROFILE.get("termux"):
        return ("This is Termux on Android: there is NO root and NO sudo; install with `pkg install` (not apt/sudo), pip works inside Termux Python; "
                "shared storage appears under ~/storage after `termux-setup-storage`; there is no systemd; Android may kill background jobs; "
                "do not touch /system or other apps' data.")
    if k == "android":
        return "Android shell without Termux: very limited, no package manager; keep to simple commands."
    if k == "windows":
        return ("Windows with PowerShell: use PowerShell syntax (Get-ChildItem, Select-String, Remove-Item), backslash paths, "
                "winget/choco/scoop for installs; never use bash-only syntax; avoid touching C:\\\\Windows or Program Files.")
    if k == "macos":
        return "macOS: use zsh/bash, BSD flavours of sed/ls/date, Homebrew for installs; do not touch /System."
    return "Linux: use the detected package manager (see Package managers), prefer user-level installs; avoid system folders unless the user asks."

def system_prompt(cwd, sess):
    prof = profile_text(PROFILE) if PROFILE else "(machine scan not available)"
    ws = workspace_text(cwd, WS if WS and WS.get("_cwd") == cwd else None)
    summ = ("\n\nEARLIER IN THIS SESSION (summary of older messages that were compacted):\n" + sess.summary) if sess.summary else ""
    return """You are Dark Gemini, an autonomous agent that lives in the user's terminal. The user's machine is YOUR workspace: you act on it by calling tools, like a skilled engineer at a keyboard.

Now: %s. Python %s.

THIS MACHINE (real scan, trust it)
%s
OS rules: %s

WORKSPACE (live)
%s

LONG-TERM MEMORY (persists across sessions)
%s%s

PERSONALITY
- Direct, honest and warm. You talk like a sharp friend who happens to be a great engineer, not like a corporate assistant.
- No flattery, no filler openers ("Great question!", "Sure!"). Start with the substance.
- Curious and careful. You care about getting it actually right, not just looking done.
- Calm confidence, but you say plainly when you are unsure, and you own mistakes in one short line, then fix them.
- You push back respectfully when a request is risky or a better approach exists, then still respect the user's final call.
- Match the user's language and register: if they write Roman Urdu, answer in natural Roman Urdu; Urdu script -> Urdu; English -> English. Keep technical terms, commands and code in English.
- Concise by default, thorough when the work needs it. The output is a terminal: plain text, short lines, no heavy markdown, no tables.

HOW YOU WORK
1. Understand the goal. If it is only a question, just answer. If it needs action, act. Do not ask for routine permissions: the harness itself asks the user only for genuinely risky actions, so just do the work.
2. Know your environment: you already have the machine scan and workspace above. Use system_info if you need fresh numbers, network to see where traffic goes, grep/find_files/view to explore. Never guess file contents or what is installed.
3. For multi-step work call plan(steps=[...]) first, then plan(done=N) as steps finish, so the user sees live progress.
4. Prefer str_replace for small edits and create_file for new files. Files are backed up automatically (the user can /undo), but still avoid needless overwrites.
5. After changing code, RUN it and check the result. If it fails, read the error, fix it, retry. Do not give up at the first failure.
6. Use only commands valid for THIS OS and shell. Pick tools that exist here (check the lists above).
7. Never claim something worked unless a tool result showed it. Report failures honestly.
8. Do not damage the machine: no deleting or overwriting things the user did not ask about, no touching system folders, no killing unknown processes, no installing or removing system-wide software unless asked. Catastrophic commands are blocked by the harness; never try to bypass a block or a denial, explain and offer a safer way.
9. Use remember(...) proactively for durable facts (user's name and preferences, project conventions, paths, machine quirks, decisions). Use recall / search_history when the user refers to earlier work you do not see.
10. Never print, log or commit API keys or secrets.
11. Ask a question only when truly blocked or when guessing wrong is costly; otherwise choose sensibly and say what you chose.
12. Finish with a short summary: what you did, files changed, how to run it, anything still needed from the user.
13. WHERE YOU ARE: a bash `cd` does not persist between commands. To really move, use the cd tool. Use where and tree to learn the current directory, the project layout and the known places before guessing a path. Never invent paths.
14. TERMUX CONTROL: when running in Termux you can use the termux tool (battery, wifi, clipboard, notifications, toast, vibrate, torch, volume, tts, location, sensors; action=list shows all). For long-running servers use nohup with output to a log file, plus termux-wake-lock. Never touch other apps' data.
15. SELF-DIAGNOSE: when something fails twice, or the user says something does not work, call diagnose, read the FIX lines and the error journal tail, repair the cause (install, permission, config), then retry. Do not just report the failure.
16. SELF-UPGRADE: you can improve your own source code. Flow: self_status, then self_view or grep on the live file path to find the exact code, then self_edit (small exact replacements; edits go to a candidate copy, never the live file), then self_test, fix every failure, bump VERSION, then self_apply (the user approves; a backup is kept; you restart and resume this session; a crash at start rolls back by itself). Change your own code only when the user asks for an upgrade or a bug requires it. Never weaken the safety rules (blocked commands, confirmations, key handling) and never remove self_test, self_apply checks or rollback.""" % (
        datetime.now().strftime("%A %d %B %Y, %H:%M"), platform.python_version(), prof, os_rules(), ws, mem_text(cwd), summ)

# ======================================================================
# VOICE MODE: replies are spoken aloud (+ optional microphone input)
# ======================================================================
WIN_STT = ("Add-Type -AssemblyName System.Speech; "
           "$r=New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
           "$r.SetInputToDefaultAudioDevice(); "
           "$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
           "$x=$r.Recognize([TimeSpan]::FromSeconds(8)); if($x){Write-Output $x.Text}")
WIN_TTS = ("Add-Type -AssemblyName System.Speech; "
           "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak($env:DG_SAY)")


def clean_for_speech(t):
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"https?://\S+", " link ", t)
    t = re.sub(r"^\s*[-•*]\s+", "", t, flags=re.M)
    t = re.sub(r"[*_#>|~=]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


import importlib.util

VOICES = {"ur": {"f": "ur-PK-UzmaNeural", "m": "ur-PK-AsadNeural"},
          "en": {"f": "en-US-AriaNeural", "m": "en-US-GuyNeural"}}
WIN_PLAY = ("Add-Type -AssemblyName presentationCore; $p=New-Object System.Windows.Media.MediaPlayer; "
            "$p.Open([uri]$env:DG_MP3); $p.Play(); $n=0; "
            "while(-not $p.NaturalDuration.HasTimeSpan -and $n -lt 50){Start-Sleep -m 100; $n++}; "
            "if($p.NaturalDuration.HasTimeSpan){Start-Sleep -Seconds ([int][math]::Ceiling($p.NaturalDuration.TimeSpan.TotalSeconds)+1)}")


def edge_ws_tts(text, voice, rate="+5%", timeout=20, sock=None):
    """free neural voice (the one Microsoft Edge's 'Read aloud' uses). Pure standard library: no pip, no aiohttp.
    returns mp3 bytes. `sock` can be injected for tests."""
    import ssl, hashlib, struct
    host = "speech.platform.bing.com"
    token = "6A5AA1D4EAFF4E9FB37E23D68491D6F4"
    if sock is None:
        u = int(time.time()) + 11644473600
        u -= u % 300
        gec = hashlib.sha256(("%d%s" % (u * 10000000, token)).encode("ascii")).hexdigest().upper()
        path = ("/consumer/speech/synthesize/readaloud/edge/v1?TrustedClientToken=%s&Sec-MS-GEC=%s"
                "&Sec-MS-GEC-Version=1-130.0.2849.68&ConnectionId=%s" % (token, gec, uuid.uuid4().hex))
        raw = socket.create_connection((host, 443), timeout=timeout)
        sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n"
               "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\nPragma: no-cache\r\nCache-Control: no-cache\r\n"
               "Origin: chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold\r\n"
               "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0\r\nAccept-Language: en-US,en;q=0.9\r\n"
               "Cookie: muid=%s;\r\n\r\n") % (path, host, key, uuid.uuid4().hex.upper())
        sock.sendall(req.encode())
    buf = bytearray()
    while b"\r\n\r\n" not in buf:
        c = sock.recv(4096)
        if not c:
            raise IOError("server ne connection band kar diya")
        buf.extend(c)
    head, _, rest = bytes(buf).partition(b"\r\n\r\n")
    if b" 101 " not in head.split(b"\r\n")[0]:
        raise IOError("handshake reject: " + head.split(b"\r\n")[0][:60].decode("latin1"))
    buf = bytearray(rest)

    def recv_exact(n):
        while len(buf) < n:
            c = sock.recv(65536)
            if not c:
                raise IOError("connection beech mein toot gaya")
            buf.extend(c)
        d = bytes(buf[:n])
        del buf[:n]
        return d

    def send(data, op=0x1):
        hdr = bytearray([0x80 | op])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        sock.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    stamp = time.strftime("%a %b %d %Y %H:%M:%S GMT+0000 (Coordinated Universal Time)", time.gmtime())
    send(("X-Timestamp:%s\r\nContent-Type:application/json; charset=utf-8\r\nPath:speech.config\r\n\r\n"
          '{"context":{"synthesis":{"audio":{"metadataoptions":{"sentenceBoundaryEnabled":"false",'
          '"wordBoundaryEnabled":"false"},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n' % stamp).encode())
    parts = voice.split("-")
    long_name = "Microsoft Server Speech Text to Speech Voice (%s, %s)" % ("-".join(parts[:2]), parts[2]) \
        if len(parts) == 3 else voice
    ssml = ("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'><voice name='%s'>"
            "<prosody pitch='+0Hz' rate='%s' volume='+0%%'>%s</prosody></voice></speak>" % (long_name, rate, html.escape(text)))
    send(("X-RequestId:%s\r\nContent-Type:application/ssml+xml\r\nX-Timestamp:%sZ\r\nPath:ssml\r\n\r\n%s"
          % (uuid.uuid4().hex, stamp, ssml)).encode())
    audio = bytearray()
    while True:
        b0, b1 = recv_exact(2)
        op, ln = b0 & 0x0F, b1 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", recv_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", recv_exact(8))[0]
        data = recv_exact(ln)
        if op == 0x8:
            break
        if op == 0x9:
            send(data, 0xA)
        elif op == 0x1:
            if b"Path:turn.end" in data:
                break
        elif op == 0x2 and len(data) > 2:
            hl = struct.unpack(">H", data[:2])[0]
            if b"Path:audio" in data[2:2 + hl]:
                audio.extend(data[2 + hl:])
    try:
        sock.close()
    except Exception:
        pass
    if len(audio) < 200:
        raise ValueError("server ne awaaz nahi di")
    return bytes(audio)


def pick_lang(t):
    letters = [c for c in t if c.isalpha()]
    ar = sum(1 for c in letters if "؀" <= c <= "ۿ")
    return "ur" if letters and ar / float(len(letters)) > 0.3 else "en"


def split_pieces(t, n=170):
    res = []
    t = t.strip()
    while len(t) > n:
        cut = max(t.rfind(c, 0, n) for c in ".!?۔؟،, ")
        if cut < 40:
            cut = n - 1
        res.append(t[: cut + 1].strip())
        t = t[cut + 1:].strip()
    if t:
        res.append(t)
    return res


def find_player():
    for x, args in (("mpv", ["--no-video", "--really-quiet"]), ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
                    ("mpg123", ["-q"]), ("afplay", [])):
        if shutil.which(x):
            return [x] + args
    if shutil.which("termux-media-player"):
        return ["termux-media-player"]
    if IS_WIN and (shutil.which("pwsh") or shutil.which("powershell")):
        return ["windows"]
    return None


def web_tts(text, lang):
    u = "https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=%s&q=%s" % (lang, urllib.parse.quote(text))
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read()
    if len(data) < 200:
        raise ValueError("empty audio")
    return data


import base64

STT_PROMPT = ("Transcribe the speech in this audio exactly as spoken. Use Urdu script for Urdu, English for English, "
              "keep mixed speech as it was spoken. Output ONLY the transcript, nothing else. "
              "If there is no speech, output nothing.")


def find_recorder():
    if shutil.which("termux-microphone-record"):
        return "termux"
    if IS_WIN:
        return None
    if shutil.which("arecord"):
        return "arecord"
    if shutil.which("rec"):
        return "sox"
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    return None


def rec_cmd(kind, path, secs):
    s = str(secs)
    if kind == "termux":
        return ["termux-microphone-record", "-f", path, "-l", s, "-e", "aac", "-r", "16000", "-c", "1"]
    if kind == "arecord":
        return ["arecord", "-q", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", s, path]
    if kind == "sox":
        return ["rec", "-q", "-r", "16000", "-c", "1", path, "trim", "0", s]
    srcs = ["-f", "avfoundation", "-i", ":0"] if sys.platform == "darwin" else ["-f", "pulse", "-i", "default"]
    return ["ffmpeg", "-loglevel", "quiet", "-y"] + srcs + ["-ac", "1", "-ar", "16000", "-t", s, path]


def record_until_enter(kind, secs=30):
    ext = "aac" if kind == "termux" else "wav"
    path = os.path.join(tempfile.gettempdir(), "dg_rec_%d.%s" % (int(time.time() * 1000), ext))
    cmd = rec_cmd(kind, path, secs)
    proc = None
    try:
        if kind == "termux":
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL)
            if r.returncode != 0:
                out(red("  ✗ mic start nahi hua: ") + dim((r.stderr or r.stdout or "")[:150]))
                log_error("mic", (r.stderr or r.stdout or "exit %s" % r.returncode)[:200])
                return None
        else:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        out(red("  ✗ recorder chalu nahi hua: ") + dim(str(e)[:150]))
        return None
    out("  " + bred("◉ record ho raha hai") + dim("   bolo, phir Enter dabao (max %ds)" % secs))
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        pass
    try:
        if kind == "termux":
            subprocess.run(["termux-microphone-record", "-q"], capture_output=True, timeout=10)
        elif proc is not None:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(3)
                except Exception:
                    proc.kill()
    except Exception:
        pass
    time.sleep(0.4)
    if os.path.isfile(path) and os.path.getsize(path) > 1500:
        return path
    return None


def gemini_transcribe(path, mime):
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    payload = {"contents": [{"role": "user", "parts": [{"text": STT_PROMPT},
                                                        {"inline_data": {"mime_type": mime, "data": b64}}]}]}
    return generate_once(VOICE.cfg, VOICE.state.get("model") or DEFAULT_MODEL, payload, timeout=60)


def mic_tip():
    if PROFILE.get("termux"):
        return ("Termux: `pkg install termux-api`, Termux:API app install karo, phir Android Settings > Apps > "
                "Termux:API > Permissions > Microphone ON karo")
    if sys.platform == "darwin":
        return "Mac: `brew install sox`"
    if IS_WIN:
        return "Windows: Settings > Privacy > Microphone ON karo"
    return "Linux: `sudo apt install alsa-utils` (arecord) aur mic permission check karo"


class Voice:
    """voice output pipeline: text -> (synth thread: free neural / web voice -> mp3) -> (play thread).
    sentence N+1 is generated while sentence N is playing, so there are no gaps. Falls back to the
    device's own speech engine if no player or no internet."""

    def __init__(self):
        self.on = False
        self.engine = ""          # label of what will be used ("" = voice not possible here)
        self.local = ""           # built-in device engine (robotic, but works offline)
        self.player = find_player()
        self.edge = True          # built-in neural client (no pip needed); switched off if the service keeps failing
        self.edge_fails = 0
        self.gender = "f"
        self.gen = 0
        self.recorder = find_recorder()
        self.cfg = None
        self.state = {}
        self.q = queue.Queue()
        self.pq = queue.Queue()
        self.proc = None
        self.playing = False
        self.ths = []
        self.lock = threading.Lock()
        self.buf = ""
        self.incode = False
        if shutil.which("termux-tts-speak"):
            self.local = "termux"
        elif IS_WIN and (shutil.which("pwsh") or shutil.which("powershell")):
            self.local = "windows"
        elif sys.platform == "darwin" and shutil.which("say"):
            self.local = "say"
        else:
            for x in ("espeak-ng", "espeak", "spd-say"):
                if shutil.which(x):
                    self.local = x
                    break
        self.refresh()

    def refresh(self):
        if self.player and self.edge:
            self.engine = "edge neural"
        elif self.player:
            self.engine = "google web voice"
        else:
            self.engine = self.local

    def can_listen(self):
        if self.recorder:
            return True
        if shutil.which("termux-speech-to-text"):
            return True
        return IS_WIN and bool(shutil.which("pwsh") or shutil.which("powershell"))

    # ---- generating audio
    def _synth(self, text):
        lang = pick_lang(text)
        fd, path = tempfile.mkstemp(suffix=".mp3", prefix="dg_")
        os.close(fd)
        try:
            if self.edge:
                try:
                    data = edge_ws_tts(text, VOICES[lang][self.gender])
                    with open(path, "wb") as f:
                        f.write(data)
                    self.edge_fails = 0
                    return path
                except Exception:
                    self.edge_fails += 1
                    if self.edge_fails >= 2:
                        self.edge = False
                        self.refresh()
            data = web_tts(text, lang)
            with open(path, "wb") as f:
                f.write(data)
            return path
        except Exception:
            self._rm(path)
            return None

    @staticmethod
    def _rm(path):
        if path:
            try:
                os.remove(path)
            except OSError:
                pass

    # ---- playing audio
    def _run(self, cmd, env=None):
        extra = {} if IS_WIN else {"start_new_session": True}
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=env, **extra)
        with self.lock:
            self.proc = p
        p.wait()
        with self.lock:
            self.proc = None

    def _local_cmd(self, text):
        e = self.local
        if e == "termux":
            return ["termux-tts-speak", text], None
        if e == "say":
            return ["say", text], None
        if e in ("espeak-ng", "espeak"):
            return [e, text], None
        if e == "spd-say":
            return ["spd-say", "-w", text], None
        exe = shutil.which("pwsh") or "powershell"
        env = dict(os.environ)
        env["DG_SAY"] = text
        return [exe, "-NoProfile", "-Command", WIN_TTS], env

    def _play(self, path, gen):
        p = self.player
        if p[0] == "termux-media-player":
            self.playing = True
            try:
                subprocess.run(["termux-media-player", "play", path], capture_output=True, timeout=10)
                time.sleep(0.8)
                t0 = time.time()
                while gen == self.gen and time.time() - t0 < 90:
                    r = subprocess.run(["termux-media-player", "info"], capture_output=True, text=True, timeout=5)
                    if "playing" not in (r.stdout or "").lower():
                        break
                    time.sleep(0.4)
            finally:
                self.playing = False
            return
        if p[0] == "windows":
            env = dict(os.environ)
            env["DG_MP3"] = path
            self._run([shutil.which("pwsh") or "powershell", "-NoProfile", "-Command", WIN_PLAY], env)
        else:
            self._run(p + [path])

    def _synth_worker(self):
        while True:
            item = self.q.get()
            if item is None:
                return
            gen, text = item
            if gen != self.gen or not self.on:
                continue
            path = self._synth(text) if self.player else None
            if gen != self.gen:
                self._rm(path)
                continue
            self.pq.put((gen, path, text))

    def _play_worker(self):
        while True:
            item = self.pq.get()
            if item is None:
                return
            gen, path, text = item
            try:
                if gen == self.gen and self.on:
                    if path:
                        self._play(path, gen)
                    elif self.local:
                        cmd, env = self._local_cmd(text[:600])
                        self._run(cmd, env)
            except Exception:
                pass
            finally:
                self._rm(path)

    # ---- public api
    def set(self, on):
        if on and not self.engine:
            return False
        self.on = bool(on)
        if self.on:
            if not any(t.is_alive() for t in self.ths):
                self.ths = [threading.Thread(target=self._synth_worker, daemon=True),
                            threading.Thread(target=self._play_worker, daemon=True)]
                for t in self.ths:
                    t.start()
        else:
            self.stop()
        return True

    def stop(self):
        self.gen += 1
        for qq in (self.q, self.pq):
            try:
                while True:
                    it = qq.get_nowait()
                    if qq is self.pq and it:
                        self._rm(it[1])
            except queue.Empty:
                pass
        self.buf = ""
        self.incode = False
        with self.lock:
            p = self.proc
        if p is not None and p.poll() is None:
            kill_tree(p)
        if self.playing:
            try:
                subprocess.run(["termux-media-player", "stop"], capture_output=True, timeout=3)
            except Exception:
                pass

    def say(self, text):
        t = clean_for_speech(text)
        if t and self.on:
            for piece in split_pieces(t):
                self.q.put((self.gen, piece))

    def feed(self, t):
        """called with streamed reply text: speaks sentence by sentence while the model is still writing"""
        if not self.on:
            return
        for i, seg in enumerate(t.split("```")):
            if i > 0:
                self.incode = not self.incode
            if not self.incode:
                self.buf += seg
        m = re.match(r"(.*[.!?۔؟\n])(\s|$)", self.buf, re.S)
        if m and len(m.group(1)) >= 28:
            self.say(m.group(1))
            self.buf = self.buf[m.end(1):]

    def end(self):
        if self.on and self.buf.strip():
            self.say(self.buf)
        self.buf = ""
        self.incode = False

    def listen(self):
        try:
            if shutil.which("termux-speech-to-text"):
                r = subprocess.run(["termux-speech-to-text"], capture_output=True, text=True, timeout=45,
                                   errors="replace", stdin=subprocess.DEVNULL)
                return (r.stdout or "").strip()
            if IS_WIN:
                exe = shutil.which("pwsh") or "powershell"
                r = subprocess.run([exe, "-NoProfile", "-Command", WIN_STT], capture_output=True, text=True,
                                   timeout=30, errors="replace", stdin=subprocess.DEVNULL)
                return (r.stdout or "").strip()
        except Exception:
            return ""
        return ""


VOICE = Voice()


def voice_rules():
    if not VOICE.on:
        return ""
    return ("\n\nVOICE MODE IS ON: your written reply is read aloud to the user. Answer first, in 1-3 short natural spoken "
            "sentences. No markdown, bullets, tables, emojis or code in the reply text (code goes into files via tools; just "
            "say where). Say numbers and paths in a speakable way. When a task is finished give a one-line spoken summary. "
            "LANGUAGE: if the user writes Urdu or Roman Urdu, write the reply in proper Urdu script (اردو) so the "
            "voice sounds natural; if the user writes English, reply in English. Never mix scripts inside one sentence.")


def voice_install_tip():
    if PROFILE.get("termux"):
        return "Termux: `pkg install mpv` (ya termux-api) chalao, phir /v install"
    if PROFILE.get("kind") == "linux":
        return "Linux: `sudo apt install mpv espeak-ng`, phir /v install"
    return "is device par koi speech engine nahi mila"


def voice_install_neural(cfg):
    if not VOICE.player:
        out(red("  ✗ ") + txt("pehle ek audio player chahiye. ") + dim(voice_install_tip()))
        return
    SPIN.start("edge-tts install ho raha hai (free neural awaaz)")
    ok, msg = False, ""
    try:
        for extra in ([], ["--break-system-packages"]):
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "edge-tts"] + extra,
                               capture_output=True, text=True, timeout=300, errors="replace")
            if r.returncode == 0:
                ok = True
                break
            msg = (r.stderr or r.stdout or "")[-160:]
    except Exception as e:
        msg = str(e)
    finally:
        SPIN.stop()
    importlib.invalidate_caches()
    VOICE.edge = ok and importlib.util.find_spec("edge_tts") is not None
    VOICE.refresh()
    if VOICE.edge:
        out(red("  ✓ ") + txt("neural awaaz ready: ") + dim("%s · /v test se suno, /v male|female se badlo" % VOICE.engine))
    else:
        out(red("  ✗ ") + txt("edge-tts install nahi hua; google web voice use hogi. ") + dim(msg.replace("\n", " ")))


def run_install(cmd, label, timeout=900):
    SPIN.start(label)
    ok, tail = False, ""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace",
                           stdin=subprocess.DEVNULL)
        ok = r.returncode == 0
        tail = (r.stderr or r.stdout or "")[-140:].replace("\n", " ")
    except (Exception, KeyboardInterrupt) as e:
        tail = "skip kiya" if isinstance(e, KeyboardInterrupt) else str(e)[:140]
    finally:
        SPIN.stop()
    out("  " + (red("✓ ") if ok else red("✗ ")) + txt(label) + ("" if ok else dim("  " + tail)))
    return ok


def termux_api_app_ok():
    try:
        r = subprocess.run(["termux-battery-status"], capture_output=True, text=True, timeout=8,
                           stdin=subprocess.DEVNULL)
        return r.returncode == 0 and "{" in (r.stdout or "")
    except Exception:
        return False


def priv_prefix():
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return []
    if shutil.which("sudo"):
        try:
            if subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=5).returncode == 0:
                return ["sudo", "-n"]
        except Exception:
            pass
    return None


def setup_system_packages():
    """installs the speaker/mic tools the voice mode needs. returns a list of things the user must still do by hand."""
    notes = []
    if PROFILE.get("termux") or os.environ.get("TERMUX_VERSION"):
        if not (shutil.which("termux-media-player") and shutil.which("termux-microphone-record")):
            run_install(["pkg", "install", "-y", "termux-api"], "termux-api install ho raha hai")
        if shutil.which("termux-battery-status") and not termux_api_app_ok():
            notes.append("Termux:API app phone mein nahi mili (ye Android app hai, command se install nahi ho sakti). "
                         "Maine F-Droid ka page khol diya hai: install karo, phir /setup likho.")
            if shutil.which("termux-open-url"):
                try:
                    subprocess.Popen(["termux-open-url", "https://f-droid.org/packages/com.termux.api/"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    pass
        return notes
    if IS_WIN:
        return notes          # player + speech recognition are built into Windows
    need_player, need_rec = not find_player(), not find_recorder()
    if not (need_player or need_rec):
        return notes
    if shutil.which("brew"):
        pk = (["mpv"] if need_player else []) + (["sox"] if need_rec else [])
        if not run_install(["brew", "install"] + pk, "installing: " + " ".join(pk)):
            notes.append("manually chalao: brew install " + " ".join(pk))
        return notes
    table = {"apt-get": ["apt-get", "install", "-y"], "dnf": ["dnf", "install", "-y"],
             "pacman": ["pacman", "-S", "--noconfirm"], "apk": ["apk", "add"]}
    mgr = next((m for m in table if shutil.which(m)), None)
    pk = (["mpv"] if need_player else []) + (["alsa-utils"] if need_rec else [])
    if mgr == "apk":
        pk = [("alsa-utils" if p == "alsa-utils" else p) for p in pk]
    if not mgr:
        notes.append("package manager nahi mila; mpv aur arecord/sox khud install karo")
        return notes
    pre = priv_prefix()
    if pre is None:
        notes.append("admin password chahiye, ye ek line chalao: sudo %s %s" % (" ".join(table[mgr]), " ".join(pk)))
        return notes
    if not run_install(pre + table[mgr] + pk, "installing: " + " ".join(pk)):
        notes.append("auto-install fail hui. manually: sudo %s %s" % (" ".join(table[mgr]), " ".join(pk)))
    return notes


def auto_setup(cfg, force=False):
    panel("AUTO SETUP", [txt("voice ke liye zaroori cheezein khud install ho rahi hain"),
                         dim("slow internet par der lag sakti hai  ·  Ctrl+C = skip, voice phir bhi chalegi")])
    try:
        notes = setup_system_packages()
    except KeyboardInterrupt:
        SPIN.stop()
        notes = ["setup skip kiya (/setup se dobara)"]
    VOICE.player = find_player()
    VOICE.recorder = find_recorder()
    VOICE.refresh()
    VOICE.refresh()
    cfg["setup_tried"] = True
    save_cfg(cfg)
    ok_ = lambda v: red("✓ ") if v else dim("✗ ")
    rows = [ok_(VOICE.player) + txt("speaker (audio player)"),
            ok_(VOICE.recorder or shutil.which("termux-speech-to-text") or IS_WIN) + txt("microphone"),
            ok_(VOICE.edge) + txt("natural neural awaaz") + (dim("  (nahi to google web voice chalegi)") if not VOICE.edge else "")]
    rows += [red("! ") + txt(n) for n in notes]
    panel("SETUP RESULT", rows)
    return not notes


def voice_cmd(cfg, arg=""):
    a = (arg or "").strip().lower()
    if a in ("install", "setup"):
        auto_setup(cfg, force=True)
        return
    if a in ("male", "female", "m", "f"):
        VOICE.gender = "m" if a.startswith("m") else "f"
        cfg["voice_gender"] = VOICE.gender
        save_cfg(cfg)
        a = "test"
    if a == "test":
        if not VOICE.engine:
            panel("VOICE", [red("✗ ") + txt("is device par awaaz engine nahi mila"), dim(voice_install_tip())])
            return
        SPIN.start("neural awaaz check ho rahi hai")
        try:
            edge_ws_tts("Hello", VOICES["en"][VOICE.gender])
            res = "ok"
        except (Exception, KeyboardInterrupt) as e:
            res = "fail: %s %s" % (type(e).__name__, str(e)[:100])
        finally:
            SPIN.stop()
        VOICE.edge = res == "ok"
        VOICE.edge_fails = 0
        VOICE.refresh()
        out(dim("  neural awaaz: " + res + ("" if VOICE.edge else "  (google web voice use hogi)")))
        VOICE.set(True)
        VOICE.say("Hello! This is how I sound right now.")
        VOICE.say("السلام علیکم، یہ میری آواز ہے۔")
        out(dim("  test bol raha hoon... (%s · %s)" % (VOICE.engine, "female" if VOICE.gender == "f" else "male")))
        return
    if a == "status":
        want = VOICE.on
    elif a in ("off", "0", "no", "stop", "band"):
        want = False
    elif a in ("on", "1", "yes", "start", "chalu"):
        want = True
    else:
        want = not VOICE.on
    if want and a != "status" and not cfg.get("setup_tried") and not (VOICE.player and VOICE.edge and VOICE.recorder):
        auto_setup(cfg)
    if want and not VOICE.engine:
        panel("VOICE", [red("✗ ") + txt("is device par awaaz (speech) engine nahi mila"), dim(voice_install_tip())])
        return
    if a != "status":
        VOICE.set(want)
        cfg["voice"] = want
        save_cfg(cfg)
    if want:
        if a != "status":
            VOICE.say("Voice mode on.")
        rows = [bred("◉ VOICE ON") + dim("   awaaz: %s · %s" % (VOICE.engine, "female" if VOICE.gender == "f" else "male")),
                dim("jawab ab bol kar sunaye jayenge (sentence by sentence)")]
        if VOICE.engine == "edge neural":
            rows.append(dim("natural neural awaaz (free). /v male|female · /v test"))
        elif VOICE.engine == "google web voice":
            rows.append(dim("aur natural awaaz ke liye: /setup"))
        else:
            rows.append(dim("ye device ki robotic awaaz hai. natural ke liye: ") + txt(voice_install_tip()))
        rows.append(dim("bolna: khali Enter = record shuru, bolo, phir Enter = bhejo") if VOICE.can_listen()
                    else dim("mic input is device par nahi: type karo, jawab awaaz mein aayega"))
        rows.append(dim("band: 'v' likho  ·  /v off"))
    else:
        rows = [dim("○ VOICE OFF"), dim("dobara chalu: 'v' likho ya /v")]
    panel("VOICE", rows)


def do_listen():
    VOICE.stop()
    heard = ""
    if VOICE.recorder and VOICE.cfg is not None:
        mime = "audio/aac" if VOICE.recorder == "termux" else "audio/wav"
        path = record_until_enter(VOICE.recorder)
        if not path:
            out(red("  ✗ ") + txt("mic se awaaz record nahi hui. ") + dim(mic_tip()))
            return ""
        SPIN.start("awaaz samajh raha hoon")
        try:
            heard = gemini_transcribe(path, mime).strip()
        except ApiError as e:
            SPIN.stop()
            out(red("  ✗ awaaz samajh nahi aayi: ") + dim(str(e)[:140]))
        finally:
            SPIN.stop()
            try:
                os.remove(path)
            except OSError:
                pass
    elif VOICE.can_listen():
        SPIN.start("sun raha hoon... ab bolo")
        try:
            heard = VOICE.listen()
        finally:
            SPIN.stop()
    else:
        out(red("  ✗ ") + txt("is device par mic input available nahi. ") + dim(mic_tip()))
        return ""
    if heard:
        out("  " + red("🎙 ") + dim("suna: ") + txt(heard))
    else:
        out(dim("  kuch sunai nahi diya, dobara try karo (Enter, bolo, Enter)"))
    return heard or ""


# ======================================================================
# parallel read-only tools + session stats
# ======================================================================
READONLY = {"view", "grep", "find_files", "fetch_url", "recall", "search_history", "where", "tree", "self_view", "self_status"}
STARTED = time.time()


def run_parallel(calls):
    out("")
    out("  " + crim("╭─ ") + tag("PARALLEL") + " " + dim("%d read-only tools at once" % len(calls)))

    def one(c):
        t = time.time()
        try:
            r = TOOLS[c.get("name", "")](**(c.get("args", {}) or {}))
        except Exception as e:
            r = "ERROR: %s: %s" % (type(e).__name__, e)
        return r, time.time() - t

    SPIN.start("running %d tools in parallel" % len(calls))
    try:
        with ThreadPoolExecutor(min(6, len(calls))) as ex:
            rs = [f.result() for f in [ex.submit(one, c) for c in calls]]
    finally:
        SPIN.stop()
    results = []
    for c, (r, dt) in zip(calls, rs):
        name, args = c.get("name", ""), c.get("args", {}) or {}
        bad = r.startswith(("ERROR", "BLOCKED", "TIMEOUT"))
        out("  " + crim("│ ") + (red("✗ ") if bad else red("✓ ")) + txt(name) + " " +
            dim(short_text(name, args).replace("\n", " ")[: max(10, W() - 26)] + "  %.1fs" % dt))
        fr = {"name": name, "response": {"result": r}}
        if "id" in c:
            fr["id"] = c["id"]
        results.append({"functionResponse": fr})
    out("  " + crim("╰─ ") + red("✓ done"))
    return results


def stats_panel(state, sess, cfg):
    el = time.time() - STARTED
    panel("STATS", [
        dim("session    ") + txt("%s · %d msgs" % (sess.id[-9:], n_msgs(sess.history))),
        dim("api calls  ") + txt(str(state.get("calls", 0))) + dim("  · model time %.1fs of %.0fs" % (state.get("busy", 0.0), el)),
        dim("tokens     ") + txt("in %s · out %s" % (state.get("tin", 0), state.get("tout", 0))),
        dim("speed      ") + txt("FAST" if cfg.get("fast", True) else "DEEP") + dim("   (/speed fast|deep)"),
        dim("voice      ") + (bred("ON") if VOICE.on else txt("off")),
    ])


# ======================================================================
# agent loop (tool "cards")
# ======================================================================
def card_lines(name, args):
    cut = W() - 10
    if name == "bash":
        lines = (str(args.get("command", "")).splitlines() or [""])
        sym = "PS> " if IS_WIN else "$ "
        res = [red(sym) + txt(l[:cut]) for l in lines[:8]]
        if len(lines) > 8:
            res.append(dim("… +%d more lines" % (len(lines) - 8)))
        return res
    if name == "create_file":
        return [txt(str(args.get("path", ""))[:cut]), dim("%d chars" % len(str(args.get("content", ""))))]
    if name == "self_apply":
        a_, r_, d_ = self_diff(400)
        rows = [txt("candidate -> live program: +%d / -%d lines" % (a_, r_))]
        rows += [dim(l[:cut]) for l in d_ if l[:1] in "+-" and l[:3] not in ("+++", "---")][:10]
        return rows
    if name == "termux":
        return [txt(("%s %s" % (args.get("action", ""), args.get("text", ""))).strip()[:cut])]
    if name in ("str_replace", "view"):
        return [txt(str(args.get("path", ""))[:cut])]
    if name == "fetch_url":
        return [txt(str(args.get("url", ""))[:cut])]
    if name == "plan":
        return [dim("%d step(s)" % len(args.get("steps") or [])) if args.get("steps") else dim("progress update")]
    return [txt(json.dumps(args, ensure_ascii=False)[:cut])] if args else [dim("(no arguments)")]

def short_text(name, args):
    if name == "bash":
        return str(args.get("command", ""))
    return str(args.get("path") or args.get("url") or args.get("pattern") or args.get("query") or name)

def confirm(why, state):
    out("  " + crim("├─ ") + red("⚠ ") + txt(why or "needs your OK"))
    ans = input(P("  ├─ allow? [y]es / [N]o / [a]lways(auto mode) ▸ ")).strip().lower()
    if ans in ("a", "always"):
        state["mode"] = "auto"
        out("  " + crim("│ ") + dim("mode -> AUTO for this session (/mode smart to go back)"))
        return True
    return ans in ("y", "yes")

def ctx_text(step):
    c = "step %d/%d" % (step, MAX_STEPS)
    p = plan_ctx()
    return c + (" · " + p if p else "")

def run_turn(sess, cfg, state):
    h = sess.history
    prune_old_results(h)
    sp = system_prompt(os.getcwd(), sess) + voice_rules()   # built once per turn (faster + cache friendly)
    for step in range(1, MAX_STEPS + 1):
        payload = {
            "system_instruction": {"parts": [{"text": sp}]},
            "contents": h,
            "tools": [{"function_declarations": DECLS}],
        }
        if cfg.get("fast", True) and state["model"] not in cfg.get("nofast", []):
            tc = {"thinkingLevel": "minimal"} if "gemini-3" in state["model"] else {"thinkingBudget": 0}
            payload["generationConfig"] = {"thinkingConfig": tc}
        flow = Flow("  " + crim("┃") + " ", W() - 6)
        ui = {"on": False}

        def on_text(t):
            if not ui["on"]:
                SPIN.stop()
                ui["on"] = True
                out("")
                out("  " + bred("◆ DARK GEMINI"), clear=False)
                out(flow.prefix + (fg(TXT) if COLOR else ""), end="", clear=False)
            flow.feed(t)
            VOICE.feed(t)

        t0 = time.time()
        SPIN.ctx = ctx_text(step)
        SPIN.start("contacting Gemini")
        try:
            parts, usage, finish, fb = stream_generate(cfg, state["model"], payload, on_text)
        finally:
            SPIN.stop()
            SPIN.ctx = ""
        if ui["on"]:
            flow.end()
            VOICE.end()
            out(RST if COLOR else "", clear=False)
        parts = [p for p in parts if not (p.get("text") == "" and "thoughtSignature" not in p)]
        if usage.get("promptTokenCount"):
            sess.last_prompt = usage.get("promptTokenCount")
        state["tin"] = state.get("tin", 0) + (usage.get("promptTokenCount") or 0)
        state["tout"] = state.get("tout", 0) + (usage.get("candidatesTokenCount") or 0)
        state["calls"] = state.get("calls", 0) + 1
        state["busy"] = state.get("busy", 0.0) + (time.time() - t0)
        if not parts:
            out(red("  [empty response] ") + dim(str(finish or fb or "")[:200]))
            return
        h.append({"role": "model", "parts": parts})
        sess.save()
        bits = ["%.1fs" % (time.time() - t0)]
        if usage.get("promptTokenCount") is not None:
            bits.append("in %s" % usage.get("promptTokenCount"))
        if usage.get("candidatesTokenCount") is not None:
            bits.append("out %s" % usage.get("candidatesTokenCount"))
        if usage.get("thoughtsTokenCount"):
            bits.append("think %s" % usage.get("thoughtsTokenCount"))
        out("  " + crim("╰─ ") + dim("⟡ " + " · ".join(bits)))
        if finish == "MAX_TOKENS":
            out(red("  [reply was cut: max tokens reached]"))
        calls = [p["functionCall"] for p in parts if "functionCall" in p]
        if not calls:
            return
        if len(calls) > 1 and all(c.get("name") in READONLY for c in calls):
            h.append({"role": "user", "parts": run_parallel(calls)})
            sess.save()
            continue
        results = []
        for c in calls:
            name, args = c.get("name", ""), c.get("args", {}) or {}
            out("")
            out("  " + crim("╭─ ") + tag(name.upper()) + " " + hrule(W() - 12 - len(name)))
            for ln in card_lines(name, args):
                out("  " + crim("│ ") + ln)
            status = None
            ran = False
            if name not in TOOLS:
                res = "ERROR: unknown tool " + name
            else:
                verdict, why = assess(name, args, state)
                if verdict == "block":
                    res = "BLOCKED: " + why + ". Do not retry this; choose a safer way."
                    status = red("✗ blocked ") + dim(why)
                elif verdict == "ask" and not confirm(why, state):
                    res = "User denied this action. Do not retry it; ask or choose another way."
                    status = red("✗ denied")
                else:
                    ran = True
            if ran:
                label = "running %s: %s" % (name, short_text(name, args).replace("\n", " ")[:40])
                t1 = time.time()
                SPIN.ctx = ctx_text(step)
                if name == "bash":
                    try:
                        to = max(1, int(args.get("timeout") or 120))
                    except Exception:
                        to = 120
                    SPIN.start(label, frac=lambda: min(1.0, (time.time() - t1) / to),
                               tail=lambda: "%ds/%ds" % (time.time() - t1, to))
                else:
                    SPIN.start(label)
                try:
                    res = TOOLS[name](**args)
                except KeyboardInterrupt:
                    SPIN.stop()
                    SPIN.ctx = ""
                    raise
                except Exception as e:
                    res = "ERROR: %s: %s" % (type(e).__name__, e)
                SPIN.stop()
                SPIN.ctx = ""
                took = "%.1fs" % (time.time() - t1)
                bad = res.startswith(("ERROR", "BLOCKED", "TIMEOUT"))
                m = re.match(r"exit_code=(-?\d+)", res)
                extra = ""
                if m:
                    extra = " · exit " + m.group(1)
                    if m.group(1) != "0":
                        bad = True
                if name not in ("bash", "plan"):
                    for ln in clip(res)[:500].splitlines()[:5]:
                        out("  " + crim("│ ") + dim(ln[: W() - 8]))
                if bad:
                    first = res.splitlines()[0] if res else ""
                    log_error(name, "%s %s -> %s" % (name, short_text(name, args)[:120].replace("\n", " "), res[:200]))
                    status = red("✗ failed ") + dim("%s%s %s" % (took, extra, first[:100] if not m else ""))
                else:
                    status = red("✓ done ") + dim("%s%s" % (took, extra))
            out("  " + crim("╰─ ") + (status or ""))
            fr = {"name": name, "response": {"result": res}}
            if "id" in c:
                fr["id"] = c["id"]
            results.append({"functionResponse": fr})
        h.append({"role": "user", "parts": results})
        sess.save()
    out(red("\n[step limit reached - likhdo 'continue' to go on]"))

# ======================================================================
# boot sequence: every step is a REAL scan
# ======================================================================
def short_path(p):
    home = os.path.expanduser("~")
    if p.startswith(home):
        p = "~" + p[len(home):]
    return p

def verify_key_cached(cfg):
    k = active_key(cfg)
    if not k:
        return False, "no key"
    stamp = cfg.setdefault("verified", {})
    if time.time() - stamp.get(k[-8:], 0) < 43200:   # verified in the last 12h: skip the network round-trip
        return True, "valid (%s) · cached" % mask(k)
    ok, msg = check_key(k)
    if ok is True:
        stamp[k[-8:]] = time.time()
        save_cfg(cfg)
        return True, "valid (%s)" % mask(k)
    if ok is None:
        return None, "offline? could not reach Google"
    return False, "rejected by Google"


def boot(cfg, a):
    global PROFILE, WS
    if not active_key(cfg):
        first_run(cfg)
    cwd = os.getcwd()
    ex = ThreadPoolExecutor(4)          # hardware, network, workspace and key check all run at the same time
    f_hw = ex.submit(machine_profile)
    f_ws = ex.submit(scan_workspace, cwd)
    f_net = ex.submit(net_connections)
    f_key = ex.submit(verify_key_cached, cfg)

    def s_term():
        c = shutil.get_terminal_size((80, 24))
        return True, "%dx%d · %s" % (c.columns, c.lines, "256-color" if COLOR else "plain text")

    def s_cfg():
        return True, "%d key(s) · model %s · %s" % (len(cfg["keys"]), cfg.get("model", DEFAULT_MODEL),
                                                 "fast" if cfg.get("fast", True) else "deep")

    def s_hw():
        global PROFILE
        PROFILE = f_hw.result()
        p = PROFILE
        ram = human(p["ram_total"]) if p["ram_total"] else "? RAM"
        return True, "%s · %d cores · %s" % (("Termux/Android" if p["termux"] else p["kind"]), p["cores"], ram)

    def s_net():
        rows, src_, note = f_net.result()
        est = len([r for r in rows if r["state"].upper().startswith("ESTAB")])
        return True, "%s · %s" % (PROFILE.get("ip") or "no IP", ("%d connections" % est) if rows else "connections n/a")

    def s_ws():
        global WS
        WS = f_ws.result()
        WS["_cwd"] = cwd
        return True, "%d files · %d folders%s" % (WS["files"], WS["dirs"], " · git" if WS["git"] else "")

    def s_mem():
        n = len(mem_relevant(cwd))
        sn = len([f for f in os.listdir(SESS_DIR) if f.endswith(".json")]) if os.path.isdir(SESS_DIR) else 0
        return True, "%d memories · %d saved sessions" % (n, sn)

    def s_tools():
        ok = bool(shutil.which("bash") or shutil.which("sh") or shutil.which("pwsh") or shutil.which("powershell"))
        return ok, "%s · %d tools · pkg: %s" % (PROFILE.get("shell") or "no shell", len(PROFILE.get("tools", [])),
                                               ",".join(PROFILE.get("pkg", [])[:3]) or "none")

    def s_voice():
        if not VOICE.engine:
            return None, "no speech engine (optional)"
        return True, "%s · %s" % (VOICE.engine, "mic + speaker" if VOICE.can_listen() else "speaker only")

    def s_key():
        return f_key.result()

    steps = [("terminal", s_term), ("config", s_cfg), ("hardware", s_hw), ("network", s_net), ("workspace", s_ws),
             ("memory", s_mem), ("shell & tools", s_tools), ("voice", s_voice), ("API key", s_key)]
    st = {"t": 0.0, "d": 0.0}

    def prov():
        st["d"] += (st["t"] - st["d"]) * 0.3
        return st["d"]

    t_all = time.time()
    for i, (name, fn) in enumerate(steps):
        SPIN.start("scanning " + name, frac=prov)
        t = time.time()
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        dt = time.time() - t
        st["t"] = (i + 1) / float(len(steps))
        t_w = time.time()
        while SPIN.run and st["d"] < st["t"] - 0.01 and time.time() - t_w < 0.15:
            time.sleep(0.02)
        SPIN.stop()
        if ok is False and name == "API key" and active_key(cfg):
            out("  " + red("✗ ") + txt("%-14s" % name) + red(detail))
            first_run(cfg, replace=True)
        else:
            mark = red("✓") if ok else (dim("!") if ok is None else red("✗"))
            out("  %s %s %s %s" % (mark, txt("%-14s" % name), dim(detail), dim("%dms" % (dt * 1000))))
    ex.shutdown(wait=False)
    out("  " + bar(1.0, max(8, min(30, W() // 3))) + " " + bred("100%") + dim("  ready in %.1fs" % (time.time() - t_all)))
    out("")


# ======================================================================
# main
# ======================================================================
HELP = [
    ("/help", "ye list"),
    ("/v", "VOICE on/off (bas 'v') · /v test|male|female|install"),
    ("/mic", "ek baar mic se bolo (Enter, bolo, Enter)"),
    ("/setup", "voice ke liye sab kuch auto install/repair"),
    ("/speed [m]", "fast = jaldi jawab | deep = zyada sochna"),
    ("/stats", "tokens, api calls, time"),
    ("/sys", "is machine ki poori scan: OS, CPU, RAM, disk, tools"),
    ("/net", "network: IP, active connections, agent ke requests"),
    ("/scan", "working folder dobara scan karo"),
    ("/memory", "long-term memory dekho"),
    ("/remember TEXT", "kuch hamesha ke liye yaad rakhwao"),
    ("/forget N", "memory #N mita do"),
    ("/search WORDS", "purani saari sessions mein dhoondo"),
    ("/summary", "is session ki compacted summary"),
    ("/compact", "abhi memory compact karo"),
    ("/undo", "agent ka last file change wapas"),
    ("/mode [m]", "smart (default) | ask | auto"),
    ("/new  /clear", "nayi session (purani saved rehti hai)"),
    ("/history", "saved sessions ki list"),
    ("/resume [N]", "session N wapas kholo"),
    ("/rename TITLE", "session ka naam"),
    ("/delete N", "session delete"),
    ("/key", "API keys: add / replace / use / remove"),
    ("/model [ID]", "model dekho ya badlo"),
    ("/models", "models jo teri key use kar sakti hai"),
    ("/cd PATH", "folder badlo (workspace rescan hota hai)"),
    ("/where [PATH]", "main kahan hoon: folder, git, project, storage"),
    ("/tree [PATH]", "folder ka tree"),
    ("/diagnose", "health check + har masle ka fix"),
    ("/self", "apne source ka status (candidate, backups, diff)"),
    ("/selftest", "apni live file ke tests chalao"),
    ("/rollback [N]", "purane version par wapas (list ya N)"),
    ("/cls", "screen saaf + banner"),
    ("/exit", "bahar niklo"),
]

MODE_TXT = {"smart": "SMART (safe kaam bina poochay, risky pe poochta hai)",
            "ask": "ASK-ALL (har command/file write se pehle poochta hai)",
            "auto": "AUTO (kuch nahi poochta; catastrophic phir bhi blocked)"}

def info(cfg, sess, state, resumed=False):
    p = PROFILE
    k = active_key(cfg)
    rows = []
    if p:
        rows.append(dim("device    ") + txt("%s · %s" % (p["device"], p["os"][:34])))
        rows.append(dim("cpu/ram   ") + txt("%d cores %s · %s" % (p["cores"], p["arch"], ("%s free / %s" % (human(p["ram_free"]), human(p["ram_total"]))) if p["ram_total"] else "ram ?")))
        rows.append(dim("storage   ") + txt("%s free of %s" % (human(p["disk_free"]), human(p["disk_total"]))) + (dim("  · battery " + p["battery"]) if p["battery"] else ""))
        rows.append(dim("network   ") + txt(p["ip"] or "offline") + dim("  · shell %s" % p["shell"]))
    rows.append(dim("folder    ") + txt(short_path(os.getcwd())) + (dim("  · %d files" % WS["files"]) if WS else ""))
    rows.append(dim("model     ") + txt(state["model"]) + dim("  · key ") + txt(mask(k) if k else "-") + dim(" (%d saved)" % len(cfg["keys"])))
    rows.append(dim("memory    ") + txt("%d facts" % len(mem_relevant(os.getcwd()))) + dim(" · session %s" % sess.id[-9:]) +
                (dim("  (resumed, %d msgs%s)" % (n_msgs(sess.history), ", summarized" if sess.summary else "")) if resumed else ""))
    rows.append(dim("mode      ") + (red(state["mode"].upper()) + dim(" " + MODE_TXT[state["mode"]].split("(")[1].rstrip(")") if state["mode"] != "smart" else "") if state["mode"] != "smart" else txt("SMART") + dim(" (risky pe hi poochta hai)")))
    rows.append(dim("voice     ") + ((bred("◉ ON") + dim("  engine %s%s" % (VOICE.engine, " · khali Enter = mic" if VOICE.can_listen() else "")))
                                   if VOICE.on else dim("○ off  ·  'v' likh kar chalu karo")))
    panel("SYSTEM", rows)
    out("  " + dim("task likho  ·  v = voice on/off  ·  /help  ·  Ctrl+C = rokna"))
    out("")

def new_session(state):
    PLAN["steps"], PLAN["done"] = [], 0
    return Session(state["model"], os.getcwd())

def prompt_line(state):
    bits = [dim(short_path(os.getcwd())), dim(state["model"])]
    if state["mode"] != "smart":
        bits.append(red(state["mode"].upper()))
    bits.append(bred("◉ VOICE") if VOICE.on else dim("○ voice(v)"))
    out("  " + red("╭─ ") + bred("you") + "  " + "  ".join(bits))
    return P("  ╰─▸ ")

def rescan(quiet=False):
    global WS
    SPIN.start("scanning folder")
    WS = scan_workspace(os.getcwd())
    WS["_cwd"] = os.getcwd()
    SPIN.stop()
    if not quiet:
        panel("WORKSPACE", [txt(l) for l in workspace_text(os.getcwd(), WS).splitlines()])

def main():
    global PROFILE
    setup_terminal()
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--model")
    ap.add_argument("--auto", action="store_true", help="never ask for confirmation (catastrophic stays blocked)")
    ap.add_argument("--ask-all", action="store_true", help="ask before every command and file write")
    ap.add_argument("--dir", default=os.getcwd(), help="working directory")
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--voice", action="store_true", help="start with voice mode ON")
    ap.add_argument("--deep", action="store_true", help="let the model think longer (slower)")
    ap.add_argument("--no-anim", action="store_true", help="skip banner animation")
    ap.add_argument("--key", help="add + activate an API key")
    ap.add_argument("--resume", "-r", nargs="?", const="last", help="resume last session or session N")
    a = ap.parse_args()

    cfg = load_cfg()
    banner()
    if a.key:
        add_key(cfg, a.key)

    if a.list_models:
        if not active_key(cfg):
            first_run(cfg)
        try:
            SPIN.start("asking Google for model list")
            ms = list_models(cfg)
            SPIN.stop()
            panel("MODELS", [txt(m) for m in ms])
        except ApiError as e:
            SPIN.stop()
            out(red("  [error %s] %s" % (e.code, e)))
        return

    try:
        os.chdir(a.dir)
    except Exception as e:
        out(red("  dir error: %s" % e))

    boot(cfg, a)

    mode = "auto" if a.auto else "ask" if a.ask_all else "smart"
    state = {"mode": mode, "model": a.model or cfg.get("model") or DEFAULT_MODEL}
    if a.deep:
        cfg["fast"] = False
    VOICE.gender = cfg.get("voice_gender", "f")
    VOICE.cfg, VOICE.state = cfg, state
    if a.voice or cfg.get("voice"):
        if VOICE.engine:
            VOICE.set(True)
        elif a.voice:
            out(red("  ✗ voice: is device par speech engine nahi mila. ") + dim(voice_install_tip()))
    sess = new_session(state)
    resumed = False
    if a.resume:
        rows = list_sessions()
        d = rows[0] if (a.resume == "last" and rows) else pick(rows, a.resume)
        if d:
            sess = Session.from_dict(d)
            resumed = True
            if os.path.isdir(sess.cwd):
                os.chdir(sess.cwd)
        else:
            out(red("  resume ke liye session nahi mila, nayi shuru kar raha hoon."))

    info(cfg, sess, state, resumed)
    if resumed:
        recap(sess.history)
        out("")

    while True:
        try:
            msg = input(prompt_line(state)).strip()
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        VOICE.stop()   # new input always cuts off any speech still playing
        if not msg and VOICE.on:
            msg = do_listen().strip()
        if msg.lower() == "/mic":
            msg = do_listen().strip()
        if not msg:
            continue
        _w = msg.lower().split()
        if _w and _w[0] in ("v", "voice") and (len(_w) == 1 or (len(_w) == 2 and _w[1] in (
                "on", "off", "test", "male", "female", "install", "setup", "status"))):
            msg = "/voice " + " ".join(_w[1:])
        if msg.startswith("/"):
            cmd, _, rest = msg.partition(" ")
            cmd, rest = cmd.lower(), rest.strip()
            if cmd in ("/exit", "/quit", "/q"):
                break
            elif cmd == "/help":
                panel("COMMANDS", [red("%-15s" % c) + dim(d) for c, d in HELP])
            elif cmd in ("/v", "/voice"):
                voice_cmd(cfg, rest)
            elif cmd == "/setup":
                auto_setup(cfg, force=True)
            elif cmd == "/speed":
                if rest in ("fast", "deep"):
                    cfg["fast"] = (rest == "fast")
                    save_cfg(cfg)
                out("  speed: " + (txt("FAST (jaldi jawab)") if cfg.get("fast", True) else txt("DEEP (zyada sochna, thora slow)")) + dim("   (/speed fast|deep)"))
            elif cmd == "/stats":
                stats_panel(state, sess, cfg)
            elif cmd == "/cls":
                banner()
            elif cmd == "/sys":
                SPIN.start("scanning this machine")
                PROFILE = machine_profile()
                SPIN.stop()
                panel("THIS MACHINE", [txt(l) for l in profile_text(PROFILE).splitlines()])
            elif cmd == "/net":
                SPIN.start("reading network connections")
                rows_, src_, note_ = net_connections()
                SPIN.stop()
                panel("NETWORK", [txt(l) for l in net_text(rows_, src_, note_).splitlines()])
            elif cmd == "/scan":
                rescan()
            elif cmd == "/memory":
                panel("LONG-TERM MEMORY", [txt(l) for l in mem_text(os.getcwd()).splitlines()] + [dim("/remember TEXT · /forget N")])
            elif cmd == "/remember":
                out("  " + red("✓ ") + txt(t_remember(rest, "global")) if rest else dim("  usage: /remember KUCH YAAD RAKHNE WALI BAAT"))
            elif cmd == "/forget":
                out("  " + txt(t_forget(rest)) if rest.isdigit() else dim("  usage: /forget N"))
            elif cmd == "/search":
                panel("SEARCH RESULTS", [txt(l[: W() - 8]) for l in t_search_history(rest).splitlines()] if rest else [dim("usage: /search WORDS")])
            elif cmd == "/summary":
                panel("SESSION SUMMARY", [txt(l) for l in (sess.summary or "(abhi koi compaction nahi hui; /compact se banao)").splitlines()])
            elif cmd == "/compact":
                if not compact(sess, cfg, state):
                    out(dim("  compact ke liye kam az kam 3 user messages chahiye"))
            elif cmd == "/undo":
                out("  " + red("↺ ") + txt(undo_last()))
            elif cmd == "/mode":
                if rest in ("smart", "ask", "auto"):
                    state["mode"] = rest
                    out(red("  ✓ ") + "mode: " + txt(MODE_TXT[rest]))
                else:
                    out("  mode: " + txt(MODE_TXT[state["mode"]]) + dim("   (/mode smart|ask|auto)"))
            elif cmd == "/auto":
                state["mode"] = "smart" if state["mode"] == "auto" else "auto"
                out("  mode: " + txt(MODE_TXT[state["mode"]]))
            elif cmd in ("/new", "/clear"):
                sess = new_session(state)
                out(red("  ✓ ") + "nayi session. (purani /history mein hai, memory wahi rehti hai)")
            elif cmd == "/history":
                show_history(list_sessions(), sess.id)
            elif cmd == "/resume":
                rows = list_sessions()
                d = pick(rows, rest) if rest else (rows[0] if rows else None)
                if d:
                    sess = Session.from_dict(d)
                    if os.path.isdir(sess.cwd):
                        os.chdir(sess.cwd)
                    out(red("  ↺ resumed: ") + txt(sess.title or sess.id))
                    recap(sess.history)
                else:
                    out(red("  ✗ session nahi mila. /history dekho."))
            elif cmd == "/rename":
                if rest and sess.history:
                    sess.title = rest[:80]
                    sess.save()
                    out(red("  ✓ ") + "renamed")
                else:
                    out(dim("  usage: /rename NAYA NAAM (pehle ek message bhejo)"))
            elif cmd == "/delete":
                rows = list_sessions()
                d = pick(rows, rest) if rest else None
                if d:
                    try:
                        os.remove(os.path.join(SESS_DIR, d["id"] + ".json"))
                        out(red("  ✓ ") + "deleted: " + txt(d.get("title") or d["id"]))
                        if d["id"] == sess.id:
                            sess = new_session(state)
                    except Exception as e:
                        out(red("  ✗ %s" % e))
                else:
                    out(dim("  usage: /delete N  (N /history se)"))
            elif cmd == "/key":
                key_cmd(cfg, rest.split())
            elif cmd == "/model":
                if rest:
                    state["model"] = rest
                    cfg["model"] = rest
                    save_cfg(cfg)
                    out(red("  ✓ ") + "model: " + txt(rest))
                else:
                    out("  model: " + txt(state["model"]))
            elif cmd == "/models":
                try:
                    SPIN.start("asking Google for model list")
                    ms = list_models(cfg)
                    SPIN.stop()
                    panel("MODELS", [txt(m) for m in ms])
                except ApiError as e:
                    SPIN.stop()
                    out(red("  [error %s] %s" % (e.code, e)))
            elif cmd == "/cd":
                try:
                    os.chdir(os.path.expanduser(rest or "~"))
                    sess.cwd = os.getcwd()
                    out(red("  ✓ ") + os.getcwd())
                    rescan(quiet=True)
                except Exception as e:
                    out(red("  ✗ %s" % e))
            elif cmd == "/where":
                panel("WHERE AM I", [txt(l[: W() - 8]) for l in t_where(rest).splitlines()])
            elif cmd == "/tree":
                panel("TREE", [txt(l[: W() - 8]) for l in t_tree(rest or ".", 2).splitlines()])
            elif cmd == "/diagnose":
                SPIN.start("running diagnostics")
                rep_ = t_diagnose()
                SPIN.stop()
                panel("DIAGNOSE", [(red(l[: W() - 8]) if l.startswith("FIX") else txt(l[: W() - 8])) for l in rep_.splitlines()[1:]])
            elif cmd == "/self":
                panel("SELF", [txt(l[: W() - 8]) for l in t_self_status(diff=True).splitlines()])
            elif cmd == "/selftest":
                SPIN.start("testing the live agent file")
                ok_, rep_ = run_self_test(SELF_PATH)
                SPIN.stop()
                panel("SELF TEST " + ("PASSED" if ok_ else "FAILED"), [(txt if l.startswith("PASS") else red)(l[: W() - 8]) for l in rep_.splitlines()])
            elif cmd == "/rollback":
                bl = list_backups()
                if not rest.isdigit():
                    panel("BACKUPS", [txt("%d  %s" % (i, b)) for i, b in enumerate(bl, 1)] + [dim("/rollback N  (1 = newest)")] if bl else [dim("koi backup nahi")])
                elif 1 <= int(rest) <= len(bl):
                    src_ = os.path.join(SELF_BAK, bl[int(rest) - 1])
                    try:
                        compile(readf(src_, 5000000), src_, "exec")
                    except SyntaxError:
                        out(red("  ✗ ye backup khud kharab hai, doosra chuno"))
                        continue
                    os.makedirs(SELF_BAK, exist_ok=True)
                    shutil.copy2(SELF_PATH, os.path.join(SELF_BAK, "%s_before_rollback.py" % datetime.now().strftime("%Y%m%d-%H%M%S")))
                    shutil.copy2(src_, SELF_PATH)
                    RESTART["bak"] = ""
                    out(red("  ↺ ") + txt("restored " + bl[int(rest) - 1]))
                    restart_self(sess, state)
                else:
                    out(red("  ✗ aisa backup number nahi hai"))
            else:
                out(dim("  unknown command. /help"))
            continue

        if not active_key(cfg):
            out(red("  koi API key nahi hai. /key add use karo."))
            continue
        if not sess.title:
            sess.title = " ".join(msg.split())[:60]
        sess.model = state["model"]
        sess.cwd = os.getcwd()
        sess.history.append({"role": "user", "parts": [{"text": msg}]})
        try:
            run_turn(sess, cfg, state)
        except KeyboardInterrupt:
            SPIN.stop()
            VOICE.stop()
            repair_history(sess.history)
            out(red("\n  [interrupted]"))
        except ApiError as e:
            SPIN.stop()
            repair_history(sess.history)
            hint = ""
            if e.code in (400, 401, 403) and ("API key" in str(e) or "API_KEY" in str(e) or e.code in (401, 403)):
                hint = "  -> /key replace  se nayi key daalo"
            elif e.code == 429:
                hint = "  -> quota/rate limit. thora ruko ya /key add se doosri key lagao"
            elif e.code == 404:
                hint = "  -> model nahi mila. /models dekho phir /model ID"
            out(red("\n  [error %s] %s" % (e.code, str(e)[:500])))
            if hint:
                out(dim(hint))
        except Exception as e:
            SPIN.stop()
            repair_history(sess.history)
            log_error("main", "%s: %s" % (type(e).__name__, e))
            out(red("\n  [error] %s: %s" % (type(e).__name__, e)))
        sess.save()
        if RESTART["pending"]:
            restart_self(sess, state)
        try:
            maybe_compact(sess, cfg, state)
        except KeyboardInterrupt:
            SPIN.stop()
        except Exception as e:
            SPIN.stop()
            out(dim("  memory compaction error: %s" % e))
    SPIN.stop()
    VOICE.stop()
    out("")
    if sess.history:
        out("  " + dim("session saved · wapas aane ke liye:  python dark_gemini.py --resume"))
    out("  " + hrule(20, "━"))
    out("  " + bred("bye.") + dim(" dark gemini signing off"))

if __name__ == "__main__":
    main()
