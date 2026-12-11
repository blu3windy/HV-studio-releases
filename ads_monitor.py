"""Read-only Meta Ads monitor for HV Studio (Graph API v21.0).

Stores credentials strictly in local `app/data/ads_config.json` (never committed or
bundled into OTA updates). Only performs GET requests (`ads_read`); never modifies
campaigns, ad sets, ads, or creatives.
"""
import json
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app_manager import atomic, read

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
CONFIG_FILE = DATA_DIR / "ads_config.json"
DASHBOARD_CACHE_FILE = DATA_DIR / "ads_dashboard_cache.json"
GRAPH_BASE = "https://graph.facebook.com/v21.0"

_LOCK = threading.RLock()
_CACHE = {}  # key -> {"ts": float, "data": dict}
CACHE_TTL = 60.0
_LAST_BG_SYNC = 0.0
BG_SYNC_INTERVAL = 300.0  # auto-sync linked ads retention to disk at most every 5 min

VALID_PRESETS = {"today", "yesterday", "last_3d", "last_7d", "last_14d", "last_30d", "maximum"}

LOCALE_MAP = {
    6: "English (US)",
    23: "Spanish",
    24: "English (UK)",
    44: "Vietnamese",
}

GENDER_MAP = {1: "Nam", 2: "Nữ"}


def _norm_account_id(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if s.isdigit():
        return "act_" + s
    return s


def mask_token(tok: str) -> str:
    t = (tok or "").strip()
    if not t:
        return ""
    if len(t) <= 12:
        return "****"
    return t[:6] + "…" + t[-4:]


def _read_env(name: str) -> str:
    import os
    val = (os.environ.get(name) or "").strip()
    if val:
        return val
    for env_file in (HERE.parent / ".env", HERE / ".env"):
        if not env_file.is_file():
            continue
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                if k.strip() == name:
                    return v.strip().strip('"').strip("'")
        except OSError:
            pass
    return ""


def load_config() -> dict:
    cfg = read(CONFIG_FILE, {})
    if not isinstance(cfg, dict):
        cfg = {}
    pt = cfg.get("page_tokens")
    page_tokens = {str(k).strip(): str(v).strip() for k, v in pt.items() if str(k).strip() and str(v).strip()} if isinstance(pt, dict) else {}
    return {
        "account_id": _norm_account_id(str(cfg.get("account_id", "") or "")),
        "access_token": str(cfg.get("access_token", "") or "").strip(),
        "token_expires_at": float(cfg.get("token_expires_at") or 0),
        "page_tokens": page_tokens,
        "name_prefix": str(cfg.get("name_prefix", "") or "").strip(),
        "kpi_cpc_max": float(cfg.get("kpi_cpc_max") or 0.53),
        "kpi_ctr_min": float(cfg.get("kpi_ctr_min") or 1.5),
        "kpi_hook_min": float(cfg.get("kpi_hook_min") or 30.0),
    }


def public_config(cfg: dict = None) -> dict:
    c = cfg or load_config()
    exp = float(c.get("token_expires_at") or 0)
    days_left = round((exp - time.time()) / 86400.0, 1) if exp > 0 else None
    return {
        "account_id": c["account_id"],
        "has_token": bool(c["access_token"]),
        "token_masked": mask_token(c["access_token"]),
        "token_expires_at": exp,
        "token_days_left": days_left,
        "has_app_secret": bool(_read_env("META_APP_ID") and _read_env("META_APP_SECRET")),
        "page_tokens_masked": {pid: mask_token(tok) for pid, tok in (c.get("page_tokens") or {}).items()},
        "name_prefix": c["name_prefix"],
        "kpi_cpc_max": c["kpi_cpc_max"],
        "kpi_ctr_min": c["kpi_ctr_min"],
        "kpi_hook_min": c["kpi_hook_min"],
        "configured": bool(c["account_id"] and c["access_token"]),
    }


def save_config(patch: dict) -> dict:
    with _LOCK:
        cur = load_config()
        if "account_id" in patch:
            cur["account_id"] = _norm_account_id(str(patch["account_id"] or ""))
        if "access_token" in patch and str(patch["access_token"] or "").strip():
            cur["access_token"] = str(patch["access_token"]).strip()
        if "token_expires_at" in patch:
            cur["token_expires_at"] = float(patch["token_expires_at"] or 0)
        if "clear_token" in patch and patch["clear_token"]:
            cur["access_token"] = ""
            cur["token_expires_at"] = 0
        if "page_tokens" in patch and isinstance(patch["page_tokens"], dict):
            pt = dict(cur.get("page_tokens") or {})
            for pid, tok in patch["page_tokens"].items():
                k = str(pid).strip()
                v = str(tok or "").strip()
                if not k:
                    continue
                if v == "__DELETE__":
                    pt.pop(k, None)
                elif v:
                    pt[k] = v
            cur["page_tokens"] = pt
        if "name_prefix" in patch:
            cur["name_prefix"] = str(patch["name_prefix"] or "").strip()
        for k in ("kpi_cpc_max", "kpi_ctr_min", "kpi_hook_min"):
            if k in patch and patch[k] not in ("", None):
                cur[k] = float(patch[k])
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(CONFIG_FILE, cur)
        _CACHE.clear()
        return public_config(cur)


def import_token(raw_token: str) -> dict:
    """Receive a Meta token (from UI or 1-click Bookmarklet), auto-exchange to 60-day if META_APP_ID/SECRET exist in .env, and refresh page_tokens."""
    tok = str(raw_token or "").strip()
    if len(tok) < 30:
        raise ValueError("Token không hợp lệ hoặc quá ngắn.")
    app_id = _read_env("META_APP_ID")
    app_secret = _read_env("META_APP_SECRET")
    exchanged = False
    expires_at = 0.0
    if app_id and app_secret:
        try:
            q = urllib.parse.urlencode({
                "grant_type": "fb_exchange_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "fb_exchange_token": tok,
            })
            req = urllib.request.Request(f"{GRAPH_BASE}/oauth/access_token?{q}", headers={"User-Agent": "HVStudio-AdsMonitor/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
                if d.get("access_token"):
                    tok = str(d["access_token"]).strip()
                    exchanged = True
                    exp_in = float(d.get("expires_in") or 5184000)
                    expires_at = time.time() + exp_in
        except Exception:
            pass
    page_tokens = {}
    try:
        res = _graph_get("me/accounts", {"fields": "id,name,access_token", "limit": 50}, tok)
        for pg in (res.get("data") or []):
            if pg.get("id") and pg.get("access_token"):
                page_tokens[str(pg["id"])] = str(pg["access_token"])
    except Exception:
        pass
    patch = {"access_token": tok, "page_tokens": page_tokens}
    if expires_at > 0:
        patch["token_expires_at"] = expires_at
    cfg = save_config(patch)
    return {"ok": True, "exchanged_60d": exchanged, "pages_count": len(page_tokens), "config": cfg}


def clear_cache():
    with _LOCK:
        _CACHE.clear()


def _graph_get(path: str, params: dict, token: str, timeout: int = 20) -> dict:
    q = dict(params or {})
    q["access_token"] = token
    url = f"{GRAPH_BASE}/{path.lstrip('/')}?{urllib.parse.urlencode(q)}"
    req = urllib.request.Request(url, headers={"User-Agent": "HVStudio-AdsMonitor/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            msg = err.get("message") or raw
            code = err.get("code")
            if code == 190:
                raise RuntimeError("Access Token Meta đã hết hạn hoặc không hợp lệ. Vui lòng dán token mới trong Cài đặt Ads.")
            raise RuntimeError(f"Meta API lỗi ({code or e.code}): {msg}")
        except RuntimeError:
            raise
        except Exception:
            raise RuntimeError(f"Meta API HTTP {e.code}: {raw[:240]}")


def _action_val(actions: list, *types) -> float:
    if not isinstance(actions, list):
        return 0.0
    for t in types:
        for item in actions:
            if item.get("action_type") == t:
                try:
                    return float(item.get("value") or 0)
                except (TypeError, ValueError):
                    return 0.0
    return 0.0


def _video_metric(arr: list) -> float:
    if not isinstance(arr, list) or not arr:
        return 0.0
    try:
        return float(arr[0].get("value") or 0)
    except (TypeError, ValueError):
        return 0.0


def _parse_insight(row: dict) -> dict:
    if not row:
        return {
            "spend": 0.0, "impressions": 0, "clicks": 0, "ctr": 0.0, "cpc": 0.0, "cpm": 0.0,
            "lpv": 0, "atc": 0, "ic": 0, "purchases": 0, "purchase_value": 0.0, "cpa": 0.0, "roas": 0.0,
            "funnel": {"v3s": 0, "hook_pct": 0.0, "avg_sec": 0.0, "p25": 0, "p50": 0, "p75": 0, "p95": 0, "thruplay": 0, "thruplay_pct": 0.0},
        }
    spend = float(row.get("spend") or 0)
    imp = int(float(row.get("impressions") or 0))
    clicks = int(float(row.get("inline_link_clicks") or 0))
    ctr = float(row.get("inline_link_click_ctr") or 0)
    cpc = float(row.get("cost_per_inline_link_click") or (spend / clicks if clicks else 0))
    cpm = float(row.get("cpm") or (spend * 1000 / imp if imp else 0))
    acts = row.get("actions") or []
    act_vals = row.get("action_values") or []
    lpv = int(_action_val(acts, "landing_page_view"))
    atc = int(_action_val(acts, "offsite_conversion.fb_pixel_add_to_cart", "add_to_cart"))
    ic = int(_action_val(acts, "offsite_conversion.fb_pixel_initiate_checkout", "initiate_checkout"))
    purch = int(_action_val(acts, "offsite_conversion.fb_pixel_purchase", "purchase"))
    pval = _action_val(act_vals, "offsite_conversion.fb_pixel_purchase", "purchase")
    cpa = round(spend / purch, 2) if purch else 0.0
    roas = round(pval / spend, 2) if spend > 0 and pval > 0 else 0.0

    v3s = int(_action_val(acts, "video_view"))
    p25 = int(_video_metric(row.get("video_p25_watched_actions")))
    p50 = int(_video_metric(row.get("video_p50_watched_actions")))
    p75 = int(_video_metric(row.get("video_p75_watched_actions")))
    p95 = int(_video_metric(row.get("video_p95_watched_actions")))
    thru = int(_video_metric(row.get("video_thruplay_watched_actions")))
    avg_sec = round(_video_metric(row.get("video_avg_time_watched_actions")), 1)
    hook_pct = round(v3s * 100.0 / imp, 1) if imp else 0.0
    thru_pct = round(thru * 100.0 / imp, 1) if imp else 0.0

    return {
        "spend": round(spend, 2),
        "impressions": imp,
        "clicks": clicks,
        "ctr": round(ctr, 2),
        "cpc": round(cpc, 2),
        "cpm": round(cpm, 2),
        "lpv": lpv,
        "atc": atc,
        "ic": ic,
        "purchases": purch,
        "purchase_value": round(pval, 2),
        "cpa": cpa,
        "roas": roas,
        "funnel": {
            "v3s": v3s,
            "hook_pct": hook_pct,
            "avg_sec": avg_sec,
            "p25": p25,
            "p25_pct": round(p25 * 100.0 / imp, 1) if imp else 0.0,
            "p50": p50,
            "p50_pct": round(p50 * 100.0 / imp, 1) if imp else 0.0,
            "p75": p75,
            "p75_pct": round(p75 * 100.0 / imp, 1) if imp else 0.0,
            "p95": p95,
            "p95_pct": round(p95 * 100.0 / imp, 1) if imp else 0.0,
            "thruplay": thru,
            "thruplay_pct": thru_pct,
        },
    }


def _summarize_targeting(t: dict) -> dict:
    if not isinstance(t, dict):
        return {"summary": "(không rõ)", "genders": "Tất cả", "age": "", "countries": [], "locales": [], "devices": [], "positions": [], "excluded": [], "advantage_audience": None}
    genders = [GENDER_MAP.get(g, str(g)) for g in (t.get("genders") or [])] or ["Tất cả"]
    age_min = t.get("age_min") or 18
    age_max = t.get("age_max") or 65
    age = f"{age_min}–{age_max}+" if age_max >= 65 else f"{age_min}–{age_max}"
    countries = ((t.get("geo_locations") or {}).get("countries") or [])
    locales = [LOCALE_MAP.get(int(x), f"locale:{x}") for x in (t.get("locales") or [])]
    devices = t.get("device_platforms") or ["all"]
    pos = []
    for k, lbl in (("facebook_positions", "FB"), ("instagram_positions", "IG"), ("audience_network_positions", "AN"), ("messenger_positions", "MSG")):
        vals = t.get(k) or []
        if vals:
            pos.append(f"{lbl}: {', '.join(vals)}")
    excl = [x.get("name") or x.get("id") for x in (t.get("excluded_custom_audiences") or []) if isinstance(x, dict)]
    incl = [x.get("name") or x.get("id") for x in (t.get("custom_audiences") or []) if isinstance(x, dict)]
    adv = (t.get("targeting_automation") or {}).get("advantage_audience")
    parts = [
        ", ".join(genders) + " " + age,
        ", ".join(countries) if countries else "",
        ", ".join(locales) if locales else "",
        ", ".join(devices),
    ]
    return {
        "summary": " · ".join(p for p in parts if p),
        "genders": ", ".join(genders),
        "age": age,
        "countries": countries,
        "locales": locales,
        "devices": devices,
        "positions": pos,
        "included": incl,
        "excluded": excl,
        "advantage_audience": adv,
    }


def _dash_cache_key_str(acc_id: str, preset: str, active_only: bool) -> str:
    return f"{acc_id}|{preset}|{1 if active_only else 0}"


def _load_disk_dashboard_store() -> dict:
    raw = read(DASHBOARD_CACHE_FILE, {})
    return raw if isinstance(raw, dict) else {}


def _save_disk_dashboard(acc_id: str, preset: str, active_only: bool, result: dict) -> None:
    try:
        with _LOCK:
            store = _load_disk_dashboard_store()
            snaps = store.get("snapshots") if isinstance(store.get("snapshots"), dict) else {}
            k = _dash_cache_key_str(acc_id, preset, active_only)
            snap = dict(result)
            snap.pop("from_disk_cache", None)
            snap.pop("stale", None)
            snap.pop("stale_reason", None)
            snap["saved_at"] = time.time()
            snaps[k] = snap
            # Keep at most 16 recent snapshots on disk
            if len(snaps) > 16:
                ordered = sorted(snaps.items(), key=lambda kv: float((kv[1] or {}).get("saved_at") or 0), reverse=True)
                snaps = dict(ordered[:16])
            store["snapshots"] = snaps
            store["latest_key"] = k
            store["updated_at"] = time.time()
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            atomic(DASHBOARD_CACHE_FILE, store)
    except Exception:
        pass


def _get_disk_dashboard(acc_id: str, preset: str, active_only: bool) -> dict | None:
    store = _load_disk_dashboard_store()
    snaps = store.get("snapshots") if isinstance(store.get("snapshots"), dict) else {}
    if not snaps:
        return None
    for cand_key in (
        _dash_cache_key_str(acc_id, preset, active_only),
        _dash_cache_key_str(acc_id, preset, not active_only),
        store.get("latest_key") or "",
    ):
        if cand_key and isinstance(snaps.get(cand_key), dict):
            return dict(snaps[cand_key])
    # Final fallback: most recently saved snapshot
    ordered = sorted(snaps.values(), key=lambda v: float((v or {}).get("saved_at") or 0), reverse=True)
    return dict(ordered[0]) if ordered and isinstance(ordered[0], dict) else None


def _rehydrate_links_in_dashboard(snap: dict) -> dict:
    """Attach freshest local render_manifest links onto a cached dashboard snapshot."""
    try:
        import src_ranking
        links = src_ranking.load_links()
        for c in snap.get("campaigns") or []:
            for ad in c.get("ads") or []:
                aid = str(ad.get("id") or "")
                if aid and aid in links:
                    ad["link"] = links[aid]
    except Exception:
        pass
    return snap


def _trigger_bg_retention_sync() -> None:
    global _LAST_BG_SYNC
    now = time.time()
    with _LOCK:
        if now - _LAST_BG_SYNC < BG_SYNC_INTERVAL:
            return
        _LAST_BG_SYNC = now

    def _worker():
        try:
            sync_all_linked_ads()
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def fetch_dashboard(date_preset: str = "today", active_only: bool = True, reset: bool = False) -> dict:
    preset = date_preset if date_preset in VALID_PRESETS else "today"
    cfg = load_config()
    acc_id = cfg["account_id"]

    # If no token/config right now, serve saved disk snapshot if one exists!
    if not acc_id or not cfg["access_token"]:
        saved = _get_disk_dashboard(acc_id, preset, active_only)
        if saved:
            _rehydrate_links_in_dashboard(saved)
            saved["config"] = public_config(cfg)
            saved["from_disk_cache"] = True
            saved["stale"] = True
            saved["stale_reason"] = "Chưa có Meta Access Token — đang hiển thị dữ liệu đã lưu lần cuối."
            return saved
        return {
            "ok": True,
            "configured": False,
            "config": public_config(cfg),
            "date_preset": preset,
            "active_only": active_only,
            "account": None,
            "campaigns": [],
            "rules": [],
            "fetched_at": time.time(),
        }

    cache_key = (acc_id, preset, bool(active_only))
    if reset:
        clear_cache()
    else:
        with _LOCK:
            hit = _CACHE.get(cache_key)
            if hit and (time.time() - hit["ts"] < CACHE_TTL):
                return hit["data"]

    token = cfg["access_token"]
    try:
        # 1. Account info & spend cap
        acc = _graph_get(acc_id, {"fields": "id,name,currency,account_status,spend_cap,amount_spent"}, token)
    except Exception as err:
        saved = _get_disk_dashboard(acc_id, preset, active_only)
        if saved:
            _rehydrate_links_in_dashboard(saved)
            saved["config"] = public_config(cfg)
            saved["from_disk_cache"] = True
            saved["stale"] = True
            saved["stale_reason"] = str(err)
            return saved
        raise

    spend_cap = round(float(acc.get("spend_cap") or 0) / 100.0, 2)
    amount_spent = round(float(acc.get("amount_spent") or 0) / 100.0, 2)
    remaining = round(max(0.0, spend_cap - amount_spent), 2) if spend_cap > 0 else None

    # 2. Campaigns
    c_params = {
        "fields": "id,name,status,effective_status,objective,daily_budget,lifetime_budget,created_time,updated_time",
        "limit": 100,
    }
    if active_only:
        c_params["filtering"] = json.dumps([{"field": "effective_status", "operator": "IN", "value": ["ACTIVE"]}])
    camps_raw = _graph_get(f"{acc_id}/campaigns", c_params, token).get("data") or []

    # 3. Ad sets (for targeting + budgets)
    as_params = {
        "fields": "id,name,campaign_id,status,effective_status,daily_budget,optimization_goal,targeting",
        "limit": 200,
    }
    if active_only:
        as_params["filtering"] = json.dumps([{"field": "effective_status", "operator": "IN", "value": ["ACTIVE"]}])
    adsets_raw = _graph_get(f"{acc_id}/adsets", as_params, token).get("data") or []

    # 4. Campaign-level insights
    ins_fields = ",".join([
        "campaign_id", "campaign_name", "spend", "impressions",
        "inline_link_clicks", "inline_link_click_ctr", "cost_per_inline_link_click", "cpm",
        "actions", "action_values",
        "video_avg_time_watched_actions",
        "video_p25_watched_actions", "video_p50_watched_actions",
        "video_p75_watched_actions", "video_p95_watched_actions",
        "video_thruplay_watched_actions",
    ])
    ins_raw = _graph_get(f"{acc_id}/insights", {
        "level": "campaign",
        "date_preset": preset,
        "fields": ins_fields,
        "limit": 200,
    }, token).get("data") or []
    ins_by_camp = {r.get("campaign_id"): _parse_insight(r) for r in ins_raw if r.get("campaign_id")}

    # 5. Automated stop-loss rules
    rules_out = []
    try:
        rules_raw = _graph_get(f"{acc_id}/adrules_library", {"fields": "id,name,status,evaluation_spec,execution_spec", "limit": 50}, token).get("data") or []
        for rl in rules_raw:
            rules_out.append({
                "id": rl.get("id", ""),
                "name": rl.get("name", ""),
                "status": rl.get("status", ""),
            })
    except Exception:
        pass

    adsets_by_camp = {}
    for a in adsets_raw:
        cid = a.get("campaign_id")
        if not cid:
            continue
        adsets_by_camp.setdefault(cid, []).append({
            "id": a.get("id", ""),
            "name": a.get("name", ""),
            "status": a.get("effective_status") or a.get("status") or "",
            "daily_budget": round(float(a.get("daily_budget") or 0) / 100.0, 2),
            "optimization_goal": a.get("optimization_goal") or "",
            "targeting": _summarize_targeting(a.get("targeting") or {}),
        })

    # 3b. Ads (to show ad list + attach Studio render manifest per ad)
    ads_by_camp = {}
    try:
        import src_ranking
        links = src_ranking.load_links()
        ad_params = {
            "fields": "id,name,campaign_id,adset_id,status,effective_status,creative{video_id,thumbnail_url,object_story_spec}",
            "limit": 200,
        }
        if active_only:
            ad_params["filtering"] = json.dumps([{"field": "effective_status", "operator": "IN", "value": ["ACTIVE"]}])
        ads_raw = _graph_get(f"{acc_id}/ads", ad_params, token).get("data") or []
        # Fast local auto-match for newly created unlinked ads (scan FINAL_ADS first!)
        src_ranking.scan_final_ads(auto_detect=True)
        manifests_local = src_ranking.list_manifests(include_projects=True, only_active=True)
        by_hvr_local = {m["hvr_code"].upper(): m for m in manifests_local if m.get("hvr_code")}
        by_vid_local = {str(lk["video_id"]): str(lk["render_id"]) for lk in links.values() if isinstance(lk, dict) and lk.get("video_id") and lk.get("render_id")}
        def _fast_toks(s: str) -> set:
            return {w for w in re.findall(r"[a-z0-9]{2,}", (s or "").lower()) if w not in ("final", "video", "project", "clone", "copy", "mp4", "us", "ad", "lipsync")}
        for ad in ads_raw:
            cid = ad.get("campaign_id")
            if not cid:
                continue
            cr = ad.get("creative") or {}
            oss = cr.get("object_story_spec") or {}
            vid = str(cr.get("video_id") or (oss.get("video_data") or {}).get("video_id") or "")
            pid = str(oss.get("page_id") or "")
            aid = str(ad.get("id") or "")
            aname = str(ad.get("name") or "")
            cthumb = str(cr.get("thumbnail_url") or (oss.get("video_data") or {}).get("image_url") or "")
            if aid and not links.get(aid, {}).get("render_id"):
                auto_rid = ""
                hvr = src_ranking._extract_hvr(aname)
                if hvr and hvr in by_hvr_local:
                    auto_rid = by_hvr_local[hvr]["render_id"]
                elif vid and vid in by_vid_local:
                    auto_rid = by_vid_local[vid]
                else:
                    atoks = _fast_toks(aname)
                    best_m, best_sc = None, 0.0
                    for m in manifests_local:
                        mtoks = _fast_toks(m.get("project_name", "") + " " + m.get("raw_output_file", ""))
                        ov = len(atoks & mtoks)
                        if ov >= 2:
                            sc = ov * 3.0 + (1.0 if m.get("approved") else 0.0)
                            if sc > best_sc:
                                best_sc, best_m = sc, m
                    if best_m and best_sc >= 6.0:
                        auto_rid = best_m["render_id"]
                if auto_rid:
                    links[aid] = src_ranking.link_ad(ad_id=aid, render_id=auto_rid, video_id=vid, page_id=pid, campaign_id=cid, ad_name=aname)
                    if vid:
                        by_vid_local[vid] = auto_rid
            ads_by_camp.setdefault(cid, []).append({
                "id": aid,
                "name": aname,
                "status": ad.get("effective_status") or ad.get("status") or "",
                "video_id": vid,
                "page_id": pid,
                "thumbnail_url": cthumb,
                "link": links.get(aid),
            })
    except Exception:
        pass

    prefix = cfg["name_prefix"]
    campaigns = []
    total_active_budget = 0.0
    for c in camps_raw:
        cid = c.get("id", "")
        c_budget = round(float(c.get("daily_budget") or 0) / 100.0, 2)
        sets = adsets_by_camp.get(cid, [])
        if c_budget <= 0:
            c_budget = round(sum(s["daily_budget"] for s in sets if s["status"] == "ACTIVE"), 2)
        eff = c.get("effective_status") or c.get("status") or ""
        if eff == "ACTIVE":
            total_active_budget += c_budget
        cname = c.get("name", "")
        campaigns.append({
            "id": cid,
            "name": cname,
            "status": eff,
            "objective": c.get("objective") or "",
            "daily_budget": c_budget,
            "prefix_ok": (cname.startswith(prefix) if prefix else True),
            "metrics": ins_by_camp.get(cid) or _parse_insight({}),
            "adsets": sets,
            "ads": ads_by_camp.get(cid, []),
        })

    campaigns.sort(key=lambda x: (0 if x["status"] == "ACTIVE" else 1, -x["metrics"]["spend"], x["name"]))
    days_left = round(remaining / total_active_budget, 1) if (remaining is not None and total_active_budget > 0) else None

    result = {
        "ok": True,
        "configured": True,
        "config": public_config(cfg),
        "date_preset": preset,
        "active_only": bool(active_only),
        "account": {
            "id": acc.get("id", acc_id),
            "name": acc.get("name", ""),
            "currency": acc.get("currency", "USD"),
            "spend_cap": spend_cap,
            "amount_spent": amount_spent,
            "remaining": remaining,
            "active_daily_budget": round(total_active_budget, 2),
            "days_left": days_left,
        },
        "campaigns": campaigns,
        "rules": rules_out,
        "fetched_at": time.time(),
        "from_disk_cache": False,
        "stale": False,
        "stale_reason": "",
    }
    with _LOCK:
        _CACHE[cache_key] = {"ts": time.time(), "data": result}
    _save_disk_dashboard(acc_id, preset, active_only, result)
    _trigger_bg_retention_sync()
    return result


# ---------- Per-Second Retention Curve (Meta video_insights 1s + PCHIP 7pt fallback) ----------
def _parse_video_retention_graph(raw_data: dict, duration: float) -> list:
    """Parse Meta /{video_id}/video_insights total_video_retention_graph into [{t, pct}]."""
    items = raw_data.get("data") or []
    graph_val = None
    for m in items:
        if m.get("name") == "total_video_retention_graph":
            vals = m.get("values") or []
            if vals and vals[0].get("value"):
                graph_val = vals[0]["value"]
                break
    if not graph_val:
        return []
    pairs = []
    if isinstance(graph_val, dict):
        for k, v in graph_val.items():
            try:
                idx = int(k)
                pct = float(v) * (100.0 if float(v) <= 1.0 else 1.0)
                pairs.append((idx, max(0.0, min(100.0, pct))))
            except (TypeError, ValueError):
                pass
    elif isinstance(graph_val, list):
        for i, entry in enumerate(graph_val):
            if isinstance(entry, dict):
                idx = int(entry.get("id", i))
                val = entry.get("percentageOfAllViews", entry.get("value", 0))
                pct = float(val) * (100.0 if float(val) <= 1.0 else 1.0)
                pairs.append((idx, max(0.0, min(100.0, pct))))
            else:
                pct = float(entry) * (100.0 if float(entry) <= 1.0 else 1.0)
                pairs.append((i, max(0.0, min(100.0, pct))))
    pairs.sort(key=lambda x: x[0])
    n = len(pairs)
    if n < 2:
        return []
    dur = float(duration or n)
    out = []
    for pos, (idx, pct) in enumerate(pairs):
        t = float(idx) if dur <= 40.0 else (pos / float(n - 1)) * dur
        out.append({"t": round(t, 2), "pct": round(pct, 2)})
    return out


def fetch_ad_retention(ad_id: str, reset: bool = False) -> dict:
    """Fetch per-second retention curve + per-scene drop analysis for an Ad."""
    import src_ranking

    aid = str(ad_id or "").strip()
    if not aid:
        raise ValueError("Thiếu ad_id.")
    links = src_ranking.load_links()
    link = links.get(aid) or {}
    cur_rid = str(link.get("render_id") or "")
    manifest_now = src_ranking.get_manifest(cur_rid, ensure_thumbs=True) if cur_rid else {}
    cached = src_ranking.load_retention_cache().get(aid)
    if not reset and cached and cached.get("curve") and str(cached.get("render_id") or "") == cur_rid:
        enriched = src_ranking.enrich_cached_analysis(cached, manifest_now)
        if enriched != cached:
            src_ranking.save_ad_analysis(aid, enriched)
        return {"ok": True, "cached": True, "stale": False, **enriched}

    def _offline_fallback(reason: str):
        # 1) Serve saved retention cache even if token expired or reset=True failed
        if cached and isinstance(cached, dict):
            enriched = src_ranking.enrich_cached_analysis(cached, manifest_now)
            if enriched != cached:
                src_ranking.save_ad_analysis(aid, enriched)
            return {"ok": True, "cached": True, "stale": True, "stale_reason": reason, **enriched}
        # 2) Build from locally imported 1s curve or local manifest scenes without needing Meta API
        imported_local = src_ranking.get_imported_retention(aid)
        if (imported_local and imported_local.get("points")) or manifest_now:
            pts_loc = imported_local.get("points") or []
            dur_loc = float(manifest_now.get("duration") or imported_local.get("duration") or (pts_loc[-1]["t"] if pts_loc else 0))
            src_loc = imported_local.get("source") or ("meta_business_suite_1s" if pts_loc else "offline_manifest")
            analysis_loc = src_ranking.analyze_ad_retention(
                pts_loc, dur_loc, manifest_now, curve_source=src_loc,
                ad_meta={
                    "ad_id": aid,
                    "ad_name": str(link.get("ad_name") or aid),
                    "campaign_id": str(link.get("campaign_id") or ""),
                    "impressions": 0,
                    "ctr": 0.0,
                },
            )
            return {"ok": True, "cached": True, "stale": True, "stale_reason": reason, **analysis_loc}
        return None

    cfg = load_config()
    if not cfg["access_token"]:
        fb = _offline_fallback("Chưa có Meta Access Token — đang dùng dữ liệu đã lưu trên máy.")
        if fb:
            return fb
        raise RuntimeError("Chưa có Meta Access Token trong Cài đặt Ads.")

    token = cfg["access_token"]
    page_id = str(link.get("page_id") or "")
    video_id = str(link.get("video_id") or "")
    ad_name = str(link.get("ad_name") or "")
    campaign_id = str(link.get("campaign_id") or "")
    creative_thumb = ""

    # Resolve creative video_id, thumbnail_url & page_id
    if not video_id or not page_id or not ad_name or not cur_rid:
        try:
            ad_obj = _graph_get(aid, {"fields": "id,name,campaign_id,creative{video_id,thumbnail_url,object_story_spec}"}, token)
            ad_name = ad_name or ad_obj.get("name", "")
            campaign_id = campaign_id or ad_obj.get("campaign_id", "")
            cr = ad_obj.get("creative") or {}
            oss = cr.get("object_story_spec") or {}
            video_id = video_id or str(cr.get("video_id") or (oss.get("video_data") or {}).get("video_id") or "")
            page_id = page_id or str(oss.get("page_id") or "")
            creative_thumb = str(cr.get("thumbnail_url") or (oss.get("video_data") or {}).get("image_url") or "")
        except Exception:
            pass

    manifest = manifest_now
    duration = float(manifest.get("duration") or 0)

    # Fetch ad-level insights (impressions, CTR, 9 real video checkpoints via ads_read)
    ins_fields = ",".join([
        "impressions", "inline_link_click_ctr", "actions",
        "video_15_sec_watched_actions", "video_30_sec_watched_actions",
        "video_p25_watched_actions", "video_p50_watched_actions",
        "video_p75_watched_actions", "video_p95_watched_actions",
        "video_p100_watched_actions", "video_thruplay_watched_actions",
    ])
    try:
        ins_data = _graph_get(f"{aid}/insights", {"date_preset": "maximum", "fields": ins_fields}, token).get("data") or []
    except Exception as err:
        fb = _offline_fallback(str(err))
        if fb:
            return fb
        raise
    row = ins_data[0] if ins_data else {}
    imp = int(float(row.get("impressions") or 0))
    ctr = float(row.get("inline_link_click_ctr") or 0)

    curve = []
    curve_source = "interpolated_9pt"

    # Priority 1: Durable 1s curve imported from Meta Business Suite (never overwritten by API refresh!)
    imported = src_ranking.get_imported_retention(aid)
    if imported and imported.get("points"):
        curve = imported["points"]
        curve_source = imported.get("source") or "meta_business_suite_1s"
        if duration <= 0:
            duration = float(imported.get("duration") or (curve[-1]["t"] if curve else 0))

    # Priority 2: Meta /{video_id}/video_insights (if legacy App has read_insights)
    if not curve and video_id:
        vid_tok = (cfg.get("page_tokens") or {}).get(page_id) or token
        try:
            if duration <= 0:
                vmeta = _graph_get(video_id, {"fields": "length"}, vid_tok)
                duration = float(vmeta.get("length") or 0)
            vi = _graph_get(f"{video_id}/video_insights", {"metric": "total_video_retention_graph"}, vid_tok)
            curve = _parse_video_retention_graph(vi, duration)
            if curve:
                curve_source = "meta_video_insights_1s"
        except Exception:
            curve = []

    # Priority 3: Monotone Cubic (PCHIP) from 9 real Ads Insights checkpoints
    if not curve and imp > 0:
        dur = duration if duration > 0 else 30.0
        acts = row.get("actions") or []
        v3s = _action_val(acts, "video_view")
        v15s = _video_metric(row.get("video_15_sec_watched_actions"))
        v30s = _video_metric(row.get("video_30_sec_watched_actions"))
        p25 = _video_metric(row.get("video_p25_watched_actions"))
        p50 = _video_metric(row.get("video_p50_watched_actions"))
        p75 = _video_metric(row.get("video_p75_watched_actions"))
        p95 = _video_metric(row.get("video_p95_watched_actions"))
        p100 = _video_metric(row.get("video_p100_watched_actions"))
        pts9 = [
            (0.0, 100.0),
            (min(3.0, dur * 0.2), v3s * 100.0 / imp),
            (dur * 0.25, p25 * 100.0 / imp),
            (dur * 0.50, p50 * 100.0 / imp),
            (dur * 0.75, p75 * 100.0 / imp),
            (dur * 0.95, p95 * 100.0 / imp),
            (dur, p100 * 100.0 / imp),
        ]
        if dur > 15.5 and v15s > 0:
            pts9.append((15.0, v15s * 100.0 / imp))
        if dur > 30.5 and v30s > 0:
            pts9.append((30.0, v30s * 100.0 / imp))
        pts9.sort(key=lambda x: x[0])
        xs = [p[0] for p in pts9]
        ys = [p[1] for p in pts9]
        curve = src_ranking.interpolate_pchip(xs, ys, dur)
        curve_source = "interpolated_9pt"
        duration = dur

    analysis = src_ranking.analyze_ad_retention(
        curve, duration, manifest, curve_source=curve_source,
        ad_meta={"ad_id": aid, "ad_name": ad_name, "campaign_id": campaign_id, "impressions": imp, "ctr": ctr, "creative_thumb": creative_thumb},
    )
    src_ranking.save_ad_analysis(aid, analysis)
    return {"ok": True, "cached": False, **analysis}


def sync_all_linked_ads(lib_by_id: dict = None) -> dict:
    """Refresh retention for all linked ads and recompute data/src_rankings.json."""
    import src_ranking

    links = src_ranking.load_links()
    synced, errors = [], []
    for aid in links:
        try:
            fetch_ad_retention(aid, reset=True)
            synced.append(aid)
        except Exception as e:
            errors.append({"ad_id": aid, "error": str(e)})
    rankings = src_ranking.recompute_rankings(lib_by_id=lib_by_id)
    return {"ok": True, "synced": len(synced), "errors": errors, "ranked_clips": len(rankings.get("items") or {})}


def auto_match_ads(lib_by_id: dict = None) -> dict:
    """3-tier automatic Ad <-> Render Manifest matcher:
    1. Exact HVRxxxxxx code in ad name or Meta video.title
    2. Shared Meta video_id with an already-linked Ad
    3. Strong keyword overlap + duration match (±1.5s), prioritizing approved final renders
    """
    import re
    import src_ranking

    cfg = load_config()
    if not cfg["account_id"] or not cfg["access_token"]:
        raise RuntimeError("Chưa cấu hình Meta API.")
    token = cfg["access_token"]
    dash = fetch_dashboard(date_preset="maximum", active_only=False, reset=False)
    links = src_ranking.load_links()
    src_ranking.scan_final_ads(auto_detect=True)
    manifests = src_ranking.list_manifests(include_projects=True, only_active=True)

    by_hvr = {m["hvr_code"].upper(): m for m in manifests if m.get("hvr_code")}
    by_vid = {}
    for lk in links.values():
        if isinstance(lk, dict) and lk.get("video_id") and lk.get("render_id"):
            by_vid[str(lk["video_id"])] = str(lk["render_id"])

    def tokens_of(s: str) -> set:
        return {w for w in re.findall(r"[a-z0-9]{4,}", (s or "").lower()) if w not in ("final", "video", "project", "clone", "copy", "mp4")}

    matched, skipped = [], []
    vid_meta_cache = {}

    all_ads = []
    for c in dash.get("campaigns") or []:
        for a in c.get("ads") or []:
            all_ads.append((c["id"], a))

    for camp_id, ad in all_ads:
        aid = str(ad.get("id") or "")
        if not aid or links.get(aid, {}).get("render_id"):
            continue
        aname = str(ad.get("name") or "")
        vid = str(ad.get("video_id") or "")
        pid = str(ad.get("page_id") or "")
        v_title, v_len = "", 0.0
        if vid:
            if vid not in vid_meta_cache:
                try:
                    vm = _graph_get(vid, {"fields": "title,length"}, (cfg.get("page_tokens") or {}).get(pid) or token)
                    vid_meta_cache[vid] = (str(vm.get("title") or ""), float(vm.get("length") or 0))
                except Exception:
                    vid_meta_cache[vid] = ("", 0.0)
            v_title, v_len = vid_meta_cache[vid]

        chosen_rid, reason = "", ""
        # Tier 1: Exact HVR code
        hvr = src_ranking._extract_hvr(aname + " " + v_title)
        if hvr and hvr in by_hvr:
            chosen_rid = by_hvr[hvr]["render_id"]
            reason = f"HVR ({hvr})"

        # Tier 2: Shared video_id
        if not chosen_rid and vid and vid in by_vid:
            chosen_rid = by_vid[vid]
            reason = f"trùng video_id ({vid})"

        # Tier 3: Keyword + duration (±1.5s) against approved/latest manifests
        if not chosen_rid:
            ad_toks = tokens_of(aname + " " + v_title)
            best_m, best_score = None, 0.0
            for m in manifests:
                m_toks = tokens_of(m.get("project_name", "") + " " + m.get("raw_output_file", ""))
                overlap = len(ad_toks & m_toks)
                dur_ok = (v_len > 0 and m.get("duration", 0) > 0 and abs(v_len - float(m["duration"])) <= 1.5)
                sc = overlap * 3.0 + (2.5 if dur_ok else 0.0) + (1.0 if m.get("approved") else 0.0)
                if (overlap >= 1 and (dur_ok or v_len <= 0)) or (overlap >= 2):
                    if sc > best_score:
                        best_score, best_m = sc, m
            if best_m and best_score >= 3.0:
                chosen_rid = best_m["render_id"]
                reason = f"tên + thời lượng ({best_m['project_name']})"

        if chosen_rid:
            src_ranking.link_ad(ad_id=aid, render_id=chosen_rid, video_id=vid, page_id=pid, campaign_id=camp_id, ad_name=aname)
            if vid:
                by_vid[vid] = chosen_rid
            matched.append({"ad_id": aid, "ad_name": aname, "render_id": chosen_rid, "reason": reason})
        else:
            skipped.append({"ad_id": aid, "ad_name": aname})

    sync_res = sync_all_linked_ads(lib_by_id=lib_by_id) if matched else {"synced": 0, "ranked_clips": len(src_ranking.load_rankings().get("items") or {})}
    return {"ok": True, "matched": matched, "matched_count": len(matched), "unmatched_count": len(skipped), **sync_res}
