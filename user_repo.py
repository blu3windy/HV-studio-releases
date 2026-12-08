# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
# Unauthorized copying, modification, rebranding, redistribution, or license bypass is strictly prohibited.
"""Bản cài là một repo Git: người dùng tự sửa, tạo nhánh tuỳ ý; "Cập nhật" kéo nhánh phát hành về ghép vào nhánh đang mở.

Cập nhật: tự lưu (commit) chỗ đang sửa → fetch origin/app → merge → kiểm app còn chạy được → cài thư viện nếu đổi.
Đụng nhau hoặc bản ghép không chạy: trả về đúng như trước khi bấm, kèm prompt để nhờ AI ghép. Không bao giờ xoá nhánh
hay commit của người dùng. data/, out/, build/, studio_paths.json nằm ngoài Git.

Chỉ bật khi có file đánh dấu .git/clonestudio-user (bộ cài tạo). Repo mã nguồn của người phát triển không dính vào đây.
Bộ cài mới cài đè lên bản đã có: python app-moi/user_repo.py merge-from <app> <app-moi>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import updater

MARKER = ".git/clonestudio-user"
BRANCH = "app"                      # nhánh phát hành trên kho
UPSTREAM = "origin/" + BRANCH
IDENTITY = ("-c", "user.name=HV Studio", "-c", "user.email=app@clonestudio.local", "-c", "commit.gpgsign=false")


class NeedsHelp(ValueError):
    """Không tự làm tiếp được; .prompt là lời nhờ AI trên máy người dùng."""

    def __init__(self, message, prompt=""):
        super().__init__(message)
        self.prompt = prompt


def is_user_repo(here):
    return (Path(here) / MARKER).is_file()


def git_exe(here):
    """Git đi kèm bộ cài (runtime/git, cạnh thư mục app); không có thì Git của máy."""
    for found in sorted((Path(here).resolve().parent / "runtime" / "git").glob("*/bin/git.exe")):
        return str(found)
    found = shutil.which("git")
    if not found:
        raise ValueError("Thiếu Git đi kèm. Chạy lại file cài đặt HV Studio.")
    return found


def _run(here, *args, timeout=60):
    here = Path(here).resolve()
    exe = git_exe(here)
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GCM_INTERACTIVE": "never"}
    env["PATH"] = str(Path(exe).parent) + os.pathsep + env.get("PATH", "")
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run([exe, "-c", "safe.directory=" + here.as_posix(), "-c", "core.autocrlf=false",
                           "-c", "core.quotepath=false", *args], cwd=here, env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout, **options)


def git(here, *args, timeout=60):
    result = _run(here, *args, timeout=timeout)
    if result.returncode:
        raise ValueError("Git: " + ((result.stderr.strip() or result.stdout.strip())[-600:] or "mã lỗi %d" % result.returncode))
    return result.stdout.strip()


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def changed_files(here):
    out = _run(here, "status", "--porcelain", "--untracked-files=all").stdout
    return [line[3:].strip().strip('"') for line in out.splitlines() if line.strip()]


def info(here):
    here = Path(here)
    manifest = _read(here / "app_version.json")
    data = {"version": manifest.get("version", "?"), "channel": BRANCH, "git_available": False, "user_repo": True,
            "source": "repo", "dirty": False,
            "auto_update": bool(_read(here / "data" / "machine_settings.json").get("auto_update", True))}
    try:
        commit = git(here, "rev-parse", "HEAD")
        feed = updater.feed_url(here) or git(here, "remote", "get-url", "origin")
        data.update(branch=git(here, "branch", "--show-current"), commit=commit, short_commit=commit[:8],
                    edited=len(changed_files(here)), feed=feed,
                    has_license_key=bool(updater.get_license_key(here)),
                    license_required=bool(updater.gateway_base(here)))
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        data["error"] = str(error)
    return data


def _version_at(here, ref):
    try:
        return str(json.loads(git(here, "show", ref + ":app_version.json").lstrip("﻿"))["version"])
    except (ValueError, KeyError):
        return "?"


def fetch_bundle(here, bundle_url):
    """Tải git bundle qua cổng Cloudflare có License Key và nạp vào refs/remotes/origin/app."""
    data = updater._fetch(bundle_url, updater.LIMIT, here=here, timeout=180)
    with tempfile.NamedTemporaryFile(prefix="hv-ota-", suffix=".bundle", delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        git(here, "fetch", "--no-tags", tmp_path, "+refs/heads/%s:refs/remotes/%s" % (BRANCH, UPSTREAM), timeout=180)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
    return git(here, "rev-parse", UPSTREAM)


def check(here):
    feed = updater.feed_url(here)
    if updater.is_gateway(feed, here) and not os.environ.get("CLONE_STUDIO_DIRECT_GIT"):
        feed_info = updater.check(here)
        latest_commit = str(feed_info.get("commit") or "").strip()
        available = bool(feed_info.get("available"))
        if latest_commit and len(latest_commit) >= 7:
            if _run(here, "merge-base", "--is-ancestor", latest_commit, "HEAD").returncode == 0:
                available = False
        return {**info(here), "available": available, "can_update": available, "behind": int(available), "ahead": 0,
                "needs_installer": False, "latest_commit": latest_commit or feed_info.get("sha256") or UPSTREAM,
                "latest_version": feed_info["latest_version"], "bundle": feed_info.get("bundle", ""),
                "notes": feed_info.get("notes", "")}
    try:
        git(here, "fetch", "--no-tags", "origin", "+refs/heads/%s:refs/remotes/%s" % (BRANCH, UPSTREAM), timeout=120)
    except (ValueError, subprocess.TimeoutExpired) as error:
        raise ValueError("Không tải được bản cập nhật. Kiểm tra mạng rồi thử lại. (" + str(error)[-200:] + ")")
    behind = int(git(here, "rev-list", "--count", "HEAD.." + UPSTREAM))
    notes = git(here, "log", "-1", "--format=%b", UPSTREAM) if behind else ""
    return {**info(here), "available": behind > 0, "can_update": behind > 0, "behind": behind, "ahead": 0,
            "needs_installer": False, "latest_commit": git(here, "rev-parse", UPSTREAM),
            "latest_version": _version_at(here, UPSTREAM), "notes": notes.strip()[:500]}


def help_prompt(here, reason, files=(), python=None):
    here = Path(here).resolve()
    lines = ["HV Studio trên máy này có bản mới nhưng chưa tự ghép được vào chỗ tôi đã tự sửa.",
             "Thư mục app (là repo Git): " + here.as_posix(),
             "Git: " + Path(git_exe(here)).as_posix(),
             "Python của app: " + Path(python or sys.executable).as_posix(),
             "Lý do: " + reason]
    if files:
        lines.append("File liên quan: " + ", ".join(files[:20]))
    lines += ["",
              "Hãy làm:",
              "1. Đọc CLAUDE.md trong thư mục app, xem git status, git log và nhánh đang mở.",
              "2. Ghép bản mới: git merge " + UPSTREAM + " . Giải quyết chỗ đụng nhau sao cho tính năng tôi đã thêm vẫn còn"
              " và nhận đủ phần mới. Không xoá nhánh, không git reset --hard, không đụng data/, out/, build/, studio_paths.json.",
              '3. Kiểm: chạy Python của app với -c "import server" trong thư mục app, không được lỗi.',
              "4. Commit, rồi bảo tôi đóng và mở lại HV Studio. Chỗ nào không chắc thì hỏi tôi trước."]
    return "\n".join(lines)


def _ready(here, python):
    git_dir = Path(here) / ".git"
    if any((git_dir / name).exists() for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")):
        raise NeedsHelp("Đang ghép dở từ trước. Nhờ AI hoàn tất rồi bấm cập nhật lại.",
                        help_prompt(here, "đang có một lần ghép/sửa Git làm dở", python=python))
    if not git(here, "branch", "--show-current"):
        raise NeedsHelp("App đang không ở nhánh nào. Nhờ AI chuyển về một nhánh rồi cập nhật.",
                        help_prompt(here, "HEAD đang tách khỏi nhánh", python=python))


def save_mine(here):
    """Chỗ người dùng đang sửa thành một commit trên nhánh đang mở (để ghép được và không bao giờ mất)."""
    files = changed_files(here)
    if not files:
        return []
    git(here, "add", "-A")
    git(here, *IDENTITY, "commit", "--no-verify", "-m", "Chỗ bạn tự sửa (app lưu trước khi cập nhật %s)" % time.strftime("%d/%m/%Y %H:%M"))
    return files


def _move_aside(here, ref):
    """File bản mới sắp thêm mà trên máy đang có ngoài Git (vd skill đi kèm bộ cài): cất sang data/ban-cu để không bị chặn."""
    added = git(here, "diff", "--name-only", "--no-renames", "--diff-filter=A", "HEAD..." + ref).splitlines()
    tracked = set(git(here, "ls-files").splitlines())
    keep = Path(here) / "data" / "ban-cu" / time.strftime("%Y%m%d-%H%M%S")
    for name in added:
        path = Path(here) / name
        if name not in tracked and path.is_file():
            (keep / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(keep / name))


def verify(here, python):
    """App sau khi ghép còn nạp được không (không mở cổng)."""
    env = {**os.environ, "CLONE_STUDIO_NO_AUTOINDEX": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    code = ("import pathlib,subprocess,sys\n"
            "sys.path.insert(0,'.')\n"
            "for p in pathlib.Path('.').glob('*.py'): compile(p.read_bytes(), str(p), 'exec')\n"
            "import server\n")
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    result = subprocess.run([python, "-c", code], cwd=here, env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=180, **options)
    return "" if not result.returncode else (result.stderr.strip() or result.stdout.strip())[-700:]


def pip_install(here, python):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    result = subprocess.run([python, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
                            cwd=here, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, **options)
    return "" if not result.returncode else result.stderr.strip()[-400:]


def merge(here, ref, progress, python=None, *, install_dependencies=True):
    """Ghép ref vào nhánh đang mở. Lỗi ở bước nào cũng trả code về đúng trạng thái trước khi ghép."""
    here, python = Path(here).resolve(), python or sys.executable
    _ready(here, python)
    saved = save_mine(here)
    before = git(here, "rev-parse", "HEAD")
    libraries = lambda: (here / "requirements.txt").read_bytes() if (here / "requirements.txt").exists() else b""
    old_libraries = libraries()
    _move_aside(here, ref)
    progress("installing", "Đang ghép bản mới" + (" (đã lưu %d file bạn sửa)…" % len(saved) if saved else "…"))
    result = _run(here, *IDENTITY, "merge", "--no-edit", "--no-verify", ref, timeout=180)
    if result.returncode:
        files = git(here, "diff", "--name-only", "--diff-filter=U").splitlines()
        _run(here, "merge", "--abort")
        raise NeedsHelp("Bản mới đụng vào chỗ bạn đã sửa" + (" (" + ", ".join(files[:5]) + ")" if files else "") +
                        ". App giữ nguyên bản đang dùng; bấm chép prompt để nhờ AI ghép.",
                        help_prompt(here, "hai bên sửa cùng một chỗ" if files else (result.stderr or result.stdout)[-400:], files, python))
    try:
        if libraries() != old_libraries:
            if not install_dependencies:
                raise ValueError("Bản mới đổi thư viện đi kèm. Studio giữ runtime hiện tại.")
            progress("dependencies", "Đang cài thêm thư viện cho bản mới…")
            problem = pip_install(here, python)
            if problem:
                raise NeedsHelp("Không cài được thư viện của bản mới. App giữ bản cũ; thử lại khi có mạng hoặc dùng bộ cài mới.",
                                help_prompt(here, "pip install lỗi: " + problem, ["requirements.txt"], python))
        progress("installing", "Đang kiểm bản mới…")
        problem = verify(here, python)
        if problem:
            raise NeedsHelp("Ghép xong thì app không chạy được. Đã trả về bản cũ; bấm chép prompt để nhờ AI sửa.",
                            help_prompt(here, "ghép không đụng file nhưng app không nạp được: " + problem, python=python))
    except BaseException:
        git(here, "reset", "--keep", before)
        raise
    return git(here, "rev-parse", "HEAD")


def install(here, found, progress, python=None, *, install_dependencies=True):
    target = found.get("latest_commit") or UPSTREAM
    bundle_url = found.get("bundle") or ""
    if bundle_url:
        has_commit = (target != UPSTREAM and _run(here, "cat-file", "-e", target + "^{commit}").returncode == 0)
        if not has_commit:
            progress("downloading", "Đang tải bản " + str(found.get("latest_version") or "mới") + "…")
            fetched = fetch_bundle(here, bundle_url)
            target = fetched or UPSTREAM
    return merge(here, target, progress, python, install_dependencies=install_dependencies)


def merge_from(app, fresh, progress=None, python=None):
    """Bộ cài mới cài đè lên bản đã có: ghép nhánh phát hành của nó (không cần mạng), rồi thay các file ngoài Git đi kèm."""
    app, fresh = Path(app).resolve(), Path(fresh).resolve()
    git(app, "-c", "safe.directory=*", "fetch", "--no-tags", str(fresh), "refs/remotes/" + UPSTREAM, timeout=180)
    new = git(app, "rev-parse", "FETCH_HEAD")
    if _run(app, "merge-base", "--is-ancestor", UPSTREAM, new).returncode == 0:
        git(app, "update-ref", "refs/remotes/" + UPSTREAM, new)   # để AI ghép được khi đụng nhau, kể cả lúc không có mạng
    if _run(app, "merge-base", "--is-ancestor", new, "HEAD").returncode:
        merge(app, new, progress or (lambda *a: None), python)
    exclude = fresh / ".git" / "info" / "exclude"
    if exclude.is_file():
        tracked = set(git(app, "ls-files").splitlines())
        for line in exclude.read_text(encoding="utf-8").splitlines():
            name = line.strip().lstrip("/")
            if name and not name.startswith("#") and (fresh / name).is_file() and name not in tracked:
                (app / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fresh / name, app / name)
        shutil.copy2(exclude, app / ".git" / "info" / "exclude")


def main(argv):
    if len(argv) != 3 or argv[0] != "merge-from":
        print(__doc__)
        return 2
    try:
        merge_from(argv[1], argv[2])
    except NeedsHelp as error:
        (Path(argv[1]) / "data").mkdir(exist_ok=True)
        (Path(argv[1]) / "data" / "nho-ai-ghep.txt").write_text(error.prompt, encoding="utf-8")
        print(str(error))
        return 3
    except Exception as error:
        print(str(error))
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main(sys.argv[1:]))
