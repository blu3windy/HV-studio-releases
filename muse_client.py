"""Client for the Clone Studio muse API (stdlib only; run this ON the muse machine).
  set STUDIO_URL=http://<studio-tailscale-ip>:8781      set STUDIO_TOKEN=<token from the studio's "Kết nối Muse" panel>
  python muse_client.py ping
  python muse_client.py list                       -> pending jobs (id, duration, type, text, notes)
  python muse_client.py job  <id>                  -> full job JSON (includes "instruction")
  python muse_client.py frames <id> [outdir]       -> downloads the 3 frames of the scene
  python muse_client.py result <id> result.json    -> post prompts/flow (JSON with image_prompt, video_prompt, negative_prompt, flow[])
  python muse_client.py upload <id> file.png|mp4   -> send a generated image/video; it appears in the studio library ("AI tạo")
"""
import json
import os
import sys
import urllib.parse
import urllib.request

URL = os.environ.get("STUDIO_URL", "").rstrip("/")
TOKEN = os.environ.get("STUDIO_TOKEN", "")


def call(method, path, data=None, headers=None):
    h = {"X-Studio-Token": TOKEN, **(headers or {})}
    req = urllib.request.Request(URL + path, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read(), r.headers.get("Content-Type", "")


def main(a):
    if not URL or not TOKEN:
        sys.exit("Set STUDIO_URL and STUDIO_TOKEN first")
    cmd = a[0] if a else ""
    if cmd in ("ping", "list"):
        print(call("GET", "/agent/ping" if cmd == "ping" else "/agent/jobs")[0].decode())
    elif cmd == "job":
        print(call("GET", f"/agent/job/{a[1]}")[0].decode())
    elif cmd == "frames":
        out = a[2] if len(a) > 2 else "."
        os.makedirs(out, exist_ok=True)
        for f in json.loads(call("GET", f"/agent/job/{a[1]}")[0])["frames"]:
            open(os.path.join(out, f), "wb").write(call("GET", f"/agent/frame/{f}")[0])
            print("saved", os.path.join(out, f))
    elif cmd == "result":
        print(call("POST", f"/agent/job/{a[1]}/result", open(a[2], "rb").read(), {"Content-Type": "application/json"})[0].decode())
    elif cmd == "upload":
        name = os.path.basename(a[2])
        print(call("POST", f"/agent/job/{a[1]}/upload", open(a[2], "rb").read(), {"X-Filename": urllib.parse.quote(name)})[0].decode())
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
