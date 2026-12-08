"""Write the per-session launchd job for the installed Mac app."""
import hashlib
import os
from pathlib import Path
import plistlib
import sys


def label_for(home):
    digest = hashlib.sha256(os.fsencode(Path(home).resolve())).hexdigest()[:16]
    return "com.clonestudio.agent." + digest


def configuration(home, python, port):
    home = Path(home).resolve()
    runtime = Path(python).parents[2]
    app = home / "app"
    env = {key: os.environ[key] for key in (
        "HOME", "CLONE_STUDIO_BG_MODEL", "CLONE_STUDIO_AGENT_PORT",
        "CLONE_STUDIO_NO_AUTOINDEX", "CLONE_STUDIO_SKILLS",
    ) if key in os.environ}
    env.update(
        CLONE_STUDIO_HOME=str(home), CLONE_STUDIO_PORT=str(port), CLONE_STUDIO_LAUNCHD="1",
        PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
        PATH=str(runtime / "bin") + ":/usr/bin:/bin:/usr/sbin:/sbin",
    )
    if "/AppTranslocation/" in str(python):
        print("CANH BAO: HV Studio dang chay tu ~/Downloads (AppTranslocation). Hay keo app vao /Applications de on dinh lau dai.", flush=True)
    return {
        "Label": label_for(home),
        "ProgramArguments": [str(python), "-u", str(app / "server.py")],
        "WorkingDirectory": str(app),
        "EnvironmentVariables": env,
        "StandardOutPath": str(home / "agent.log"),
        "StandardErrorPath": str(home / "agent.log"),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 5,
    }


if __name__ == "__main__":
    home, python, port = sys.argv[1:]
    target = Path(home) / "agent.plist"
    pending = target.with_suffix(".tmp")
    pending.write_bytes(plistlib.dumps(configuration(home, python, port)))
    pending.replace(target)
