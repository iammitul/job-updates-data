import json, requests, feedparser
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36"
for u in json.load(open("research/boards.json")):
    try:
        r = requests.get(u, headers={"User-Agent": UA}, timeout=25)
        print("=== URL", u, r.status_code, r.headers.get("content-type"))
        if r.text.lstrip().startswith(("{", "[")):
            j = r.json()
            items = j if isinstance(j, list) else next((v for v in j.values() if isinstance(v, list)), [])
            if isinstance(j, dict): print("TOPKEYS", list(j.keys())[:15])
            for it in items[:2]: print("ITEM", json.dumps(it, ensure_ascii=False)[:900])
        else:
            f = feedparser.parse(r.content)
            for e in f.entries[:3]:
                print("ENTRY", json.dumps({k: (str(v)[:300]) for k, v in e.items() if k in ("title","link","summary","tags","author","published","location","job_listing_location","category","company")}, ensure_ascii=False))
                print("KEYS", sorted(e.keys())[:40])
    except Exception as ex:
        print("ERR", u, ex)
