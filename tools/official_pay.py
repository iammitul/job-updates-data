"""Run by hand once a year: python3 tools/official_pay.py <folder with the files below>

Writes tools/pay_official.json (official pay per field) and tools/h1b.json (US employers with visa filings).

US  Bureau of Labor Statistics, OEWS national table (public domain): the medians typed below.
US  Department of Labor, LCA disclosure files (public domain): lca_Q1.xlsx .. lca_Q4.xlsx,
    https://www.dol.gov/agencies/eta/foreign-labor/performance
UK  ONS, Annual Survey of Hours and Earnings, table 14.7a, full-time (Open Government Licence v3.0)
EU  Eurostat, earn_ses22_49 (reuse allowed with the source named)
Only employer, job title and wage are read from the visa filings. Names of people in them are never touched.
"""
import collections, glob, json, os, re, statistics, sys, urllib.request
from python_calamine import CalamineWorkbook

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import roles, sponsors

# Median hourly wage, May 2025, times 2,080 hours: how the BLS itself makes the yearly figure.
BLS = {"ai": ("Computer and information research scientists", 67.45), "dev": ("Software developers", 65.38),
       "data": ("Data scientists", 57.80), "cloud": ("Network and computer systems administrators", 47.66),
       "security": ("Information security analysts", 62.11), "design": ("Web and digital interface designers", 50.00),
       "marketing": ("Marketing specialists and market research analysts", 37.87), "sales": ("Sales representatives, services", 32.78),
       "finance": ("Accountants and auditors", 40.23), "hr": ("Human resources specialists", 36.51)}
ONS = {"dev": ("2134", "Software development professionals"), "security": ("2135", "Cyber security professionals"),
       "data": ("3544", "Data analysts"), "cloud": ("2137", "IT network professionals"), "design": ("2141", "Web design professionals"),
       "marketing": ("3554", "Marketing associate professionals"), "sales": ("3556", "Sales accounts and business development managers"),
       "finance": ("2421", "Chartered and certified accountants"), "hr": ("3571", "Human resources officers")}
EU = {**{f: ("J", "Professionals in IT and communications") for f in ("ai", "dev", "data", "cloud", "security", "product", "design")},
      **{f: ("B-N", "Professionals in business") for f in ("marketing", "sales", "hr")},
      "finance": ("K", "Professionals in finance and insurance"), "robotics": ("C", "Professionals in manufacturing")}


# Several legal names of one employer.
FAMILY = [(re.compile(p, re.I), n) for p, n in [
    (r"^amazon\b", "Amazon"), (r"^meta platforms", "Meta"), (r"^wal-?mart", "Walmart"), (r"^capital one\b", "Capital One"),
    (r"^goldman sachs", "Goldman Sachs"), (r"^j\.?\s?p\.?\s?morgan", "JPMorgan Chase"), (r"^deloitte", "Deloitte"),
    (r"^ernst\b", "EY"), (r"^pricewaterhouse", "PwC"), (r"^kpmg", "KPMG"), (r"fidelity (?:technology|investments|brokerage)", "Fidelity"),
    (r"^google", "Google"), (r"^apple\b", "Apple"), (r"^microsoft", "Microsoft"), (r"^cisco", "Cisco"), (r"^dell\b", "Dell"),
    (r"^charles schwab", "Charles Schwab"), (r"^u\.?\s?s\.? bank", "U.S. Bank"), (r"^cvs|^caremark", "CVS Health"),
    (r"^uber\b", "Uber"), (r"^nvidia", "NVIDIA"), (r"^cognizant", "Cognizant"), (r"^oracle", "Oracle"), (r"^hewlett packard enterprise", "HPE"),
    (r"^citi(?:bank|group)", "Citi"), (r"^wells fargo", "Wells Fargo"), (r"^bank of america", "Bank of America"), (r"^infosys", "Infosys"),
    (r"^morgan stanley", "Morgan Stanley"), (r"^linkedin", "LinkedIn"), (r"^tiktok|^bytedance", "TikTok and ByteDance"), (r"^federal express|^fedex", "FedEx"),
    (r"^accenture", "Accenture"), (r"^ibm|^international business machines", "IBM"), (r"^cgi technologies", "CGI"), (r"^adobe", "Adobe"),
    (r"^tata consultancy", "Tata Consultancy Services"), (r"^american express", "American Express"), (r"^visa (?:u|t)", "Visa"),
    (r"^intel corp", "Intel"), (r"^infineon", "Infineon"), (r"^rivian", "Rivian"), (r"^kla\b", "KLA"), (r"^ebay", "eBay")]]


def family(name):
    return next((n for rx, n in FAMILY if rx.search(name)), None)


def pretty(name):
    if family(name):
        return family(name)
    name = re.split(r"\bd/?b/?a\b\.?:?", name, flags=re.I)[-1].strip()
    n = re.sub(r"\s+", " ", re.sub(r",?\s*\b(?:Inc|LLC|L\.L\.C|LLP|Corp|Corporation|Ltd|Limited|Co|Company|N\.?A|L\.?P|PLLC|P\.C|USA)\b\.?(?=[\s,.]|$)", "", name, flags=re.I)).strip(" ,.&")
    if n.isupper() or n.islower():
        n = " ".join(w if len(w) <= 3 and w.upper() == w and w not in ("THE", "AND", "FOR", "OF") else w.capitalize() for w in n.split())
    return n


def filings(folder):
    by, names, employers = collections.defaultdict(list), collections.defaultdict(collections.Counter), collections.Counter()
    for f in sorted(glob.glob(os.path.join(folder, "lca_Q*.xlsx"))):
        it = CalamineWorkbook.from_path(f).get_sheet_by_index(0).iter_rows()
        h = next(it)
        c = {k: h.index(k) for k in ("CASE_STATUS", "VISA_CLASS", "JOB_TITLE", "EMPLOYER_NAME", "FULL_TIME_POSITION", "WAGE_RATE_OF_PAY_FROM",
                                     "WAGE_RATE_OF_PAY_TO", "WAGE_UNIT_OF_PAY")}
        for r in it:
            if r[c["CASE_STATUS"]] != "Certified" or not str(r[c["VISA_CLASS"]]).startswith("H-1B"):
                continue
            emp = str(r[c["EMPLOYER_NAME"]]).strip()
            k = min(sponsors.keys(emp) or {""}, key=len)
            if not k:
                continue
            employers[k] += 1
            if r[c["WAGE_UNIT_OF_PAY"]] != "Year" or r[c["FULL_TIME_POSITION"]] != "Y":
                continue
            try:
                lo = float(r[c["WAGE_RATE_OF_PAY_FROM"]]); hi = float(r[c["WAGE_RATE_OF_PAY_TO"]] or lo)
            except (TypeError, ValueError):
                continue
            if not 30000 <= lo <= 1.5e6:
                continue
            k = family(emp) or k
            names[k][emp] += 1
            for g in roles.groups_for_title(str(r[c["JOB_TITLE"]])):
                by[g].append((k, (lo + max(lo, hi)) / 2))
    return by, names, employers


def main(folder):
    out = {"us": {}, "uk": {}, "eu": {}, "visa": {}}
    for g, (label, hourly) in BLS.items():
        out["us"][g] = {"t": label, "m": round(hourly * 2080, -1), "k": "median"}
    rows = CalamineWorkbook.from_path(glob.glob(os.path.join(folder, "*14.7a*.xlsx"))[0]).get_sheet_by_name("Full-Time").to_python()
    ons = {str(r[1]).strip("' "): r for r in rows}
    for g, (code, label) in ONS.items():
        out["uk"][g] = {"t": label, "m": round(ons[code][3]), "k": "median"}
    d = json.load(open(os.path.join(folder, "earn_ses22_49.json")))
    def val(nace):
        want, i = dict(freq="A", sex="T", indic_se="ERN", isco08="OC2", sizeclas="GE10", nace_r2=nace, unit="EUR", geo="EU27_2020", time="2022"), 0
        for a, n in zip(d["id"], d["size"]):
            i = i * n + d["dimension"][a]["category"]["index"][want[a]]
        return d["value"][str(i)]
    for g, (nace, label) in EU.items():
        out["eu"][g] = {"t": label, "m": round(val(nace)), "k": "average"}
    out["src"] = {"us": ["US Bureau of Labor Statistics", "May 2025", "https://www.bls.gov/oes/"],
                  "uk": ["Office for National Statistics", "April 2026", "https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/earningsandworkinghours/datasets/occupation4digitsoc2010ashetable14"],
                  "eu": ["Eurostat", "2022", "https://ec.europa.eu/eurostat/databrowser/view/earn_ses22_49/default/table"],
                  "visa": ["US Department of Labor visa filings", "October 2025 to September 2026", "https://www.dol.gov/agencies/eta/foreign-labor/performance"]}
    by, names, employers = filings(folder)
    for g, rows in by.items():
        co = collections.defaultdict(list)
        for k, v in rows:
            co[k].append(v)
        top = sorted((k for k in co if len(co[k]) >= 10), key=lambda k: -len(co[k]))[:40]
        out["visa"][g] = {"n": len(rows), "m": round(statistics.median(v for _, v in rows)),
                          "co": [[pretty(names[k].most_common(1)[0][0]), round(statistics.median(co[k])), len(co[k])] for k in top]}
    json.dump(out, open(os.path.join(HERE, "pay_official.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump(sorted(k for k, n in employers.items() if n >= 2 and len(k) >= 3), open(os.path.join(HERE, "h1b.json"), "w"), separators=(",", ":"))
    print({g: (v["n"], v["m"], v["co"][:6]) for g, v in out["visa"].items()}, len(employers))


if __name__ == "__main__":
    main(sys.argv[1])
