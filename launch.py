#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

HOST = "127.0.0.1"
PORT = int(os.environ.get("AGY_LAUNCHER_PORT", "18440"))
BASE_URL = f"http://{HOST}:{PORT}"
HEALTH_URL = f"{BASE_URL}/api/health"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SERVER_PY = os.path.join(BASE_DIR, "server.py")

SYS_NAME = platform.system().lower()
OS_KIND = "windows" if SYS_NAME.startswith("win") else ("macos" if SYS_NAME == "darwin" else "linux")

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0)


def is_server_up(timeout=0.5):
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_server():
    if is_server_up():
        return True
    if OS_KIND == "windows":
        py = sys.executable
        if not py.lower().endswith("pythonw.exe"):
            cand = os.path.join(os.path.dirname(py), "pythonw.exe")
            if os.path.isfile(cand):
                py = cand
        subprocess.Popen(
            [py, SERVER_PY],
            cwd=BASE_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW | DETACHED_PROCESS,
        )
    else:
        subprocess.Popen(
            [sys.executable, SERVER_PY],
            cwd=BASE_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    deadline = time.time() + 6.0
    while time.time() < deadline:
        if is_server_up(timeout=0.4):
            return True
        time.sleep(0.15)
    return False


def focus_existing_window_macos():
    targets = [
        ("Google Chrome", "Google Chrome"),
        ("Microsoft Edge", "Microsoft Edge"),
        ("Brave Browser", "Brave Browser"),
        ("Chromium", "Chromium"),
    ]
    prefixes = (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}")
    for app_name, proc_name in targets:
        try:
            chk = subprocess.run(
                ["pgrep", "-x", proc_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
            if chk.returncode != 0:
                continue
            as_code = f'''
tell application "{app_name}"
  repeat with w in windows
    set tabIdx to 0
    repeat with t in tabs of w
      set tabIdx to tabIdx + 1
      set u to URL of t
      if (u starts with "{prefixes[0]}") or (u starts with "{prefixes[1]}") then
        set active tab index of w to tabIdx
        set index of w to 1
        activate
        return "FOUND"
      end if
    end repeat
  end repeat
end tell
return "NONE"
'''
            res = subprocess.run(
                ["osascript", "-e", as_code],
                capture_output=True,
                text=True,
                timeout=2.5,
            )
            if res.returncode == 0 and "FOUND" in (res.stdout or ""):
                return True
        except Exception:
            continue
    return False


def open_app_window():
    if OS_KIND == "windows":
        candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        ]
        for b in candidates:
            if os.path.isfile(b):
                subprocess.Popen(
                    [b, f"--app={BASE_URL}", "--window-size=1220,820"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
        webbrowser.open(BASE_URL)
        return

    if OS_KIND == "macos":
        if focus_existing_window_macos():
            return
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
        for b in candidates:
            if os.path.isfile(b):
                subprocess.Popen(
                    [b, f"--app={BASE_URL}", "--window-size=1220,820"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return
        subprocess.Popen(["open", BASE_URL])
        return

    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
        b = shutil.which(name)
        if b:
            subprocess.Popen(
                [b, f"--app={BASE_URL}", "--window-size=1220,820"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return
    webbrowser.open(BASE_URL)


def main():
    ensure_server()
    open_app_window()


if __name__ == "__main__":
    main()
