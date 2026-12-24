"""Short facts out of a job post: skills, years of experience, working hours, languages and yearly pay.
A fact is only taken when the post says it. The text itself is never published."""
import html
import re

TAG_RE = re.compile(r"<[^>]+>")
BREAK_RE = re.compile(r"</(?:p|li|div|h\d|ul|ol|tr)>|<br\s*/?>", re.I)


def plain(s):
    """Text of a post without tags. Greenhouse escapes its html twice."""
    if not s:
        return ""
    s = str(s)
    for _ in range(2):
        if "&lt;" in s or "&amp;" in s or "&#" in s or "&nbsp;" in s:
            s = html.unescape(s)
    s = BREAK_RE.sub("\n", s)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s).replace("\xa0", " ").replace("\u200b", "")
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\s*\n\s*", "\n", s).strip()[:20000]


# ---------------------------------------------------------------- titles

CODE_RE = re.compile(
    r"\s*[\[\(](?:(?:IC|L|P|M|E|T|G|MTS)[ -]?\d{1,2}(?:\s*[-/]\s*(?:IC|L|P|M|E|T|G)?\d{1,2})?|(?:JR|REQ|R|ID|Ref\.?|Job)[ #:-]*\d{3,}[\w-]*|\d{4,})[\]\)]"
    r"|\s*[-–|,]\s*(?:JR|REQ|R|ID|Ref\.?)[ #:-]*\d{4,}[\w-]*\s*$|\s+#\s?\d{3,}\s*$", re.I)


def clean_title(t):
    """"Field Marketing Manager [IC3]" is a Field Marketing Manager. Internal codes go."""
    out = CODE_RE.sub("", t or "")
    return re.sub(r"\s{2,}", " ", out).strip(" -–,|") or t


# ---------------------------------------------------------------- skills

def _w(p):
    return re.compile(r"(?<![\w+#.])(?:" + p + r")(?![\w+#])", re.I)


def _c(p):
    """Case matters: Go, R, Rust and Excel are also plain words."""
    return re.compile(r"(?<![\w+#.])(?:" + p + r")(?![\w+#])")


# Shown name, pattern, the fields it says something about.
SKILLS = [
    ("Python", _w("python"), "ai dev data cloud robotics security"),
    ("SQL", _c("SQL"), "data dev product marketing finance"),
    ("Java", _c("Java"), "dev data"),
    ("JavaScript", _w("javascript"), "dev design"),
    ("TypeScript", _w("typescript"), "dev"),
    ("React", _c(r"React(?:\.?js)?"), "dev"),
    ("React Native", _w("react native"), "dev"),
    ("Node.js", _w(r"node\.?js"), "dev"),
    ("Angular", _w("angular"), "dev"),
    ("Vue", _w(r"vue(?:\.?js)?"), "dev"),
    ("Next.js", _w(r"next\.?js"), "dev"),
    ("Go", _c(r"Golang|Go(?=\s*(?:,|/|\)|or\b|and\b|programming|lang))"), "dev cloud"),
    ("Rust", _c("Rust"), "dev robotics"),
    ("C++", _w(r"c\+\+"), "dev robotics ai"),
    ("C#", _w(r"c#"), "dev"),
    (".NET", re.compile(r"(?<!\w)\.net(?: core)?(?!\w)", re.I), "dev"),
    ("PHP", _c("PHP"), "dev"),
    ("Laravel", _w("laravel"), "dev"),
    ("Ruby on Rails", _w(r"ruby on rails|rails"), "dev"),
    ("Kotlin", _w("kotlin"), "dev"),
    ("Swift", _c("Swift(?!ly)"), "dev"),
    ("Flutter", _c("Flutter"), "dev"),
    ("Android", _w("android"), "dev"),
    ("iOS", _c("iOS"), "dev"),
    ("Spring Boot", _w("spring boot"), "dev"),
    ("Django", _w("django"), "dev"),
    ("GraphQL", _w("graphql"), "dev"),
    ("PostgreSQL", _w(r"postgre(?:s|sql)"), "dev data cloud"),
    ("MongoDB", _w("mongodb"), "dev data"),
    ("Kafka", _w("kafka"), "dev data cloud"),
    ("Selenium", _w("selenium"), "dev"),
    ("Playwright", _c("Playwright"), "dev"),
    ("AWS", _c("AWS|Amazon Web Services"), "cloud dev data ai security"),
    ("Azure", _w("azure"), "cloud dev data security"),
    ("Google Cloud", _c("GCP|Google Cloud(?: Platform)?"), "cloud dev data ai"),
    ("Kubernetes", _w("kubernetes|k8s"), "cloud dev ai security"),
    ("Docker", _w("docker"), "cloud dev"),
    ("Terraform", _w("terraform"), "cloud security"),
    ("Ansible", _w("ansible"), "cloud"),
    ("Jenkins", _w("jenkins"), "cloud"),
    ("CI/CD", _w(r"ci\s?/\s?cd"), "cloud dev"),
    ("Linux", _w("linux"), "cloud security robotics"),
    ("Prometheus", _w("prometheus"), "cloud"),
    ("Grafana", _w("grafana"), "cloud"),
    ("Datadog", _w("datadog"), "cloud"),
    ("PyTorch", _w("pytorch"), "ai robotics"),
    ("TensorFlow", _w("tensorflow"), "ai"),
    ("LLMs", _c(r"LLMs?|[Ll]arge [Ll]anguage [Mm]odels?"), "ai"),
    ("RAG", _c("RAG"), "ai"),
    ("LangChain", _w("langchain"), "ai"),
    ("Computer vision", _w("computer vision"), "ai robotics"),
    ("NLP", _c("NLP"), "ai"),
    ("MLOps", _w("mlops"), "ai"),
    ("CUDA", _c("CUDA"), "ai robotics"),
    ("Spark", _c("(?:Apache |Py)?Spark"), "data ai"),
    ("Airflow", _w("airflow"), "data"),
    ("dbt", _c("dbt|DBT"), "data"),
    ("Snowflake", _c("Snowflake"), "data"),
    ("Databricks", _w("databricks"), "data ai"),
    ("BigQuery", _w("bigquery"), "data marketing"),
    ("Power BI", _w(r"power\s?bi"), "data finance product hr"),
    ("Tableau", _w("tableau"), "data finance product marketing"),
    ("Looker", _w("looker(?: studio)?"), "data marketing product"),
    ("Excel", _c("Excel(?!l|e|s\\b)"), "finance data hr sales"),
    ("Statistics", _w("statistics"), "data ai"),
    ("A/B testing", _w(r"a/b[ -]test(?:s|ing)?"), "product data marketing design"),
    ("SIEM", _c("SIEM"), "security"),
    ("Splunk", _w("splunk"), "security cloud"),
    ("SOC 2", _w(r"soc\s?2"), "security"),
    ("ISO 27001", _w(r"iso(?:/iec)?\s?27001"), "security"),
    ("NIST", _c("NIST"), "security"),
    ("Incident response", _w("incident response"), "security"),
    ("Pen testing", _w(r"pen(?:etration)?[ -]?test(?:s|ing)?"), "security"),
    ("IAM", _c("IAM"), "security cloud"),
    ("Vulnerability management", _w("vulnerability management"), "security"),
    ("CISSP", _c("CISSP"), "security"),
    ("Roadmaps", _w("roadmaps?"), "product"),
    ("User research", _w("user research"), "product design"),
    ("Jira", _w("jira"), "product dev"),
    ("Agile", _w("agile|scrum"), "product dev"),
    ("Product analytics", _w("amplitude|mixpanel|product analytics"), "product"),
    ("Figma", _c("Figma"), "design product"),
    ("Design systems", _w("design systems?"), "design"),
    ("Prototyping", _w("prototyp(?:es?|ing)"), "design"),
    ("Photoshop", _w("photoshop"), "design marketing"),
    ("Illustrator", _c("Illustrator"), "design marketing"),
    ("After Effects", _w("after effects"), "design marketing"),
    ("Webflow", _w("webflow"), "design marketing"),
    ("Accessibility", _w("wcag|accessibility standards"), "design"),
    ("SEO", _c("SEO"), "marketing"),
    ("Google Ads", _w("google ads|google adwords"), "marketing"),
    ("Meta Ads", _w("meta ads|facebook ads"), "marketing"),
    ("Google Analytics", _w("google analytics|ga4"), "marketing data"),
    ("HubSpot", _w("hubspot"), "marketing sales"),
    ("Salesforce", _c("Salesforce|SFDC"), "sales marketing"),
    ("Marketo", _w("marketo"), "marketing"),
    ("Paid social", _w("paid social"), "marketing"),
    ("Copywriting", _w("copywriting"), "marketing"),
    ("Email marketing", _w("email marketing"), "marketing"),
    ("Content strategy", _w("content strategy"), "marketing"),
    ("CRM", _c("CRM"), "sales marketing"),
    ("Klaviyo", _w("klaviyo"), "marketing"),
    ("Outreach", _c("Outreach(?:\\.io)?(?=,| or| and|/)"), "sales"),
    ("Sales Navigator", _w("sales navigator"), "sales"),
    ("Cold calling", _w("cold[ -]call(?:s|ing)?"), "sales"),
    ("Prospecting", _w("prospecting"), "sales"),
    ("Negotiation", _w("negotiation"), "sales finance"),
    ("SaaS sales", _w("saas sales|selling saas"), "sales"),
    ("MEDDIC", _w(r"meddp?icc?"), "sales"),
    ("Forecasting", _w("forecasting"), "sales finance"),
    ("SAP", _c("SAP"), "finance hr"),
    ("NetSuite", _w("netsuite"), "finance"),
    ("QuickBooks", _w("quickbooks"), "finance"),
    ("Xero", _c("Xero"), "finance"),
    ("IFRS", _c("IFRS"), "finance"),
    ("US GAAP", _c("(?:US |U\\.S\\. )?GAAP"), "finance"),
    ("CPA", _c("CPA"), "finance"),
    ("ACCA", _c("ACCA"), "finance"),
    ("Chartered accountant", _w("chartered accountant|ACA"), "finance"),
    ("Financial modelling", _w("financial model(?:s|l?ing)"), "finance"),
    ("Month-end close", _w("month[- ]end"), "finance"),
    ("Tally", _c("Tally"), "finance"),
    ("GST", _c("GST"), "finance"),
    ("Workday", _c("Workday"), "hr finance"),
    ("Sourcing", _w("sourcing"), "hr"),
    ("LinkedIn Recruiter", _w("linkedin recruiter"), "hr"),
    ("Employment law", _w("employment law|labou?r law"), "hr"),
    ("Employee relations", _w("employee relations"), "hr"),
    ("Payroll", _w("payroll"), "hr finance"),
    ("Onboarding", _w("onboarding"), "hr"),
    ("HRIS", _c("HRIS"), "hr"),
    ("CIPD", _c("CIPD"), "hr"),
    ("ROS", _c("ROS ?2?"), "robotics"),
    ("PLC", _c("PLCs?"), "robotics"),
    ("SCADA", _c("SCADA"), "robotics"),
    ("SolidWorks", _w("solidworks"), "robotics"),
    ("MATLAB", _w("matlab"), "robotics ai"),
    ("Embedded C", _w("embedded c"), "robotics"),
    ("SLAM", _c("SLAM"), "robotics"),
    ("Motion planning", _w("motion planning"), "robotics"),
    ("LiDAR", _w("lidar"), "robotics"),
]
SKILLS = [(n, r, set(f.split())) for n, r, f in SKILLS]


def skills_of(title, text, fields):
    """Up to five skills the post names, those of the job's own field, title and most repeated first."""
    out = []
    for i, (name, rx, of) in enumerate(SKILLS):
        if not of & set(fields):
            continue
        n = len(rx.findall(text))
        in_title = bool(rx.search(title))
        if n or in_title:
            out.append((-(10 * in_title + min(n, 4)), i, name))
    names = [n for _, _, n in sorted(out)]
    if "React Native" in names and "React" in names:
        names.remove("React")
    return names[:5]


# ---------------------------------------------------------------- years of experience

_N = r"(\d{1,2})(?:\s*(?:\+|plus))?(?:\s*(?:-|–|—|to|or|bis|à|a|tot)\s*(\d{1,2}))?\s*(?:\+|plus)?\s*"
YEARS = [
    re.compile(_N + r"(?:years?|yrs?)\b(?:'|’)?(?=[^.\n;]{0,70}\bexperience|[^.\n;]{0,12}\b(?:in|of|as|working|building)\b)", re.I),
    re.compile(r"experience[^.\n;]{0,25}?\b" + _N + r"(?:years?|yrs?)\b", re.I),
    re.compile(_N + r"Jahren?\b(?=[^.\n;]{0,60}erfahrung)", re.I),
    re.compile(_N + r"ans?\b(?=[^.\n;]{0,30}exp[ée]rience)", re.I),
    re.compile(_N + r"jaar\b(?=[^.\n;]{0,40}ervaring)", re.I),
    re.compile(_N + r"a[ñn]os\b(?=[^.\n;]{0,30}experiencia)", re.I),
    re.compile(_N + r"anni\b(?=[^.\n;]{0,30}esperienza)", re.I),
    re.compile(_N + r"års?\b(?=[^.\n;]{0,30}erfarenhet)", re.I),
]
# "We have 20 years of experience", "founded 10 years ago", "over the last 5 years"
NOT_YEARS = re.compile(r"(?:\bwe\b|\bour\b|\bus\b|\bhas\b|company|firm|team (?:has|with)|founded|last|past|next|over the|celebrat\w*|combined|"
                       r"wir\b|unser\w*|seit|nous|notre)[^.\n]{0,40}$", re.I)
AGO = re.compile(r"^[^.\n]{0,12}\b(?:ago|old|contract|warranty|vesting|in a row|running)\b", re.I)


def years_of(text):
    """The lowest number of years the post asks for: "3 to 5 years of experience" is 3."""
    for rx in YEARS:
        for m in rx.finditer(text):
            n = int(m.group(1))
            if not 1 <= n <= 15:
                continue
            if NOT_YEARS.search(text[max(0, m.start() - 60):m.start()]) or AGO.search(text[m.end():m.end() + 30]):
                continue
            return n
    return None


# ---------------------------------------------------------------- languages

LANGS = {
    "de": r"german|deutsch\w*", "fr": r"french|français", "nl": r"dutch|nederlands\w*", "es": r"spanish|español",
    "it": r"italian|italiano", "pt": r"portuguese|português", "pl": r"polish|polski\w*", "sv": r"swedish|svenska",
    "da": r"danish|dansk", "no": r"norwegian|norsk", "fi": r"finnish|suomi|suomen", "cs": r"czech", "hi": r"hindi",
    "ja": r"japanese", "zh": r"mandarin|chinese",
}
_LVL = r"(?:fluent|fluency|native|proficien\w+|professional|business|excellent|strong|good|very good|working|full professional|c1|c2|b2|fließend\w*|sehr gute|gute|verhandlungssicher\w*|courant|vloeiend\w*|flytande|obehindrad|bilingual)"
LANG_RE = {c: re.compile(
    rf"\b{_LVL}\b[^.\n;]{{0,45}}?\b(?:{p})\b|\b(?:{p})\b\s*(?:\(|language |skills |-|–|:|at |auf )*\s*(?:level |niveau )?\(?(?:c1|c2|b2|fluent|native|required|mandatory|is (?:a must|required|essential|mandatory)|kenntnisse|speaking|speaker)\b"
    , re.I) for c, p in LANGS.items()}
PLUS_RE = re.compile(r"\b(?:plus|bonus|nice[- ]to[- ]have|advantage\w*|preferred|desirable|beneficial|asset|optional|von vorteil|ideal\w*|or another|additional language\w*|not required|other languages?|un atout)\b", re.I)
STOP = {
    "de": r"\b(?:und|der|die|das|für|mit|wir|sie|eine|ist|zur|von|dich|deine|du)\b",
    "fr": r"\b(?:et|les|des|vous|nous|pour|une|dans|votre|notre|avec|est|sur)\b",
    "nl": r"\b(?:en|het|een|van|voor|met|jij|je|wij|ons|onze|zijn|bij)\b",
    "es": r"\b(?:los|las|para|una|con|del|nuestro|equipo|que|por|como)\b",
    "it": r"\b(?:di|il|della|per|con|una|nel|sono|che|nostro|team)\b",
    "pt": r"\b(?:para|uma|com|dos|das|você|nossa|nosso|que|em|não)\b",
    "pl": r"\b(?:oraz|jest|dla|pracy|się|na|do|nie|przez|naszych)\b",
    "sv": r"\b(?:och|att|som|med|för|vi|är|du|det|av|på|en)\b",
    "da": r"\b(?:og|du|vi|med|til|som|det|er|af|på|vores|dig)\b",
    "en": r"\b(?:the|and|of|to|with|you|our|for|will|we|your|are|in)\b",
}
STOP = {c: re.compile(p, re.I) for c, p in STOP.items()}


def post_language(text):
    words = len(text.split())
    if words < 60:
        return "en"
    n = {c: len(r.findall(text)) for c, r in STOP.items()}
    best = max(n, key=n.get)
    return best if best == "en" or n[best] > 2 * n["en"] and n[best] > words * 0.08 else "en"


def languages_of(text):
    """Languages other than English the job asks for. A post written in German asks for German."""
    out = []
    own = post_language(text)
    if own != "en":
        out.append(own)
    for c, rx in LANG_RE.items():
        if c in out:
            continue
        for m in rx.finditer(text):
            a = text.rfind("\n", 0, m.start()) + 1
            b = text.find("\n", m.end())
            line = text[max(a, m.start() - 120):min(b if b > 0 else len(text), m.end() + 80)]
            if not PLUS_RE.search(line) and " or " not in line[max(0, m.start() - a - 30):]:
                out.append(c)
                break
    return out[:2]


# ---------------------------------------------------------------- working hours

FULL_RE = re.compile(r"\b(?:full[- ]?time|vollzeit|temps plein|voltijds?|tiempo completo|tempo pieno|heltid|fulltime|permanent full)\b", re.I)
PART_RE = re.compile(r"\b(?:part[- ]?time|teilzeit|temps partiel|deeltijd|media jornada|deltid|parttime)\b", re.I)


def hours_of(raw_type):
    """"full" or "part" from the type the hiring system gives. Both named means people can choose."""
    f, p = bool(FULL_RE.search(raw_type or "")), bool(PART_RE.search(raw_type or ""))
    if "full-or-part" in (raw_type or "").lower():
        return "either"
    return "either" if f and p else "full" if f else "part" if p else ""


# ---------------------------------------------------------------- pay written in the text

_AMT = r"(\d{2,3}(?:[,.]\d{3})+(?:\.\d{2})?|\d{2,3}(?:\.\d)?\s?[kK])"
PAY_TEXT = re.compile(
    r"(?P<c1>US\$|CA\$|A\$|\$|£|€|USD|GBP|EUR)\s?" + _AMT + r"\s*(?:USD|GBP|EUR|CAD|per year|/year|/yr|annually|a year)?\s*(?:-|–|—|to|and|through|bis)\s*"
    r"(?:US\$|CA\$|A\$|\$|£|€|USD|GBP|EUR)?\s?" + _AMT + r"(?P<tail>[^\n]{0,40})")
PAY_TEXT_AFTER = re.compile(_AMT + r"\s*(?:€|EUR|£|GBP)?\s*(?:-|–|—|to|bis)\s*" + _AMT + r"\s?(?P<c1>€|EUR|£|GBP|USD|\$)(?P<tail>[^\n]{0,40})")
NOT_YEARLY = re.compile(r"per (?:hour|month|day|week)|/\s?(?:hr|hour|month|mo|day|week)|hourly|monthly|pro monat|par mois|per maand", re.I)
NOT_PAY = re.compile(r"\b(?:revenue|funding|raised|budget|arr|deal(?:s| size)?|quota|customers?|contracts?|portfolio|assets|sign[- ]?on|bonus(?:es)? of|commission of|stipend|401|equity of|acv|average deal|tickets?)\b[^.\n]{0,60}$", re.I)
SIGN = {"US$": "$", "USD": "$", "$": "$", "£": "£", "GBP": "£", "€": "€", "EUR": "€", "CA$": "CA$", "A$": "A$"}


def _num(s):
    s = s.strip()
    if s[-1] in "kK":
        return float(s[:-1].strip()) * 1000
    s = re.sub(r"\.\d{2}$", "", s) if re.search(r",\d{3}\.\d{2}$", s) else s
    return float(re.sub(r"[.,]", "", s))


def pay_of(text, place=""):
    """The first yearly pay range in the post, as "$120K–$150K". None for hourly pay or other sums of money."""
    for rx in (PAY_TEXT, PAY_TEXT_AFTER):
        for m in rx.finditer(text):
            before, tail = text[max(0, m.start() - 90):m.start()].split("\n")[-1], m.group("tail")
            if NOT_YEARLY.search(tail) or NOT_YEARLY.search(before[-30:]) or NOT_PAY.search(before):
                continue
            amounts = [g for g in m.groups() if g and re.match(r"\d", g)]
            try:
                lo, hi = _num(amounts[0]), _num(amounts[1])
            except (ValueError, IndexError):
                continue
            if lo < 1000:  # "$120 - 150K"
                lo *= 1000
            if lo > hi or lo < 15000 or hi > 1.5e6 or hi > lo * 3.5:
                continue
            sign = SIGN[m.group("c1")]
            if sign == "$" and (re.search(r"\bCAD\b", m.group(0) + tail) or re.search(r"\b(?:canada|toronto|vancouver|montreal)\b", place, re.I) and not re.search(r"\b(?:US|USA|United States)\b", place)):
                sign = "CA$"
            if sign == "$" and re.search(r"\bAUD\b", m.group(0) + tail):
                sign = "A$"
            return f"{sign}{lo / 1000:.0f}K–{sign}{hi / 1000:.0f}K" if lo != hi else f"{sign}{lo / 1000:.0f}K"
    return None
