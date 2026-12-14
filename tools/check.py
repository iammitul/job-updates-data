"""Checks a list of feeds and job APIs. Prints one JSON line per candidate between markers."""
import sys, json, time, calendar, re, urllib.request, urllib.parse, concurrent.futures as cf
import feedparser
NOW = int(time.time()); DAY = 86400
UA = "Mozilla/5.0 (compatible; feed-fetcher/1.0)"
BUA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

def get(url, accept="*/*", ua=UA):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": accept, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(), r.status

import html.entities as HE
XML_ENT = {"amp", "lt", "gt", "quot", "apos"}
def clean_xml(raw):
    t = raw.decode("utf-8", "replace")
    i = t.find("<")
    t = t[i:] if i > 0 else t
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
    t = re.sub(r"&([A-Za-z][A-Za-z0-9]*);", lambda m: m.group(0) if m.group(1) in XML_ENT else (f"&#{HE.name2codepoint[m.group(1)]};" if m.group(1) in HE.name2codepoint else ""), t)
    t = re.sub(r"&(?!#?\w+;)", "&amp;", t)
    return t.encode("utf-8")

def ts(e):
    for k in ("published_parsed", "updated_parsed"):
        if e.get(k): return calendar.timegm(e[k])
    return None

def rss(c):
    last = None
    for ua in (UA, BUA):
        try:
            raw, st = get(c["url"], "application/rss+xml, application/atom+xml, application/xml, text/xml, */*", ua)
            p = feedparser.parse(raw)
            if not p.entries:
                p = feedparser.parse(clean_xml(raw))
            if not p.entries:
                last = f"no entries ({len(raw)} bytes) {str(p.get('bozo_exception',''))[:60]}"; continue
            times = [t for t in (ts(e) for e in p.entries) if t]
            recent = [t for t in times if t >= NOW - 14*DAY]
            span = (max(times) - min(times)) / DAY if len(times) > 1 else 0
            return {"ok": True, "n": len(p.entries), "newest": time.strftime("%Y-%m-%d", time.gmtime(max(times))) if times else None,
                    "oldest": time.strftime("%Y-%m-%d", time.gmtime(min(times))) if times else None,
                    "per_day_14d": round(len(recent)/14, 2), "span_days": round(span,1), "ua": "browser" if ua == BUA else "bot",
                    "img": sum(1 for e in p.entries if e.get("media_content") or e.get("media_thumbnail") or "<img" in (e.get("summary") or "")),
                    "titles": [(time.strftime("%m-%d", time.gmtime(ts(e))) if ts(e) else "?") + " " + (e.get("title") or "")[:90] for e in p.entries[:8]],
                    "tags": sorted({(t.get("term") or "")[:30] for e in p.entries[:20] for t in (e.get("tags") or [])})[:25]}
        except Exception as ex:
            last = f"{type(ex).__name__}: {str(ex)[:100]}"
    return {"ok": False, "err": last}

def jobs_summary(rows, title, loc, date=None):
    out = {"ok": bool(rows), "n": len(rows), "sample": [f"{title(r)[:60]} | {str(loc(r))[:50]}" for r in rows[:10]]}
    locs = " || ".join(str(loc(r)) for r in rows).lower()
    out["loc_counts"] = {k: len(re.findall(p, locs)) for k, p in {
        "india": r"india|bengaluru|bangalore|hyderabad|mumbai|pune|chennai|gurgaon|gurugram|noida|delhi",
        "us": r"united states|\busa?\b|new york|san francisco|seattle|austin|remote - us|, ca\b|, ny\b|, wa\b|, tx\b",
        "uk": r"united kingdom|\buk\b|london|manchester|edinburgh",
        "eu": r"germany|berlin|munich|france|paris|netherlands|amsterdam|ireland|dublin|spain|madrid|barcelona|poland|warsaw|portugal|lisbon|sweden|stockholm|europe|emea",
        "remote": r"remote|anywhere|worldwide"}.items()}
    if date:
        ds = [d for d in (date(r) for r in rows) if d]
        if ds:
            out["newest"] = max(ds)[:10]; out["oldest"] = min(ds)[:10]
            out["last7"] = sum(1 for d in ds if d[:10] >= time.strftime("%Y-%m-%d", time.gmtime(NOW-7*DAY)))
    return out

def api(c):
    k, t = c["kind"], c.get("token")
    try:
        if k == "greenhouse":
            d = json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{t}/jobs", "application/json")[0])
            rows = d.get("jobs", [])
            s = jobs_summary(rows, lambda r: r["title"], lambda r: (r.get("location") or {}).get("name"), lambda r: r.get("first_published") or r.get("updated_at"))
            s["keys"] = sorted(rows[0].keys()) if rows else []
            s["company"] = rows[0].get("company_name") if rows else None
            return s
        if k == "lever":
            for host in ("api.lever.co", "api.eu.lever.co"):
                try:
                    rows = json.loads(get(f"https://{host}/v0/postings/{t}?mode=json", "application/json")[0])
                    if isinstance(rows, list) and rows:
                        s = jobs_summary(rows, lambda r: r["text"], lambda r: (r.get("categories") or {}).get("location"),
                                         lambda r: time.strftime("%Y-%m-%dT", time.gmtime(r["createdAt"]/1000)) if r.get("createdAt") else None)
                        s["host"] = host; s["salary"] = sum(1 for r in rows if r.get("salaryRange")); return s
                except Exception as ex:
                    last = ex
            return {"ok": False, "err": "empty or 404"}
        if k == "ashby":
            d = json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{t}?includeCompensation=true", "application/json")[0])
            rows = d.get("jobs", [])
            s = jobs_summary(rows, lambda r: r["title"], lambda r: r.get("location"), lambda r: r.get("publishedAt"))
            s["salary"] = sum(1 for r in rows if (r.get("compensation") or {}).get("compensationTierSummary")); return s
        if k == "smartrecruiters":
            d = json.loads(get(f"https://api.smartrecruiters.com/v1/companies/{t}/postings?limit=100", "application/json")[0])
            rows = d.get("content", [])
            s = jobs_summary(rows, lambda r: r["name"], lambda r: ", ".join(filter(None, [(r.get("location") or {}).get("city"), (r.get("location") or {}).get("country")])), lambda r: r.get("releasedDate"))
            s["total"] = d.get("totalFound"); return s
        if k == "workable":
            d = json.loads(get(f"https://apply.workable.com/api/v1/widget/accounts/{t}", "application/json")[0])
            rows = d.get("jobs", [])
            return jobs_summary(rows, lambda r: r["title"], lambda r: f"{r.get('city')}, {r.get('country')}", lambda r: r.get("published_on"))
        if k == "recruitee":
            d = json.loads(get(f"https://{t}.recruitee.com/api/offers/", "application/json")[0])
            rows = d.get("offers", [])
            return jobs_summary(rows, lambda r: r["title"], lambda r: r.get("location"), lambda r: r.get("published_at"))
        if k == "json":
            raw = get(c["url"], "application/json", BUA if c.get("browser") else UA)[0]
            d = json.loads(raw)
            if isinstance(d, dict):
                lists = {kk: v for kk, v in d.items() if isinstance(v, list)}
                key = max(lists, key=lambda kk: len(lists[kk])) if lists else None
                rows = lists.get(key, [])
                return {"ok": bool(rows), "top": list(d.keys())[:12], "list": key, "n": len(rows),
                        "first": json.dumps(rows[0])[:900] if rows else None, "meta": {kk: d[kk] for kk in d if not isinstance(d[kk], (list, dict))}}
            return {"ok": bool(d), "n": len(d), "first": json.dumps(d[1] if len(d) > 1 else d[0])[:900]}
    except Exception as ex:
        return {"ok": False, "err": f"{type(ex).__name__}: {str(ex)[:120]}"}

def one(c):
    r = rss(c) if c.get("kind", "rss") == "rss" else api(c)
    return {**c, **r}

cands = json.load(open(sys.argv[1]))
import os, threading
print("=====BEGIN=====", flush=True)
done = 0
pool = cf.ThreadPoolExecutor(32)
futs = {pool.submit(one, c): c for c in cands}
try:
    for f in cf.as_completed(futs, timeout=420):
        r = f.result(); done += 1
        print("R " + json.dumps(r, ensure_ascii=False), flush=True)
except cf.TimeoutError:
    for f, c in futs.items():
        if not f.done():
            print("R " + json.dumps({**c, "ok": False, "err": "hung"}), flush=True)
print("=====END=====", flush=True)
print(f"{done}/{len(cands)} finished", flush=True)
os._exit(0)
