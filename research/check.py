"""Tests candidate sources from research: feeds, job board feeds and company career boards."""
import json, sys, time, re, calendar, concurrent.futures as cf
import requests, feedparser
sys.path.insert(0, "tools")
import roles

UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36"
S = requests.Session()
NOW = time.time()

def get(url, **kw):
    for ua in ("JobUpdatesBot/1.0 (+https://github.com/iammitul/job-updates-data)", UA):
        try:
            r = S.get(url, headers={"User-Agent": ua, "Accept": "*/*"}, timeout=25, **kw)
            if r.status_code < 400:
                return r
            last = r
        except Exception as ex:
            last = ex
    return last

def feed(c):
    out = {"k": c["feed_url"]}
    r = get(c["feed_url"])
    if not isinstance(r, requests.Response):
        out["err"] = type(r).__name__; return out
    out["st"] = r.status_code
    if r.status_code >= 400:
        return out
    ct = r.headers.get("content-type", "")
    if "json" in ct or r.text.lstrip().startswith(("{", "[")):
        try:
            j = r.json()
            items = j if isinstance(j, list) else next((v for v in j.values() if isinstance(v, list)), [])
            out["n"] = len(items); out["json"] = 1
            out["sample"] = json.dumps(items[:1], ensure_ascii=False)[:1200] if items else json.dumps(j, ensure_ascii=False)[:600]
        except Exception:
            out["err"] = "badjson"
        return out
    f = feedparser.parse(r.content)
    out["n"] = len(f.entries)
    ts = [calendar.timegm(e[k]) for e in f.entries for k in ("published_parsed", "updated_parsed") if e.get(k)]
    if ts:
        out["age"] = round((NOW - max(ts)) / 86400, 1)
        recent = [t for t in ts if NOW - t < 30 * 86400]
        out["m30"] = len(set(recent))
    out["t"] = [e.get("title", "")[:80] for e in f.entries[:3]]
    if f.entries:
        e = f.entries[0]
        out["sample"] = {k: str(e.get(k))[:300] for k in ("title", "link", "summary", "author", "tags", "location", "job_listing_location", "published")}
    return out

def fields_of(titles):
    cnt = {}
    for t in titles:
        for g in roles.groups_for_title(t):
            cnt[g] = cnt.get(g, 0) + 1
    return cnt

def company(c):
    a, t = c["ats"], c["token"]
    out = {"k": f"{a}:{t}"}
    try:
        if a == "greenhouse":
            r = S.get(f"https://boards-api.greenhouse.io/v1/boards/{t}/jobs", timeout=25)
            out["st"] = r.status_code
            jobs = r.json().get("jobs", []) if r.ok else []
            titles = [j["title"] for j in jobs]
            out["loc"] = [j.get("location", {}).get("name", "") for j in jobs[:400]]
        elif a == "lever":
            r = S.get(f"https://api.lever.co/v0/postings/{t}?mode=json", timeout=25)
            if r.ok and r.json() == []:
                r2 = S.get(f"https://api.eu.lever.co/v0/postings/{t}?mode=json", timeout=25)
                if r2.ok and r2.json():
                    r = r2; out["leu"] = 1
            out["st"] = r.status_code
            jobs = r.json() if r.ok else []
            titles = [j["text"] for j in jobs]
            out["loc"] = [(j.get("categories") or {}).get("location", "") for j in jobs[:400]]
        elif a == "ashby":
            r = S.get(f"https://api.ashbyhq.com/posting-api/job-board/{t}", timeout=25)
            out["st"] = r.status_code
            jobs = r.json().get("jobs", []) if r.ok else []
            titles = [j["title"] for j in jobs]
            out["loc"] = [j.get("location", "") for j in jobs[:400]]
        elif a == "smartrecruiters":
            r = S.get(f"https://api.smartrecruiters.com/v1/companies/{t}/postings?limit=100", timeout=25)
            out["st"] = r.status_code
            j = r.json() if r.ok else {}
            out["total"] = j.get("totalFound", 0)
            jobs = j.get("content", [])
            titles = [x["name"] for x in jobs]
            out["loc"] = [", ".join(filter(None, [(x.get("location") or {}).get("city"), (x.get("location") or {}).get("country")])) for x in jobs]
        elif a == "workday":
            tenant, wd, site = t.split("|")
            url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
            titles, locs, total = [], [], 0
            for off in (0, 20, 40):
                r = S.post(url, json={"appliedFacets": {}, "limit": 20, "offset": off, "searchText": ""},
                           headers={"User-Agent": UA, "Accept": "application/json"}, timeout=25)
                out["st"] = r.status_code
                if not r.ok:
                    break
                j = r.json(); total = j.get("total", total) or total
                rows = j.get("jobPostings", [])
                titles += [x.get("title", "") for x in rows]; locs += [x.get("locationsText", "") for x in rows]
                if len(rows) < 20:
                    break
                time.sleep(1.5)
            out["total"] = total; out["loc"] = locs
        out["n"] = len(titles)
        out["f"] = fields_of(titles)
        locs = " | ".join(out.pop("loc", []))
        out["in"] = len(re.findall(r"india|bengaluru|bangalore|hyderabad|pune|chennai|gurugram|gurgaon|noida|mumbai", locs, re.I))
        out["eu"] = len(re.findall(r"germany|berlin|munich|netherlands|amsterdam|france|paris|ireland|dublin|spain|madrid|barcelona|poland|warsaw|krak|switzerland|zurich|sweden|stockholm|portugal|lisbon|italy|milan|europe|emea", locs, re.I))
        out["uk"] = len(re.findall(r"united kingdom|\buk\b|london|manchester|edinburgh|cambridge", locs, re.I))
    except Exception as ex:
        out["err"] = f"{type(ex).__name__}: {str(ex)[:80]}"
    return out

def main():
    c = json.load(open("research/candidates.json"))
    res = {"feeds": [], "boards": [], "companies": []}
    with cf.ThreadPoolExecutor(16) as pool:
        # EURES public search, one sample call
        try:
            r = S.post("https://europa.eu/eures/api/jv-searchengine/public/jv-search/search",
                       json={"resultsPerPage": 5, "page": 1, "sortSearch": "MOST_RECENT", "keywords": [{"keyword": "developer", "specificSearchCode": "EVERYWHERE"}],
                             "publicationPeriod": None, "occupationUris": [], "skillUris": [], "requiredExperienceCodes": [], "positionScheduleCodes": [],
                             "sectorCodes": [], "educationAndQualificationLevelCodes": [], "positionOfferingCodes": [], "locationCodes": ["de"],
                             "euresFlagCodes": [], "otherBenefitsCodes": [], "requiredLanguages": [], "minNumberPost": None, "sessionId": "jobupdates"},
                       headers={"User-Agent": UA, "Accept": "application/json"}, timeout=30)
            print("EURES", r.status_code, r.text[:1500])
        except Exception as ex:
            print("EURES ERR", ex)
        for key, fn in (("feeds", feed), ("boards", feed)):
            res[key] = list(pool.map(fn, c[key]))
        others = [x for x in c["companies"] if x["ats"] != "workday"]
        res["companies"] = list(pool.map(company, others))
    for x in [x for x in c["companies"] if x["ats"] == "workday"]:
        res["companies"].append(company(x)); time.sleep(2)
    for key, rows in res.items():
        for r in rows:
            print("RES", key, json.dumps(r, ensure_ascii=False))
    print("DONE")

main()
