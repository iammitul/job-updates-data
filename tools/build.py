"""Builds the sample lists: openings, news, tool updates and learning posts, one file per group.

Usage: python3 tools/build.py <previous output dir> <output dir>

Every run reads what the sources publish now and merges it with the previous output, so a
post stays for a few days after it leaves its source's feed and an opening stays until its
board drops it. Only titles, a short summary and links are kept; the full page stays on the
publisher's or employer's site.
"""
import sys, os, re, gzip, json, time, html, hashlib, calendar, urllib.request, urllib.parse, urllib.error
import html.entities as HE
import concurrent.futures as cf
import multiprocessing
import statistics
import unicodedata
import xml.etree.ElementTree as ET
import feedparser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facts
import picks
import sponsors
import roles

HERE = os.path.dirname(os.path.abspath(__file__))
PREV, OUT = sys.argv[1:3]
NOW = int(time.time())
DAY = 86400
UA = "Mozilla/5.0 (compatible; list-builder/1.0)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

KEEP_DAYS = {"news": 5, "tools": 14, "learn": 21}
QUIET_MIN, QUIET_FLOOR_DAYS = 2, 45   # a quiet source still shows its latest 2 posts from the last 45 days
PER_DAY = 3                           # posts a day per source at "Normal"; a source can set perDay
MAX_PER_DAY = 10                      # the most any reader can pick ("More")
LATE_SECS = 3 * 3600
SUMMARY_LEN = 240
JOB_DAYS = 30                         # openings first seen in the last 30 days
STATE_VERSION = 2
report = []


def log(*a):
    print(*a, flush=True)


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def load_gz(path):
    try:
        with gzip.open(path, "rt") as f:
            return json.load(f)
    except Exception:
        return None


def save(name, data):
    path = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def get(url, accept="*/*", ua=UA, timeout=25, headers=None):
    h = {"User-Agent": ua, "Accept": accept, "Accept-Language": "en"}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def get_json(url, **kw):
    return json.loads(get(url, accept="application/json", **kw))


TAG = re.compile(r"<[^>]+>")
JUNK = re.compile(r"\s*(The post .{0,200} appeared first on .{0,80}\.?|Read more.*|Continue reading.*|\[…\]|\[\.\.\.\])\s*$", re.I)
IMG = re.compile(r"<img[^>]+src=[\"'](https?://[^\"']+)[\"']", re.I)


def text(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s or "")
    s = TAG.sub(" ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def trim(s, n=SUMMARY_LEN):
    s = s or ""
    if len(s) <= n:
        return s
    return s[:n].rsplit(" ", 1)[0].rstrip(",;:-(") + "…"


def canon(u):
    p = urllib.parse.urlsplit(u.strip())
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
         if not k.lower().startswith(("utm_", "ref", "fbclid", "gclid", "mc_", "source"))]
    return urllib.parse.urlunsplit(((p.scheme or "https").lower(), p.netloc.lower(), p.path, urllib.parse.urlencode(q), ""))


def hid(s):
    return hashlib.sha1(s.encode()).hexdigest()[:14]


def title_key(t):
    t = (t or "").lower().translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'}))
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def iso_ts(s):
    """Seconds for an ISO date or datetime string, or None."""
    if not s:
        return None
    if isinstance(s, (int, float)):
        return int(s / 1000) if s > 10**11 else int(s)
    s = str(s).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return calendar.timegm(time.strptime(s[:19] if "T" in fmt or " " in fmt else s[:10], fmt))
        except Exception:
            pass
    try:
        import email.utils
        return int(email.utils.parsedate_to_datetime(s).timestamp())
    except Exception:
        pass
    try:
        import datetime
        return int(datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except Exception:
        return None


# ================================================================ feeds

XML_ENT = {"amp", "lt", "gt", "quot", "apos"}


def clean_xml(raw):
    """Some feeds use HTML entities or stray bytes that strict XML parsers reject."""
    t = raw.decode("utf-8", "replace")
    i = t.find("<")
    t = t[i:] if i > 0 else t
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    t = re.sub(r"&([A-Za-z][A-Za-z0-9]*);", lambda m: m.group(0) if m.group(1) in XML_ENT else
               (f"&#{HE.name2codepoint[m.group(1)]};" if m.group(1) in HE.name2codepoint else ""), t)
    t = re.sub(r"&(?!#?\w+;)", "&amp;", t)
    return t.encode("utf-8")


def fetch_feed(url):
    err = None
    for ua in (UA, BROWSER_UA):
        try:
            raw = get(url, "application/rss+xml, application/atom+xml, application/xml, text/xml, */*", ua)
            p = feedparser.parse(raw)
            if not p.entries:
                p = feedparser.parse(clean_xml(raw))
            if p.entries:
                return p.entries, None
            err = "no entries"
        except Exception as ex:
            err = f"{type(ex).__name__}: {str(ex)[:120]}"
    return [], err


def when(e):
    for k in ("published_parsed", "updated_parsed", "created_parsed"):
        t = e.get(k)
        if t:
            return min(calendar.timegm(t), NOW)
    return None


def good_image(u):
    if not u or not u.startswith("http"):
        return False
    low = u.lower()
    return not any(x in low for x in ("pixel", "1x1", "feedburner", "gravatar", "emoji", ".svg", "spacer"))


def image(e):
    for k in ("media_thumbnail", "media_content"):
        for m in e.get(k) or []:
            u = m.get("url")
            if good_image(u) and m.get("medium") in (None, "image"):
                return u
    for l in e.get("links") or []:
        if l.get("rel") == "enclosure" and (l.get("type") or "").startswith("image") and good_image(l.get("href")):
            return l.get("href")
    for blob in [e.get("summary") or ""] + [c.get("value") or "" for c in e.get("content") or []]:
        m = IMG.search(blob)
        if m and good_image(m.group(1)):
            return m.group(1)
    return None


# Vendor blogs mix launches with guides, case studies and events. "product" keeps launches.
LAUNCH_RE = re.compile(r"\b(introduc\w*|launch\w*|now available|available (?:now|today|in|on|to|for)|rolling out|rolls out|"
                       r"general(?:ly)? availab\w*|\bga\b|unveil\w*|announc\w*|releas\w*|new|now (?:in|supports?|with|lets|has)|"
                       r"is here|are here|coming to|preview|beta|update[sd]?|what'?s new|v?\d+\.\d+|version|adds?|"
                       r"meet|ships?|expand\w*|upgrade\w*|feature\w*|integration)\b", re.I)
STORY_RE = re.compile(r"(^(how|why|what|when|where|who|inside|behind|lessons|a look|\d+ (?:ways|tips|reasons|best|things|trends|predictions))\b)|"
                      r"\b(case study|customer story|customer stories|guide|tips|webinar|podcast|interview|explained|best practices|"
                      r"how to|tutorial|checklist|template|ebook|report finds|survey|predictions?|trends|recap|roundup|"
                      r"year in review|look back|data from|study|research shows|scams?|polic(?:y|ies)|celebrat\w*|"
                      r"spotlight|stories|event|summit|conference|keynote|awards?|winners?|designing and building|"
                      r"vulnerabilit\w*|cve-\d+|security update|outage|incident|hiring|careers?|opinion|"
                      r"state of|lessons learned|behind the scenes|meet the|q&a|ama)\b|\?\s*$", re.I)
COMPANY_RE = re.compile(r"\b(raises|funding|series [a-f]|acquires|acquisition|ipo|earnings|appoints|lawsuit|partners? with)\b", re.I)


def is_launch(title):
    if COMPANY_RE.search(title) or STORY_RE.search(title):
        return False
    return bool(LAUNCH_RE.search(title))


# Learning posts: courses, tutorials, certifications, free classes.
LEARN_RE = re.compile(r"\b(courses?|tutorials?|full course|crash course|bootcamp|certificat\w*|certified|exam|"
                      r"learn\w*|lessons?|beginners?|step[- ]by[- ]step|explained|roadmap|guide|how to|"
                      r"masterclass|workshop|hands-on|from scratch|build (?:a|an|your)|project|interview|"
                      r"curriculum|syllabus|classes?|study|training|upskill\w*|skills?|free)\b", re.I)
FREE_RE = re.compile(r"\b(free|no[- ]cost|at no charge|audit for free|open course|youtube)\b", re.I)
PAID_RE = re.compile(r"\b(\$\d|₹\s?\d|€\s?\d|£\s?\d|paid|subscription|enroll now|tuition|fee|discount|deal|% off|coupon)\b", re.I)
SPAM_RE = re.compile(r"casino|roulette|betting|gambl|porn|nsfw|crypto pump|airdrop|loan offer", re.I)
DEALS_RE = re.compile(r"\b(deals?|% off|discount|black friday|cyber monday|sale|coupon|gift guide|price drop)\b", re.I)


def groups_of(src, title, summary):
    """The groups a post belongs to, or [] to drop it."""
    blob = f"{title} {summary or ''}"
    allowed = roles.GROUP_IDS if "all" in src["pf"] else src["pf"]
    if src.get("career"):
        career = roles.LOCAL_CAREER_RE.get(src.get("lang"), roles.CAREER_RE)
        if not career.search(title):
            return []
        # HR words (hiring, pay) overlap with job-market words, so they do not narrow a post down.
        hit = [g for g in roles.topics_for(blob, allowed) if g != "hr"]
        # General job-market news (layoffs, hiring, pay) matters to every group, and always to HR.
        out = hit or list(allowed)
        if "hr" in roles.GROUP_IDS and "hr" not in out:
            out.append("hr")
        return out
    if src.get("topic") == "none" and "all" not in src["pf"]:
        return list(allowed)
    check = title if src.get("strict") else blob
    return roles.topics_for(check, allowed)


PRERELEASE_RE = re.compile(r"\bnightly\b|\bnightly-dev\b|^(?:latest|stable|latest-oss)$|\bcollab-(?:staging|production)\b|\.dev\d|\bdev\d+\b", re.I)


def passes(src, tab, title, summary, link):
    blob = f"{title} {summary or ''}"
    if SPAM_RE.search(blob):
        return False
    if "/shorts/" in (link or ""):
        return False
    # Category pages that some feeds list as posts ("Agentic AI Archives").
    if re.search(r"\bArchives?$", title.strip()):
        return False
    # Nightly, dev and staging builds: nobody tracking their field needs these.
    if tab == "tools" and PRERELEASE_RE.search(title):
        return False
    if src.get("require") and not re.search(src["require"], blob, re.I):
        return False
    if src.get("require_title") and not re.search(src["require_title"], title, re.I):
        return False
    if src.get("skip") and re.search(src["skip"], title, re.I):
        return False
    if src.get("filter") == "product" and not is_launch(title):
        return False
    if tab == "tools" and src.get("filter") != "all" and not src.get("changelog") and STORY_RE.search(title):
        return False
    if src.get("filter") == "notproduct" and is_launch(title) and not STORY_RE.search(title):
        return False
    if tab == "learn" and src.get("learn") != "all" and not LEARN_RE.search(blob):
        return False
    if tab in ("news", "learn") and DEALS_RE.search(title) and src.get("deals") != "keep":
        return False
    return True


def posts_from(src, tab, entries):
    out = []
    entries = sorted(entries, key=lambda e: -(when(e) or 0))
    for e in entries[:src.get("max", 40)]:
        link, title = e.get("link"), text(e.get("title"))
        if src.get("gnews") and title:
            title = re.sub(r"\s+[-–|]\s+[^-–|]{2,60}$", "", title)
        if not link or not title:
            continue
        raw = text(e.get("summary") or "")
        if not raw and e.get("media_description"):
            raw = text(e.get("media_description"))
        summary = "" if src.get("nosummary") else trim(JUNK.sub("", raw))
        summary = re.sub(r"\s*Discussion\s*\|\s*Link\s*$", "", summary)
        if summary:
            summary = re.sub(r"^\s*(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|[A-Z][a-z]{2,8} \d{1,2},? \d{4})\s*[-–:|]?\s*", "", summary)
            low, tl = summary.lower(), title.lower()
            if low.rstrip("…").strip() in tl:
                summary = ""
            elif low.startswith(tl[:40]):
                rest = summary[len(title):].lstrip(" .:-–|")
                summary = rest if len(rest) > 40 else ""
        if not passes(src, tab, title, summary, link):
            continue
        pf = groups_of(src, title, summary)
        if not pf:
            continue
        it = {"id": hid(canon(link)), "src": src["id"], "t": title, "s": summary, "u": link,
              "img": image(e), "ts": when(e), "pf": pf}
        if tab == "learn":
            blob = f"{title} {summary}"
            if src.get("free") or (FREE_RE.search(blob) and not PAID_RE.search(blob)):
                it["free"] = 1
        if "youtube.com" in link and not it["img"]:
            m = re.search(r"[?&]v=([\w-]{6,})", link)
            if m:
                it["img"] = f"https://i.ytimg.com/vi/{m.group(1)}/hqdefault.jpg"
        out.append(it)
    return out


def day_ranks(items, prev_dr):
    """Rank within each source's day (1 = first seen). Readers see the top perDay."""
    groups = {}
    for it in items:
        groups.setdefault((it["src"], time.strftime("%Y-%m-%d", time.gmtime(it["ts"]))), []).append(it)
    out = []
    for group in groups.values():
        taken = set()
        for it in group:
            r = prev_dr.get(it["id"])
            if r and r not in taken:
                it["dr"] = r
                taken.add(r)
            else:
                it.pop("dr", None)
        free = (r for r in range(1, 1000) if r not in taken)
        for it in sorted((i for i in group if "dr" not in i), key=lambda i: (i.get("seen") or 0, i["ts"] or 0)):
            it["dr"] = next(free)
        out += [i for i in group if i["dr"] <= MAX_PER_DAY]
    return sorted(out, key=lambda i: i["ts"], reverse=True)


def build_posts(tab, sources, fetched, prev_items):
    """Posts for one tab across all groups. Each post carries the groups it belongs to."""
    prev = {i["id"]: i for i in prev_items}
    merged = {}
    base_cut = NOW - KEEP_DAYS[tab] * DAY
    for src in sources:
        entries, err = fetched.get(src["id"], ([], "not fetched"))
        kept = 0
        for it in sorted(posts_from(src, tab, entries), key=lambda i: -(i["ts"] or 0)):
            if it["id"] in merged:
                continue
            old = prev.get(it["id"])
            it["seen"] = old["seen"] if old else NOW
            if it["ts"] is None:
                it["ts"] = it["seen"]
            if not old and it["ts"] < base_cut:
                it["seen"] = it["ts"]          # a backfilled older post is filed by its own date
            if it["ts"] >= base_cut or (kept < QUIET_MIN and it["ts"] >= NOW - QUIET_FLOOR_DAYS * DAY):
                merged[it["id"]] = it
                kept += 1
        src["_kept"] = kept
    by_id = {s["id"]: s for s in sources}
    for pid, it in prev.items():
        if pid in merged or it["src"] not in by_id or it["ts"] < NOW - QUIET_FLOOR_DAYS * DAY:
            continue
        if it["ts"] < base_cut and it["seen"] < base_cut:
            # Old posts stay only as a quiet source's latest two; the fresh fetch decides that.
            continue
        # Carried-over posts meet today's rules too, so a tightened filter clears them at once.
        if not passes(by_id[it["src"]], tab, it["t"], it.get("s"), it.get("u")):
            continue
        merged[pid] = it
    # One post under two links from the same source: keep the first.
    first = {}
    for it in sorted(merged.values(), key=lambda i: (i.get("seen") or 0, i["id"])):
        k = (it["src"], title_key(it["t"]))
        if k in first:
            del merged[it["id"]]
        else:
            first[k] = it
    for it in merged.values():
        if it["seen"] > it["ts"] + LATE_SECS:
            it["seen"] = it["ts"] + LATE_SECS
    items = day_ranks(list(merged.values()), {i["id"]: i.get("dr") for i in prev.values()})
    for i in items:
        if (i.get("img") or "").startswith("http://"):
            i["img"] = "https://" + i["img"][7:]
        s_, t_ = (i.get("s") or ""), i["t"]
        if s_ and s_.lower().startswith(t_.lower()[:40]):
            rest = s_[len(t_):].lstrip(" .:-–|")
            i["s"] = rest if len(rest) > 40 else ""
        for k in ("img", "s"):
            if not i.get(k):
                i.pop(k, None)
    return items


# ================================================================ openings

HYBRID_RE = re.compile(r"\bhybrid\b", re.I)
ONSITE_RE = re.compile(r"\b(?:on-?site|in[- ]office|office[- ]based|in person)\b", re.I)


GENDER_RE = re.compile(r"\s*[\(\[]\s*(?:all genders?|(?=[^\)\]]*[/|])(?:(?:[mwfdxhko]\*?|div\.?|divers)\s*[/|,]?\s*){2,})(?:\s*,?\s*\d+\s*[–-]\s*\d+\s*%)?\s*[\)\]]", re.I)


CITY = {}   # town -> country name, for towns the place rules do not list (GeoNames, CC BY 4.0)
for _cc, _names in load(os.path.join(HERE, "cities.json"), {}).items():
    for _n in _names.split("|"):
        CITY[_n] = _cc.lower()


def city_country(loc):
    """"Augsburg" is in Germany. Only for a place name with no country in it."""
    for part in re.split(r"[,/|;()•·]| - | or | and ", loc or ""):
        k = "".join(c for c in unicodedata.normalize("NFKD", part.lower()) if not unicodedata.combining(c))
        k = re.sub(r"\s+", " ", k.replace("ß", "ss").replace("ø", "o").replace("ł", "l")).strip()
        k = re.sub(r"^(?:greater|metro|city of|area) | (?:area|office|hq|city)$", "", k)
        if k in CITY:
            return COUNTRY_CODES.get(CITY[k]) or roles.EU_NAMES.get(CITY[k], "")
    return ""


def norm_job(board, jid, title, company, location, url, posted=None, remote=False, salary=None, raw_type="",
             logo=None, extra_place="", workplace=None, desc=None, closes=None):
    """workplace: "remote", "hybrid" or "onsite" when the board says so. It wins over a remote flag
    or the word Remote in a list of locations, because boards often mark hybrid jobs as remote."""
    title = GENDER_RE.sub("", text(title)).strip(" -–,")[:140]
    title = re.sub(r"\s*[-–:(]*\s*\bjob description\b\)?\s*$", "", title, flags=re.I) or title
    title = facts.clean_title(title)
    company = text(company)[:80]
    if not title or not company or not url or not str(url).startswith("http"):
        return None
    pf = roles.groups_for_title(title)
    if not pf:
        return None
    loc = text(location)[:120]
    wp = (workplace or "").lower().replace("-", "").replace("_", "").replace(" ", "")
    wp = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "inoffice": "onsite", "office": "onsite"}.get(wp)
    if not wp:
        if HYBRID_RE.search(loc) or HYBRID_RE.search(title):
            wp = "hybrid"
        elif ONSITE_RE.search(loc):
            wp = "onsite"
    rg, rm, aw = roles.place_of(f"{loc} {extra_place}".strip(), remote_hint=remote and wp in (None, "remote"))
    if wp in ("hybrid", "onsite"):
        rm, aw = False, False
    if aw:
        # "Engineer (UK Based)" on a board that says Worldwide: the title wins.
        rg_t, _, _ = roles.place_of(title, strict=True)
        if rg_t:
            rg, aw = rg_t, False
    if not rg and not aw and not roles.OTHER_ASIA_RE.search(loc):
        # A city we do not cover. A title like "Engineer (London)" can still tell.
        rg2, rm2, _ = roles.place_of(title, strict=True)
        rg = rg2
        rm = rm or rm2
    if not rg and not aw and not roles.OTHER_ASIA_RE.search(loc):
        town = city_country(loc)
        if town:
            extra_place = f"{extra_place} {town}".strip()
            rg, _, _ = roles.place_of(town)
    if not rg and not aw:
        return None
    j = {"id": f"{board}:{jid}", "t": title, "c": company, "ck": re.sub(r"[^a-z0-9]+", "", company.lower())[:40],
         "l": loc or ("Remote" if rm else ""), "rg": rg, "u": url, "pf": pf, "lv": roles.level_of(title)}
    if rm:
        j["rm"] = 1
    if aw:
        j["aw"] = 1
    if wp == "hybrid":
        j["wp"] = "h"
    elif wp == "onsite":
        j["wp"] = "o"
    if "eu" in rg:
        cn = roles.countries_of(f"{loc} {extra_place}")
        if not cn and not loc:
            cn = roles.countries_of(title)
        if cn:
            j["cn"] = cn
    ty = roles.type_of(title, raw_type)
    if ty:
        j["ty"] = ty
    if salary:
        j["sal"] = salary[:40]
    if posted:
        j["ts"] = posted
    hours = facts.hours_of(raw_type)
    if hours and ty != "intern":
        j["hr"] = hours
    if closes and NOW - DAY < closes < NOW + 400 * DAY:
        j["cl"] = closes
    if desc:
        old = READ_BEFORE.get(j["id"])
        # Posts hardly change once they are up: most keep what was read before, a few are read again each time.
        if old is not None and (NOW // 3600 + int(hid(j["id"]), 16)) % 24:
            for k, v in old.items():
                if k == "lv" or not j.get(k):
                    j[k] = v
        else:
            add_facts(j, facts.plain(desc))
    return j


READ_BEFORE = {}   # job id -> the facts read from its text in an earlier run


def add_facts(j, body):
    """Short facts from the post's text. The text itself is not kept."""
    if len(body) < 200:
        return j
    sk = facts.skills_of(j["t"], body, j["pf"])
    if sk:
        j["sk"] = sk
    yr = facts.years_of(body)
    if yr:
        j["yr"] = yr
        # A title that says nothing about level: the years asked for can.
        if j["lv"] == "mid" and not roles.MID_RE.search(j["t"]):
            j["lv"] = "senior" if yr >= 7 else "entry" if yr == 1 else "mid"
    la = facts.languages_of(body)
    if la:
        j["la"] = la
    if not j.get("sal"):
        sal = facts.pay_of(body, j["l"])
        if sal:
            j["sal"] = sal
    return j


CUR = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "CAD": "CA$", "AUD": "A$"}


def money(lo, hi, cur="USD", period=""):
    def fmt(v):
        if v is None:
            return None
        v = float(v)
        if cur == "INR" and v >= 100000:
            return f"{v / 100000:.0f}L" if v < 10000000 else f"{v / 10000000:.1f}Cr"
        if v >= 1000:
            return f"{v / 1000:.0f}K"
        return f"{v:.0f}"
    a, b = fmt(lo), fmt(hi)
    if not a and not b:
        return None
    sym = CUR.get((cur or "USD").upper(), (cur or "") + " ")
    per = {"hourly": "/hr", "hour": "/hr", "monthly": "/mo", "month": "/mo"}.get((period or "").lower(), "")
    if a and b and a != b:
        return f"{sym}{a}–{sym}{b}{per}"
    return f"{sym}{a or b}{per}"


PAY_NUM = re.compile(r"(\d[\d.,]*)\s*(K|L|Cr|M)?(?![A-Za-z])", re.I)
PAY_CUR = [("CA$", "CAD"), ("C$", "CAD"), ("A$", "AUD"), ("S$", "SGD"), ("US$", "USD"), ("$", "USD"), ("£", "GBP"),
           ("€", "EUR"), ("₹", "INR"), ("CHF", "CHF"), ("PLN", "PLN"), ("SEK", "SEK"), ("USD", "USD"), ("GBP", "GBP"),
           ("EUR", "EUR"), ("INR", "INR")]
PAY_YEAR = {"USD": (15e3, 2e6), "GBP": (12e3, 1e6), "EUR": (12e3, 1e6), "INR": (1e5, 5e7), "CAD": (15e3, 2e6),
            "AUD": (15e3, 2e6), "SGD": (12e3, 2e6), "CHF": (20e3, 1e6), "PLN": (30e3, 2e6), "SEK": (1.5e5, 5e6)}


def pay_range(sal):
    """"$135K – $180K" gives (135000, 180000, "USD"). Yearly pay only: hourly, daily and monthly give None."""
    if not sal or re.search(r"/\s*(hr|h|hour|mo|month|day|wk|week)|per (hour|month|day|week)|hourly|monthly|daily", sal, re.I):
        return None
    cur = next((c for sign, c in PAY_CUR if sign in sal), None)
    if not cur:
        return None
    vals = []
    for num, unit in PAY_NUM.findall(sal):
        n = num.rstrip(".,")
        u = (unit or "").upper()
        # "93.5K" has a decimal point; "70.000" and "70,000" have a thousands mark.
        if not u and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", n):
            n = re.sub(r"[.,]", "", n)
        try:
            v = float(n.replace(",", ""))
        except ValueError:
            continue
        vals.append(v * {"K": 1e3, "L": 1e5, "CR": 1e7, "M": 1e6}.get(u, 1))
    if not vals:
        return None
    lo, hi = min(vals[:2]), max(vals[:2])
    a, b = PAY_YEAR[cur]
    if lo < a or hi > b or hi > lo * 4:
        return None
    return int(lo), int(hi), cur


# The currency that speaks for each region, and how many jobs a figure needs before it is shown.
PAY_REGION = {"us": "USD", "uk": "GBP", "eu": "EUR", "in": "INR"}
PAY_MIN = 8


# Sister sites with one owner count as one source of pay.
PAY_FAMILY = {k: "devit" for k in ("j-germantechjobs", "j-devitjobs-nl", "j-devitjobs-uk", "j-devitjobs-us", "j-devitjobs-fr",
                                   "j-swissdevjobs", "j-devjob-ro")}
PAY_SKIP = {"j-adzuna"}   # its terms do not allow figures made from its listings


def fair_sample(rows):
    """No employer counts more than five times, and no single job site makes up more than half."""
    per, kept = {}, []
    for r in rows:
        per[r["ck"]] = per.get(r["ck"], 0) + 1
        if per[r["ck"]] <= 5:
            kept.append(r)
    by = {}
    for r in kept:
        by.setdefault(r["fam"], []).append(r)
    if not by:
        return []
    big = max((f for f in by if f != "co"), key=lambda f: len(by[f]), default=None)
    if big and len(by[big]) > len(kept) / 2:
        rest = [r for r in kept if r["fam"] != big]
        if len(rest) < PAY_MIN:
            return []
        part, n = sorted(by[big], key=lambda r: r["v"]), len(rest)
        kept = rest + [part[int((i + 0.5) * len(part) / n)] for i in range(n)]
    return kept


def pay_table(jobs):
    """Usual yearly pay per field and region from the openings that show pay: middle, usual range and
    the middle for each level with enough jobs. {"marketing": {"us": {"n": 70, "m": 175000, ...}}}"""
    out = {}
    def at(vals, q):
        return int(vals[int(q * (len(vals) - 1))])
    for g in roles.GROUP_IDS:
        for rg, cur in PAY_REGION.items():
            rows = fair_sample([{"v": (j["pa"][0] + j["pa"][1]) / 2, "lv": j["lv"], "ck": j["ck"],
                                 "fam": "co" if j["src"] == "j-companies" else PAY_FAMILY.get(j["src"], j["src"])} for j in jobs
                                if g in j["pf"] and rg in j["rg"] and j.get("pa") and j.get("pc") == cur and j["src"] not in PAY_SKIP
                                and j.get("ty") != "intern"])
            if len(rows) < PAY_MIN:
                continue
            vals = sorted(r["v"] for r in rows)
            row = {"n": len(vals), "c": len({r["ck"] for r in rows}), "m": int(statistics.median(vals)),
                   "lo": at(vals, 0.1), "hi": at(vals, 0.9), "q1": at(vals, 0.25), "q3": at(vals, 0.75)}
            levels = {}
            for lv in ("entry", "mid", "senior"):
                part = [r["v"] for r in rows if r["lv"] == lv]
                if len(part) >= PAY_MIN:
                    levels[lv] = [int(statistics.median(part)), len(part)]
            # A few very high paying employers can push mid above senior. Then only the overall figure is fair.
            steps = [v[0] for v in levels.values()]
            if steps == sorted(steps):
                row.update(levels)
            out.setdefault(g, {})[rg] = row
    return out


# How many openings of each region a field's file holds, newest first: a busy country must not push out a quiet one.
JOB_QUOTA = {"us": 1100, "uk": 900, "eu": 1300, "in": 700, "any": 400}
PER_COMPANY = 25


def pick_jobs(jobs, g):
    """The newest openings of a field, fair to every region and every European country, no employer filling the list."""
    left, firm, land, out = dict(JOB_QUOTA), {}, {}, []
    for j in jobs:
        if g not in j["pf"] or firm.get(j["ck"], 0) >= PER_COMPANY:
            continue
        rgs = j["rg"] or ["any"]
        small = "eu" in rgs and any(land.get(c, 0) < 60 for c in j.get("cn", []))
        if not small and not any(left[r] > 0 for r in rgs):
            continue
        for r in rgs:
            left[r] -= 1
        for c in j.get("cn", []):
            land[c] = land.get(c, 0) + 1
        firm[j["ck"]] = firm.get(j["ck"], 0) + 1
        out.append(j)
    return out


def board_greenhouse(token, name):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true", timeout=60)
    out = []
    for r in d.get("jobs", []):
        j = norm_job("gh", f"{token}:{r['id']}", r.get("title"), name or r.get("company_name") or token,
                     (r.get("location") or {}).get("name"), r.get("absolute_url"),
                     posted=iso_ts(r.get("first_published") or r.get("updated_at")), desc=r.get("content"),
                     closes=iso_ts(r.get("application_deadline")))
        if j:
            out.append(j)
    return out


def board_lever(token, name):
    rows = None
    for host in ("api.lever.co", "api.eu.lever.co"):
        try:
            rows = get_json(f"https://{host}/v0/postings/{token}?mode=json")
            if rows:
                break
        except urllib.error.HTTPError:
            continue
    out = []
    for r in rows or []:
        cat = r.get("categories") or {}
        sal = None
        sr = r.get("salaryRange") or {}
        if sr.get("min") or sr.get("max"):
            sal = money(sr.get("min"), sr.get("max"), sr.get("currency") or "USD", sr.get("interval", "").replace("per-", ""))
        loc = cat.get("location") or ", ".join(cat.get("allLocations") or [])
        j = norm_job("lv", f"{token}:{r['id']}", r.get("text"), name, loc, r.get("hostedUrl"),
                     posted=iso_ts(r.get("createdAt")), remote=(r.get("workplaceType") == "remote"),
                     salary=sal, raw_type=cat.get("commitment") or "",
                     workplace=r.get("workplaceType") if r.get("workplaceType") in ("remote", "hybrid", "onsite") else None,
                     desc="\n".join([r.get("description") or "", r.get("additional") or ""] +
                                    [f"{x.get('text')}\n{x.get('content')}" for x in r.get("lists") or []]))
        if j:
            out.append(j)
    return out


def board_ashby(token, name):
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true")
    out = []
    for r in d.get("jobs", []):
        if r.get("isListed") is False:
            continue
        locs = [r.get("location") or ""] + [(s.get("location") or "") for s in r.get("secondaryLocations") or []]
        sal = ((r.get("compensation") or {}).get("compensationTierSummary") or "").split("•")[0].strip() or None
        j = norm_job("ab", f"{token}:{r['id']}", r.get("title"), name, ", ".join(x for x in locs if x),
                     r.get("jobUrl"), posted=iso_ts(r.get("publishedAt")),
                     remote=bool(r.get("isRemote")) if not r.get("workplaceType") else r.get("workplaceType") == "Remote",
                     salary=sal, raw_type=re.sub(r"(?<=[a-z])(?=[A-Z])", "-", r.get("employmentType") or ""), workplace=r.get("workplaceType"),
                     desc=r.get("descriptionHtml") or r.get("descriptionPlain"), closes=iso_ts(r.get("applicationDeadline")))
        if j:
            out.append(j)
    return out


def board_smartrecruiters(token, name):
    rows = []
    for offset in (0, 100, 200):
        d = get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100&offset={offset}")
        rows += d.get("content", [])
        if len(d.get("content", [])) < 100:
            break
    out = []
    for r in rows:
        loc = r.get("location") or {}
        country = COUNTRY_CODES.get((loc.get("country") or "").lower(), "")
        place = ", ".join(x for x in [loc.get("city"), country] if x)
        url = f"https://jobs.smartrecruiters.com/{token}/{r['id']}"
        j = norm_job("sr", f"{token}:{r['id']}", r.get("name"), name, place, url,
                     posted=iso_ts(r.get("releasedDate")), remote=bool(loc.get("remote")),
                     raw_type=(r.get("typeOfEmployment") or {}).get("label") or "",
                     workplace="remote" if loc.get("remote") and not loc.get("hybrid") else ("hybrid" if loc.get("hybrid") else None))
        if j:
            out.append(j)
    return out


WD_AGO = re.compile(r"(\d+)\+?\s+days?\s+ago", re.I)


def board_workday(token, name):
    """Workday career sites. token is "tenant|wdN|site". Reads the newest 100 postings."""
    tenant, wd, site = token.split("|")
    base = f"https://{tenant}.{wd}.myworkdayjobs.com"
    out = []
    for offset in range(0, 100, 20):
        body = json.dumps({"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""}).encode()
        req = urllib.request.Request(f"{base}/wday/cxs/{tenant}/{site}/jobs", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "Accept": "application/json",
                                              "User-Agent": BROWSER_UA, "Accept-Language": "en-US"})
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read())
        rows = d.get("jobPostings") or []
        for r in rows:
            posted = (r.get("postedOn") or "").lower()
            if "today" in posted:
                ago = 0
            elif "yesterday" in posted:
                ago = 1
            else:
                m = WD_AGO.search(posted)
                ago = int(m.group(1)) if m else 30
            path = r.get("externalPath") or ""
            loc = r.get("locationsText") or ""
            if re.match(r"^\d+ locations?$", loc, re.I):
                loc = " ".join(r.get("bulletFields") or [])
            j = norm_job("wd", f"{tenant}:{path.rsplit('_', 1)[-1] or hid(path)}", r.get("title"), name, loc,
                         f"{base}/en-US/{site}{path}", posted=NOW - ago * DAY)
            if j:
                out.append(j)
        if len(rows) < 20:
            break
        time.sleep(1.5)
    return out


def _tag(el, *names):
    for n in names:
        x = el.find(n)
        if x is not None and (x.text or "").strip():
            return x.text.strip()
    return ""


def board_recruitee(token, name):
    d = get_json(f"https://{token}.recruitee.com/api/offers/", timeout=40)
    out = []
    for r in d.get("offers", []):
        if r.get("status") not in (None, "published"):
            continue
        place = ", ".join(x for x in [r.get("city"), r.get("country")] if x) or r.get("location") or ""
        sr, sal = r.get("salary") or {}, None
        if (sr.get("min") or sr.get("max")) and (sr.get("period") or "year") in ("year", "yearly", "annual"):
            sal = money(sr.get("min"), sr.get("max"), sr.get("currency") or "EUR")
        wp = "remote" if r.get("remote") and not r.get("hybrid") and not r.get("on_site") else "hybrid" if r.get("hybrid") else "onsite" if r.get("on_site") else None
        j = norm_job("rc", f"{token}:{r['id']}", r.get("title"), name or r.get("company_name") or token, place, r.get("careers_url"),
                     posted=iso_ts(r.get("published_at") or r.get("created_at")), remote=wp == "remote", salary=sal,
                     raw_type=(r.get("employment_type_code") or "").replace("_", "-"), workplace=wp,
                     desc=f"{r.get('description') or ''}\n{r.get('requirements') or ''}", closes=iso_ts(r.get("close_at")))
        if j:
            out.append(j)
    return out


def board_personio(token, name):
    raw = None
    for tld in ("de", "com"):
        try:
            raw = get(f"https://{token}.jobs.personio.{tld}/xml?language=en", timeout=40)
            break
        except urllib.error.HTTPError as e:
            if e.code != 404 or tld == "com":
                raise
    root = ET.fromstring(raw)
    out = []
    for p in root.iter("position"):
        offices = [_tag(p, "office")] + [o.text or "" for o in p.findall("additionalOffices/office")]
        loc = ", ".join(x for x in dict.fromkeys(offices) if x)
        body = "\n".join(f"{_tag(x, 'name')}\n{_tag(x, 'value')}" for x in p.findall("jobDescriptions/jobDescription"))
        jid = _tag(p, "id")
        j = norm_job("pe", f"{token}:{jid}", _tag(p, "name"), name or _tag(p, "subcompany") or token, loc,
                     f"https://{token}.jobs.personio.{tld}/job/{jid}", posted=iso_ts(_tag(p, "createdAt")),
                     raw_type=f"{_tag(p, 'schedule')} {_tag(p, 'employmentType')}", desc=body)
        if j:
            out.append(j)
    return out


TT = "{https://teamtailor.com/locations}"


def board_teamtailor(token, name):
    root = ET.fromstring(get(f"https://{token}.teamtailor.com/jobs.rss", timeout=40))
    company = name or (root.findtext("channel/title") or token)
    out = []
    for it in root.iter("item"):
        places = []
        for l in it.iter(f"{TT}location"):
            places.append(", ".join(x for x in [l.findtext(f"{TT}city"), l.findtext(f"{TT}country")] if x))
        rs = (it.findtext("remoteStatus") or "").lower()
        link = it.findtext("link") or ""
        j = norm_job("tt", f"{token}:{it.findtext('guid') or hid(link)}", it.findtext("title"), company, "; ".join(x for x in places[:4] if x), link,
                     posted=iso_ts(it.findtext("pubDate")), remote=rs == "fully",
                     workplace={"fully": "remote", "hybrid": "hybrid", "none": None}.get(rs), desc=it.findtext("description"))
        if j:
            out.append(j)
    return out


def board_workable(token, name):
    d = get_json(f"https://apply.workable.com/api/v1/widget/accounts/{token}?details=true", timeout=40)
    out, seen = [], set()
    for r in d.get("jobs", []):
        if r.get("shortcode") in seen:
            continue
        seen.add(r.get("shortcode"))
        place = ", ".join(x for x in [r.get("city"), r.get("state"), r.get("country")] if x)
        j = norm_job("wk", f"{token}:{r['shortcode']}", r.get("title"), name or d.get("name") or token, place, r.get("url"),
                     posted=iso_ts(r.get("published_on") or r.get("created_at")), remote=bool(r.get("telecommuting")),
                     raw_type=r.get("employment_type") or "", desc=r.get("description"))
        if j:
            out.append(j)
    return out


def board_breezy(token, name):
    d = get_json(f"https://{token}.breezy.hr/json?verbose=true", timeout=40)
    out = []
    for r in d if isinstance(d, list) else []:
        l = r.get("location") or {}
        sal = r.get("salary") or None
        if sal and re.search(r"hour|month|week|day", sal, re.I):
            sal = None
        place = ", ".join(x for x in [l.get("city"), (l.get("state") or {}).get("name"), (l.get("country") or {}).get("name")] if x) or l.get("name") or ""
        j = norm_job("bz", f"{token}:{r['id']}", r.get("name"), name or (r.get("company") or {}).get("name") or token, place, r.get("url"),
                     posted=iso_ts(r.get("published_date")), remote=bool(l.get("is_remote")),
                     raw_type=re.sub(r"(?<=[a-z])(?=[A-Z])", "-", (r.get("type") or {}).get("id") or ""), desc=r.get("description"),
                     salary=salary_text(re.sub(r"\s*/\s*(?:yr|year).*$", "", sal)) if sal else None)
        if j:
            out.append(j)
    return out


def board_pinpoint(token, name):
    d = get_json(f"https://{token}.pinpointhq.com/postings.json", timeout=40)
    out = []
    for r in d.get("data", []):
        l = r.get("location") or {}
        sal = None
        if (r.get("compensation_minimum") or r.get("compensation_maximum")) and (r.get("compensation_frequency") or "year") == "year" and r.get("compensation_visible", True):
            sal = money(r.get("compensation_minimum"), r.get("compensation_maximum"), r.get("compensation_currency") or "GBP")
        j = norm_job("pp", f"{token}:{r['id']}", r.get("title"), name or token, ", ".join(x for x in [l.get("city"), l.get("province"), l.get("name")] if x),
                     r.get("url"), posted=iso_ts(r.get("published_at") or r.get("created_at")), remote=r.get("workplace_type") == "remote",
                     workplace=r.get("workplace_type"), salary=sal, raw_type=(r.get("employment_type") or "").replace("_", "-"),
                     desc="\n".join(str(r.get(k) or "") for k in ("description", "key_responsibilities", "skills_knowledge_expertise")),
                     closes=iso_ts(r.get("deadline_at")))
        if j:
            out.append(j)
    return out


KEKA_ID = re.compile(r"(?:/ats/documents/|/embedjobs/js/)([0-9a-f]{8}-[0-9a-f-]{27})", re.I)


def board_keka(token, name):
    base = f"https://{token}.keka.com/careers"
    m = KEKA_ID.search(get(base).decode("utf-8", "replace"))
    d = get_json(f"{base}/api/embedjobs/default/active/{m.group(1)}" if m else f"{base}/api/jobs/default/active", timeout=40)
    out = []
    for r in d if isinstance(d, list) else []:
        sr, sal = r.get("salaryRange") or {}, None
        place = "; ".join(", ".join(dict.fromkeys(x for x in [l.get("city"), l.get("state"), l.get("countryName") or l.get("country")] if isinstance(x, str) and x))
                          or l.get("name") or "" for l in (r.get("jobLocations") or [])[:4])
        if not place and sr.get("currency") == "INR":
            place = "India"
        if sr.get("maximum") and sr.get("salaryPeriod") in (0, 4) and sr["maximum"] >= 100000:
            sal = money(sr.get("minimum") or None, sr["maximum"], sr.get("currency") or "INR")
        xp = r.get("experience") or ""
        j = norm_job("kk", f"{token}:{r['id']}", r.get("title"), name or token, place, f"{base}/jobdetails/{r['id']}",
                     posted=iso_ts(r.get("publishedOn")), salary=sal, raw_type={1: "part-time", 2: "full-time"}.get(r.get("jobType"), ""),
                     desc=f"{r.get('description') or ''}\n{xp + ' experience' if re.search(r'[1-9]', xp) else ''}")
        if j:
            out.append(j)
    return out


ZOHO_JOBS = re.compile(r'<input[^>]*?id="jobs"[^>]*?value="([^"]*)"|<input[^>]*?value="([^"]*)"[^>]*?id="jobs"', re.S)


def board_zoho(token, name):
    """Zoho Recruit career sites. token is the host's first part and ending: "acme.in"."""
    t, _, tld = token.rpartition(".")
    base = f"https://{t}.zohorecruit.{tld}/jobs/Careers"
    m = ZOHO_JOBS.search(get(base, timeout=40).decode("utf-8", "replace"))
    if not m:
        raise RuntimeError("no jobs on the page")
    out = []
    for r in json.loads(html.unescape(m.group(1) or m.group(2) or "[]")):
        if r.get("Publish") is False or r.get("Is_Locked"):
            continue
        remote = bool(r.get("Remote_Job"))
        place = ", ".join(str(x) for x in [r.get("City"), r.get("State"), r.get("Country")] if x) or ("India" if tld == "in" else "")
        xp = str(r.get("Work_Experience") or "")
        j = norm_job("zr", f"{token}:{r['id']}", r.get("Posting_Title") or r.get("Job_Opening_Name"), name or t, place, f"{base}/{r['id']}",
                     posted=iso_ts(r.get("Date_Opened")), remote=remote, raw_type=str(r.get("Job_Type") or ""),
                     desc=f"{r.get('Job_Description') or ''} {' '.join(map(str, r.get('Required_Skills') or [])) if isinstance(r.get('Required_Skills'), list) else r.get('Required_Skills') or ''}"
                          f"\n{xp + ' experience' if re.search('[1-9]', xp) else ''}")
        if j:
            out.append(j)
    return out


# SmartRecruiters and Workday give the post's text only one job at a time.

def detail_smart(jid):
    token, _, pid = jid[3:].rpartition(":")
    d = get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings/{pid}")
    sec = (d.get("jobAd") or {}).get("sections") or {}
    return "\n".join((sec.get(k) or {}).get("text") or "" for k in ("jobDescription", "qualifications", "additionalInformation"))


def detail_workday(url):
    m = re.match(r"https://([^.]+)\.(wd\d+)\.myworkdayjobs\.com/en-US/([^/]+)(/.*)$", url)
    d = get_json(f"https://{m.group(1)}.{m.group(2)}.myworkdayjobs.com/wday/cxs/{m.group(1)}/{m.group(3)}{m.group(4)}", ua=BROWSER_UA)
    return (d.get("jobPostingInfo") or {}).get("jobDescription") or ""


SMART_DETAILS, WORKDAY_DETAILS = 260, 70   # posts opened per run


def fill_details(jobs, state):
    """Opens the newest posts whose text has not been read yet and keeps the facts for later runs."""
    memo = state.setdefault("details", {})
    todo = {"sr": [], "wd": []}
    for j in jobs:
        b = j["id"].split(":")[0]
        if b in todo and j["id"] not in memo:
            todo[b].append(j)

    def read(j):
        try:
            body = detail_smart(j["id"]) if j["id"].startswith("sr:") else detail_workday(j["u"])
            x = add_facts({"t": j["t"], "pf": j["pf"], "lv": j["lv"], "l": j["l"], "sal": j.get("sal")}, facts.plain(body))
            memo[j["id"]] = {k: x[k] for k in ("sk", "yr", "la", "sal", "lv") if x.get(k)}
        except urllib.error.HTTPError as e:
            if e.code in (404, 410, 403):
                memo[j["id"]] = {}
            return e.code
        except Exception:
            return 1
        return 0

    def workday():
        bad = 0
        for j in todo["wd"][:WORKDAY_DETAILS]:
            bad = bad + 1 if read(j) else 0
            if bad >= 4:
                break
            time.sleep(1)

    with cf.ThreadPoolExecutor(6) as pool:
        w = pool.submit(workday)
        list(pool.map(read, todo["sr"][:SMART_DETAILS]))
        w.result()
    for j in jobs:
        for k, v in (memo.get(j["id"]) or {}).items():
            if not j.get(k) or k == "lv":
                j[k] = v
    ids = {j["id"] for j in jobs}
    for k in [k for k in memo if k not in ids]:
        del memo[k]


COUNTRY_CODES = {"in": "India", "us": "United States", "gb": "United Kingdom", "uk": "United Kingdom",
                 "de": "Germany", "fr": "France", "nl": "Netherlands", "ie": "Ireland", "es": "Spain", "it": "Italy",
                 "pl": "Poland", "pt": "Portugal", "se": "Sweden", "dk": "Denmark", "fi": "Finland", "no": "Norway",
                 "be": "Belgium", "at": "Austria", "ch": "Switzerland", "cz": "Czechia", "ro": "Romania", "hu": "Hungary",
                 "gr": "Greece", "ca": "Canada", "au": "Australia", "sg": "Singapore", "jp": "Japan", "br": "Brazil",
                 "mx": "Mexico", "cn": "China", "ae": "United Arab Emirates"}


def fix_country(s):
    s = (s or "").strip()
    if re.fullmatch(r"\(?[A-Z]{2}\)?", s):
        return COUNTRY_CODES.get(s.strip("()").lower(), s)
    return s


def board_remotive():
    d = get_json("https://remotive.com/api/remote-jobs")
    out = []
    for r in d.get("jobs", []):
        j = norm_job("rt", r["id"], r.get("title"), r.get("company_name"), r.get("candidate_required_location") or "Worldwide",
                     r.get("url"), posted=iso_ts(r.get("publication_date")), remote=True,
                     salary=(r.get("salary") or None), raw_type=r.get("job_type") or "")
        if j:
            out.append(j)
    return out


def board_remoteok():
    rows = get_json("https://remoteok.com/api", ua=BROWSER_UA)
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not r.get("position"):
            continue
        sal = money(r.get("salary_min") or None, r.get("salary_max") or None) if (r.get("salary_min") or r.get("salary_max")) else None
        j = norm_job("ro", r.get("id"), r.get("position"), r.get("company"), r.get("location") or "Worldwide",
                     r.get("url") or f"https://remoteok.com/remote-jobs/{r.get('id')}", posted=iso_ts(r.get("epoch") or r.get("date")),
                     remote=True, salary=sal)
        if j:
            out.append(j)
    return out


def board_himalayas():
    out, seen = [], set()
    for off in range(0, 100, 20):
        try:
            d = get_json(f"https://himalayas.app/jobs/api?limit=20&offset={off}")
        except Exception:
            break
        for r in d.get("jobs", []):
            key = r.get("guid") or r.get("applicationLink")
            if not key or key in seen:
                continue
            seen.add(key)
            restr = r.get("locationRestrictions") or []
            loc = ", ".join(restr) if restr else "Worldwide"
            sal = money(r.get("minSalary"), r.get("maxSalary"), r.get("currency") or "USD", r.get("salaryPeriod")) \
                if (r.get("minSalary") or r.get("maxSalary")) else None
            j = norm_job("hm", hid(key), r.get("title"), r.get("companyName"), loc, r.get("applicationLink") or key,
                         posted=iso_ts(r.get("pubDate")), remote=True, salary=sal, raw_type=r.get("employmentType") or "")
            if j:
                out.append(j)
        time.sleep(1.0)
    return out


JOBICY_GEO = {"usa": "United States", "uk": "United Kingdom", "europe": "Europe", "emea": "EMEA", "apac": "APAC",
              "india": "India", "anywhere": "Worldwide", "worldwide": "Worldwide"}


def board_jobicy():
    out, seen = [], set()
    for geo in ("", "india", "usa", "uk", "europe"):
        url = "https://jobicy.com/api/v2/remote-jobs?count=100" if not geo else f"https://jobicy.com/api/v2/remote-jobs?count=50&geo={geo}"
        try:
            d = get_json(url)
        except Exception:
            continue
        for r in d.get("jobs", []):
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            g = r.get("jobGeo") or ""
            loc = JOBICY_GEO.get(g.lower(), g) or "Worldwide"
            lo = r.get("salaryMin") or r.get("annualSalaryMin")
            hi = r.get("salaryMax") or r.get("annualSalaryMax")
            sal = money(lo, hi, r.get("salaryCurrency") or "USD", r.get("salaryPeriod")) if (lo or hi) else None
            j = norm_job("jc", r["id"], html.unescape(r.get("jobTitle") or ""), html.unescape(r.get("companyName") or ""), loc,
                         r.get("url"), posted=iso_ts(r.get("pubDate")), remote=True, salary=sal,
                         raw_type=" ".join(r.get("jobType") or []))
            if j:
                out.append(j)
        time.sleep(1.0)
    return out


def board_workingnomads():
    rows = get_json("https://www.workingnomads.com/api/exposed_jobs/")
    out = []
    for r in rows if isinstance(rows, list) else []:
        j = norm_job("wn", hid(r.get("url") or r.get("title", "")), r.get("title"), r.get("company_name"),
                     r.get("location") or "Worldwide", r.get("url"), posted=iso_ts(r.get("pub_date")), remote=True)
        if j:
            out.append(j)
    return out


def board_arbeitnow():
    out = []
    for page in (1, 2):
        try:
            d = get_json(f"https://www.arbeitnow.com/api/job-board-api?page={page}")
        except Exception:
            break
        for r in d.get("data", []):
            loc = r.get("location") or ""
            if not roles.place_of(loc)[0]:
                loc = f"{loc}, Germany" if loc else "Germany"
            j = norm_job("an", r.get("slug"), r.get("title"), r.get("company_name"), loc,
                         r.get("url"), posted=iso_ts(r.get("created_at")), remote=bool(r.get("remote")),
                         raw_type=" ".join(r.get("job_types") or []))
            if j:
                out.append(j)
    return out


WWR_CATS = ["remote-full-stack-programming-jobs", "remote-back-end-programming-jobs", "remote-front-end-programming-jobs",
            "remote-devops-sysadmin-jobs", "remote-design-jobs", "remote-product-jobs", "remote-sales-and-marketing-jobs",
            "remote-management-and-finance-jobs"]


def board_wwr():
    out, seen = [], set()
    for cat in WWR_CATS:
        entries, err = fetch_feed(f"https://weworkremotely.com/categories/{cat}.rss")
        for e in entries:
            link = e.get("link")
            if not link or link in seen:
                continue
            seen.add(link)
            t = text(e.get("title"))
            company, _, title = t.partition(":")
            if not title:
                continue
            region = text(e.get("region") or "") or "Anywhere in the World"
            j = norm_job("ww", hid(link), title.strip(), company.strip(), region, link, posted=when(e), remote=True)
            if j:
                out.append(j)
    return out


AT_RE = re.compile(r"^(.*?)\s+(?:at|@)\s+([^()]+?)(?:\s*\((.*?)\))?\s*$", re.I)


def board_rss_at(code, url, default_place, remote):
    """Feeds whose titles read "Title at Company" or "Title // Company"."""
    entries, err = fetch_feed(url)
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        t, link = text(e.get("title")), e.get("link")
        if not t or not link:
            continue
        if "//" in t:
            title, _, company = t.partition("//")
            place = default_place
        else:
            m = AT_RE.match(t)
            if not m:
                continue
            title, company, place = m.group(1), m.group(2), m.group(3) or default_place
        summary = text(e.get("summary") or "")[:400]
        j = norm_job(code, hid(link), title.strip(), company.strip(), place, link, posted=when(e),
                     remote=remote or bool(roles.REMOTE_RE.search(place or "")), extra_place=summary[:200] if not remote else "")
        if j:
            out.append(j)
    return out


SAL_TXT_RE = re.compile(r"(€|£|\$|CHF|PLN|EUR|GBP|USD)?\s*([\d][\d.,'’ ]*\d)\s*(?:k|K)?\s*[-–]\s*(€|£|\$|CHF|PLN|EUR|GBP|USD)?\s*([\d][\d.,'’ ]*\d)\s*(k|K)?\s*(€|£|\$|CHF|PLN|EUR|GBP|USD)?")
CUR_SIGN = {"€": "EUR", "£": "GBP", "$": "USD"}


def salary_text(s):
    """"[70.000 - 110.000 €]", "CHF 115'000 - 130'000", "$65,000-$80,000 per year" -> "€70K–€110K"."""
    m = SAL_TXT_RE.search(s or "")
    if not m:
        return None
    cur = m.group(1) or m.group(3) or m.group(6) or ""
    cur = CUR_SIGN.get(cur, cur or "EUR")
    def num(x):
        return float(re.sub(r"[.,'’ ]", "", x))
    lo, hi = num(m.group(2)), num(m.group(4))
    if m.group(5):
        lo, hi = lo * 1000, hi * 1000
    if hi < 1000:
        return None
    return money(lo, hi, cur, "monthly" if cur == "PLN" and hi < 60000 else "")


def board_at_feed(code, url, place):
    """GermanTechJobs and its sister sites: "Title @ Company [salary]"."""
    entries, err = fetch_feed(url)
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        t, link = text(e.get("title")), e.get("link")
        m = re.match(r"^(.*?)\s+@\s+(.*?)(?:\s*\[(.*?)\])?\s*$", t or "")
        if not m or not link:
            continue
        j = norm_job(code, hid(link), m.group(1), m.group(2), place, link.split("?")[0], posted=when(e),
                     salary=None if "RON" in (m.group(3) or "") else salary_text(m.group(3) or ""), desc=e.get("summary") or e.get("description"))
        if j:
            out.append(j)
    return out


def feed_entries(url):
    entries, err = fetch_feed(url)
    if err and not entries:
        raise RuntimeError(err)
    return entries


def body_of(e):
    return (e.get("content") or [{}])[0].get("value") or e.get("summary") or ""


def board_fossunited():
    """Open source jobs in India: "Role at Company", the place is in the text."""
    out = []
    for e in feed_entries("https://fossunited.org/jobs/rss.xml"):
        t, body = text(e.get("title")), body_of(e)
        company = text(e.get("author") or "")
        role = t[:-len(f" at {company}")] if company and t.endswith(f" at {company}") else t.rpartition(" at ")[0] or t
        place = re.search(r"Location:\s*(?:</strong>)?\s*([^<\n]{2,80})", html.unescape(body), re.I)
        j = norm_job("fu", hid(e.get("link", "")), role, company or t.rpartition(" at ")[2], (text(place.group(1)) if place else "") or "India",
                     e.get("link"), posted=when(e), desc=body, extra_place="India")
        if j:
            out.append(j)
    return out


def board_pythonjobs():
    """python.org: "Role, Company", the first line of the text is the place."""
    out = []
    for e in feed_entries("https://www.python.org/jobs/feed/rss/"):
        role, _, company = text(e.get("title")).rpartition(", ")
        body = body_of(e)
        place = text(re.split(r"[\n<]", body.strip(), maxsplit=1)[0])[:80]
        j = norm_job("py", hid(e.get("link", "")), role, company, place, e.get("link"), posted=when(e), remote="remote" in place.lower(), desc=body)
        if j:
            out.append(j)
    return out


def board_dribbble():
    out = []
    for e in feed_entries("https://dribbble.com/jobs.rss"):
        m = re.match(r"^(.*?) is hiring (?:for a position of |an? )?(.*?)(?: in (.+)| \((?:remote|anywhere)\))?$", text(e.get("title")), re.I)
        if not m:
            continue
        place = m.group(3) or "Remote"
        j = norm_job("db", hid(e.get("link", "").split("?")[0]), m.group(2), m.group(1), place, e.get("link", "").split("?")[0],
                     posted=when(e), remote=not m.group(3) or "remote" in place.lower())
        if j:
            out.append(j)
    return out


def board_railsjobs():
    out = []
    for e in feed_entries("https://jobs.rubyonrails.org/jobs.rss"):
        role, _, company = text(e.get("title")).rpartition(" at ")
        body = body_of(e)
        place = re.search(r"(?:Location|Based in|Office):?\s*(?:</\w+>)?\s*([^<\n]{3,80})", html.unescape(body))
        if not place:
            continue
        j = norm_job("rb", hid(e.get("link", "")), role, company, text(place.group(1)), e.get("link"), posted=when(e), desc=body)
        if j:
            out.append(j)
    return out


def board_cyberjobsite():
    """Cybersecurity jobs in the UK: "Recruiter: Role", the text ends with the place."""
    out = []
    for e in feed_entries("https://www.cybersecurityjobsite.com/jobsrss/"):
        company, _, role = text(e.get("title")).partition(": ")
        lines = [x.strip() for x in facts.plain(body_of(e)).split("\n") if x.strip()]
        link = e.get("link", "").split("?")[0]
        j = norm_job("cj", hid(link), role, company.rstrip("."), lines[-1] if lines and len(lines[-1]) < 50 else "United Kingdom", link, posted=when(e), extra_place="United Kingdom")
        if j:
            out.append(j)
    return out


def board_jobspresso():
    entries, err = fetch_feed("https://jobspresso.co/?feed=job_feed")
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        author = html.unescape(e.get("author") or "")
        company, _, place = re.split(r"<br\s*/?>", author, maxsplit=1)[0], None, None
        parts = re.split(r"<br\s*/?>\s*⚲", author)
        company = text(parts[0])
        place = text(e.get("job_listing_location") or (parts[1] if len(parts) > 1 else "")) or "Worldwide"
        j = norm_job("jp", hid(e.get("link", "")), e.get("title"), company, place, e.get("link"), posted=when(e), remote=True)
        if j:
            out.append(j)
    return out


def board_dash_feed(code, url, place, remote):
    """"Title — Company" feeds (RemoteWorker UK)."""
    entries, err = fetch_feed(url)
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        t = text(e.get("title"))
        title, sep, company = t.rpartition(" — ")
        if not sep:
            continue
        j = norm_job(code, hid(e.get("link", "")), title, company, place, e.get("link"), posted=when(e), remote=remote)
        if j:
            out.append(j)
    return out


def board_devremotely(url):
    """"Title at Company", with "Company · Remote · London · 35K–40K GBP" opening the summary."""
    entries, err = fetch_feed(url)
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        t = text(e.get("title"))
        m = re.match(r"^(.*)\s+at\s+(.+?)$", t)
        if not m:
            continue
        first = text(e.get("summary") or "").split("Headquarters")[0]
        bits = [b.strip() for b in first.split("·")]
        place = ", ".join(b for b in bits[1:] if b and not re.search(r"\d", b) and b.lower() != "remote") or "Worldwide"
        sal = salary_text(" ".join(b for b in bits[1:] if re.search(r"\d", b)).replace("K", "000").replace("k", "000"))
        j = norm_job("dr", hid(e.get("link", "")), m.group(1), m.group(2), place, e.get("link"), posted=when(e),
                     remote=True, salary=sal)
        if j:
            out.append(j)
    return out


def board_salesjobsnow():
    entries, err = fetch_feed("https://salesjobs.now/feeds/rss.xml")
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        t = text(e.get("title"))
        sal = None
        m = re.search(r"\(([^()]*\d[^()]*)\)\s*$", t)
        if m:
            sal = salary_text(m.group(1)); t = t[:m.start()].strip()
        m = re.match(r"^(.*)\s+at\s+(.+?)$", t)
        if not m:
            continue
        pm = re.match(r"\s*<p>(.*?)</p>", e.get("summary") or "")
        place = text(pm.group(1)) if pm else "United States"
        j = norm_job("sj", hid(e.get("link", "")), m.group(1), m.group(2), place, e.get("link", "").split("?")[0],
                     posted=when(e), salary=sal)
        if j:
            out.append(j)
    return out


def board_authentic():
    entries, err = fetch_feed("https://authenticjobs.com/?feed=job_feed")
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        m = re.match(r"^(.*)\s+at\s+(.+?)$", text(e.get("title")))
        if not m:
            continue
        summary = text(e.get("summary") or "")
        lm = re.search(r"Location\s*:\s*([^:]{3,80}?)(?:\s+[A-Z][a-z]+\s*:|$)", summary)
        place = lm.group(1) if lm else "United States"
        j = norm_job("aj", hid(e.get("link", "")), m.group(1), m.group(2), place, e.get("link"), posted=when(e),
                     remote=bool(re.search(r"\bremote\b", place, re.I)))
        if j:
            out.append(j)
    return out


def board_solidjobs():
    """SOLID.Jobs public API (Poland). Links carry our campaign tag, as the API asks."""
    out = []
    for div in ("IT",):
        d = get_json(f"https://solid.jobs/public-api/offers/{div}?campaign=job-updates-app")
        for r in d.get("jobs", []):
            sal = r.get("salary") or {}
            money_s = money(sal.get("from"), sal.get("to"), sal.get("currency") or "PLN",
                            "monthly" if (sal.get("period") or "").lower() == "month" else "")
            locs = ", ".join(r.get("locations") or []) or "Poland"
            j = norm_job("sd", r.get("jobOfferKey") or hid(r.get("url", "")), r.get("title"), r.get("company"),
                         f"{locs}, Poland", r.get("url"), salary=money_s,
                         remote=bool(r.get("isRemote")),
                         workplace="remote" if r.get("isRemote") else ("hybrid" if r.get("isHybrid") else None),
                         logo=r.get("companyLogoUrl"))
            if j:
                out.append(j)
    return out


JOBTECH_QUERIES = ["utvecklare", "developer", "data", "devops", "cloud", "säkerhet", "security", "produktägare",
                   "product manager", "ux", "designer", "marknadsföring", "marketing", "säljare", "sales", "account manager",
                   "ekonom", "redovisning", "controller", "rekryterare", "hr", "automation", "robot", "machine learning", "ai"]


def board_jobtech():
    """Platsbanken, Sweden's public job service (JobTech open data, CC0)."""
    seen, out, errors = set(), [], []
    for q in JOBTECH_QUERIES:
        try:
            d = get_json("https://jobsearch.api.jobtechdev.se/search?" + urllib.parse.urlencode(
                {"q": q, "limit": 100, "sort": "pubdate-desc"}))
        except Exception as ex:
            errors.append(str(ex)[:60])
            time.sleep(2)
            continue
        for h in d.get("hits", []):
            if h.get("id") in seen:
                continue
            seen.add(h.get("id"))
            addr = h.get("workplace_address") or {}
            place = ", ".join(x for x in (addr.get("municipality"), addr.get("region")) if x) or "Sweden"
            url = (h.get("application_details") or {}).get("url") or ""
            if not url.startswith("http"):
                url = h.get("webpage_url")
            j = norm_job("se", str(h.get("id")), h.get("headline"), (h.get("employer") or {}).get("name"),
                         f"{place}, Sweden", url, posted=iso_ts(h.get("publication_date")),
                         remote=bool(h.get("remote_work")) if h.get("remote_work") is not None else False,
                         logo=h.get("logo_url"))
            if j:
                out.append(j)
        time.sleep(0.3)
    if errors and not out:
        raise RuntimeError(errors[0])
    return out


def board_hasjob():
    entries, err = fetch_feed("https://hasjob.co/feed")
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        t, link = text(e.get("title")), e.get("link")
        summ = text(e.get("summary") or "")
        m = re.match(r"^(.*?)\s+at\s+(.*)$", t)
        title, company = (m.group(1), m.group(2)) if m else (t, (e.get("author") or ""))
        if not company.strip():
            continue
        loc = text(e.get("location") or "") or (re.search(r"\b(Bangalore|Bengaluru|Mumbai|Pune|Delhi|Gurgaon|Hyderabad|Chennai|Noida|Remote)\b", summ, re.I) or [None])[0] or "India"
        j = norm_job("hj", hid(link), title, company, f"{loc}, India" if "india" not in loc.lower() else loc, link,
                     posted=when(e), remote=bool(re.search(r"remote", f"{t} {loc}", re.I)))
        if j:
            out.append(j)
    return out


def board_hn():
    """Hacker News "Who is hiring": the first line of each post reads Company | Role | Place | ..."""
    entries, err = fetch_feed("https://hnrss.org/whoishiring/jobs?count=100")
    if err and not entries:
        raise RuntimeError(err)
    out = []
    for e in entries:
        body = text(e.get("summary") or "")
        first = body.split("  ")[0][:300]
        parts = [p.strip() for p in re.split(r"\s+\|\s+", first) if p.strip()]
        if len(parts) < 3:
            continue
        company = parts[0][:60].strip("* ")
        if re.search(r"no longer|closed|filled", first, re.I) or parts[0].startswith("*"):
            continue
        role = next((p for p in parts[1:] if roles.groups_for_title(p) and len(p) <= 90
                     and not re.match(r"^\s*[$€£₹\d]", p) and not re.search(r"\bwe('| a)re\b|\bhiring\b", p, re.I)), None)
        if not role:
            continue
        place = " ".join(p for p in parts[1:] if p != role)
        link = e.get("link")
        j = norm_job("hn", hid(link), role, company, place, link, posted=when(e),
                     remote=bool(roles.REMOTE_RE.search(place)))
        if j:
            out.append(j)
    return out


ADZUNA = {"in": "India", "gb": "United Kingdom", "us": "United States", "de": "Germany", "nl": "Netherlands", "fr": "France",
          "es": "Spain", "it": "Italy", "pl": "Poland", "ch": "Switzerland", "at": "Austria", "be": "Belgium"}
ADZUNA_WHAT = {"ai": "machine learning engineer", "dev": "software engineer", "data": "data analyst OR data scientist",
               "cloud": "devops engineer", "security": "security engineer", "product": "product manager",
               "design": "ux designer", "marketing": "digital marketing", "finance": "accountant OR financial analyst",
               "hr": "recruiter OR hr", "sales": "account executive OR sales manager", "robotics": "robotics engineer OR automation engineer"}


def board_adzuna():
    app_id, key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not app_id or not key:
        raise RuntimeError("no key")
    out = []
    for cc, country in ADZUNA.items():
        for g, what in ADZUNA_WHAT.items():
            q = urllib.parse.urlencode({"app_id": app_id, "app_key": key, "results_per_page": 50, "what_or": what.replace(" OR ", " "),
                                        "max_days_old": 2, "sort_by": "date", "content-type": "application/json"})
            try:
                d = get_json(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1?{q}")
            except Exception as ex:
                log("adzuna", cc, g, ex)
                continue
            for r in d.get("results", []):
                loc = (r.get("location") or {}).get("display_name") or country
                if country.lower() not in loc.lower():
                    loc = f"{loc}, {country}"
                cur = {"in": "INR", "gb": "GBP", "us": "USD"}.get(cc, "EUR")
                sal = money(r.get("salary_min"), r.get("salary_max"), cur) if r.get("salary_is_predicted") in ("0", 0) and r.get("salary_min") else None
                j = norm_job("az", r.get("id"), r.get("title"), (r.get("company") or {}).get("display_name"), loc,
                             r.get("redirect_url"), posted=iso_ts(r.get("created")), salary=sal,
                             raw_type=r.get("contract_time") or "")
                if j:
                    out.append(j)
            time.sleep(1.2)
    return out


EURES_KEYWORDS = {"dev": "software developer", "ai": "machine learning", "data": "data analyst", "cloud": "devops",
                  "security": "cyber security", "product": "product manager", "design": "ux designer", "marketing": "digital marketing",
                  "sales": "sales manager", "finance": "accountant", "hr": "recruiter", "robotics": "automation engineer"}
EURES_COUNTRIES = ["de", "nl", "fr", "ie", "es", "pl", "ch", "se", "pt", "it", "dk", "be", "at", "fi", "no", "cz", "ro", "gr"]
COUNTRY_NAME = {"de": "Germany", "nl": "Netherlands", "fr": "France", "ie": "Ireland", "es": "Spain", "pl": "Poland",
                "ch": "Switzerland", "se": "Sweden", "pt": "Portugal", "it": "Italy", "dk": "Denmark", "be": "Belgium",
                "at": "Austria", "fi": "Finland", "no": "Norway", "cz": "Czechia", "ro": "Romania", "gr": "Greece",
                "gb": "United Kingdom", "uk": "United Kingdom", "in": "India", "us": "United States"}


def post_json(url, body, headers=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"User-Agent": BROWSER_UA, "Accept": "application/json",
                                          "Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def board_eures():
    """EURES, the EU's job mobility portal: openings from Europe's public job services."""
    seen, out = set(), []
    for g, kw in EURES_KEYWORDS.items():
        for page in (1, 2):
            body = {"resultsPerPage": 50, "page": page, "sortSearch": "MOST_RECENT",
                    "keywords": [{"keyword": kw, "specificSearchCode": "EVERYWHERE"}], "publicationPeriod": None,
                    "occupationUris": [], "skillUris": [], "requiredExperienceCodes": [], "positionScheduleCodes": [],
                    "sectorCodes": [], "educationAndQualificationLevelCodes": [], "positionOfferingCodes": [],
                    "locationCodes": EURES_COUNTRIES, "euresFlagCodes": [], "otherBenefitsCodes": [], "requiredLanguages": [],
                    "minNumberPost": None, "sessionId": "jobupdates"}
            try:
                d = post_json("https://europa.eu/eures/api/jv-searchengine/public/jv-search/search", body)
            except Exception as ex:
                log("eures", g, ex)
                break
            for jv in d.get("jvs", []):
                if jv.get("id") in seen:
                    continue
                seen.add(jv.get("id"))
                tr = (jv.get("translations") or {}).get("en") or {}
                title = tr.get("title") or jv.get("title")
                countries = [COUNTRY_NAME.get(c.lower(), c) for c in (jv.get("locationMap") or {})]
                j = norm_job("eu", jv["id"][:40], title, (jv.get("employer") or {}).get("name"), ", ".join(countries),
                             f"https://europa.eu/eures/portal/jv-se/jv-details/{jv['id']}?lang=en",
                             posted=(jv.get("creationDate") or 0) / 1000 or None)
                if j:
                    out.append(j)
            time.sleep(1)
    return out


JOOBLE_COUNTRIES = ["India", "United Kingdom", "Germany", "Netherlands", "France", "Spain", "Italy", "Poland", "Portugal",
                    "Sweden", "Ireland", "Switzerland"]
JOOBLE_WHAT = {"dev": "software developer", "ai": "machine learning engineer", "data": "data analyst", "cloud": "devops engineer",
               "security": "security engineer", "product": "product manager", "design": "ux designer", "marketing": "digital marketing",
               "sales": "sales executive", "finance": "accountant", "hr": "recruiter", "robotics": "robotics engineer"}


def board_jooble():
    key = os.environ.get("JOOBLE_KEY")
    if not key:
        raise RuntimeError("no key")
    host = os.environ.get("JOOBLE_HOST") or "jooble.org"
    out = []
    for country in JOOBLE_COUNTRIES:
        for g, what in JOOBLE_WHAT.items():
            try:
                d = post_json(f"https://{host}/api/{key}", {"keywords": what, "location": country, "page": "1"})
            except Exception as ex:
                log("jooble", country, g, ex)
                continue
            for r in d.get("jobs", []):
                loc = r.get("location") or country
                if country.lower() not in loc.lower():
                    loc = f"{loc}, {country}"
                j = norm_job("jo", str(r.get("id") or hid(r.get("link", ""))), r.get("title"), r.get("company"), loc,
                             r.get("link"), posted=iso_ts(r.get("updated")), salary=(r.get("salary") or None),
                             raw_type=r.get("type") or "")
                if j:
                    out.append(j)
            time.sleep(0.5)
    return out


USAJOBS_KEYWORDS = ["information technology", "software", "cybersecurity", "data scientist", "data analyst", "cloud",
                    "product manager", "user experience", "marketing", "contract specialist", "accountant", "financial",
                    "human resources", "robotics", "automation", "machine learning", "artificial intelligence"]


def board_usajobs():
    key, email = os.environ.get("USAJOBS_KEY"), os.environ.get("USAJOBS_EMAIL")
    if not key or not email:
        raise RuntimeError("no key")
    out, seen = [], set()
    for kw in USAJOBS_KEYWORDS:
        url = "https://data.usajobs.gov/api/search?" + urllib.parse.urlencode({"Keyword": kw, "ResultsPerPage": 100, "DatePosted": 7})
        req = urllib.request.Request(url, headers={"Host": "data.usajobs.gov", "User-Agent": email, "Authorization-Key": key})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read())
        except Exception as ex:
            log("usajobs", kw, ex)
            continue
        for item in (d.get("SearchResult") or {}).get("SearchResultItems", []):
            m = item.get("MatchedObjectDescriptor") or {}
            if m.get("PositionID") in seen:
                continue
            seen.add(m.get("PositionID"))
            pay = (m.get("PositionRemuneration") or [{}])[0]
            sal = money(pay.get("MinimumRange"), pay.get("MaximumRange"), "USD",
                        "hourly" if pay.get("RateIntervalCode") == "PH" else "")
            j = norm_job("ua", str(m.get("PositionID")), m.get("PositionTitle"), m.get("OrganizationName"),
                         f"{m.get('PositionLocationDisplay') or ''}, United States", m.get("PositionURI"),
                         posted=iso_ts(m.get("PublicationStartDate")), salary=sal)
            if j:
                out.append(j)
        time.sleep(0.5)
    return out


def board_xml(code, env):
    """A publisher XML job feed (Talent.com, JobCloud): one element per job, with the usual tag names."""
    url = os.environ.get(env)
    if not url:
        raise RuntimeError("no key")
    import xml.etree.ElementTree as ET
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        root = ET.fromstring(r.read())
    def pick(el, *names):
        for n in names:
            for c in el:
                if c.tag.split("}")[-1].lower() == n and (c.text or "").strip():
                    return c.text.strip()
        return ""
    out = []
    for el in root.iter():
        if el.tag.split("}")[-1].lower() not in ("job", "item", "offer", "vacancy", "ad"):
            continue
        title = pick(el, "title", "jobtitle", "name")
        link = pick(el, "url", "link", "joburl", "apply_url", "applyurl")
        if not title or not link:
            continue
        place = ", ".join(x for x in (pick(el, "city", "location"), pick(el, "state", "region"), pick(el, "country")) if x)
        j = norm_job(code, pick(el, "id", "referencenumber", "jobid") or hid(link), title,
                     pick(el, "company", "employer", "companyname"), place, link,
                     posted=iso_ts(pick(el, "date", "pubdate", "dateposted", "date_posted", "published")),
                     salary=pick(el, "salary") or None)
        if j:
            out.append(j)
    return out


# Each board: how often to read it (hours), and the function.
BOARDS = {
    "j-remotive": (6, board_remotive),
    "j-remoteok": (3, board_remoteok),
    "j-himalayas": (2, board_himalayas),
    "j-jobicy": (2, board_jobicy),
    "j-wwr": (1, board_wwr),
    "j-workingnomads": (3, board_workingnomads),
    "j-rwfa": (1, lambda: board_rss_at("rw", "https://www.realworkfromanywhere.com/rss.xml", "Worldwide", True)),
    "j-nodesk": (2, lambda: board_rss_at("nd", "https://nodesk.co/remote-jobs/index.xml", "Worldwide", True)),
    "j-berlinstartupjobs": (3, lambda: board_rss_at("bs", "https://berlinstartupjobs.com/feed/", "Berlin, Germany", False)),
    "j-hasjob": (2, board_hasjob),
    "j-hn": (2, board_hn),
    "j-adzuna": (24, board_adzuna),     # free plan: 250 calls a day
    "j-germantechjobs": (3, lambda: board_at_feed("gt", "https://germantechjobs.de/rss", "Germany")),
    "j-devitjobs-nl": (3, lambda: board_at_feed("dn", "https://devitjobs.nl/rss", "Netherlands")),
    "j-swissdevjobs": (6, lambda: board_at_feed("sw", "https://swissdevjobs.ch/rss", "Switzerland")),
    "j-devitjobs-uk": (3, lambda: board_at_feed("du", "https://devitjobs.uk/rss", "United Kingdom")),
    "j-devitjobs-us": (3, lambda: board_at_feed("dw", "https://devitjobs.us/rss", "United States")),
    "j-devitjobs-fr": (3, lambda: board_at_feed("df", "https://devitjobs.fr/rss", "France")),
    "j-devjob-ro": (6, lambda: board_at_feed("dj", "https://devjob.ro/rss", "Romania")),
    "j-fossunited": (6, board_fossunited),
    "j-pythonjobs": (6, board_pythonjobs),
    "j-dribbble": (3, board_dribbble),
    "j-railsjobs": (6, board_railsjobs),
    "j-cyberjobsite": (3, board_cyberjobsite),
    "j-solidjobs": (3, board_solidjobs),
    "j-remoteworker-uk": (3, lambda: board_dash_feed("ru", "https://remoteworker.co.uk/feeds/all.xml", "United Kingdom", True)),
    "j-jobspresso": (3, board_jobspresso),
    "j-devremotely-ai": (3, lambda: board_devremotely("https://devremotely.com/feeds/aiml.xml")),
    "j-devremotely-devops": (3, lambda: board_devremotely("https://devremotely.com/feeds/devops.xml")),
    "j-salesjobsnow": (3, board_salesjobsnow),
    "j-authenticjobs": (6, board_authentic),
    "j-jobtech-se": (3, board_jobtech),
    "j-eures": (6, board_eures),
    "j-jooble": (12, board_jooble),
    "j-usajobs": (6, board_usajobs),
    "j-talent": (6, lambda: board_xml("tl", "TALENT_FEED_URL")),
    "j-jobcloud": (6, lambda: board_xml("jc", "JOBCLOUD_FEED_URL")),
}
COMPANY_HOURS = 3
# Bump when the rules that turn a posting into a job change, so every board is read again at once.
JOB_RULES = 5
ATS = {"greenhouse": board_greenhouse, "lever": board_lever, "ashby": board_ashby, "smartrecruiters": board_smartrecruiters,
       "workday": board_workday, "recruitee": board_recruitee, "personio": board_personio, "teamtailor": board_teamtailor,
       "workable": board_workable, "breezy": board_breezy, "pinpoint": board_pinpoint,
       "keka": board_keka, "zoho": board_zoho}
# Systems that answer 429 to side by side reading: a few boards per run, in turn, the most overdue first.
SLOW = {"workday": (16, 2), "workable": (45, 1.6), "zoho": (45, 0.5)}


# ATS boards that always answer with every open job, so a missing one is closed.
FULL_BOARDS = {"gh": "greenhouse", "lv": "lever", "ab": "ashby", "rc": "recruitee", "pe": "personio", "wk": "workable",
               "bz": "breezy", "pp": "pinpoint", "kk": "keka"}
CLOSED_DAYS = 45
REPOST_DAYS = 21


READ_MINUTES = 10   # a first pass over thousands of boards must not outlast the job: the rest is read next hour
TASKS = {}


def read_some(keys, until):
    """Reads some of the boards in TASKS, a few side by side. Runs in its own process."""
    out = {}

    def one(key):
        if time.time() > until:
            return
        try:
            out[key] = (TASKS[key](), None)
        except Exception as ex:
            out[key] = (None, f"{type(ex).__name__}: {str(ex)[:120]}")

    with cf.ThreadPoolExecutor(8) as pool:
        list(pool.map(one, keys))
    return out


def build_jobs(state, sources):
    """Reads the boards that are due, keeps the rest from the last run, and returns every open job."""
    boards = state.setdefault("boards", {})
    companies = load(os.path.join(HERE, "companies.json"), [])
    live_ids = {s["id"] for s in sources if s["tab"] == "jobs"}
    tasks = {}
    slow = {a: [] for a in SLOW}
    for c in companies:
        key = f"co:{c['ats']}:{c['token']}"
        st = boards.get(key) or {}
        # Boards with little for us are read less often.
        hours = COMPANY_HOURS if st.get("n", 9) >= 5 else COMPANY_HOURS * 2
        if NOW - st.get("at", 0) >= hours * 3600 - 300 or st.get("v") != JOB_RULES:
            if c["ats"] in SLOW:
                slow[c["ats"]].append((st.get("at", 0), key, c))
            else:
                tasks[key] = (lambda c=c: ATS[c["ats"]](c["token"], c.get("name")))
    slow = {a: sorted(v, key=lambda t: t[0])[:SLOW[a][0]] for a, v in slow.items()}
    started = time.time()
    for sid, (hours, fn) in BOARDS.items():
        if sid not in live_ids:
            continue
        st = boards.get(sid) or {}
        if NOW - st.get("at", 0) >= hours * 3600 - 300 or st.get("v") != JOB_RULES:
            tasks[sid] = fn
    results = {}

    def read_slow(ats):
        for i, (_, key, c) in enumerate(slow[ats]):
            if i:
                time.sleep(SLOW[ats][1])
            try:
                results[key] = (ATS[ats](c["token"], c.get("name")), None)
            except Exception as ex:
                results[key] = (None, f"{type(ex).__name__}: {str(ex)[:120]}")
                if "429" in str(ex):
                    time.sleep(20)

    # Most overdue first, and the hiring systems mixed, so none is hit by all readers at once.
    order = sorted(tasks, key=lambda k: ((boards.get(k) or {}).get("at", 0) // 3600, hid(k)))
    READ_BEFORE.clear()
    for key, st in boards.items():
        if st.get("v") == JOB_RULES:
            for j in st.get("jobs") or []:
                READ_BEFORE[j["id"]] = {k: j[k] for k in ("sk", "yr", "la", "sal", "lv") if j.get(k)}
    TASKS.clear()
    TASKS.update(tasks)
    workers = max(2, os.cpu_count() or 2)
    until = started + READ_MINUTES * 60
    # Reading the posts for facts is work for the processor, so it is shared by all of them. The tasks
    # are handed over by forking, which must happen before any thread starts.
    with cf.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as pool:
        futs = [pool.submit(read_some, order[n::workers], until) for n in range(workers)]
        with cf.ThreadPoolExecutor(len(slow)) as side:
            list(side.map(read_slow, slow))
        for f in futs:
            results.update(f.result())
    log(f"boards read {len(results)}, left for the next run {len(order) + sum(map(len, slow.values())) - len(results)}, {time.time() - started:.0f} s")
    # Boards read before under today's rules and read again now: a job missing from these is really gone,
    # not dropped by a change in our own matching.
    compared = {key for key, (jobs, _) in results.items() if jobs is not None and (boards.get(key) or {}).get("v") == JOB_RULES}
    for key, (jobs, err) in results.items():
        st = boards.setdefault(key, {})
        st["err"] = err
        if jobs is not None:
            st["at"] = NOW
            st["ok"] = NOW
            st["v"] = JOB_RULES
            st["jobs"] = jobs
            st["n"] = len(jobs)
    # Forget boards that were removed.
    keep = {f"co:{c['ats']}:{c['token']}" for c in companies} | live_ids
    for key in [k for k in boards if k not in keep]:
        del boards[key]

    known = state.setdefault("jobs_seen", {})      # job id -> first time we saw it
    first_run = not known
    roles_seen = state.setdefault("roles_seen", {})  # company + title + place -> [first time, id, last time]
    out = {}
    for key, st in boards.items():
        sid = "j-companies" if key.startswith("co:") else key
        new_board = st.get("first") is None and st.get("jobs") is not None
        if new_board:
            st["first"] = NOW
        for j in st.get("jobs") or []:
            jid = j["id"]
            if jid not in known:
                # Jobs already open when a board is first read are not new: file them by their own date.
                if first_run or new_board:
                    known[jid] = min(j.get("ts") or 0, NOW) or 1
                else:
                    known[jid] = NOW
            j2 = dict(j)
            j2["src"] = sid
            j2["seen"] = known[jid]
            if not j2.get("ts"):
                j2["ts"] = j2["seen"]
            j2["ts"] = min(j2["ts"], NOW)
            if j2["seen"] > j2["ts"] + LATE_SECS and j2["ts"] > 1:
                j2["seen"] = j2["ts"] + LATE_SECS
            out[jid] = j2
    # Openings gone from a company's own board are closed. Only boards that list everything they have
    # open count: a job leaving an RSS feed says nothing. The app tells people when a saved job closes.
    closed = state.setdefault("closed", {})
    for jid in [k for k in known if k not in out]:
        ats, _, rest = jid.partition(":")
        if ats in FULL_BOARDS and f"co:{FULL_BOARDS[ats]}:{rest.rpartition(':')[0]}" in compared:
            closed[jid] = NOW
        # Drop ids no board lists any more, so the memory does not grow forever.
        del known[jid]
    for jid in [k for k, t in closed.items() if k in out or NOW - t > CLOSED_DAYS * DAY]:
        del closed[jid]
    # The same role put up again under a new id: remember when it first appeared.
    for jid, j in out.items():
        if j["src"] != "j-companies":
            continue
        k = hid(f"{j['ck']}|{title_key(j['t'])}|{j['l'].lower()}")
        first, last_id, _ = roles_seen.get(k) or [j["ts"], jid, NOW]
        if last_id != jid and first < j["ts"] - REPOST_DAYS * DAY:
            j["rp"] = first
        roles_seen[k] = [min(first, j["ts"]), last_id if first < j["ts"] else jid, NOW]
    for k in [k for k, v in roles_seen.items() if NOW - v[2] > 180 * DAY]:
        del roles_seen[k]
    # The same opening on a company board and an aggregator: keep the company board's copy.
    best = {}
    for j in sorted(out.values(), key=lambda j: (j["src"] != "j-companies", j["seen"])):
        k = (j["ck"], title_key(j["t"]), tuple(j["rg"]))
        if k not in best:
            best[k] = j
    jobs = [j for j in best.values() if j["seen"] >= NOW - JOB_DAYS * DAY]
    jobs.sort(key=lambda j: (j["seen"], j["ts"]), reverse=True)
    fill_details(jobs, state)
    companies_in = {"uk": {j["c"] for j in jobs if "uk" in j["rg"]}, "nl": {j["c"] for j in jobs if "nl" in j.get("cn", [])},
                    "us": {j["c"] for j in jobs if "us" in j["rg"]}}
    sp = sponsors.update(state, companies_in, NOW, log, {c.get("name") for c in companies if c.get("known")})
    on = {code: set(sp.get(code) or []) for code in ("uk", "nl", "us")}
    for j in jobs:
        vs = [code for code in ("uk", "nl", "us") if j["c"] in on[code] and (code in j["rg"] or code in j.get("cn", []))]
        if vs:
            j["vs"] = vs
        pay = pay_range(j.get("sal"))
        if pay:
            j["pa"], j["pc"] = [pay[0], pay[1]], pay[2]
    jobs.sort(key=lambda j: (j["seen"], j["ts"]), reverse=True)
    return jobs


# ================================================================ main

def main():
    os.makedirs(OUT, exist_ok=True)
    sources = load(os.path.join(HERE, "sources.json"), [])
    state = load_gz(os.path.join(PREV, "state.json.gz")) or load(os.path.join(PREV, "state.json"), {})
    if state.get("v") != STATE_VERSION:
        state = {"v": STATE_VERSION}

    feed_sources = [s for s in sources if s["tab"] != "jobs" and not s.get("picks")]
    by_url, fetched = {}, {}
    with cf.ThreadPoolExecutor(16) as pool:
        futs = {}
        for s in feed_sources:
            key = json.dumps(s["url"])
            if key not in futs:
                futs[key] = pool.submit(fetch_feed, s["url"])
        for key, f in futs.items():
            by_url[key] = f.result()
    for s in feed_sources:
        fetched[s["id"]] = by_url[json.dumps(s["url"])]

    prev_all = load(os.path.join(PREV, "all.json"), {})
    tabs = {}
    for tab in ("news", "tools", "learn"):
        tabs[tab] = build_posts(tab, [s for s in feed_sources if s["tab"] == tab], fetched, prev_all.get(tab, []))
    jobs = build_jobs(state, sources)

    # One file per group: everything a reader of that group needs.
    for g in roles.GROUP_IDS:
        data = {"updated": NOW, "pf": g}
        for tab, items in tabs.items():
            data[tab] = [{k: v for k, v in i.items() if k != "pf"} for i in items if g in i["pf"]]
        gj = pick_jobs(jobs, g)
        data["jobs"] = [{k: v for k, v in j.items() if k not in ("pf",)} for j in gj]
        save(f"p-{g}.json", data)
    save("all.json", {"updated": NOW, **{t: items for t, items in tabs.items()}})
    picks.apply(OUT, load(os.path.join(HERE, "picks.json"), []))

    health = state.setdefault("health", {})
    boards = state.get("boards", {})
    out_sources = []
    for s in sources:
        if s["tab"] == "jobs":
            if s["id"] == "j-companies":
                st = [v for k, v in boards.items() if k.startswith("co:")]
                ok = any(not v.get("err") for v in st)
                n = sum(v.get("n", 0) for v in st)
                s["name"], s["desc"] = "Company career pages", f"Openings straight from {len({j['ck'] for j in jobs if j['src'] == 'j-companies'}):,} employers"
                err = None if ok else "no company board answered"
            else:
                st = boards.get(s["id"]) or {}
                ok = bool(st.get("ok")) and not st.get("err")
                n, err = st.get("n", 0), st.get("err")
            if err == "RuntimeError: no key":
                continue
        else:
            entries, err = fetched.get(s["id"], ([], None))
            ok, n = err is None, len(entries)
        prev_ok = (health.get(s["id"]) or {}).get("lastOk")
        health[s["id"]] = {"lastOk": NOW if ok else prev_ok, "error": err}
        out_sources.append({k: v for k, v in {
            "id": s["id"], "name": s["name"], "tab": s["tab"], "group": s.get("group", ""), "home": s.get("home", ""),
            "desc": s.get("desc"), "pf": s["pf"], "rg": s.get("rg") or [], "on": s.get("on", True), "ok": ok,
            "perDay": s.get("perDay", PER_DAY) if s["tab"] != "jobs" else None,
            "lang": s.get("lang") if s.get("lang") not in (None, "en") else None,
        }.items() if v is not None})
        report.append(f"| {s['tab']} | {s['id']} | {'ok' if ok else 'FAIL'} | {n} | {s.get('_kept', '')} | {(err or '')[:80]} |")
    save("sources.json", {"updated": NOW, "groups": [{"id": g, "name": n} for g, n in roles.GROUPS], "sources": out_sources})
    meta = load(os.path.join(HERE, "meta.json"), {"latest": 1, "minimum": 1})
    meta["pay"] = pay_table(jobs)
    meta["open"] = {g: sum(1 for j in jobs if g in j["pf"]) for g in roles.GROUP_IDS}
    save("closed.json", {"updated": NOW, "ids": sorted(state.get("closed", {}))})
    save("meta.json", meta)
    # What the pay screen needs beside today's openings, and who the openings come from.
    save("pay.json", load(os.path.join(HERE, "pay_official.json"), {}))
    firms = {}
    for j in jobs:
        if j["src"] == "j-companies":
            f = firms.setdefault(j["ck"], [j["ck"], j["c"], 0, set()])
            f[2] += 1
            f[3].update(j["rg"])
    save("companies.json", {"updated": NOW, "companies": [[k, c, n, sorted(r)] for k, c, n, r in sorted(firms.values(), key=lambda f: f[1].lower())]})
    with gzip.open(os.path.join(OUT, "state.json.gz"), "wt", compresslevel=6) as f:
        json.dump(state, f, ensure_ascii=False, separators=(",", ":"))

    counts = {g: 0 for g in roles.GROUP_IDS}
    for j in jobs:
        for g in j["pf"]:
            counts[g] += 1
    with open(os.path.join(OUT, "report.md"), "w") as f:
        f.write(f"# Lists {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(NOW))}\n\n")
        f.write("News {}, Tools {}, Learn {}, Openings {}\n\n".format(len(tabs["news"]), len(tabs["tools"]), len(tabs["learn"]), len(jobs)))
        f.write("Openings by group: " + ", ".join(f"{g} {n}" for g, n in counts.items()) + "\n\n")
        rc = {}
        for j in jobs:
            for r in j["rg"] or (["anywhere"] if j.get("aw") else []):
                rc[r] = rc.get(r, 0) + 1
        f.write("Openings by region: " + ", ".join(f"{r} {n}" for r, n in sorted(rc.items())) + "\n\n")
        # Sources marked English whose titles read like another language: English readers would see them.
        foreign = []
        for t in ("news", "tools", "learn"):
            seen_src = {}
            for i in tabs[t]:
                seen_src.setdefault(i["src"], []).append(i["t"])
            for sid, titles in seen_src.items():
                s0 = next((x for x in sources if x["id"] == sid), {})
                if s0.get("lang", "en") != "en":
                    continue
                blob = " ".join(titles[:10]).lower()
                en = len(re.findall(r"\b(the|and|for|with|to|of|in|is|how|your|on|new|a)\b", blob))
                other = max(len(re.findall(r"\b(der|die|und|für|le|les|des|pour|el|los|para|il|della|het|een|och|för|się|não)\b", blob)), 0)
                if other >= 3 and other > en:
                    foreign.append(sid)
        if foreign:
            f.write("Sources that look non-English but have no lang: " + ", ".join(sorted(foreign)) + "\n\n")
        f.write("| tab | source | status | entries | kept | error |\n|---|---|---|---|---|---|\n")
        f.write("\n".join(report) + "\n")
        f.write("\n## Company boards\n\n")
        for k, v in sorted(boards.items()):
            if k.startswith("co:") and v.get("err"):
                f.write(f"- {k}: {v.get('n', 0)} {v.get('err') or ''}\n")
    log(open(os.path.join(OUT, "report.md")).read()[:6000])


if __name__ == "__main__":
    main()
