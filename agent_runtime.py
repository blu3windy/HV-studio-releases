"""Find agent CLIs and their dependencies when Studio starts outside a terminal."""
import os
from pathlib import Path
import re
import shutil
import sys


def _node_bins(tree, pattern):
    def version(path):
        return tuple(map(int, re.findall(r"\d+", str(path.relative_to(tree))))) or (0,)

    return sorted(tree.glob(pattern), key=version, reverse=True)


def extra_bins(home=None):
    home = Path.home() if home is None else Path(home)
    if os.name == "nt":
        return [home / ".local/bin", home / ".agy/bin"] + [Path(value) / suffix for key, suffix in (
            ("LOCALAPPDATA", "Microsoft/WinGet/Links"), ("LOCALAPPDATA", "agy/bin"),
            ("LOCALAPPDATA", "Volta/bin"),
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


def executable(name):
    found = shutil.which(name)
    if found:
        return found
    names = [name, name + ".exe", name + ".cmd"] if os.name == "nt" else [name]
    folders = extra_bins()
    if sys.platform == "darwin" and name == "codex":
        folders.extend(base / "Codex.app/Contents/Resources" for base in (Path("/Applications"), Path.home() / "Applications"))
    for folder in folders:
        for filename in names:
            path = folder / filename
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def environment(command):
    """Keep a CLI's sibling node visible to scripts installed by npm or a node manager."""
    folder = Path(command).parent
    bins = [str(path) for path in (folder, *extra_bins()) if path.is_absolute() and path.is_dir()]
    original = os.environ.get("PATH")
    return {**os.environ, "PATH": os.pathsep.join(dict.fromkeys(bins + ([original] if original else [])))}
