"""Find agent CLIs and their dependencies when Studio starts outside a terminal.

Claude and Codex desktop apps ship the same command-line program inside the app, so a person who only uses the app
needs nothing extra: app_bundled() lists those copies and executable() falls back to them.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def _numbers(text):
    return tuple(map(int, re.findall(r"\d+", text))) or (0,)


def _node_bins(tree, pattern):
    return sorted(tree.glob(pattern), key=lambda path: _numbers(str(path.relative_to(tree))), reverse=True)


def extra_bins(home=None):
    home = Path.home() if home is None else Path(home)
    if os.name == "nt":
        return [home / ".local/bin", home / ".agy/bin"] + [Path(value) / suffix for key, suffix in (
            ("LOCALAPPDATA", "Microsoft/WinGet/Links"), ("LOCALAPPDATA", "agy/bin"),
            ("LOCALAPPDATA", "Programs/OpenAI/Codex/bin"), ("LOCALAPPDATA", "Volta/bin"),
            ("APPDATA", "npm"), ("ProgramFiles", "nodejs"), ("NVM_SYMLINK", "."),
        ) if (value := os.environ.get(key))]

    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    nvm = Path(os.environ.get("NVM_DIR") or home / ".nvm")
    fnm = Path(os.environ.get("FNM_DIR") or data / "fnm")
    prefix = os.environ.get("NPM_CONFIG_PREFIX") or os.environ.get("npm_config_prefix")
    bins = [home / ".local/bin", home / ".npm-global/bin", home / ".volta/bin", home / ".asdf/shims",
            home / ".agy/bin", *_node_bins(nvm, "versions/node/*/bin"),
            *_node_bins(fnm, "node-versions/*/installation/bin")]
    if prefix:
        bins.insert(0, Path(prefix).expanduser() / "bin")
    if sys.platform == "darwin":
        bins.extend(_node_bins(home / "Library/Application Support/fnm", "node-versions/*/installation/bin"))
    return bins + [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]


def _store_packages(prefix):
    """Install folders of Microsoft Store packages for this user (newest first)."""
    try:
        import winreg
        base = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
        found = []
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as key:
            for index in range(winreg.QueryInfoKey(key)[0]):
                name = winreg.EnumKey(key, index)
                if name.startswith(prefix):
                    with winreg.OpenKey(key, name) as package:
                        found.append((_numbers(name.split("_")[1]), Path(winreg.QueryValueEx(package, "PackageRootFolder")[0])))
        return [folder for _version, folder in sorted(found, reverse=True)]
    except (ImportError, OSError, IndexError):
        return []


def _claude_code(root, tails):
    """<Claude data>/claude-code/<version>[/<hash>]/<tail>, newest version first."""
    tree = root / "claude-code"
    found = [path for tail in tails for pattern in ("*/" + tail, "*/*/" + tail) for path in tree.glob(pattern)]
    return sorted(found, key=lambda path: _numbers(path.relative_to(tree).parts[0]), reverse=True)


def app_bundled(name, home=None):
    """Copies of the claude / codex program that come inside the desktop apps, best first."""
    home = Path.home() if home is None else Path(home)
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
        roaming = Path(os.environ.get("APPDATA") or home / "AppData/Roaming")
        if name == "codex":
            copies = sorted(local.glob("OpenAI/Codex/bin/*/codex.exe"), key=lambda path: path.stat().st_mtime, reverse=True)
            return [folder / "app/resources/codex.exe" for folder in _store_packages("OpenAI.Codex_")] + copies
        if name == "claude":
            roots = [roaming / "Claude", *local.glob("Packages/Claude_*/LocalCache/Roaming/Claude")]
            return [path for root in roots for path in _claude_code(root, ["claude.exe"])]
    elif sys.platform == "darwin":
        if name == "codex":
            return [base / app / "Contents/Resources/codex" for app in ("Codex.app", "ChatGPT.app")
                    for base in (Path("/Applications"), home / "Applications")]
        if name == "claude":
            return _claude_code(home / "Library/Application Support/Claude", ["claude.app/Contents/MacOS/claude", "claude"])
    return []


def claude_app_installed(home=None):
    """The Claude desktop app is on this machine; its command-line program only appears after the Code tab is used."""
    home = Path.home() if home is None else Path(home)
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
        return (local / "AnthropicClaude/claude.exe").is_file() or any(local.glob("AnthropicClaude/app-*/claude.exe")) \
            or any(local.glob("Packages/Claude_*"))
    if sys.platform == "darwin":
        return any((base / "Claude.app").is_dir() for base in (Path("/Applications"), home / "Applications"))
    return False


_RUNS = {}


def _runs(path):
    """A copy inside an app counts only if this machine lets another program start it."""
    key = (str(path), path.stat().st_mtime)
    if key not in _RUNS:
        try:
            _RUNS[key] = subprocess.run([str(path), "--version"], capture_output=True, timeout=20, stdin=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _RUNS[key] = False
    return _RUNS[key]


def executable(name):
    found = shutil.which(name)
    if found:
        return found
    names = [name, name + ".exe", name + ".cmd"] if os.name == "nt" else [name]
    for folder in extra_bins():
        for filename in names:
            path = folder / filename
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    for path in app_bundled(name):
        try:
            if path.is_file() and _runs(path):
                return str(path)
        except OSError:
            continue
    return None


def from_app(name, path):
    """True when `path` is the copy inside the desktop app."""
    return any(str(item) == str(path) for item in app_bundled(name))


def environment(command):
    """Keep a CLI's sibling node visible to scripts installed by npm or a node manager."""
    folder = Path(command).parent
    bins = [str(path) for path in (folder, *extra_bins()) if path.is_absolute() and path.is_dir()]
    original = os.environ.get("PATH")
    return {**os.environ, "PATH": os.pathsep.join(dict.fromkeys(bins + ([original] if original else [])))}
