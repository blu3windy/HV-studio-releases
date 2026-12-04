"""Build the hosted UI: one self-contained web/index.html (all studio-*.js inlined) that talks to the local agent.

    python build_web.py [--out web] [--setup-url https://.../CloneStudio-Setup.zip] [--agent http://127.0.0.1:8780]

Upload web/index.html to the company domain (any static host).  Nothing else is needed on the web side.
"""
import argparse
import base64
import json
import os
import re

import web_access

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "web"))
    ap.add_argument("--setup-url", default="")
    ap.add_argument("--agent", default="http://127.0.0.1:8780")
    a = ap.parse_args()
    html = open(os.path.join(HERE, "index.html"), encoding="utf-8").read()

    def inline(m):
        path = os.path.join(HERE, m.group(1))
        if m.group(1) == "studio-schema.js":   # generated from categories.py (single source of truth)
            import categories
            js = categories.schema_js()
        else:
            js = open(path, encoding="utf-8").read().replace("</script", "<\\/script")
            if m.group(1) == "studio-muse-setup.js":
                with open(os.path.join(HERE, "assets", "support-avatar.png"), "rb") as avatar:
                    js = js.replace("/ui-assets/support-avatar.png", "data:image/png;base64," + base64.b64encode(avatar.read()).decode("ascii"))
        return "<script>/* " + m.group(1) + " */\n" + js + "\n</script>"

    html, n = re.subn(r'<script src="/([^"?]+\.js)(?:\?[^"]*)?"></script>', inline, html)
    boot = open(os.path.join(HERE, "web_bootstrap.js"), encoding="utf-8").read().replace("</script", "<\\/script")
    build = json.dumps({"agent": a.agent, "setupUrl": a.setup_url, "minAgent": web_access.AGENT_VERSION})
    head = ('<meta name="referrer" content="origin">\n<script>window.STUDIO_BUILD=' + build + ";</script>\n<script>\n" + boot + "\n</script>\n")
    marker = '<meta name="viewport" content="width=device-width,initial-scale=1">'
    assert html.count(marker) == 1, "viewport meta not found"
    html = html.replace(marker, marker + "\n" + head, 1)
    left = re.findall(r'<script src="[^"]+"', html)
    assert not left, "external scripts left: %s" % left
    os.makedirs(a.out, exist_ok=True)
    out = os.path.join(a.out, "index.html")
    open(out, "w", encoding="utf-8").write(html)
    print(f"built {out}: inlined {n} scripts, {len(html)//1024} KB, agent {a.agent}, min agent v{web_access.AGENT_VERSION}")


if __name__ == "__main__":
    main()
