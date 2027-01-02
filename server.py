# -*- coding: utf-8 -*-
import datetime
import json
import os
import platform
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import pty
    import select
except ImportError:
    pty = None
    select = None

HOST = "127.0.0.1"
PORT = int(os.environ.get("AGY_LAUNCHER_PORT", "18440"))
ALLOWED_HOSTS = {f"{HOST}:{PORT}", f"localhost:{PORT}"}
ALLOWED_ORIGINS = {f"http://{HOST}:{PORT}", f"http://localhost:{PORT}"}

SYS_NAME = platform.system().lower()
if SYS_NAME.startswith("win"):
    OS_KIND = "windows"
elif SYS_NAME == "darwin":
    OS_KIND = "macos"
else:
    OS_KIND = "linux"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_FILE = os.path.join(BASE_DIR, "ui", "index.html")
PRESETS_FILE = os.path.join(BASE_DIR, "presets.json")
PRESETS_DEFAULT_FILE = os.path.join(BASE_DIR, "presets.default.json")
PS_SESSION_SCRIPT = os.path.join(BASE_DIR, "scripts", "run_agy_session.ps1")
SH_SESSION_SCRIPT = os.path.join(BASE_DIR, "scripts", "run_agy_session.sh")
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".gemini", "antigravity-cli", "settings.json")

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

MODEL_OPTIONS = [
    {"id": "", "label": "跟随 CLI 默认（Orchestrator Neon）"},
    {"id": "gemini-pro-orchestrator-neon", "label": "Orchestrator (Neon) · 均衡主力"},
    {"id": "gemini-pro-orchestrator", "label": "Orchestrator (Carbon) · 备选编排"},
    {"id": "gemini-4-neon-high", "label": "Gemini Neon (High) · 高难/高风险"},
    {"id": "gemini-4-neon-xhigh", "label": "Gemini Neon (XHigh) · 极深推理"},
    {"id": "gemini-4-neon-medium", "label": "Gemini Neon (Medium)"},
    {"id": "gemini-4-carbon-high", "label": "Gemini Carbon (High) · 长链路工程"},
    {"id": "gemini-helium-high", "label": "Gemini Helium (High) · 高速执行"},
    {"id": "gemini-helium-medium", "label": "Gemini Helium (Medium) · 极速轻量"},
    {"id": "claude-opus-5-5-high", "label": "Claude Opus 5.5 (High) · 强力排错"},
    {"id": "claude-opus-5-5-medium", "label": "Claude Opus 5.5 (Medium)"},
    {"id": "claude-sonnet-5-5-high", "label": "Claude Sonnet 5.5 (High) · 均衡编码"},
    {"id": "claude-sonnet-5-5-medium", "label": "Claude Sonnet 5.5 (Medium)"},
]

VALID_CATEGORIES = {"code", "system", "custom"}
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
FILENAME_SAFE_RE = re.compile(r'[\\/:*?"<>|\r\n]+')
HUB_URL_RE = re.compile(r"https?://(?:localhost|127\.0\.0\.1):\d+/#t=[A-Za-z0-9_-]+")

state_lock = threading.Lock()
presets_lock = threading.Lock()
jobs = {}
managed_hubs = {}
status_cache = {
    "ts": 0,
    "version": None,
    "hub_supported": False,
}
server_ref = {"instance": None}


def get_desktop_dir():
    home = os.path.expanduser("~")
    if OS_KIND == "windows":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_DESKTOPDIRECTORY = 0x0010
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 and os.path.isdir(buf.value):
                return buf.value
        except Exception:
            pass
    desktop = os.path.join(home, "Desktop")
    return desktop if os.path.isdir(desktop) else home


DEFAULT_EXPORT_DIR = get_desktop_dir()


def get_extra_bin_dirs():
    home = os.path.expanduser("~")
    if OS_KIND == "windows":
        local_app = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
        return [os.path.join(local_app, "agy", "bin")]
    return [
        os.path.join(home, ".local", "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
    ]


def build_env():
    env = os.environ.copy()
    existing_path = env.get("PATH", "")
    parts = [p for p in existing_path.split(os.pathsep) if p]
    lower_parts = {p.lower() for p in parts}
    prefix = [d for d in get_extra_bin_dirs() if os.path.isdir(d) and d.lower() not in lower_parts]
    if prefix:
        env["PATH"] = os.pathsep.join(prefix + parts)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["NO_COLOR"] = "1"
    return env


def find_agy_binary():
    env = build_env()
    found = shutil.which("agy", path=env.get("PATH", ""))
    if found and os.path.isfile(found):
        return found
    exe_name = "agy.exe" if OS_KIND == "windows" else "agy"
    for d in get_extra_bin_dirs():
        cand = os.path.join(d, exe_name)
        if os.path.isfile(cand):
            return cand
    return None


def strip_ansi(text):
    return ANSI_RE.sub("", text or "")


def get_python_console_exe():
    python_exe = sys.executable
    if OS_KIND == "windows" and python_exe.lower().endswith("pythonw.exe"):
        candidate = python_exe[:-5] + ".exe"
        if os.path.isfile(candidate):
            return candidate
    return python_exe


def check_port_listening(port, timeout=0.18):
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def open_url_in_browser(url):
    if OS_KIND == "macos":
        subprocess.Popen(
            ["open", url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return
    webbrowser.open(url)


def cleanup_dead_hubs():
    with state_lock:
        dead = []
        for port, info in list(managed_hubs.items()):
            proc = info.get("proc")
            if proc is None or proc.poll() is not None:
                dead.append((port, info))
                managed_hubs.pop(port, None)
    for _, info in dead:
        fd = info.get("master_fd")
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
            info["master_fd"] = None


def get_hub_ports_status():
    cleanup_dead_hubs()
    with state_lock:
        snapshot = {
            port: {
                "dir": info.get("dir", ""),
                "has_token": bool(info.get("url")),
            }
            for port, info in managed_hubs.items()
        }
    port_set = sorted(set(range(4400, 4406)) | set(snapshot.keys()))
    ports = []
    for p in port_set:
        listening = check_port_listening(p)
        meta = snapshot.get(p)
        ports.append({
            "port": p,
            "listening": listening,
            "managed": bool(meta),
            "dir": meta["dir"] if meta else "",
            "has_token": meta["has_token"] if meta else False,
        })
    suggested = 4400
    for p in range(4400, 4420):
        if not check_port_listening(p):
            suggested = p
            break
    return ports, suggested


def start_managed_hub(work_dir, hub_port, add_dirs=None, timeout=18.0):
    agy_bin = find_agy_binary()
    if not agy_bin:
        raise RuntimeError("未检测到 agy CLI，请先安装后再试。")
    clean_extra = normalize_add_dirs(add_dirs, primary_dir=work_dir)
    cmd = [agy_bin, "--hub", "--hub-port", str(hub_port)]
    for ed in clean_extra:
        cmd.extend(["--add-dir", ed])

    master_fd, slave_fd = pty.openpty()
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=work_dir,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            env=build_env(),
            start_new_session=True,
        )
    except Exception:
        os.close(slave_fd)
        os.close(master_fd)
        raise
    os.close(slave_fd)

    buf = b""
    found_url = None
    deadline = time.time() + timeout
    listening_since = None

    while time.time() < deadline:
        if proc.poll() is not None:
            try:
                while select.select([master_fd], [], [], 0.05)[0]:
                    chunk = os.read(master_fd, 4096)
                    if not chunk:
                        break
                    buf += chunk
            except OSError:
                pass
            try:
                os.close(master_fd)
            except OSError:
                pass
            out = strip_ansi(buf.decode("utf-8", errors="replace")).strip()
            raise RuntimeError(f"Web 工作台启动失败（退出码 {proc.returncode}）" + (f"：{out[:300]}" if out else ""))

        r, _, _ = select.select([master_fd], [], [], 0.25)
        if r:
            try:
                chunk = os.read(master_fd, 4096)
                if chunk:
                    buf += chunk
                    text = strip_ansi(buf.decode("utf-8", errors="replace"))
                    m = HUB_URL_RE.search(text)
                    if m:
                        found_url = m.group(0)
                        break
            except OSError:
                break

        if check_port_listening(hub_port, timeout=0.12):
            if listening_since is None:
                listening_since = time.time()
            elif time.time() - listening_since > 1.5:
                break

    if not found_url and not check_port_listening(hub_port, timeout=0.25):
        terminate_process(proc)
        try:
            os.close(master_fd)
        except OSError:
            pass
        out = strip_ansi(buf.decode("utf-8", errors="replace")).strip()
        raise RuntimeError("Web 工作台启动超时，请检查 agy 登录状态或端口情况" + (f"：{out[:240]}" if out else ""))

    url = found_url or f"http://localhost:{hub_port}"
    entry = {
        "port": hub_port,
        "proc": proc,
        "url": url,
        "dir": work_dir,
        "add_dirs": clean_extra,
        "started_at": time.time(),
        "master_fd": master_fd,
    }
    with state_lock:
        managed_hubs[hub_port] = entry

    def drain_pty():
        try:
            while True:
                try:
                    r, _, _ = select.select([master_fd], [], [], 1.0)
                except (OSError, ValueError):
                    break
                if r:
                    try:
                        chunk = os.read(master_fd, 4096)
                        if not chunk:
                            break
                    except OSError:
                        break
                elif proc.poll() is not None:
                    break
        finally:
            try:
                os.close(master_fd)
            except OSError:
                pass
            entry["master_fd"] = None
            with state_lock:
                if managed_hubs.get(hub_port) is entry and proc.poll() is not None:
                    managed_hubs.pop(hub_port, None)

    threading.Thread(target=drain_pty, daemon=True).start()
    open_url_in_browser(url)
    return url, entry


def stop_managed_hub(port):
    cleanup_dead_hubs()
    with state_lock:
        entry = managed_hubs.pop(port, None)
    if not entry:
        return False
    proc = entry.get("proc")
    terminate_process(proc)
    if proc is not None:
        try:
            proc.wait(timeout=2.5)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass
    fd = entry.get("master_fd")
    if fd is not None:
        try:
            os.close(fd)
        except OSError:
            pass
        entry["master_fd"] = None
    return True


def infer_category(preset):
    cat = (preset.get("category") or "").strip().lower()
    if cat in VALID_CATEGORIES:
        return cat
    pid = preset.get("id", "")
    if pid in {"git-review", "git-commit-msg", "project-overview"}:
        return "code"
    if pid in {"pc-health", "port-check"}:
        return "system"
    return "custom"


def default_presets_template():
    home = os.path.expanduser("~")
    if os.path.isfile(PRESETS_DEFAULT_FILE):
        try:
            with open(PRESETS_DEFAULT_FILE, "r", encoding="utf-8") as f:
                tpl = json.load(f)
            if isinstance(tpl, dict):
                tpl.setdefault("theme", "light")
                tpl["last_dir"] = home
                tpl["recent_dirs"] = [home]
                tpl["add_dirs"] = []
                tpl.setdefault("presets", [])
                return tpl
        except Exception:
            pass
    return {
        "theme": "light",
        "last_dir": home,
        "recent_dirs": [home],
        "add_dirs": [],
        "presets": [],
    }


def load_presets_data():
    with presets_lock:
        home = os.path.expanduser("~")
        if os.path.exists(PRESETS_FILE):
            try:
                with open(PRESETS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("theme", "light")
                    data.setdefault("recent_dirs", [home])
                    last_dir = data.get("last_dir") or home
                    if not os.path.isdir(last_dir):
                        last_dir = home
                    data["last_dir"] = last_dir
                    data["recent_dirs"] = [d for d in data.get("recent_dirs", []) if os.path.isdir(d)] or [home]
                    data["add_dirs"] = [d for d in data.get("add_dirs", []) if os.path.isdir(d)]
                    data.setdefault("presets", [])
                    for p in data["presets"]:
                        if isinstance(p, dict):
                            p["category"] = infer_category(p)
                    return data
            except Exception:
                pass
        data = default_presets_template()
        try:
            tmp = PRESETS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, PRESETS_FILE)
        except Exception:
            pass
        return data


def save_presets_data(data):
    with presets_lock:
        tmp = PRESETS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, PRESETS_FILE)


def record_recent_dir(path):
    norm = os.path.normpath(os.path.expanduser(path))
    data = load_presets_data()
    data["last_dir"] = norm
    recents = [
        d for d in data.get("recent_dirs", [])
        if os.path.normcase(os.path.normpath(d)) != os.path.normcase(norm) and os.path.isdir(d)
    ]
    recents.insert(0, norm)
    data["recent_dirs"] = recents[:10]
    save_presets_data(data)
    return data


def normalize_add_dirs(raw_dirs, primary_dir=""):
    primary_key = os.path.normcase(os.path.normpath(primary_dir)) if primary_dir else ""
    seen = set()
    clean = []
    for item in (raw_dirs or []):
        d = os.path.expanduser((str(item) or "").strip().strip('"'))
        if not d or not os.path.isdir(d):
            continue
        norm = os.path.normpath(d)
        key = os.path.normcase(norm)
        if key == primary_key or key in seen:
            continue
        seen.add(key)
        clean.append(norm)
    return clean


def get_cli_info(force=False):
    now = time.time()
    if not force and status_cache["version"] is not None and (now - status_cache["ts"] < 30):
        return status_cache["version"], status_cache["hub_supported"]

    agy_bin = find_agy_binary()
    if not agy_bin:
        return None, False

    version = None
    hub_supported = False
    kw = {"creationflags": CREATE_NO_WINDOW} if OS_KIND == "windows" else {}
    try:
        r = subprocess.run(
            [agy_bin, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=build_env(),
            timeout=10,
            **kw,
        )
        out = strip_ansi((r.stdout or "") + "\n" + (r.stderr or "")).strip()
        if out:
            version = out.splitlines()[0].strip()
    except Exception as e:
        version = f"检测失败: {e}"

    try:
        r = subprocess.run(
            [agy_bin, "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=build_env(),
            timeout=10,
            **kw,
        )
        help_text = (r.stdout or "") + "\n" + (r.stderr or "")
        hub_supported = "--hub" in help_text
    except Exception:
        hub_supported = False

    status_cache["ts"] = now
    status_cache["version"] = version
    status_cache["hub_supported"] = hub_supported
    return version, hub_supported


def read_cli_default_model():
    try:
        if os.path.isfile(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                s = json.load(f)
            return s.get("model", "")
    except Exception:
        pass
    return ""


def terminate_process(proc):
    if proc is None or proc.poll() is not None:
        return
    if OS_KIND == "windows":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
                timeout=8,
            )
            return
        except Exception:
            pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            return
        except Exception:
            pass
    try:
        proc.terminate()
    except Exception:
        pass


def start_async_job(cmd, cwd, title, refresh_cli_after=False):
    job_id = str(uuid.uuid4())[:8]
    job = {
        "id": job_id,
        "title": title,
        "cmd": " ".join(cmd),
        "cwd": cwd,
        "status": "running",
        "output": [],
        "exit_code": None,
        "started_at": time.time(),
        "ended_at": None,
        "process": None,
        "stopped": False,
    }
    with state_lock:
        jobs[job_id] = job

    def worker():
        try:
            kw = {"creationflags": CREATE_NO_WINDOW} if OS_KIND == "windows" else {"start_new_session": True}
            proc = subprocess.Popen(
                cmd,
                cwd=cwd if cwd and os.path.isdir(cwd) else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=build_env(),
                **kw,
            )
            with state_lock:
                job["process"] = proc

            for line in iter(proc.stdout.readline, ""):
                cleaned = strip_ansi(line)
                with state_lock:
                    job["output"].append(cleaned)

            proc.wait()
            with state_lock:
                job["exit_code"] = proc.returncode
                if job["stopped"]:
                    job["status"] = "stopped"
                elif proc.returncode == 0:
                    job["status"] = "done"
                else:
                    job["status"] = "error"
                job["ended_at"] = time.time()
        except Exception as e:
            with state_lock:
                job["output"].append(f"\n[执行出错] {e}\n")
                job["status"] = "stopped" if job["stopped"] else "error"
                job["ended_at"] = time.time()
        finally:
            if refresh_cli_after:
                get_cli_info(force=True)

    threading.Thread(target=worker, daemon=True).start()
    return job_id


def open_folder_dialog(initial_dir, dialog_title="选择要使用 Antigravity CLI 的工作目录"):
    safe_init = initial_dir if initial_dir and os.path.isdir(initial_dir) else os.path.expanduser("~")

    if OS_KIND == "macos":
        esc_title = dialog_title.replace("\\", "\\\\").replace('"', '\\"')
        esc_init = safe_init.replace("\\", "\\\\").replace('"', '\\"')
        as_code = f'POSIX path of (choose folder with prompt "{esc_title}" default location (POSIX file "{esc_init}"))'
        r = subprocess.run(["osascript", "-e", "activate", "-e", as_code], capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            return ""
        return (r.stdout or "").strip()

    if OS_KIND == "linux":
        if shutil.which("zenity"):
            r = subprocess.run(
                ["zenity", "--file-selection", "--directory", f"--title={dialog_title}", f"--filename={safe_init}/"],
                capture_output=True, text=True, timeout=180,
            )
            return (r.stdout or "").strip() if r.returncode == 0 else ""
        if shutil.which("kdialog"):
            r = subprocess.run(
                ["kdialog", "--getexistingdirectory", safe_init, "--title", dialog_title],
                capture_output=True, text=True, timeout=180,
            )
            return (r.stdout or "").strip() if r.returncode == 0 else ""

    script = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "import sys\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        f"p = filedialog.askdirectory(initialdir={safe_init!r}, title={dialog_title!r})\n"
        "root.destroy()\n"
        "sys.stdout.buffer.write((p or '').encode('utf-8'))\n"
    )
    kw = {"creationflags": CREATE_NO_WINDOW} if OS_KIND == "windows" else {}
    r = subprocess.run(
        [get_python_console_exe(), "-c", script],
        capture_output=True,
        env=build_env(),
        timeout=180,
        **kw,
    )
    if r.returncode != 0:
        raise RuntimeError("当前系统未安装图形文件选择器，请直接在输入框粘贴目录路径。")
    return r.stdout.decode("utf-8", errors="replace").strip()


def open_save_markdown_dialog(initial_dir, default_filename):
    safe_init = initial_dir if initial_dir and os.path.isdir(initial_dir) else DEFAULT_EXPORT_DIR

    if OS_KIND == "macos":
        esc_init = safe_init.replace("\\", "\\\\").replace('"', '\\"')
        esc_name = default_filename.replace("\\", "\\\\").replace('"', '\\"')
        as_code = (
            f'POSIX path of (choose file name with prompt "导出控制台输出为 Markdown" '
            f'default name "{esc_name}" default location (POSIX file "{esc_init}"))'
        )
        r = subprocess.run(["osascript", "-e", "activate", "-e", as_code], capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            return ""
        return (r.stdout or "").strip()

    if OS_KIND == "linux":
        target = os.path.join(safe_init, default_filename)
        if shutil.which("zenity"):
            r = subprocess.run(
                ["zenity", "--file-selection", "--save", "--confirm-overwrite",
                 "--title=导出控制台输出为 Markdown", f"--filename={target}"],
                capture_output=True, text=True, timeout=180,
            )
            return (r.stdout or "").strip() if r.returncode == 0 else ""
        if shutil.which("kdialog"):
            r = subprocess.run(
                ["kdialog", "--getsavefilename", target, "*.md|Markdown 文件"],
                capture_output=True, text=True, timeout=180,
            )
            return (r.stdout or "").strip() if r.returncode == 0 else ""

    script = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "import sys\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "p = filedialog.asksaveasfilename(\n"
        f"    initialdir={safe_init!r},\n"
        f"    initialfile={default_filename!r},\n"
        "    defaultextension='.md',\n"
        "    title='导出控制台输出为 Markdown',\n"
        "    filetypes=[('Markdown 文件', '*.md'), ('文本文件', '*.txt'), ('所有文件', '*.*')]\n"
        ")\n"
        "root.destroy()\n"
        "sys.stdout.buffer.write((p or '').encode('utf-8'))\n"
    )
    kw = {"creationflags": CREATE_NO_WINDOW} if OS_KIND == "windows" else {}
    r = subprocess.run(
        [get_python_console_exe(), "-c", script],
        capture_output=True,
        env=build_env(),
        timeout=180,
        **kw,
    )
    if r.returncode != 0:
        return os.path.join(safe_init, default_filename)
    return r.stdout.decode("utf-8", errors="replace").strip()


def open_path_in_os(target_path):
    if OS_KIND == "windows":
        if os.path.isdir(target_path):
            subprocess.Popen(["explorer.exe", os.path.normpath(target_path)])
        else:
            os.startfile(target_path)
    elif OS_KIND == "macos":
        subprocess.Popen(["open", target_path])
    else:
        subprocess.Popen(["xdg-open", target_path])


def launch_session_terminal(work_dir, model="", mode="", hub=False, hub_port=4400, add_dirs=None):
    clean_extra = normalize_add_dirs(add_dirs, primary_dir=work_dir)
    folder_name = os.path.basename(work_dir.rstrip("\\/")) or work_dir
    title = f"Antigravity Web Hub ({hub_port}) - {folder_name}" if hub else f"Antigravity CLI - {folder_name}"

    if OS_KIND == "windows":
        shell_exe = shutil.which("pwsh.exe") or shutil.which("pwsh") or shutil.which("powershell.exe") or "powershell.exe"
        wt_exe = shutil.which("wt.exe") or shutil.which("wt")
        ps_args = [
            shell_exe,
            "-NoExit",
            "-NoLogo",
            "-ExecutionPolicy", "Bypass",
            "-File", PS_SESSION_SCRIPT,
            "-WorkDir", work_dir,
        ]
        if hub:
            ps_args.extend(["-Hub", "-HubPort", str(hub_port)])
        else:
            if model:
                ps_args.extend(["-Model", model])
            if mode in {"auto", "accept-edits", "plan"}:
                ps_args.extend(["-Mode", mode])
        if clean_extra:
            ps_args.extend(["-AddDirs", "|".join(clean_extra)])

        if wt_exe and os.path.isfile(wt_exe):
            subprocess.Popen([wt_exe, "-d", work_dir, "--title", title] + ps_args, cwd=work_dir)
        else:
            subprocess.Popen(ps_args, cwd=work_dir)
        return

    sh_cmd = ["bash", SH_SESSION_SCRIPT, "--work-dir", work_dir]
    if hub:
        sh_cmd.extend(["--hub", "--hub-port", str(hub_port)])
    else:
        if model:
            sh_cmd.extend(["--model", model])
        if mode in {"auto", "accept-edits", "plan"}:
            sh_cmd.extend(["--mode", mode])
    for ed in clean_extra:
        sh_cmd.extend(["--add-dir", ed])

    quoted_cmd = " ".join(shlex.quote(c) for c in sh_cmd)

    if OS_KIND == "macos":
        esc = quoted_cmd.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.Popen([
            "osascript",
            "-e", 'tell application "Terminal" to activate',
            "-e", f'tell application "Terminal" to do script "{esc}"',
        ])
        return

    keep_cmd = f"{quoted_cmd}; exec $SHELL"
    candidates = [
        (["gnome-terminal", "--working-directory", work_dir, "--title", title, "--", "bash", "-lc", keep_cmd], "gnome-terminal"),
        (["konsole", "--workdir", work_dir, "-e", "bash", "-lc", keep_cmd], "konsole"),
        (["xfce4-terminal", "--working-directory", work_dir, "--title", title, "-e", f"bash -lc {shlex.quote(keep_cmd)}"], "xfce4-terminal"),
        (["kitty", "--directory", work_dir, "--title", title, "bash", "-lc", keep_cmd], "kitty"),
        (["alacritty", "--working-directory", work_dir, "--title", title, "-e", "bash", "-lc", keep_cmd], "alacritty"),
        (["x-terminal-emulator", "-e", "bash", "-lc", keep_cmd], "x-terminal-emulator"),
        (["xterm", "-title", title, "-e", "bash", "-lc", keep_cmd], "xterm"),
    ]
    for argv, bin_name in candidates:
        if shutil.which(bin_name):
            subprocess.Popen(argv, cwd=work_dir, start_new_session=True)
            return
    raise RuntimeError("未检测到可用的 Linux 终端程序（如 gnome-terminal / konsole / xfce4-terminal / xterm）")


def shutdown_all():
    with state_lock:
        procs = [j["process"] for j in jobs.values() if j.get("process") is not None]
        for j in jobs.values():
            j["stopped"] = True
        hub_entries = list(managed_hubs.values())
        managed_hubs.clear()
    for p in procs:
        terminate_process(p)
    for entry in hub_entries:
        terminate_process(entry.get("proc"))
        fd = entry.get("master_fd")
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
            entry["master_fd"] = None


class LauncherHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _check_local_security(self):
        host = (self.headers.get("Host") or "").strip().lower()
        if host and host not in ALLOWED_HOSTS:
            self._send_json(403, {"ok": False, "error": "拒绝非本机 Host 访问"})
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in ALLOWED_ORIGINS:
            self._send_json(403, {"ok": False, "error": "拒绝跨站 Origin 访问"})
            return False
        return True

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            if not os.path.isfile(UI_FILE):
                self._send_json(404, {"ok": False, "error": "找不到界面文件"})
                return
            with open(UI_FILE, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return

        if not path.startswith("/api/"):
            self._send_json(404, {"ok": False, "error": "Not found"})
            return

        if not self._check_local_security():
            return

        if path == "/api/health":
            self._send_json(200, {"ok": True, "platform": OS_KIND})
            return

        if path == "/api/status":
            qs = urllib.parse.parse_qs(parsed.query)
            force = qs.get("refresh", ["0"])[0] == "1"
            version, hub_supported = get_cli_info(force=force)
            presets_data = load_presets_data()
            hub_ports, suggested_port = get_hub_ports_status()
            agy_bin = find_agy_binary()
            self._send_json(200, {
                "ok": True,
                "platform": OS_KIND,
                "agy_exists": bool(agy_bin),
                "agy_path": agy_bin or "",
                "version": version,
                "hub_supported": hub_supported,
                "default_model": read_cli_default_model(),
                "hub_ports": hub_ports,
                "suggested_port": suggested_port,
                "models": MODEL_OPTIONS,
                "data": presets_data,
            })
            return

        if path.startswith("/api/job/"):
            job_id = path[len("/api/job/"):].strip("/")
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                offset = int(qs.get("offset", ["0"])[0])
            except ValueError:
                offset = 0
            with state_lock:
                job = jobs.get(job_id)
                if not job:
                    self._send_json(404, {"ok": False, "error": "任务不存在"})
                    return
                lines = job["output"]
                chunk = "".join(lines[offset:])
                next_offset = len(lines)
                end_t = job["ended_at"] or time.time()
                payload = {
                    "ok": True,
                    "id": job["id"],
                    "title": job["title"],
                    "status": job["status"],
                    "exit_code": job["exit_code"],
                    "chunk": chunk,
                    "next_offset": next_offset,
                    "elapsed": round(end_t - job["started_at"], 1),
                }
            self._send_json(200, payload)
            return

        self._send_json(404, {"ok": False, "error": "未知接口"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if not self._check_local_security():
            return

        try:
            body = self._read_json()
        except Exception as e:
            self._send_json(400, {"ok": False, "error": f"无效 JSON: {e}"})
            return

        if path == "/api/pick-folder":
            cur = load_presets_data().get("last_dir", os.path.expanduser("~"))
            record = body.get("record", True)
            title = "选择要附加的目录 (--add-dir)" if not record else "选择要使用 Antigravity CLI 的工作目录"
            try:
                chosen = open_folder_dialog(body.get("initial_dir") or cur, dialog_title=title)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": f"打开文件夹选择框失败: {e}"})
                return
            if not chosen:
                self._send_json(200, {"ok": True, "cancelled": True})
                return
            norm = os.path.normpath(chosen)
            if record:
                data = record_recent_dir(norm)
                self._send_json(200, {"ok": True, "cancelled": False, "dir": data["last_dir"], "data": data})
            else:
                data = load_presets_data()
                extra = normalize_add_dirs(data.get("add_dirs", []) + [norm], primary_dir=data.get("last_dir", ""))
                data["add_dirs"] = extra
                save_presets_data(data)
                self._send_json(200, {"ok": True, "cancelled": False, "dir": norm, "data": data})
            return

        if path == "/api/set-dir":
            d = os.path.expanduser((body.get("dir") or "").strip().strip('"'))
            if not d or not os.path.isdir(d):
                self._send_json(400, {"ok": False, "error": f"目录不存在: {d}"})
                return
            data = record_recent_dir(d)
            self._send_json(200, {"ok": True, "dir": data["last_dir"], "data": data})
            return

        if path == "/api/set-add-dirs":
            raw = body.get("add_dirs")
            if not isinstance(raw, list):
                self._send_json(400, {"ok": False, "error": "add_dirs 必须是数组"})
                return
            data = load_presets_data()
            data["add_dirs"] = normalize_add_dirs(raw, primary_dir=data.get("last_dir", ""))
            save_presets_data(data)
            self._send_json(200, {"ok": True, "data": data})
            return

        if path == "/api/set-theme":
            theme = (body.get("theme") or "").strip().lower()
            if theme not in {"light", "dark"}:
                self._send_json(400, {"ok": False, "error": "theme 仅支持 light 或 dark"})
                return
            data = load_presets_data()
            data["theme"] = theme
            save_presets_data(data)
            self._send_json(200, {"ok": True, "theme": theme})
            return

        if path == "/api/open-folder":
            d = os.path.expanduser((body.get("dir") or load_presets_data().get("last_dir") or "").strip())
            if not d or not os.path.isdir(d):
                self._send_json(400, {"ok": False, "error": f"目录不存在: {d}"})
                return
            open_path_in_os(os.path.normpath(d))
            self._send_json(200, {"ok": True})
            return

        if path == "/api/open-settings":
            if os.path.isfile(SETTINGS_FILE):
                open_path_in_os(SETTINGS_FILE)
                self._send_json(200, {"ok": True, "path": SETTINGS_FILE})
            else:
                self._send_json(404, {"ok": False, "error": f"未找到配置文件: {SETTINGS_FILE}"})
            return

        if path == "/api/open-hub-port":
            try:
                port = int(body.get("port") or 4400)
            except (TypeError, ValueError):
                self._send_json(400, {"ok": False, "error": "无效端口号"})
                return
            if not (1024 <= port <= 65535):
                self._send_json(400, {"ok": False, "error": "端口号必须在 1024~65535 之间"})
                return
            if not check_port_listening(port):
                self._send_json(409, {"ok": False, "error": f"端口 {port} 当前未在运行，请先点击「启动 Web 工作台」"})
                return
            cleanup_dead_hubs()
            with state_lock:
                entry = managed_hubs.get(port)
                saved_url = entry.get("url") if entry else None
            url = saved_url or f"http://localhost:{port}"
            open_url_in_browser(url)
            self._send_json(200, {"ok": True, "url": url})
            return

        if path == "/api/stop-hub-port":
            try:
                port = int(body.get("port") or 4400)
            except (TypeError, ValueError):
                self._send_json(400, {"ok": False, "error": "无效端口号"})
                return
            if not stop_managed_hub(port):
                self._send_json(404, {"ok": False, "error": f"端口 {port} 不是由当前面板后台托管的，若在外部终端启动请在该终端按 Ctrl+C 停止"})
                return
            for _ in range(10):
                if not check_port_listening(port, timeout=0.12):
                    break
                time.sleep(0.12)
            hub_ports, suggested_port = get_hub_ports_status()
            self._send_json(200, {
                "ok": True,
                "port": port,
                "hub_ports": hub_ports,
                "suggested_port": suggested_port,
            })
            return

        if path == "/api/presets/add":
            title = (body.get("title") or "").strip()
            prompt = (body.get("prompt") or "").strip()
            category = (body.get("category") or "custom").strip().lower()
            if category not in VALID_CATEGORIES:
                category = "custom"
            if not title or not prompt:
                self._send_json(400, {"ok": False, "error": "标题和提示词不能为空"})
                return
            data = load_presets_data()
            preset = {
                "id": "custom-" + str(uuid.uuid4())[:6],
                "icon": (body.get("icon") or "⚡").strip()[:4] or "⚡",
                "title": title[:40],
                "desc": (body.get("desc") or "自定义快捷任务").strip()[:80],
                "prompt": prompt,
                "model": (body.get("model") or "").strip(),
                "mode": (body.get("mode") or "").strip(),
                "category": category,
                "builtin": False,
            }
            data["presets"].append(preset)
            save_presets_data(data)
            self._send_json(200, {"ok": True, "preset": preset, "data": data})
            return

        if path == "/api/presets/delete":
            pid = (body.get("id") or "").strip()
            data = load_presets_data()
            before = len(data["presets"])
            data["presets"] = [p for p in data["presets"] if p.get("id") != pid]
            if len(data["presets"]) == before:
                self._send_json(404, {"ok": False, "error": "未找到该预设"})
                return
            save_presets_data(data)
            self._send_json(200, {"ok": True, "data": data})
            return

        if path == "/api/launch-tui":
            d = os.path.expanduser((body.get("dir") or load_presets_data().get("last_dir") or "").strip())
            if not d or not os.path.isdir(d):
                self._send_json(400, {"ok": False, "error": f"工作目录不存在: {d}"})
                return
            model = (body.get("model") or "").strip()
            mode = (body.get("mode") or "").strip()
            add_dirs = body.get("add_dirs")
            if add_dirs is None:
                add_dirs = load_presets_data().get("add_dirs", [])
            record_recent_dir(d)
            try:
                launch_session_terminal(os.path.normpath(d), model=model, mode=mode, hub=False, add_dirs=add_dirs)
                self._send_json(200, {"ok": True})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": f"启动终端失败: {e}"})
            return

        if path == "/api/launch-hub":
            d = os.path.expanduser((body.get("dir") or load_presets_data().get("last_dir") or "").strip())
            if not d or not os.path.isdir(d):
                self._send_json(400, {"ok": False, "error": f"工作目录不存在: {d}"})
                return
            _, hub_supported = get_cli_info(force=False)
            if not hub_supported:
                self._send_json(400, {
                    "ok": False,
                    "error": "当前安装的 agy CLI 版本暂不支持 --hub 模式，请先点击右上角「更新 CLI」后再试。",
                })
                return
            try:
                req_port = int(body.get("port") or 4400)
            except (TypeError, ValueError):
                self._send_json(400, {"ok": False, "error": "端口号格式不正确"})
                return
            if not (1024 <= req_port <= 65535):
                self._send_json(400, {"ok": False, "error": "端口号必须在 1024~65535 之间"})
                return

            auto_port = bool(body.get("auto_port", True))
            chosen_port = req_port
            if check_port_listening(req_port):
                if auto_port:
                    found = None
                    for cand in range(req_port + 1, min(req_port + 30, 65535)):
                        if not check_port_listening(cand):
                            found = cand
                            break
                    if found is None:
                        self._send_json(409, {"ok": False, "error": f"端口 {req_port} 及其相邻端口均已被占用"})
                        return
                    chosen_port = found
                else:
                    self._send_json(409, {
                        "ok": False,
                        "error": f"端口 {req_port} 正在运行中。可直接点击上方绿色端口标签重新打开，或改用其他端口 / 勾选「忙时自动换端口」。",
                    })
                    return

            add_dirs = body.get("add_dirs")
            if add_dirs is None:
                add_dirs = load_presets_data().get("add_dirs", [])
            record_recent_dir(d)
            click_key = "Cmd (⌘)" if OS_KIND == "macos" else "Ctrl"
            try:
                if OS_KIND != "windows" and pty is not None and select is not None:
                    url, _ = start_managed_hub(os.path.normpath(d), hub_port=chosen_port, add_dirs=add_dirs)
                    hub_ports, suggested_port = get_hub_ports_status()
                    if chosen_port != req_port:
                        msg = f"端口 {req_port} 已占用，已自动改用端口 {chosen_port} 后台启动 Web 工作台并打开浏览器！可随时点击下方「停止」关闭。"
                    else:
                        msg = f"Web 工作台（端口 {chosen_port}）已在后台静默启动并自动打开浏览器！可随时点击下方端口标签再次打开或停止。"
                    self._send_json(200, {
                        "ok": True,
                        "port": chosen_port,
                        "url": url,
                        "managed": True,
                        "switched_from": req_port if chosen_port != req_port else None,
                        "hub_ports": hub_ports,
                        "suggested_port": suggested_port,
                        "message": msg,
                    })
                else:
                    launch_session_terminal(os.path.normpath(d), hub=True, hub_port=chosen_port, add_dirs=add_dirs)
                    hub_ports, suggested_port = get_hub_ports_status()
                    if chosen_port != req_port:
                        msg = f"端口 {req_port} 已占用，已自动改用端口 {chosen_port} 启动 Web 工作台！请在弹出的终端里按住 {click_key} 点击 http://localhost:{chosen_port}/#t=... 打开。"
                    else:
                        msg = f"已在终端窗口启动 Web 工作台（端口 {chosen_port}），请按住 {click_key} 点击终端内 http://localhost:{chosen_port}/#t=... 链接打开浏览器。"
                    self._send_json(200, {
                        "ok": True,
                        "port": chosen_port,
                        "managed": False,
                        "switched_from": req_port if chosen_port != req_port else None,
                        "hub_ports": hub_ports,
                        "suggested_port": suggested_port,
                        "message": msg,
                    })
            except Exception as e:
                self._send_json(500, {"ok": False, "error": f"启动 Web 工作台失败: {e}"})
            return

        if path == "/api/run-prompt":
            agy_bin = find_agy_binary()
            if not agy_bin:
                self._send_json(400, {"ok": False, "error": "未检测到 agy CLI，请先安装后再运行。"})
                return
            d = os.path.expanduser((body.get("dir") or load_presets_data().get("last_dir") or "").strip())
            prompt = (body.get("prompt") or "").strip()
            title = (body.get("title") or "快捷任务 (agy -p)").strip()
            model = (body.get("model") or "").strip()
            mode = (body.get("mode") or "").strip()
            if not prompt:
                self._send_json(400, {"ok": False, "error": "请输入或粘贴要执行的提示词"})
                return
            if not d or not os.path.isdir(d):
                self._send_json(400, {"ok": False, "error": f"工作目录不存在: {d}"})
                return
            record_recent_dir(d)
            cmd = [agy_bin, "-p", prompt]
            if model:
                cmd.extend(["--model", model])
            if mode in {"auto", "accept-edits", "plan"}:
                cmd.extend(["--mode", mode])
            job_id = start_async_job(cmd, os.path.normpath(d), title)
            self._send_json(200, {"ok": True, "job_id": job_id})
            return

        if path.startswith("/api/job/") and path.endswith("/stop"):
            job_id = path[len("/api/job/"):-len("/stop")].strip("/")
            with state_lock:
                job = jobs.get(job_id)
                if not job:
                    self._send_json(404, {"ok": False, "error": "任务不存在"})
                    return
                job["stopped"] = True
                proc = job.get("process")
            terminate_process(proc)
            self._send_json(200, {"ok": True})
            return

        if path == "/api/export-markdown":
            content = (body.get("content") or "").strip()
            if not content:
                self._send_json(400, {"ok": False, "error": "控制台暂无可导出的内容"})
                return
            title = (body.get("title") or "Antigravity CLI 输出").strip()
            work_dir = (body.get("dir") or load_presets_data().get("last_dir") or "").strip()
            ts = datetime.datetime.now().strftime("%Y%m%d-%H%M")
            safe_title = FILENAME_SAFE_RE.sub("_", title).strip("_")[:30] or "output"
            default_name = f"agy-{safe_title}-{ts}.md"
            try:
                save_path = open_save_markdown_dialog(DEFAULT_EXPORT_DIR, default_name)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": f"打开保存对话框失败: {e}"})
                return
            if not save_path:
                self._send_json(200, {"ok": True, "cancelled": True})
                return
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            doc = (
                f"# {title}\n\n"
                f"- **导出时间**：{now_str}\n"
                f"- **工作目录**：`{work_dir}`\n\n"
                f"---\n\n"
                f"{content}\n"
            )
            try:
                with open(save_path, "w", encoding="utf-8") as f:
                    f.write(doc)
                self._send_json(200, {"ok": True, "cancelled": False, "path": save_path})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": f"保存文件失败: {e}"})
            return

        if path == "/api/update-cli":
            agy_bin = find_agy_binary()
            if not agy_bin:
                self._send_json(400, {"ok": False, "error": "未检测到 agy CLI，请先完成安装。"})
                return
            cmd = [agy_bin, "update"]
            job_id = start_async_job(cmd, BASE_DIR, "一键更新 Antigravity CLI", refresh_cli_after=True)
            self._send_json(200, {"ok": True, "job_id": job_id})
            return

        if path == "/api/shutdown":
            self._send_json(200, {"ok": True, "message": "服务正在退出"})
            def do_shutdown():
                time.sleep(0.25)
                shutdown_all()
                srv = server_ref.get("instance")
                if srv:
                    srv.shutdown()
            threading.Thread(target=do_shutdown, daemon=True).start()
            return

        self._send_json(404, {"ok": False, "error": "未知接口"})


def main():
    httpd = ThreadingHTTPServer((HOST, PORT), LauncherHandler)
    httpd.daemon_threads = True
    server_ref["instance"] = httpd
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        shutdown_all()
        httpd.server_close()


if __name__ == "__main__":
    main()
