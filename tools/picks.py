"""Our picks: links the owner shares from the app.

    python tools/picks.py change          add or remove one pick in tools/picks.json (inputs from PICK_* env)
    python tools/picks.py apply DIR FILE  put the picks from FILE into the built lists in DIR

The "Our picks" workflow runs both, so a new pick shows within minutes instead of waiting for the
hourly build. The hourly build also calls apply() before it publishes.
"""
import hashlib, html, json, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "picks.json")
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
TABS = ("news", "tools", "learn")
SHOW_DAYS = 30      # a pick stays in the lists this long
KEEP_DAYS = 60      # and in picks.json this long

sys.path.insert(0, HERE)
import roles  # noqa: E402


def fetch(url, accept="text/html"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(600_000).decode("utf-8", "replace")


def meta(page, *names):
    for n in names:
        for pat in (rf'<meta[^>]+(?:property|name)=["\']{re.escape(n)}["\'][^>]*content=["\']([^"\']+)',
                    rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\']{re.escape(n)}["\']'):
            m = re.search(pat, page, re.I)
            if m:
                return html.unescape(m.group(1)).strip()
    return ""


def describe(url):
    """Title, summary and image for a link. YouTube goes through its oEmbed endpoint."""
    if re.search(r"(youtube\.com|youtu\.be)/", url):
        try:
            d = json.loads(fetch("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe=""), "application/json"))
            who = d.get("author_name", "")
            return d.get("title", ""), (f"Video by {who} on YouTube" if who else ""), d.get("thumbnail_url", "")
        except Exception:
            pass
    try:
        page = fetch(url)
    except Exception:
        return "", "", ""
    title = meta(page, "og:title", "twitter:title")
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    desc = meta(page, "og:description", "twitter:description", "description")
    img = meta(page, "og:image", "twitter:image")
    if img.startswith("//"):
        img = "https:" + img
    elif img.startswith("http://"):
        img = "https://" + img[7:]
    return title, desc, img if img.startswith("https://") else ""


def clean(t, n):
    t = re.sub(r"\s+", " ", t or "").strip().replace("—", "-")
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def change():
    action = os.environ.get("PICK_ACTION", "add").strip().lower()
    picks = json.load(open(PATH)) if os.path.exists(PATH) else []
    now = int(time.time())
    if action == "remove":
        pid = os.environ.get("PICK_ID", "").strip()
        pid = pid[2:] if pid.startswith("pk") else pid
        before = len(picks)
        picks = [p for p in picks if p["id"] != pid]
        print(f"removed {before - len(picks)}")
    elif action == "add":
        tab = os.environ.get("PICK_TAB", "news").strip().lower()
        if tab not in TABS:
            sys.exit(f"unknown tab {tab}")
        m = re.search(r"https?://\S+", os.environ.get("PICK_URL", ""))
        if not m:
            sys.exit("no link")
        url = m.group(0).rstrip(").,;'\"")
        note = os.environ.get("PICK_NOTE", "").strip()
        fields = [f.strip() for f in os.environ.get("PICK_FIELDS", "all").split(",") if f.strip()]
        fields = ["all"] if not fields or "all" in fields else ([f for f in fields if f in roles.GROUP_IDS] or ["all"])
        title, desc, img = describe(url)
        pid = hashlib.sha1(url.encode()).hexdigest()[:12]
        picks = [p for p in picks if p["id"] != pid]
        picks.insert(0, {"id": pid, "tab": tab, "u": url, "t": clean(note or title or url, 200), "s": clean(desc, 300),
                         "img": img, "pf": fields, "ts": now})
        print(f"added {pid}: {picks[0]['t'][:80]}")
    else:
        sys.exit(f"unknown action {action}")
    picks = [p for p in picks if now - p.get("ts", 0) < KEEP_DAYS * 86400]
    with open(PATH, "w") as f:
        json.dump(picks, f, indent=1, ensure_ascii=False)


def items(picks, now):
    """The picks as list items, newest first, with the fields each one is for."""
    out = []
    for p in sorted(picks, key=lambda p: -p.get("ts", 0)):
        if p.get("tab") not in TABS or now - p.get("ts", now) > SHOW_DAYS * 86400:
            continue
        pf = list(roles.GROUP_IDS) if "all" in p.get("pf", ["all"]) else [g for g in p["pf"] if g in roles.GROUP_IDS]
        it = {"id": "pk" + p["id"], "src": f"picks-{p['tab']}", "t": p["t"], "s": p.get("s") or "", "u": p["u"],
              "img": p.get("img") or "", "ts": p["ts"], "seen": p["ts"], "pf": pf or list(roles.GROUP_IDS), "tab": p["tab"]}
        out.append({k: v for k, v in it.items() if v not in ("", None)})
    return out


def apply(out_dir, picks, now=None):
    """Swap the picks in the built lists for the current ones. Leaves files it can't read alone."""
    now = now or int(time.time())
    its = items(picks, now)

    def merge(lst, tab, group=None):
        rest = [i for i in (lst or []) if not str(i.get("id", "")).startswith("pk")]
        mine = []
        for i in its:
            if i["tab"] != tab or (group and group not in i["pf"]):
                continue
            j = {k: v for k, v in i.items() if k != "tab" and (k != "pf" or not group)}
            mine.append(j)
        return mine + rest

    path = os.path.join(out_dir, "all.json")
    if os.path.exists(path):
        d = json.load(open(path))
        for t in TABS:
            d[t] = merge(d.get(t), t)
        json.dump(d, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
    for g in roles.GROUP_IDS:
        path = os.path.join(out_dir, f"p-{g}.json")
        if not os.path.exists(path):
            continue
        d = json.load(open(path))
        for t in TABS:
            d[t] = merge(d.get(t), t, g)
        json.dump(d, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
    return len(its)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "apply":
        print("picks applied:", apply(sys.argv[2], json.load(open(sys.argv[3]))))
    else:
        change()
