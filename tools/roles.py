"""Sorting rules for the sample lists: which group a title belongs to, where a place is,
how senior a title is. Kept apart from the builder so it can be tested on its own."""
import re

# The groups, in the order lists show them.
GROUPS = [
    ("ai", "AI & Machine Learning"),
    ("dev", "Software Development"),
    ("data", "Data Science & Analytics"),
    ("cloud", "Cloud & DevOps"),
    ("security", "Cybersecurity"),
    ("product", "Product Management"),
    ("design", "UI/UX Design"),
    ("marketing", "Digital Marketing & SEO"),
    ("sales", "Sales & Business Development"),
    ("finance", "Finance & Accounting"),
    ("hr", "HR & Recruiting"),
    ("robotics", "Robotics & Automation"),
]
GROUP_IDS = [g for g, _ in GROUPS]

# ---------------------------------------------------------------- titles of openings

TITLE = {
    "ai": r"\b(?:ai|a\.i\.|ml|mlops|llms?|genai|gen ai|generative ai|machine learning|deep learning|nlp|natural language|"
          r"computer vision|applied scientist|research scientist|research engineer|ai engineer|ai researcher|"
          r"prompt engineer\w*|ai/ml|ml/ai|reinforcement learning|speech scientist|perception engineer|"
          r"model (?:training|evaluation)|inference engineer|ai product engineer)\b",
    "dev": r"systemutvecklare|mjukvaruutvecklare|programmerare|webbutvecklare|\b(?:software|developer|programmer|sde(?:\s?(?:i{1,3}|[1-3]))?|swe|front[- ]?end|back[- ]?end|full[- ]?stack|"
           r"web developer|mobile engineer|android|ios|flutter|react native|react|node\.?js|java|python developer|"
           r"golang|go engineer|rust|\.net|c\+\+|ruby|php|kotlin|swift|typescript|javascript|qa engineer|"
           r"test automation|sdet|quality engineer|game developer|engineering manager|member of technical staff|"
           r"mts|embedded software|firmware|application engineer|api engineer|product engineer)\b",
    "data": r"dataanalytiker|dataingenjör|data scientist|\b(?:data scien\w*|data analy\w*|data engineer\w*|analytics engineer|business intelligence|bi developer|"
            r"bi analyst|bi engineer|analytics (?:engineer|manager|lead|specialist|consultant|analyst|director|intern)|"
            r"(?:data|product|business|marketing|reporting|insights) analy\w*|analyst,? (?:data|product|business|marketing)|"
            r"statistician|quantitative analyst|data architect|etl|database|dba|insights analyst|decision scien\w*|"
            r"power bi|tableau|looker|snowflake|databricks|data platform|data operations)\b",
    "cloud": r"drifttekniker|systemadministratör|nätverkstekniker|it-tekniker|\b(?:devops|dev ops|devsecops|sre|site reliability|platform engineer\w*|cloud|infrastructure|infra|"
             r"kubernetes|k8s|aws|azure|gcp|systems engineer|system administrator|sysadmin|linux engineer|"
             r"network engineer|release engineer|build engineer|production engineer|observability|"
             r"reliability engineer|devex|developer productivity|storage engineer)\b",
    "security": r"it-säkerhet\w*|informationssäkerhet\w*|\b(?:security|cyber\w*|infosec|penetration|pentest\w*|soc analyst|soc engineer|appsec|application security|"
                r"product security|threat|incident respon\w*|vulnerability|red team|blue team|iam engineer|"
                r"identity and access|grc|governance,? risk|detection engineer|malware|forensic\w*|ciso|trust and safety engineer)\b",
    "product": r"produktägare|produktchef|\b(?:product manager|product management|product owner|product lead|head of product|vp,? product|"
               r"director,? product|chief product|group product manager|gpm|principal product|senior product manager|"
               r"product operations|product ops|technical product manager|tpm|apm|associate product manager|"
               r"product strateg\w*|product analyst|growth product manager)\b",
    "design": r"formgivare|ux-designer|\b(?:designer|ux|ui|user experience|user interface|interaction design\w*|visual design\w*|"
              r"product design\w*|design lead|head of design|design manager|design director|ux research\w*|"
              r"user research\w*|content designer|ux writer|design systems?|motion design\w*|brand design\w*|"
              r"graphic design\w*|illustrator|creative director|art director)\b",
    "marketing": r"marknadsförare|marknadskoordinator|marknadschef|kommunikatör|\b(?:marketing|marketer|seo|sem|ppc|paid (?:search|social|media)|performance marketing|growth marketing|"
                 r"growth manager|demand gen\w*|lifecycle|crm manager|email marketing|content (?:marketing|strateg\w*|writer|manager|lead|creator)|"
                 r"copywriter|social media|community manager|brand manager|brand marketing|product marketing|pmm|"
                 r"communications (?:manager|lead|director|specialist|officer)|corporate communications|public relations|"
                 r"media buyer|user acquisition|influencer|go-to-market marketing|"
                 r"field marketing|partner marketing|events? manager|digital marketing|aso|app store optimi[sz]ation)\b",
    "sales": r"säljare|säljchef|innesäljare|kundansvarig|\b(?:sales|vertrieb\w*|account executive|ae|sdr|bdr|sales development|business development|biz ?dev|"
             r"account manager|key account|account director|enterprise account|strategic account|"
             r"customer success|client success|partnerships?|partner manager|alliances|channel (?:manager|partner|sales)|"
             r"revenue operations|revops|sales operations|sales ops|sales enablement|gtm|go-to-market|"
             r"solutions? (?:engineer|consultant|architect)|pre-?sales|sales engineer|value engineer|"
             r"inside sales|field sales|territory (?:manager|sales)|regional sales|area sales|"
             r"deal desk|chief revenue officer|cro|head of sales|vp,? sales|sales director|sales manager|"
             r"relationship manager|commercial (?:manager|director|lead)|lead generation)\b",
    "finance": r"ekonom|redovisningsekonom|revisor|ekonomiassistent|lönespecialist|\b(?:accountant|accounting|accounts (?:payable|receivable)|finance|financial|fp&a|controller|comptroller|"
               r"treasury|treasurer|tax|audit\w*|bookkeep\w*|chartered accountant|\bca\b|cpa|cfa|cfo|payroll|"
               r"billing|revenue (?:accountant|operations)|credit analyst|investment analyst|equity research|"
               r"actuar\w*|underwrit\w*|risk analyst|financial analyst|corporate development|m&a|valuation|"
               r"procurement|purchasing|reconciliation|order to cash|procure to pay)\b",
    "robotics": r"automationsingenjör|automationstekniker|robottekniker|plc-programmerare|\b(?:robotics?|robots?|robotic \w+|humanoid|autonomy|autonomous (?:vehicles?|systems?|driving|navigation)|"
                r"self-driving|perception engineer|motion planning|path planning|controls? engineer|control systems|"
                r"mechatronics?|slam|sensor fusion|manipulation|teleoperation|ros\b|ros 2|ros2|"
                r"drones?|uav|uas|unmanned|flight (?:software|controls?)|avionics|"
                r"(?:industrial|factory|plc|robotic|manufacturing|warehouse) automation|plc|scada|"
                r"embedded (?:systems|hardware)|hardware engineer|electromechanical|actuator\w*|"
                r"lidar|computer vision engineer|simulation engineer|digital twin|ev powertrain|battery systems)\b",
    "hr": r"rekryterare|hr-specialist|hr-partner|hr-generalist|personalchef|\b(?:recruit\w*|talent acquisition|talent partner|sourcer|sourcing specialist|hr|h\.r\.|human resources|"
          r"people (?:partner|operations|ops|business partner|team|lead|manager|programs?)|hrbp|chief people|"
          r"head of people|compensation|benefits|total rewards|learning (?:and|&) development|l&d|"
          r"talent management|talent development|employee experience|employee relations|workforce planning|"
          r"hr generalist|hris|payroll)\b",
}
LOCAL_TITLES = {
    "dev": r"(?:software)?entwickler\w*|programmierer|ontwikkelaar|softwareontwikkelaar|développeur|developpeur|desarrollador|programista|sviluppatore|utvecklare|fullstack|full-stack",
    "cloud": r"systemadministrator|systeembeheerder|administrateur (?:système|systeme)|administrador de sistemas|administrator systemów|cloud-\w+|netzwerkadministrator|linux-administrator",
    "data": r"datenanalyst\w*|data-?analist|analyste de données|analista de datos|analityk danych|data-?engineer|dateningenieur",
    "security": r"it-sicherheit\w*|informationssicherheit\w*|cybersicherheit|cyber-?security|sécurité informatique|seguridad informática",
    "product": r"produktmanager\w*|productmanager|productowner|produktowner|chef de produit|product-?owner",
    "design": r"ux-?designer|ui-?designer|ux/ui|ui/ux|mediengestalter\w*|webdesigner",
    "finance": r"buchhalter\w*|finanzbuchhalter\w*|controller(?:in)?|steuerfachangestellte\w*|comptable|contable|księgow\w*|boekhouder",
    "hr": r"personalreferent\w*|recruiter(?:in)?|personalsachbearbeiter\w*|chargé de recrutement|reclutador|rekruter\w*",
    "marketing": r"marketingmanager\w*|online-?marketing\w*|seo-\w+|sea-\w+|social-media-\w+",
    "sales": r"vertrieb\w*|außendienst\w*|kundenberater\w*|commercial|comercial|handlowiec|accountmanager",
    "robotics": r"robotik\w*|automatisierungs\w*|sps-\w+|mechatroniker\w*|automatiseerder",
}

TITLE_RE = {g: re.compile(f"(?:{p})" + (f"|\\b(?:{LOCAL_TITLES[g]})" if g in LOCAL_TITLES else ""), re.I) for g, p in TITLE.items()}

# Titles that match a word above but are not that kind of job.
NOT = {
    "ai": r"\b(?:sales|account executive|recruit\w*|marketing|account manager|customer success|support|verkauf\w*|vertrieb\w*|"
          r"business development|product manager)\b",
    "dev": r"\b(?:sales|account executive|recruit\w*|marketing|support engineer|customer support|technical writer|"
           r"verkauf\w*|vertrieb\w*|kundenberat\w*|account manager|business development|"
           r"java(?:script)? trainer|teacher|tutor|electrical|mechanical|civil|hardware engineer|plc|scada|"
           r"solutions? engineer|pre-?sales)\b",
    "data": r"\b(?:sales|recruit\w*|account executive|data entry|data center technician|security analyst|"
            r"financial analyst|credit analyst|risk analyst|marketing analyst)\b",
    "cloud": r"\b(?:sales|account executive|recruit\w*|marketing|cloud kitchen|customer success|security|embedded|"
             r"solutions? engineer|pre-?sales)\b",
    "security": r"\b(?:security guard|security officer|social security|securities|loss prevention|recruit\w*|sales|"
                r"account executive|marketing)\b",
    "product": r"\b(?:sales|recruit\w*|product marketing|production)\b",
    "design": r"\b(?:sales|recruit\w*|interior|fashion|hair|landscape|chip design|asic|vlsi|circuit|pcb|"
              r"mechanical design|design engineer|designer babies)\b",
    "marketing": r"\b(?:recruit\w*|software engineer|data scientist|telemarketing|network marketing|mlm)\b",
    "sales": r"\b(?:recruit\w*|salesforce (?:developer|engineer|admin\w*|architect|consultant)|sales tax|"
             r"point of sale|marketing|software engineer|data scientist|aesthetic\w*|ae(?:rospace|ronautic\w*))\b",
    "robotics": r"\b(?:robotic process automation|rpa|marketing automation|test automation|qa automation|"
                r"automation (?:tester|test|qa)|sales automation|recruit\w*|sales|account executive|"
                r"process automation|workflow automation|it automation|automation (?:analyst|specialist|consultant))\b",
    "finance": r"\b(?:sales|recruit\w*|software engineer|engineering manager|data scientist|financial times|"
               r"tax(?:i|onomy)|product manager|designer)\b",
    "hr": r"\b(?:sales|software engineer|engineering|data scientist|hrv|hr? ?\d|chrome|marketing)\b",
}
NOT_RE = {g: re.compile(p, re.I) for g, p in NOT.items()}


def groups_for_title(title):
    """The groups an opening belongs to. Most titles have one; some have two (an ML platform engineer)."""
    t = (title or "").strip()
    out = []
    for g in GROUP_IDS:
        if TITLE_RE[g].search(t) and not NOT_RE[g].search(t):
            out.append(g)
    # A data scientist doing ML work stays in data and AI; a security cloud role stays in security only.
    if "security" in out and "cloud" in out:
        out.remove("cloud")
    if "ai" in out and "dev" in out and not re.search(r"\b(software|full[- ]?stack|back[- ]?end|front[- ]?end)\b", t, re.I):
        out.remove("dev")
    if "product" in out and "design" in out and re.search(r"\bdesign", t, re.I):
        out.remove("product")
    # A sales role at an AI or robotics company is sales work.
    if "sales" in out:
        out = [g for g in out if g in ("sales", "marketing")]
    return out[:2]

# ---------------------------------------------------------------- seniority

ENTRY_RE = re.compile(r"\b(?:intern|internship|stagiaire|stage|praktikum|praktikant\w*|graduate|new grad|grad(?:uate)? (?:program|scheme)|junior|jr\.?|"
                      r"entry[- ]level|trainee|apprentice\w*|fresher|early career|associate (?:software|engineer|analyst|developer)|"
                      r"campus|university|student|working student|werkstudent|placement|co-?op)\b", re.I)
SENIOR_RE = re.compile(r"\b(?:senior|sr\.?|staff|principal|lead|head|director|vp|vice president|chief|architect|"
                       r"distinguished|fellow)\b", re.I)


# A title that names the middle itself.
MID_RE = re.compile(r"\b(?:mid|mid[- ]level|intermediate|ii|iii|2|3|manager)\b", re.I)


def level_of(title):
    t = title or ""
    if ENTRY_RE.search(t):
        return "entry"
    if SENIOR_RE.search(t):
        return "senior"
    return "mid"


INTERN_RE = re.compile(r"\b(?:intern|internship|stagiaire|praktikum|praktikant\w*|werkstudent|working student|placement|co-?op)\b", re.I)
CONTRACT_RE = re.compile(r"\b(?:contract|contractor|freelance|temporary|temp|fixed[- ]term|befristet\w*|interim)\b", re.I)


def type_of(title, raw_type=""):
    blob = f"{title} {raw_type}"
    if INTERN_RE.search(blob):
        return "intern"
    if CONTRACT_RE.search(blob):
        return "contract"
    return ""

# ---------------------------------------------------------------- places

IN_RE = re.compile(r"\b(?:india|bengaluru|bangalore|hyderabad|mumbai|pune|chennai|gurgaon|gurugram|noida|delhi|"
                   r"new delhi|ncr|kolkata|ahmedabad|jaipur|kochi|cochin|trivandrum|thiruvananthapuram|coimbatore|"
                   r"indore|chandigarh|mohali|nagpur|bhubaneswar|lucknow|vadodara|surat|mysore|mysuru|goa|"
                   r"visakhapatnam|vizag|mangalore|navi mumbai|thane)\b", re.I)
US_STATES = ("alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|"
             "illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|"
             "mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|"
             "north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|"
             "south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming")
US_ABBR = ("AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|"
           "OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC")
US_RE = re.compile(r"\b(?:united states|usa|u\.s\.a?\.?|us|america|americas|north america|" + US_STATES +
                   r"|san francisco|sf bay area|bay area|silicon valley|new york city|nyc|seattle|austin|boston|chicago|"
                   r"los angeles|denver|atlanta|miami|dallas|houston|san jose|san diego|palo alto|mountain view|"
                   r"menlo park|sunnyvale|redwood city|santa clara|brooklyn|pittsburgh|philadelphia|portland|"
                   r"salt lake city|raleigh|phoenix|minneapolis|detroit|nashville|columbus|washington,? d\.?c\.?)\b", re.I)
US_ABBR_RE = re.compile(r"(?:,\s*|\s-\s|\()(?:" + US_ABBR + r")\b(?!\s*\d)")
UK_RE = re.compile(r"\b(?:united kingdom|uk|u\.k\.|great britain|britain|england|scotland|wales|northern ireland|"
                   r"london|manchester|birmingham|edinburgh|glasgow|bristol|leeds|cambridge|oxford|belfast|"
                   r"cardiff|liverpool|newcastle|nottingham|sheffield|reading|brighton|milton keynes)\b", re.I)
EU_RE = re.compile(r"\b(?:europe|european union|eu|emea|eea|germany|deutschland|berlin|munich|münchen|hamburg|frankfurt|"
                   r"cologne|köln|stuttgart|düsseldorf|france|paris|lyon|toulouse|netherlands|amsterdam|rotterdam|"
                   r"utrecht|eindhoven|the hague|ireland|dublin|cork|spain|madrid|barcelona|valencia|portugal|lisbon|"
                   r"porto|italy|milan|rome|turin|poland|warsaw|krakow|kraków|wroclaw|wrocław|gdansk|sweden|stockholm|"
                   r"gothenburg|malmö|denmark|copenhagen|finland|helsinki|norway|oslo|belgium|brussels|antwerp|"
                   r"austria|vienna|wien|switzerland|zurich|zürich|geneva|basel|czech|czechia|prague|brno|"
                   r"romania|bucharest|cluj|hungary|budapest|greece|athens|estonia|tallinn|latvia|riga|lithuania|"
                   r"vilnius|bulgaria|sofia|croatia|zagreb|serbia|belgrade|slovakia|bratislava|slovenia|ljubljana|"
                   r"luxembourg|cyprus|malta|ukraine|kyiv)\b", re.I)
# European countries people can pick one by one. Code -> words that name it (country, big cities).
EU_COUNTRIES = {
    "de": r"germany|deutschland|berlin|munich|münchen|hamburg|frankfurt|cologne|köln|stuttgart|düsseldorf|dusseldorf|leipzig|dresden|nuremberg|nürnberg|karlsruhe|bonn|hannover",
    "fr": r"france|paris|lyon|toulouse|marseille|nantes|bordeaux|lille|nice|sophia antipolis|grenoble",
    "nl": r"netherlands|the netherlands|holland|amsterdam|rotterdam|utrecht|eindhoven|the hague|den haag|delft|leiden",
    "ie": r"ireland|dublin|cork|galway|limerick",
    "es": r"spain|españa|madrid|barcelona|valencia|seville|sevilla|malaga|málaga|bilbao",
    "it": r"italy|italia|milan|milano|rome|roma|turin|torino|bologna|florence",
    "pl": r"poland|polska|warsaw|warszawa|krakow|kraków|wroclaw|wrocław|gdansk|gdańsk|poznan|poznań|lodz|łódź|katowice",
    "pt": r"portugal|lisbon|lisboa|porto|braga",
    "se": r"sweden|stockholm|gothenburg|göteborg|malmö|malmo|uppsala",
    "dk": r"denmark|copenhagen|aarhus",
    "fi": r"finland|helsinki|espoo|tampere|oulu",
    "no": r"norway|oslo|bergen|trondheim",
    "be": r"belgium|brussels|bruxelles|antwerp|ghent|leuven",
    "at": r"austria|vienna|wien|graz|linz",
    "ch": r"switzerland|zurich|zürich|geneva|genève|basel|lausanne|bern|zug",
    "cz": r"czech republic|czechia|prague|praha|brno",
    "ro": r"romania|bucharest|cluj|iasi|iași|timisoara",
    "hu": r"hungary|budapest",
    "gr": r"greece|athens|thessaloniki",
    "ee": r"estonia|tallinn",
    "lt": r"lithuania|vilnius",
    "lv": r"latvia|riga",
    "bg": r"bulgaria|sofia",
    "hr": r"croatia|zagreb",
    "rs": r"serbia|belgrade",
    "sk": r"slovakia|bratislava",
    "si": r"slovenia|ljubljana",
    "lu": r"luxembourg",
    "cy": r"cyprus|limassol|nicosia",
    "mt": r"malta",
    "ua": r"ukraine|kyiv|kiev|lviv",
}
EU_NAMES = {"ee": "Estonia", "lt": "Lithuania", "lv": "Latvia", "bg": "Bulgaria", "hr": "Croatia", "rs": "Serbia",
            "sk": "Slovakia", "si": "Slovenia", "lu": "Luxembourg", "cy": "Cyprus", "mt": "Malta", "ua": "Ukraine"}
EU_COUNTRY_RE = {c: re.compile(r"\b(?:" + p + r")\b", re.I) for c, p in EU_COUNTRIES.items()}
EU_CODE_RE = re.compile(r"(?:,\s*|\(|\s-\s)(DE|FR|NL|IE|ES|IT|PL|PT|SE|DK|FI|NO|BE|AT|CH|CZ|RO)\b(?!\s*\d)")


def countries_of(location):
    """European country codes named in a location. Empty when it names only "Europe" or "EMEA"."""
    loc = location or ""
    out = {c for c, r in EU_COUNTRY_RE.items() if r.search(loc)}
    for m in EU_CODE_RE.finditer(loc):
        out.add(m.group(1).lower())
    return sorted(out)


REMOTE_RE = re.compile(r"\b(?:remote|anywhere|worldwide|work from home|wfh|distributed|global|fully remote|telecommute)\b", re.I)
ANYWHERE_RE = re.compile(r"^\s*(?:remote|anywhere|worldwide|global|remote[ ,-]*(?:anywhere|worldwide|global))\s*$|"
                         r"\b(?:anywhere in the world|work from anywhere|worldwide|anywhere)\b", re.I)
APAC_RE = re.compile(r"\b(?:apac|asia|asia[- ]pacific|south asia)\b", re.I)
OTHER_ASIA_RE = re.compile(r"\b(?:singapore|australia|sydney|melbourne|japan|tokyo|hong kong|korea|seoul|philippines|manila|"
                           r"indonesia|jakarta|malaysia|kuala lumpur|vietnam|thailand|bangkok|china|shanghai|beijing|"
                           r"taiwan|taipei|new zealand|auckland|dubai|uae)\b", re.I)


def place_of(location, remote_hint=False, strict=False):
    """Returns (regions, remote, anywhere) for a location text. regions is a sorted list of
    "in", "us", "uk", "eu". anywhere is True when a remote opening names no country limit.
    strict: for text that is not a location (a job title). Skips state codes like "MA" and
    broad areas like "APAC", which name a place there far less often."""
    loc = (location or "").strip()
    regions = set()
    if IN_RE.search(loc):
        regions.add("in")
    if UK_RE.search(loc):
        regions.add("uk")
    if EU_RE.search(loc):
        regions.add("eu")
        if re.search(r"\b(?:emea|europe)\b", loc, re.I) and not re.search(r"\b(?:eu|european union)\b", loc, re.I):
            regions.add("uk")
    # "Chennai, TN, India" is Tamil Nadu, not Tennessee.
    us_text = re.sub(r"\b(?:new south wales|washington state university)\b", "",
                     "; ".join(x for x in re.split(r"[;|/]| or | and ", loc) if not IN_RE.search(x)), flags=re.I)
    if US_RE.search(us_text) or (not strict and US_ABBR_RE.search(us_text)):
        # "Georgia" alone could be the country, "America" could be Latin America; keep it simple.
        if not re.search(r"\b(?:latin america|south america|latam)\b", loc, re.I) or re.search(r"\b(?:united states|usa|us)\b", loc, re.I):
            regions.add("us")
    if not strict and (APAC_RE.search(loc) or re.search(r"\bsouth asia\b", loc, re.I)) and not OTHER_ASIA_RE.search(loc):
        regions.add("in")
    remote = bool(remote_hint or REMOTE_RE.search(loc))
    anywhere = remote and not regions and (not loc or bool(ANYWHERE_RE.search(loc)) or loc.lower() in ("remote", "remote job"))
    return sorted(regions), remote, anywhere

# ---------------------------------------------------------------- feed posts

# Words that tie a post to a group. A post from a source that covers several groups lands only in
# the groups whose words it uses.
TOPIC = {
    "ai": r"\b(?:ai|a\.i\.|artificial intelligence|machine learning|ml|deep learning|llms?|large language models?|"
          r"genai|generative ai|gpt\w*|chatgpt|openai|anthropic|claude|gemini|copilot|mistral|llama|deepseek|"
          r"hugging ?face|transformers?|neural|agents?|agentic|rag|fine-?tun\w*|prompt\w*|diffusion|inference|"
          r"embeddings?|nlp|computer vision|mlops|pytorch|tensorflow|nvidia)\b",
    "dev": r"\b(?:software|developers?|programming|programmers?|coding|code|engineers?|engineering|javascript|typescript|"
           r"python|java|kotlin|swift|rust|golang|go \d|c\+\+|c#|\.net|react|node\.?js|next\.?js|vue|angular|"
           r"android|ios|flutter|web dev\w*|frontend|front-end|backend|back-end|full-?stack|api|apis|sdk|"
           r"github|git|open source|framework|compiler|ide|vs code|devtools|database|sql|microservices|"
           r"system design|architecture|testing|debug\w*|refactor\w*|leetcode|tech interviews?)\b",
    "data": r"\b(?:data|datasets?|analytics|analyst|data scien\w*|data engineer\w*|sql|python|pandas|polars|spark|"
            r"databricks|snowflake|dbt|bigquery|redshift|warehouse|lakehouse|etl|elt|power bi|tableau|looker|"
            r"excel|dashboards?|visuali[sz]\w*|statistics|statistical|regression|forecast\w*|a/b test\w*|"
            r"business intelligence|bi|kaggle|jupyter|notebooks?|duckdb)\b",
    "cloud": r"\b(?:cloud|aws|amazon web services|azure|gcp|google cloud|kubernetes|k8s|docker|containers?|devops|"
             r"sre|site reliability|terraform|ansible|helm|ci/cd|ci-cd|pipelines?|serverless|lambda|"
             r"infrastructure|platform engineering|observability|monitoring|prometheus|grafana|linux|"
             r"outages?|incidents?|finops|cloudflare|edge|load balanc\w*|networking|vms?|virtual machines?)\b",
    "security": r"\b(?:security|cyber\w*|hack\w*|breach\w*|ransomware|malware|phishing|vulnerabilit\w*|cve-\d+|"
                r"exploit\w*|zero-?day|patch\w*|threat\w*|attackers?|apt\d*|botnet|ddos|infosec|soc|siem|edr|xdr|"
                r"pentest\w*|penetration|encryption|passwords?|authentication|mfa|zero trust|firewall|"
                r"data leak\w*|spyware|backdoor|cisa|nist|compliance|iso 27001|soc 2|appsec)\b",
    "product": r"\b(?:product managers?|product management|pms?|product leaders?|product strategy|roadmaps?|"
               r"product-led|plg|discovery|user research|customer interviews?|okrs?|prioriti[sz]\w*|"
               r"product teams?|product market fit|pmf|launch\w*|feature\w*|retention|activation|onboarding|"
               r"experiment\w*|a/b test\w*|growth|metrics|north star|jobs to be done|jtbd|stakeholders?|"
               r"product ops|product designers?|product sense)\b",
    "design": r"\b(?:design\w*|ux|ui|user experience|user interface|figma|sketch|adobe|photoshop|illustrator|"
              r"framer|webflow|canva|prototyp\w*|wireframe\w*|typography|fonts?|colou?rs?|accessibility|a11y|"
              r"usability|interaction|motion|animation|icons?|design systems?|css|layout|branding|logos?|"
              r"visual|creative|ux research|user research|personas?)\b",
    "marketing": r"\b(?:marketing|marketers?|seo|search engine|google search|ai overviews?|ai mode|serps?|rankings?|"
                 r"keywords?|backlinks?|content marketing|social media|instagram|tiktok|youtube|linkedin|facebook|"
                 r"meta ads|google ads|ppc|paid (?:search|social)|ads?|advertis\w*|campaigns?|brands?|branding|"
                 r"influencers?|creators?|email marketing|newsletters?|crm|hubspot|analytics|ga4|conversion\w*|"
                 r"cro|growth|engagement|audiences?|agency|agencies|media buying|programmatic|aeo|geo|"
                 r"answer engines?|algorithm update|core update|traffic)\b",
    "sales": r"\b(?:sales|sellers?|selling|salespeople|sdrs?|bdrs?|account executives?|quota|pipeline|"
             r"prospect\w*|outbound|inbound leads?|cold (?:email|call\w*|outreach)|lead gen\w*|leads?|deals?|"
             r"closing|negotiat\w*|crm|salesforce|hubspot|apollo|gong|outreach\.io|linkedin sales navigator|"
             r"revenue|revops|go-to-market|gtm|b2b|saas|arr|churn|customer success|account management|"
             r"partnerships?|channel|enablement|forecast\w*|discovery calls?|demos?|objections?|buyers?)\b",
    "finance": r"\b(?:finance|financial|accounting|accountants?|audit\w*|tax\w*|gst|income tax|tds|itr|vat|irs|hmrc|"
               r"cfo|controllers?|fp&a|budget\w*|forecast\w*|treasury|payroll|invoic\w*|bookkeeping|ledger|"
               r"ifrs|gaap|ind as|icai|ca exams?|cpa|cfa|acca|cma|chartered|revenue recognition|cash flow|"
               r"balance sheet|earnings|valuations?|m&a|fintech|payments?|banking|banks?|rbi|sebi|sec|"
               r"compliance|excel|erp|sap|oracle|netsuite|quickbooks|xero|tally|zoho books|close process|"
               r"accounts payable|accounts receivable|credit|risk|investment\w*|interest rates?)\b",
    "hr": r"\b(?:hr|human resources|people teams?|recruit\w*|hiring|hires?|talent|employees?|employers?|workforce|"
          r"workplace|employment|layoffs?|job cuts|redundanc\w*|attrition|retention|onboarding|compensation|"
          r"salar\w*|pay|wages?|benefits|payroll|performance reviews?|appraisals?|engagement|culture|"
          r"remote work|hybrid work|return to office|rto|four-day week|labou?r|unions?|dei|diversity|"
          r"learning and development|l&d|upskill\w*|reskill\w*|leadership|managers?|chro|hris|ats|"
          r"interviews?|candidates?|job seekers?|gig workers?|labour codes?|epfo|pf|gratuity)\b",
}
TOPIC["robotics"] = (r"\b(?:robot\w*|humanoids?|autonomous|autonomy|self-driving|robotaxis?|waymo|tesla optimus|optimus|"
                     r"figure ai|boston dynamics|unitree|agility robotics|drones?|uavs?|ros 2?|ros2|lidar|actuators?|"
                     r"manipulat\w*|grippers?|embodied ai|physical ai|vla|vision-language-action|isaac|mujoco|"
                     r"simulation|sim-to-real|warehouse automation|industrial automation|cobots?|plc|factory|"
                     r"mechatronics|motion planning|perception|slam|evs?|electric vehicles?|battery|batteries)\b")
TOPIC_RE = {g: re.compile(p, re.I) for g, p in TOPIC.items()}

# Posts that are about careers and the job market in general. Sources marked "career" keep only these,
# and every group gets them when the post also uses that group's words.
CAREER_RE = re.compile(r"\b(?:jobs?|hiring|hires?|layoffs?|laid off|lays? off|laying off|cuts? (?:\d[\d,]* )?(?:jobs|staff|workers|employees|roles)|"
                       r"job cuts|workforce reduction|hiring freeze|to hire|fired|redundanc\w*|recruit\w*|"
                       r"careers?|salar\w*|pay ?(?:hike|rise|raise|cut)s?|appraisals?|freshers?|graduates?|"
                       r"campus placements?|placements?|internships?|interviews?|resumes?|cvs?|job market|"
                       r"unemployment|employment|workforce|skills? gap|upskill\w*|reskill\w*|offer letters?|"
                       r"work from home|remote work|return to office|rto|h-?1b|visas?|green card|job seekers?|"
                       r"headcount|attrition|notice period|onboarding delays?)\b", re.I)


def topics_for(text, allowed):
    """Groups out of [allowed] whose words appear in text."""
    return [g for g in allowed if TOPIC_RE[g].search(text)]


# Job-market news in other languages: hiring, layoffs, pay, skills shortages, work permits.
LOCAL_CAREER = {
    "de": r"\b(?:job\w*|stellen\w*|arbeitsmarkt\w*|arbeitslos\w*|entlass\w*|stellenabbau|kündig\w*|einstell\w*|fachkräfte\w*|"
          r"gehalt\w*|gehälter|löhne|lohn\w*|tarif\w*|personal\w*|recruiting|bewerb\w*|karriere\w*|beschäftig\w*|"
          r"homeoffice|ki|künstliche intelligenz|weiterbildung|ausbildung|visum|blaue karte|kurzarbeit)",
    "sv": r"\b(?:jobb\w*|anställ\w*|varsel\w*|varslar|uppsäg\w*|rekryt\w*|arbetsmarknad\w*|arbetslös\w*|lön\w*|kompetens\w*|"
          r"arbetstillstånd|personal\w*|tjänst\w*|ai|distansarbete)",
    "it": r"\b(?:lavor\w*|occupazion\w*|assunzion\w*|licenziament\w*|disoccupazion\w*|stipend\w*|salari\w*|"
          r"competenz\w*|carriera|smart working|ia|intelligenza artificiale|personale|contratt\w*)",
    "fr": r"\b(?:emploi\w*|embauche\w*|recrut\w*|licenci\w*|chômage|salaire\w*|salarié\w*|télétravail|plan social|"
          r"compétences|carrière|ia|intelligence artificielle|métier\w*)",
    "es": r"\b(?:empleo\w*|contrat\w*|despid\w*|ere|paro|salario\w*|sueldo\w*|teletrabajo|plantilla\w*|"
          r"trabajador\w*|ia|inteligencia artificial|talento)",
    "nl": r"\b(?:baan|banen|vacature\w*|ontslag\w*|werkloos\w*|salaris\w*|loon\w*|cao|personeel\w*|arbeidsmarkt\w*|"
          r"thuiswerk\w*|ai|kenniswerker\w*|reorganisatie)",
    "pl": r"(?:prac\w*|zatrudni\w*|zwolni\w*|rekrut\w*|wynagrodz\w*|pensj\w*|bezroboci\w*|etat\w*|zdalna|\bai\b|sztuczn\w* inteligencj\w*)",
    "pt": r"\b(?:emprego\w*|contrat\w*|despedi\w*|desemprego|salári\w*|trabalh\w*|teletrabalho|recrut\w*|ia|inteligência artificial)",
}
LOCAL_CAREER_RE = {k: re.compile(v, re.I) for k, v in LOCAL_CAREER.items()}
