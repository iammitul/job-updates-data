"""Which employers are on an official visa sponsor register.

UK: the Home Office register of licensed sponsors (Skilled Worker route), a CSV on GOV.UK.
US: employers in the Department of Labor's H-1B filings.
NL: the IND public register of recognised sponsors for work, a table on ind.nl.

Being on a register means the employer may sponsor visas, not that a given job comes with one.
Names are matched exactly once legal endings (Ltd, B.V.) and country words are gone. Well known
brands whose registered name differs are listed in ALIASES, each checked against the register.
A register is read once a day; if it can't be read, the last good answer stays.
"""
import csv, html, io, json, os, re, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = set(open(os.path.join(HERE, "common_words.txt")).read().split())

UK_PAGE = "https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers"
NL_PAGE = "https://ind.nl/en/public-register-recognised-sponsors/public-register-work"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

LEGAL = {"ltd", "limited", "llp", "plc", "inc", "llc", "corp", "corporation", "co", "company", "uk", "gb", "the", "lp",
         "sarl", "gmbh", "bv", "nv", "ag", "se", "sa", "ab", "as", "ltda", "pte", "pvt", "private", "unlimited", "cic",
         "cio", "netherlands", "nederland", "nl"}

# Job board name -> registered name.
ALIASES = {
    "uk": {
        "Informa Group": "Informa UK Limited", "Zopa": "Zopa Bank Limited", "Tide": "Tide Platform Ltd",
        "DEPT®": "Dept UK Holding Ltd", "Faculty": "Faculty Science Limited", "Preply": "Preply UK Services Limited",
        "Intercom": "Intercom Software UK Limited", "Paddle": "Paddle.com Market Limited",
        "BlackRock": "BlackRock Investment Management (UK) Limited", "Monzo": "Monzo Bank Ltd",
        "Monzoreferrals": "Monzo Bank Ltd", "Canva": "CANVA UK OPERATIONS LIMITED", "WPP": "WPP 2005 Limited",
        "Perplexity": "Perplexity AI Ltd", "Wayve": "Wayve Technologies Ltd", "Datadog": "Datadog Ireland Limited",
        "Harvey": "Harvey AI UK Ltd", "Stripe": "Stripe Payments UK Ltd", "Anduril": "Anduril Industries UK Limited",
        "Trainline": "Trainline.com Ltd", "Writer": "Writer UK HQ Limited", "Easyship": "EASYSHIP FS UK LIMITED",
        "Mastercard": "Mastercard UK Management Services LTD", "Lovable": "Lovable Labs UK Limited",
        "HubSpot": "HubSpot UK Holdings Limited", "Multiverse": "Multiverse Group Limited",
        "KAYAK": "Kayak Software (UK) Limited", "Thought Machine": "Thought Machine Group Limited",
        "Smith+Nephew": "Smith & Nephew Plc", "OKX": "OKX UK FinTech Company LImited", "Wolt": "Wolt Development UK Ltd",
        "SumUp": "SumUp Payments Limited", "Mews": "Mews Systems Limited", "Barclays": "Barclays Bank PLC",
        "Miratech": "MIRATECH EUROPE LIMITED", "Flagstone": "Flagstone Group Limited",
        "Snowflake": "Snowflake Computing U.K. Limited", "Freshworks": "FRESHWORKS TECHNOLOGIES UK LIMITED",
        "CoStar Group": "CoStar UK Limited", "SoSafe": "SoSafe Security Limited", "Wise": "Wise Payments Limited",
        "Revolut": "Revolut Ltd", "Bertelsmann / Arvato": "Bertelsmann Global Business Services Limited",
    },
    "nl": {
        "ASML": "ASML Netherlands B.V.", "Adyen": "Adyen N.V.", "bol (bol.com)": "bol.com B.V.", "Picnic": "Picnic Technologies B.V.",
        "Teampicnic": "Picnic Technologies B.V.", "Just Eat Takeaway.com": "Takeaway.com Group B.V.",
        "Inter IKEA Group": "Inter IKEA Systems B.V.", "Yellowtail Conclusion": "Yellowtail B.V.",
        "Robin Radar": "Robin Radar Systems B.V.", "Snowflake": "Snowflake Computing Netherlands B.V.",
        "HelloFresh": "HelloFresh Benelux B.V.", "Optiver": "Optiver Services B.V.",
    },
}


def keys(name):
    """Comparable forms of a company name: "Foo Ltd t/a Bar" gives {"foo", "bar"}."""
    n = html.unescape(name or "").lower().replace("&", " and ")
    out = set()
    for part in re.split(r"\bt/?a\b|\btrading as\b|\(|\)|\bformerly\b", n):
        t = re.sub(r"\.(?=[a-z]\b)|(?<=\b[a-z])\.", "", part)          # B.V. -> bv, U.K. -> uk
        t = re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"['’]", "", t))
        t = re.sub(r"\s+", " ", t).strip().replace("united kingdom", "uk").replace("great britain", "gb")
        w = [x for x in t.split() if x not in LEGAL]
        if w and len("".join(w)) > 1:
            out.add("".join(w))
    return out


def _get(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def read_uk():
    page = _get(UK_PAGE).decode("utf-8", "replace")
    links = re.findall(r'https://assets\.publishing\.service\.gov\.uk/[^"\s]+\.csv', page)
    if not links:
        raise RuntimeError("no CSV on the GOV.UK page")
    raw = _get(links[0]).decode("utf-8-sig", "replace")
    out = set()
    for r in csv.DictReader(io.StringIO(raw)):
        if (r.get("Route") or "").strip() == "Skilled Worker":
            out |= keys(r.get("Organisation Name"))
    if len(out) < 50000:
        raise RuntimeError(f"UK register looks short: {len(out)}")
    return out


def read_nl():
    page = _get(NL_PAGE).decode("utf-8", "replace")
    names = re.findall(r'<th scope="row">(.*?)</th>', page, re.S)
    out = set()
    for n in names:
        out |= keys(re.sub(r"<[^>]+>", "", n))
    if len(out) < 5000:
        raise RuntimeError(f"Dutch register looks short: {len(out)}")
    return out


def match(companies, register, aliases, known=()):
    """The companies (names as the job boards write them) that are on the register."""
    # "Shield" or "League" is on every register, but it may well be another firm: plain words need an alias,
    # or a place among the well [known] employers this list began with.
    return sorted({c for c in companies if (keys(c) if c in known else keys(c) - WORDS) & register or (c in aliases and keys(aliases[c]) & register)})


def read_us():
    """US employers with at least two certified H-1B filings in the last fiscal year (tools/official_pay.py)."""
    return set(json.load(open(os.path.join(HERE, "h1b.json"))))


def update(state, companies, now, log=print, known=()):
    """Fills state["sponsors"] = {"uk": [names], "nl": [names], "at": time}. [companies] maps "uk"/"nl" to names."""
    st = state.setdefault("sponsors", {})
    total = sum(len(v) for v in companies.values())
    # Once a day, or sooner when many new companies came in.
    if now - st.get("at", 0) < 23 * 3600 and total < st.get("of", 0) * 1.1 + 50:
        return st
    ok = True
    for code, read in (("uk", read_uk), ("nl", read_nl), ("us", read_us)):
        try:
            st[code] = match(companies.get(code, set()), read(), ALIASES.get(code, {}), known)
            log(f"sponsors {code}: {len(st[code])} of {len(companies.get(code, set()))} companies")
        except Exception as ex:
            ok = False
            log(f"sponsors {code}: {type(ex).__name__}: {str(ex)[:120]}")
    # After a failure try again in the next run, not a day later.
    if ok:
        st["at"], st["of"] = now, total
    return st
