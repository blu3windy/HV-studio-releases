"""Bộ skill đi kèm app: mỗi thư mục trong skills/ là một skill; bản cài tự đặt chúng vào nơi Claude / Codex / Antigravity nhận.

    python agent_kit.py list
    python agent_kit.py add <tên skill hoặc thư mục> [--public]   # đưa một skill đang có trên máy này vào bộ cài
    python agent_kit.py sync [--home <thư mục>] [--force]         # cài / cập nhật skill cho agent trên máy này
    python agent_kit.py check                                     # soát phần phát công khai

Trong skill, chỗ khác nhau giữa các máy viết bằng {{STUDIO_APP}} {{STUDIO_DATA}} {{STUDIO_WORKSPACE}} {{STUDIO_PY}}
{{STUDIO_URL}} {{SKILLS_DIR}}; lúc cài được thay bằng đường dẫn thật. Tài khoản, sản phẩm, link: data/ho-so-may.md.
Skill mặc định CHỈ nằm trong file cài. Muốn đi theo bản cập nhật (kho công khai) thì phải ghi tên vào skills/kit.json.
An toàn: skill người dùng đã có sẵn hoặc đã tự sửa thì giữ nguyên, không ghi đè.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import threading
import time
from pathlib import Path

import agent_runtime

HERE = Path(__file__).resolve().parent
SKILLS = HERE / "skills"
MARKER = ".clone-studio-skill.json"
PROFILE = "ho-so-may.md"
RENAMED = {"spy-ads": "kho-sang-tao"}   # tên cũ -> tên mới: dọn bản cũ do chính app cài, người dùng đã sửa thì để nguyên
TEXT = {".md", ".txt", ".json", ".py", ".ps1", ".sh", ".mjs", ".js", ".cjs", ".ts", ".yaml", ".yml", ".html", ".css"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SKIP_COPY = ("__pycache__", "*.pyc", ".git", "node_modules", ".env", ".env.*", "*.log", ".DS_Store", MARKER)
BIG = 15 * 1024 * 1024
BLOCK_START = "<!-- clone-studio-kit:start (tự sinh, đừng sửa trong khối này) -->"
BLOCK_END = "<!-- clone-studio-kit:end -->"

# khóa / mật khẩu thật: không bao giờ cho vào bộ cài
SECRETS = {
    "khóa API": r"\b(sk-[A-Za-z0-9_-]{24,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|xox[bapr]-[A-Za-z0-9-]{20,})",
    "token Meta": r"\bEAA[A-Za-z0-9]{60,}",
    "khóa riêng": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
}
# thông tin riêng của máy / tài khoản: được nằm trong file cài, không được lên kho công khai
PRIVATE = {
    "tài khoản quảng cáo": r"\bact_\d{8,}",
    "mã số dài (camp/page/pixel)": r"(?<![\w/=.-])\d{15,18}(?![\w.-])",
    "đường dẫn riêng của máy": r"[A-Za-z]:[/\\]+(?:Users[/\\]+(?!<)[\w.-]+|CreativeVideoFactory|Abera Work)",
    "IP Tailscale": r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b",
    "tên thương hiệu riêng": r"(?i)\b(abera|belani|nelupure)\b",
}
# số mẫu trong ví dụ, không phải mã thật
EXAMPLES = {"1234567890123456"}


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def kit_skills(skills=SKILLS):
    skills = Path(skills)
    if not skills.is_dir():
        return []
    return sorted(p for p in skills.iterdir() if p.is_dir() and NAME.match(p.name) and (p / "SKILL.md").is_file())


def public_names(skills=SKILLS):
    return set(_read_json(Path(skills) / "kit.json", {}).get("public", []))


def set_public(name, public, skills=SKILLS):
    names = public_names(skills)
    names.add(name) if public else names.discard(name)
    (Path(skills) / "kit.json").write_text(json.dumps({"public": sorted(names)}, indent=2) + "\n", encoding="utf-8")


def _files(folder):
    for path in sorted(Path(folder).rglob("*")):
        relative = path.relative_to(folder)
        if path.is_file() and "__pycache__" not in relative.parts and path.suffix != ".pyc" and path.name != MARKER:
            yield relative.as_posix(), path


def retire(destination):
    """Gỡ một skill tên cũ, chỉ khi đúng là bản app đã cài và chưa ai đụng vào (không thiếu, không thêm, không sửa)."""
    old = _read_json(destination / MARKER, {}).get("files")
    if not old or {r: _digest(p.read_bytes()) for r, p in _files(destination)} != old:
        return
    shutil.rmtree(destination, ignore_errors=True)


def description(skill):
    """Dòng mô tả trong phần đầu SKILL.md (agent dựa vào đó để biết khi nào dùng)."""
    text = (Path(skill) / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace")
    head = re.match(r"\s*---\r?\n(.*?)\r?\n---", text, re.S)
    if not head:
        return ""
    lines = head[1].splitlines()
    for index, line in enumerate(lines):
        if line.startswith("description:"):
            value = line.split(":", 1)[1].strip()
            if value in ("", ">", "|", ">-", "|-"):
                rest = []
                for more in lines[index + 1:]:
                    if more and not more[0].isspace():
                        break
                    rest.append(more.strip())
                value = " ".join(rest)
            return value.strip().strip("\"'").strip()
    return ""


def targets(home, real=True):
    """Nơi từng agent đọc skill. Claude luôn có; agent khác chỉ khi máy có cài."""
    home = Path(home)
    config = os.environ.get("CLAUDE_CONFIG_DIR") if real else None
    found = [("Claude", (Path(config) if config else home / ".claude") / "skills")]
    if (home / ".codex").is_dir() or (real and agent_runtime.executable("codex")):
        found.append(("Codex", home / ".agents" / "skills"))
    if (home / ".gemini" / "antigravity").is_dir() or (real and agent_runtime.executable("agy")):
        found.append(("Antigravity", home / ".gemini" / "antigravity" / "skills"))
    if (home / ".gemini").is_dir():
        found.append(("Gemini", home / ".gemini" / "skills"))
    return found


def write_runner(data):
    """Lệnh chạy Python + FFmpeg đi kèm app, để agent gọi được helper trên máy không cài gì thêm."""
    data = Path(data)
    data.mkdir(parents=True, exist_ok=True)
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    ffmpeg = shutil.which("ffmpeg")
    folder = str(Path(ffmpeg).parent) if ffmpeg else ""
    if os.name == "nt":
        runner = data / "studio-py.cmd"
        lines = ["@echo off", "chcp 65001 >nul", 'set "PYTHONIOENCODING=utf-8"']
        if folder:
            lines.append('set "PATH=' + folder + ';%PATH%"')
        lines += ['"' + str(python) + '" %*', "exit /b %errorlevel%"]
        runner.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
        return '& "' + runner.as_posix() + '"'
    runner = data / "studio-py.sh"
    py_str = str(python)
    lines = ["#!/bin/sh", "export PYTHONIOENCODING=utf-8"]
    if folder and "/AppTranslocation/" not in folder:
        lines.append('export PATH=' + shlex.quote(folder) + ':"$PATH"')
    if "/AppTranslocation/" in py_str:
        # Không ghi cứng đường dẫn tạm AppTranslocation (UUID đổi mỗi lần mở); dò động lúc chạy
        lines += [
            'for cand in "/Applications/HV Studio.app/Contents/Resources/runtime/python/bin/python3" "/Applications/Clone Studio.app/Contents/Resources/runtime/python/bin/python3" "$HOME/Applications/HV Studio.app/Contents/Resources/runtime/python/bin/python3"; do',
            '  [ -x "$cand" ] && exec "$cand" "$@"',
            'done',
            'exec python3 "$@"',
        ]
    else:
        lines.append('if [ -x ' + shlex.quote(py_str) + ' ]; then exec ' + shlex.quote(py_str) + ' "$@"; else exec python3 "$@"; fi')
    runner.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    runner.chmod(0o755)
    return '"' + str(runner) + '"'


def render(data, values):
    if b"{{STUDIO_" not in data and b"{{SKILLS_DIR}}" not in data:
        return data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text.encode("utf-8")


def install_one(source, destination, values, force=False, backup=None):
    """Trả về: installed | updated | same | kept-yours (đã có sẵn) | kept-edited (người dùng đã sửa)."""
    source, destination = Path(source), Path(destination)
    wanted = {}
    for relative, path in _files(source):
        data = path.read_bytes()
        wanted[relative] = render(data, values) if path.suffix.lower() in TEXT else data
    existed = destination.exists()
    old = _read_json(destination / MARKER, {}).get("files") if existed else None
    if existed:
        mine = old is not None and all((destination / r).is_file() and _digest((destination / r).read_bytes()) == h
                                       for r, h in old.items())
        if mine and old == {r: _digest(d) for r, d in wanted.items()}:
            return "same"
        # file người dùng tự thêm trùng tên với file mới của bộ cài cũng là "đã sửa"
        clash = mine and any(r not in old and (destination / r).is_file() and (destination / r).read_bytes() != d
                             for r, d in wanted.items())
        if not mine or clash:
            if not force:
                return "kept-yours" if old is None else "kept-edited"
            if backup:
                shutil.copytree(destination, Path(backup) / (destination.name + "-" + time.strftime("%Y%m%d-%H%M%S")),
                                dirs_exist_ok=True)
    for relative, data in wanted.items():
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if target.suffix == ".sh" and os.name != "nt":
            target.chmod(0o755)
    for relative in set(old or {}) - set(wanted):
        (destination / relative).unlink(missing_ok=True)
    (destination / MARKER).write_text(json.dumps({"files": {r: _digest(d) for r, d in wanted.items()}}, indent=1),
                                      encoding="utf-8")
    return "updated" if existed else "installed"


PROFILE_TEMPLATE = """# Hồ sơ máy này (sản phẩm và tài khoản)

Agent đọc file này trước các việc gắn với sản phẩm / tài khoản. Ô trống: agent hỏi một lần rồi điền vào.
Không ghi mật khẩu, token hay số thẻ vào đây. Bản cập nhật và cài lại không đụng file này.

## Sản phẩm
- Tên sản phẩm:
- Thư mục tư liệu (trong kho):
- Mô tả bao bì, công dụng được phép nói:
- Giá / combo:
- Link bán hàng:
- Thị trường, ngôn ngữ, giọng đọc:

## Quảng cáo
- Ad account:
- Page / Instagram:
- Pixel:
- Quy tắc đặt tên chiến dịch:
- Target chuẩn:
- Mốc chỉ số (CTR, CPC, CPA trần):

## Máy
- Hồ sơ Chrome dùng cho Muse / quảng cáo:
- Nơi lưu báo cáo:
"""


def _workspace_block(app, data, url, skills):
    rows = ["## HV Studio trên máy này",
            "- App: `" + app + "` · dữ liệu: `" + data + "` · mở: " + url,
            "- Sản phẩm và tài khoản của máy này: `" + data + "/" + PROFILE + "` (đọc trước khi làm việc gắn tài khoản).",
            "- Làm hoặc sửa video: theo skill `studio-rules`.",
            "", "### Skill đi kèm (đọc SKILL.md của skill khi việc khớp mô tả)"]
    for name, folder, text in skills:
        rows.append("- **" + name + "** (`" + folder + "/SKILL.md`): " + (text[:220] + "…" if len(text) > 220 else text))
    return BLOCK_START + "\n" + "\n".join(rows) + "\n" + BLOCK_END


def map_workspace(workspace, block):
    """Ghi bảng chỉ đường vào CLAUDE.md (Claude) và AGENTS.md (Codex, Antigravity) của kho, giữ nguyên chữ người dùng."""
    import workspace_map
    written = []
    header = "# Kho làm video\n\nCó WORKSPACE-MAP.md thì đọc trước.\n"
    old = [t.strip() for t in (workspace_map.CLAUDE_MD, *workspace_map.OLD_CLAUDE_MDS)]   # tự ghi cho kho không có mã nguồn: đường dẫn trong đó sai
    for name in ("CLAUDE.md", "AGENTS.md"):
        path = Path(workspace) / name
        try:
            text = path.read_text(encoding="utf-8-sig") if path.exists() else header
            developer = next((t for t in old if text.startswith(t)), "")
            if developer and not (Path(workspace) / "PROJECTS" / "clone-studio").is_dir():
                text = header + text[len(developer):]
            if BLOCK_START in text and BLOCK_END in text:
                new = text[:text.index(BLOCK_START)] + block + text[text.index(BLOCK_END) + len(BLOCK_END):]
            else:
                new = text.rstrip("\n") + "\n\n" + block + "\n"
            if not path.exists() or new != text:
                path.write_text(new, encoding="utf-8")
            written.append(name)
        except (OSError, UnicodeError):
            continue
    return written


def sync(app=HERE, home=None, workspace=None, port=8780, force=False):
    app = Path(app).resolve()
    real = home is None and not os.environ.get("CLONE_STUDIO_AGENT_HOME")
    home = Path(home or os.environ.get("CLONE_STUDIO_AGENT_HOME") or Path.home())
    data = app / "data"
    skills = kit_skills(app / "skills")
    report = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "agents": {}, "errors": []}
    if not skills:
        return report
    command = write_runner(data)
    profile = data / PROFILE
    if not profile.exists():
        profile.write_text(PROFILE_TEMPLATE, encoding="utf-8")
    url = "http://127.0.0.1:" + str(port)
    base = {"STUDIO_APP": app.as_posix(), "STUDIO_DATA": data.as_posix(), "STUDIO_URL": url, "STUDIO_PY": command,
            "STUDIO_WORKSPACE": Path(workspace or app.parent.parent).resolve().as_posix()}
    listing = []
    for agent, folder in targets(home, real):
        results = report["agents"].setdefault(agent, {"folder": folder.as_posix(), "skills": {}})["skills"]
        values = dict(base, SKILLS_DIR=folder.as_posix())
        for skill in skills:
            try:
                results[skill.name] = install_one(skill, folder / skill.name, values, force,
                                                  home / ".clone-studio-backup" / agent)
            except OSError as error:
                report["errors"].append(agent + "/" + skill.name + ": " + str(error)[:200])
        for former, current in RENAMED.items():
            if any(s.name == current for s in skills) and not any(s.name == former for s in skills):
                retire(folder / former)
        if agent == "Claude":
            listing = [(s.name, (folder / s.name).as_posix(), description(s)) for s in skills]
    if workspace and Path(workspace).is_dir():
        report["workspace"] = map_workspace(workspace, _workspace_block(base["STUDIO_APP"], base["STUDIO_DATA"], url, listing))
    (data / "agent_kit_status.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def wanted_at_start():
    """Chỉ bản cài (launcher đặt CLONE_STUDIO_HOME) tự cài skill; bản chạy từ mã nguồn không tự đụng vào máy người viết skill."""
    switch = os.environ.get("CLONE_STUDIO_SKILLS")
    return switch == "1" or (switch != "0" and bool(os.environ.get("CLONE_STUDIO_HOME")))


_sync_running = threading.Lock()


def start(workspace, port):
    if not wanted_at_start() or not _sync_running.acquire(blocking=False):
        return None

    def work():
        try:
            report = sync(workspace=workspace, port=port)
            done = {a: sum(v in ("installed", "updated") for v in r["skills"].values()) for a, r in report["agents"].items()}
            print("Skill cho agent:", done, "| lỗi:", len(report["errors"]), flush=True)
        except Exception as error:   # skill hỏng không được làm app không mở
            print("Skill cho agent: chưa cài được:", error, flush=True)
        finally:
            _sync_running.release()

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread


def scan(folder, patterns):
    found = []
    for relative, path in _files(folder):
        if path.suffix.lower() not in TEXT:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in patterns.items():
            hits = {m.group(0) for m in re.finditer(pattern, text)} - EXAMPLES
            if hits:
                found.append((relative, label, len(hits)))
    return found


def check_public(skills=SKILLS):
    """Những thứ không được phép lên kho công khai trong các skill đánh dấu công khai."""
    names = public_names(skills)
    return [(s.name, *item) for s in kit_skills(skills) if s.name in names for item in scan(s, {**SECRETS, **PRIVATE})]


def templatize(text, app=HERE, home=None):
    """Đổi đường dẫn của máy này thành chỗ điền, để skill chạy được trên máy khác."""
    home = Path(home or Path.home())
    sep = r"[/\\]+"

    def literal(path):
        return sep.join(re.escape(part) for part in re.split(r"[/\\]+", str(path).rstrip("/\\")))

    app = Path(app).resolve()
    anywhere = r"[A-Za-z]:" + sep + "CreativeVideoFactory"
    studio = "(?:" + literal(app) + "|" + anywhere + sep + "PROJECTS" + sep + "clone-studio)"
    rules = [(studio + sep + "data", "{{STUDIO_DATA}}"), (studio, "{{STUDIO_APP}}"), (anywhere, "{{STUDIO_WORKSPACE}}")]
    rules += [(literal(home / name / "skills"), "{{SKILLS_DIR}}") for name in (".claude", ".agents")]
    for pattern, token in rules:
        text = re.sub(pattern, token, text, flags=re.I)
    return re.sub(r'(?<![\w/\\.-])python3?(?:\.exe)? (?="\{\{STUDIO_APP\}\})', "{{STUDIO_PY}} ", text)


def find_skill(value, home=None):
    path = Path(value).expanduser()
    if (path / "SKILL.md").is_file():
        return path.resolve()
    home = Path(home or Path.home())
    for base in (".claude", ".agents", ".gemini", ".gemini/antigravity"):
        candidate = home / base / "skills" / value
        if (candidate / "SKILL.md").is_file():
            return candidate
    raise ValueError("Không thấy skill '" + value + "' (cần thư mục có SKILL.md).")


def add(value, public=False, skills=SKILLS, home=None):
    """Chép một skill vào bộ cài (ghi đè bản cùng tên trong kho). Trả về (tên, cảnh báo)."""
    source = find_skill(value, home)
    name = source.name
    if not NAME.match(name):
        raise ValueError("Tên thư mục skill chỉ gồm chữ, số, dấu . _ -")
    secrets = scan(source, SECRETS)
    if secrets:
        raise ValueError("Skill có khóa / mật khẩu, không đưa vào bộ cài: " + ", ".join(f + " (" + w + ")" for f, w, _ in secrets))
    skills = Path(skills)
    target = skills / name
    if source.resolve() == target.resolve():
        raise ValueError("Skill này đã nằm trong bộ cài.")
    staging = skills / ("." + name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(source, staging, ignore=shutil.ignore_patterns(*SKIP_COPY))
    warnings = []
    for relative, path in list(_files(staging)):
        if path.stat().st_size > BIG:
            warnings.append("bỏ file quá lớn: " + relative)
            path.unlink()
        elif path.suffix.lower() in TEXT:
            raw = path.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            new = templatize(text, home=home)
            if new != text:
                path.write_bytes(new.encode("utf-8"))
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    private = scan(target, PRIVATE)
    warnings += [relative + ": còn " + label + " (" + str(count) + ")" for relative, label, count in private]
    if public and private:
        warnings.append("KHÔNG đánh dấu công khai vì còn thông tin riêng; skill chỉ nằm trong file cài.")
        public = False
    set_public(name, public or (name in public_names(skills) and not private), skills)
    return name, warnings


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("check")
    adding = commands.add_parser("add")
    adding.add_argument("skill", nargs="+")
    adding.add_argument("--public", action="store_true", help="cho đi theo bản cập nhật (kho công khai)")
    syncing = commands.add_parser("sync")
    syncing.add_argument("--home")
    syncing.add_argument("--workspace")
    syncing.add_argument("--force", action="store_true", help="ghi đè cả skill đã có (bản cũ được sao lưu)")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            public = public_names()
            for skill in kit_skills():
                size = sum(p.stat().st_size for _, p in _files(skill))
                print(f"{skill.name:24} {'công khai' if skill.name in public else 'chỉ file cài':13} {size // 1024:>6} KB")
        elif args.command == "check":
            found = check_public()
            for item in found:
                print("%s/%s: %s (%d)" % item)
            print("Phần công khai sạch." if not found else f"Còn {len(found)} chỗ phải sửa.")
            return 1 if found else 0
        elif args.command == "add":
            for value in args.skill:
                name, warnings = add(value, args.public)
                print("Đã thêm:", name, "(công khai)" if name in public_names() else "(chỉ file cài)")
                for line in warnings:
                    print("   !", line)
        else:
            report = sync(home=args.home, workspace=args.workspace, force=args.force)
            print(json.dumps(report, ensure_ascii=False, indent=1))
            return 1 if report["errors"] else 0
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
