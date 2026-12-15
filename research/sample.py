import json, requests
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36"
body = {"resultsPerPage": 3, "page": 1, "sortSearch": "MOST_RECENT", "keywords": [], "publicationPeriod": None, "occupationUris": [], "skillUris": [],
        "requiredExperienceCodes": [], "positionScheduleCodes": [], "sectorCodes": [], "educationAndQualificationLevelCodes": [],
        "positionOfferingCodes": [], "locationCodes": ["nl"], "euresFlagCodes": [], "otherBenefitsCodes": [], "requiredLanguages": [],
        "minNumberPost": None, "sessionId": "jobupdates"}
r = requests.post("https://europa.eu/eures/api/jv-searchengine/public/jv-search/search", json=body, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=30)
j = r.json()
print("TOP", list(j.keys()), j.get("numberRecords"))
for jv in j.get("jvs", [])[:2]:
    jv["description"] = (jv.get("description") or "")[:80]
    print("JV", json.dumps(jv, ensure_ascii=False)[:2500])
for u in ["https://www.lemonde.fr/economie/rss_full.xml","https://cincodias.elpais.com/rss/cincodias/portada.xml","https://www.rp.pl/rss/631-praca","https://www.nu.nl/rss/Economie","https://eco.sapo.pt/feed/","https://www.handelsblatt.com/contentexport/feed/technologie","https://www.lesechos.fr/rss/rss_tech_medias.xml","https://www.expansion.com/rss/economia.xml","https://www.bankier.pl/rss/wiadomosci.xml","https://www.corriere.it/dynamic-feed/rss/section/Economia.xml","https://www.computable.nl/rss","https://www.di.se/rss","https://www.welt.de/feeds/section/wirtschaft.rss"]:
    try:
        rr = requests.get(u, headers={"User-Agent": UA}, timeout=20); print("FEED", rr.status_code, len(rr.content), u)
    except Exception as ex:
        print("FEED ERR", u, ex)
