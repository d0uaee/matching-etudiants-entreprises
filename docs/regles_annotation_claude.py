import csv, re, sys, collections
R = lambda s: re.compile(s, re.I)
HEAVY = R(r"\b(principal|principle|director|vp|vice president|head of|chief|distinguished|fellow|architect|managing|superintendent)\b|\bstaff\b(?! accountant)")
SENIOR = R(r"(\bsr\b\.?|\bsenior\b|\blead\b|\biii\b|\biv\b|\bv\b|level (iii|iv|v)\b|10\+|15 years|6\+ years)")
MANAGER = R(r"\bmanager\b")
JUNIOR = R(r"(\bjunior\b|\bjr\b\.?|entry|intern(ship)?\b|trainee|apprentice|\bi\b$|\bi\b\)|level i\b|\b1\b)")
INTERN = R(r"intern(ship)?\b|\balternance\b|\bstage\b|stagiaire")

# pid: (core, related, skills, bad, cap1, entry_only)
P = {}
def add(pid, core, related, skills, bad="", cap1="", entry=False):
    P[pid] = (R(core), R(related) if related else None, [s.lower() for s in skills], R(bad) if bad else None, R(cap1) if cap1 else None, entry)

add("P01", r"web developer|python developer|full ?-?stack|front ?-?end|react|django|flask|wordpress", r"developer|software engineer|programmer",
    ["python (computer programming)","django","flask","javascript","react","html","css","sql","git","docker","rest api","postgresql"], cap1=r"\bnet\b|embedded|ecm|biometric")
add("P02", r"full ?-?stack|front ?-?end|react|node|typescript|javascript", r"developer|software engineer|programmer",
    ["node.js","react","typescript","mongodb","amazon web services","ci/cd","javascript","rest api","next.js","express"], cap1=r"mobile|data scientist")
add("P03", r"java (developer|full|software|engineer|oop|consultant|and)|full stack java|spring", r"developer|software engineer|engineer",
    ["java (computer programming)","spring boot","sql","apache maven","jenkins (tools for software configuration management)","git","junit","oracle","microservices"])
add("P04", r"devops|dev ops|site reliability|\bsre\b|platform engineer|cloud (infrastructure|engineer)|infrastructure engineer|container", r"cloud|systems engineer|linux|engineer",
    ["linux","docker","kubernetes","terraform","ansible","amazon web services","python (computer programming)","prometheus","jenkins (tools for software configuration management)","ci/cd","devops","puppet (tools for software configuration management)"],
    cap1=r"business analyst|dba|dotnet|\.net")
add("P05", r"android|\bios\b|mobile (app|application|developer|software|sdk|engineer)|\bswift\b", r"software engineer|developer",
    ["android (mobile operating systems)","kotlin","java (computer programming)","rest api","ios","swift (computer programming)","firebase"], cap1=r"in test|distinguished|architect")
add("P06", r"system(s)? administrator|administrateur syst|network (administrator|engineer)|linux admin(istrator)?\b|sysadmin|information technology (administrator|specialist)|infrastructure engineer|\bit (administrator|manager)", r"systems engineer|information technology|network|field service|infrastructure|messaging|support engineer|administrator",
    ["linux","windows server","active directory","vmware","cisco","powershell","microsoft azure","hyper-v","ldap","operating systems"], bad=r"software developer|splunk")
add("P07", r"cyber|security (analyst|engineer|operations|consultant)|soc analyst|information security|devsecops|soar", r"security|cloud (engineer|ops)|devops|network|\bsre\b",
    ["cyber security","penetration testing","siem","incident response","vulnerability","security threats","kali linux","nessus","computer forensics","risk management","python (computer programming)","linux"],
    cap1=r"embedded|clearance|business analyst|test engineer|automation", bad=r"clinical|firmware|sales engineer|account engineer")
add("P08", r"\bqa\b|quality assurance|test(er|ing)? engineer|engineer in test|sdet|test automation|automation (qa|engineer|architect)|quality analyst|test engineer|\bqa", r"automation|quality|\btest",
    ["selenium","java (computer programming)","postman","agile","cypress","jira","sql","jenkins (tools for software configuration management)","api testing","agile development"],
    cap1=r"clearance|architect|principal|business systems|\.net content")
add("P09", r"embedded|firmware|c\+\+ developer|\bbmc\b|c\+\+", r"software engineer|developer|validation|verification",
    ["c++","embedded systems","linux","git","python (computer programming)","c","microprocessors","electrical engineering","firmware","matlab","rtos"], cap1=r"manager|\bintern\b|network|data analyst|product manager|cybersecurity research", bad=r"network engineer|data analyst|product manager")
add("P10", r"cloud|azure|aws|terraform|infrastructure architect|devops architect|devops engineer|\bsre\b|site reliability", r"devops|systems? engineer|architect|systems? administrator|platform|security engineer|firewall",
    ["microsoft azure","amazon web services","powershell","terraform","devops","google cloud","ansible","bash","cloud technologies","git"], cap1=r"firewall|security engineer|service delivery|microsoft specialist|dba")
add("P11", r"php|wordpress|drupal|laravel|web developer|lamp|full ?-?stack|front ?-?end|\bfront web|open source", r"developer|software engineer|programmer|programmer",
    ["php","laravel","mysql","javascript","wordpress","html","git","linux","css","drupal"], cap1=r"\.net|data engineer")
add("P12", r"help ?desk|service desk|desktop support|it support|technical support|pc technician|support technician|information technology (support|help)|pc/field|mobile device technician|it help", r"technician|support|systems? administrator|cloud administrator|network specialist|service",
    ["microsoft 365","troubleshoot","customer service","windows","ticketing","help desk"], bad=r"controls engineer|developer|systems engineer", cap1=r"field")
add("P13", r"data analyst|business intelligence (analyst|developer)|\bbi (analyst|developer)|analytics|reporting analyst|tableau|power ?bi|business analyst|data_analyst", r"analyst|data scientist|business intelligence|data engineer|analytic",
    ["sql","microsoft excel","power bi","tableau software","python (computer programming)","pandas","statistics","business intelligence"], cap1=r"scientist|engineer|systems analyst|program manager|contact center|vp\b|vice", bad=r"vp |vice president")
add("P14", r"data scientist|machine learning|\bml\b|applied scientist", r"ai engineer|artificial intelligence|data analyst|analytics|ai /|generative|genai|developer",
    ["python (computer programming)","scikit-learn","machine learning","sql","statistics","jupyter notebook","nlp","deep learning","pandas","tensorflow","pytorch"])
add("P15", r"machine learning|\bml\b|ai engineer|artificial intelligence|computer vision|generative ai|gen ?ai|ai ?/ ?machine|deep learning|ai - machine|ai engineer", r"data scientist|software engineer|architect|developer",
    ["pytorch","tensorflow","docker","computer vision","python (computer programming)","machine learning","deep learning","amazon web services","mlops"], cap1=r"flight|intern\b|specialist$")
add("P16", r"data engineer|big data|\betl\b|spark|data engineering|bigquery|data solutions engineer", r"cloud engineer|data scientist|data analyst|full stack|software engineer|analytics engineer",
    ["apache spark","apache airflow","sql","python (computer programming)","apache kafka","google bigquery","data warehouse","hadoop","scala","data extraction, transformation and loading tools"], cap1=r"scientist|analyst|full stack|machine learning|cloud engineer")
add("P17", r"business intelligence|\bbi\b|power ?bi", r"data analyst|data engineer|reporting|analytics|developer|tableau|customer engineer",
    ["power bi","dax","sql server","data warehouse","ssis","sql","tableau software","business intelligence"], cap1=r"customer engineer|data engineer \(d365|^developer$")
add("P18", r"business (system(s)? )?analyst|product owner|system analyst|product analyst|business analysts", r"data analyst|project manager|analyst|quality analyst|insight|solutions? engineer",
    ["sql","jira","agile","business analysis","user stories","process mapping","project management"], cap1=r"data analyst|data and insight|project manager|quality analyst|solutions engineer|systems? analyst", bad=r"sre|senior developer|developer iii|software engineer|database developer|data scientist|senior architect|senior product software")
add("P19", r"machine learning|\bml\b|\bai\b|artificial intelligence|data scien|deep learning|gen ?ai|generative|\bllm|research scientist|applied scientist|\bmle\b", r"data analyst|software engineer|architect",
    ["deep learning","python (computer programming)","pytorch","nlp","machine learning","transformers"], entry=True, cap1=r"security|investment|vice president")
add("P20", r"statistic|biostat|epidemiolog|actuar|quantitative|survey|modeler|model development|research data analyst|applied researcher", r"data (analyst|scientist)|analyst|research|model risk|machine learning",
    ["statistics","r","sas","regression","statistical analysis"], bad=r"circuit|ammonia|vice president, model|threat hunter|sales|digital strategy|circuits", cap1=r"data scientist|machine learning|business intelligence|\bintern\b|information technology data|standard analyst|data analyst$|data science manager|^analyst|applied researcher|actuar")
add("P21", r"analytics engineer|data engineer|snowflake|looker|\bdbt\b|databricks|data (platform|as a service)", r"data analyst|\bbi\b|business intelligence|information architect|business systems engineer",
    ["dbt","snowflake","sql","looker","data modelling","databricks","python (computer programming)","apache airflow","data warehouse"], cap1=r"data analyst|business intelligence|business systems|information architect", bad=r"reliability|privacy")
add("P22", r"computer vision|perception|image processing|\bvision", r"machine learning|applied scientist|\bai\b|data scientist|embedded software|software engineer|autonomous|c\+\+ developer",
    ["opencv","python (computer programming)","c++","deep learning","computer vision","machine learning","pytorch","tensorflow","image processing"], cap1=r"qa|embedded|manager|flight|\bintern\b|nonproliferation|general intelligence")
add("P23", r"accountant|accounting", r"accounts (receivable|payable)|financial analyst|bookkeep|controller|finance|product accounting",
    ["general ledger","month-end close","bank reconciliation","ifrs","microsoft excel","sap","accounts payable","accounts receivable","accounting"], bad=r"engineer|production planner|persec|data management|complaints", cap1=r"financial analyst|accounts receivable analyst|project support|analyst$")
add("P24", r"financial (analyst|business intelligence|systems)|fp&a|financial planning|finance analyst|analytical finance|business analyst - fp", r"business intelligence|data analyst|\banalyst|project control|pricing|accounting|controller|portfolio",
    ["microsoft excel","power bi","budgeting","forecasting","financial analysis","financial modelling","variance analysis"], cap1=r"data analyst|business intelligence|it |project control|portfolio|pricing|audit", bad=r"supply chain|pmo|information technology auditor|it planning")
add("P25", r"\bcontroller\b|contrôleur|cost control|management accountant", r"accounting manager|financial analyst|sap (fico|bpc|consultant|project|mm)|finance|product accounting|accountant|\bsap\b|fico",
    ["sap","microsoft excel","budgeting","reporting","financial reporting","variance analysis"], bad=r"engineer|persec|packaging|complaints|trade controls|production planner|inventory|data management|co-gérant|regulations|data entry|trainer", cap1=r"sap (mm|pp|bpc|data|project)|sap bpc|financial analyst|administrator|product accounting")
add("P26", r"human resources|\bhr\b", r"payroll|benefits|recruit|talent", ["recruitment","payroll","hris","labour law","onboarding","employee relations"],
    bad=r"resource room|teacher|construction", cap1=r"payroll|systems and data|director|interim")
add("P27", r"project manager|program manager|scrum master|project management|technical project|pmo", r"project (administrator|engineer|coordinator|lead)|product owner|delivery manager|operations",
    ["project management","agile","jira","microsoft project","risk management","stakeholder management","scrum"], cap1=r"administrator|engineer|director|sap erp|program manager")
add("P28", r"auditor|\baudit", r"risk|compliance|credit|accounting|controls|sox", ["risk management","compliance","sox","audit","microsoft excel"],
    cap1=r"manager|credit|\bintern\b|director|pmo", bad=r"3pmo|real estate|logistics management|principal engineer|accounts receivable manager|executive analyst|field inventory|client service")
add("P29", r"administrative assistant|assistant administratif|office assistant|admin(istrative)? support|operations assistant|accounting (assistant|clerk)|bookkeeper|data entry|executive administrative", r"accounting|accountant|coordinator|receptionist|inventory specialist|processor|assistant|administrator",
    ["microsoft office","microsoft word","microsoft excel","invoicing","bookkeeping","filing"], cap1=r"executive|bookkeeper|clerk|accountant|accounting assistant|tax|property|controller|administrator|specialist|coordinator|processor|inventory", bad=r"landscape|sales account|account executive|property manager|liquidity|loan officer|audit|risk and controls|netsuite|office 365 engineer|collaboration|microsoft 365 admin|sponsorship|market & logistics|cash application|assistant manager")
add("P30", r"procurement|sourcing|purchasing|\bbuyer\b|supplier|subcontracts", r"supply chain|material|contract|category manager|catalog", ["supplier management","negotiation","erp","cost reduction","contract management","sourcing","procurement"],
    cap1=r"manager|director|catalog|contract specialist|material management|business matching|program manager|architect", bad=r"network engineer|quality engineer")
add("P31", r"mechanical (design )?(engineer|designer)|design engineer|computer aided design|mechanical engineering|catia|solidworks|thermal & mechanical|cad engineer", r"structural|structures engineer|manufacturing engineer|product design|ic packaging|packaging engineer|systems engineer",
    ["solidworks","catia","ansys","technical drawings","gd&t","finite element","autocad","cad","3d modelling"], cap1=r"intern|structural|structures|manufacturing|packaging|systems engineer|director|signal|application", bad=r"signal integrity")
add("P32", r"lean|continuous improvement|industrial engineer|manufacturing (process )?engineer|process engineer|methods engineer|six sigma|operations engineer", r"production|manufacturing|operations|quality|engineering (and|&) maintenance|engineering manager",
    ["lean manufacturing","six sigma","gpao","5s","continuous improvement","production planning","kaizen"], cap1=r"supervisor|superintendent|manager|purchasing|controls|director|technology", bad=r"purchasing manager|electrical controls")
add("P33", r"maintenance|reliability|industrial automation technician|plant engineer|powerplant|power plant engineer", r"manufacturing engineer|electrical engineer|equipment|asset integrity|automation|technician|production|engineer",
    ["preventive maintenance","plc","root cause analysis","cmms","gmao","troubleshoot","mechanical engineering","electrical engineering"], cap1=r"technician|apprentice|mechanic|supervisor|manager|oil|pharma|specialist|food|dairy|data center|cloud|change control|deviation|project|quality|aircraft",
    bad=r"oil&gas|problem manager|deviation|change control|data center|food|dairy|quality engineer|aircraft|pharmaceutical|electrical quality")
add("P34", r"quality (system |assurance |control )?engineer|metrology|quality control|process control engineer|supplier quality|qa validation|quality engineering", r"process engineer|manufacturing|validation|quality|test",
    ["iso 9001","statistical process control","fmea","internal audits","corrective actions","metrology","quality control"], cap1=r"laboratory|analytical|process engineer|manufacturing|test technology|field service|senior engineer|mask|deposition|diamond", bad=r"press operator|account manager|field service")
add("P35", r"supply chain (planner|planning|coordinator|analyst)|logistics coordinator|materials planning|demand planning|inventory control|production planner|\bplanner\b", r"logistics|supply chain|sap (logistics|mm|pp)|operations analyst|inventory|warehouse|materials",
    ["mrp","inventory management","demand planning","sap","warehouse","supplier management","supply chain"], cap1=r"manager|tech|sap (logistics|bw|time|success)|operations analyst|inventory control|assistant manager", bad=r"success ?factors|oracle fusion|network engineer|project manager|sap bw|sap time|system analyst|inside sales")
add("P36", r"electrical (engineer|design|cad|power|project)|autocad|cad (drafter|designer|support|technician)|drafter|power systems|circuit", r"electrician|technician|automation|controls engineer|hvac|solar engineer|design engineer|mechanical design",
    ["autocad","electricity","plc","siemens","wiring","electrical engineering","technical drawings"], cap1=r"technician|electrician|solar|hvac|refrigeration|mechanical|process engineer|pnc|power systems|project engineer", bad=r"market sales|energy market|business analyst|sales retention|decision support|process engineer|refrigeration")
add("P37", r"civil|structural|construction|site engineer|project engineer|\bbim\b|revit|drafter|architect(ural)?|quantity", r"mechanical engineer|electrical engineer|design engineer|engineering design|solar engineer",
    ["autocad","revit","project scheduling","site supervision","quantity estimating","construction","building information"], cap1=r"electrical|mechanical|solar|designer|drafter|architect|virtual|bim", bad=r"site reliability|software")
add("P38", r"production (supervisor|manager|superintendent)|manufacturing (supervisor|manager)|operations supervisor|\bsupervisor\b|superintendent|welding supervisor", r"manufacturing engineer|continuous improvement|planner|production|operations manager|ehs|machining|operations",
    ["lean manufacturing","oee","production planning","team leadership","workplace safety"], cap1=r"engineer|planner|ehs|assistant manager|maintenance|project manager|engineering|continuous improvement", bad=r"machine operator|mechanic|active ingredient")
add("P39", r"digital marketing|online marketing|\bseo\b|google ads|paid (marketing|media)|media buyer|digital (media|strategist|ads)|marketing specialist|\bppc\b|social media|marketing analytics|digital analytics", r"marketing|media analyst|analytics|account strategist|digital|channel",
    ["seo","google analytics","google ads","social media","content marketing","email marketing"], cap1=r"manager|lead|technical|business analyst|analyst|account strategist|channel|director|strategist|marketing data")
add("P40", r"account executive|sales (representative|executive|rep\b|account|development)|territory|inside sales|account representative|account manager|business development|outreach executive|representative ii", r"\bsales\b|relationship manager|\baccount\b|\bcrm\b",
    ["sales","lead generation","customer relationship management","salesforce","negotiation","account management","cold calling"], bad=r"systems administrator|office assistant|clinical program|business system analyst|crm business", cap1=r"manager|national|relationship|senior|lead|msa")
add("P41", r"marketing (specialist|coordinator|campaign|communications|social|assistant|intern)|social media|community manager|\bseo\b|digital marketing|communications officer|market research|editorial|marketing & business development|marketing/design", r"marketing|communications|\bmarket\b|research|product marketing",
    ["social media","canva","market research","content marketing","email marketing"], cap1=r"manager|director|coordinator|officer|research manager|research project|associate director|\bsr\b|product marketing|editorial|market center|chief", bad=r"market center coordinator|research project manager")
add("P42", r"customer success|partner success|customer service manager|customer support manager|client success", r"customer (service|support)|service delivery|service operations|account manager|inside sales",
    ["customer service","crm","zendesk","onboarding","upselling","renewals","customer success"], bad=r"shopper|store manager|retail sales|conveyance|merchandising|network engineer|part[- ]time", cap1=r"director|service delivery|service operations|inside sales|project manager|senior manager|manager of|manager, customer success")
add("P43", r"e-?commerce|shopify|marketplace manager|online store", r"digital marketing|\bseo\b|retail operations|sales manager|marketing|agency partner",
    ["shopify","web analytics","paid advertising","product listings","inventory","e-commerce"], cap1=r"developer|architect|designer|intern|support|business intelligence|specialist|app", bad=r"mobile software|data analyst|business it|application developer|graphic designer|sales manager")
add("P44", r"store manager|retail (store )?manager|retail operations manager|assistant (store )?manager|assistant manager|retail assistant manager", r"retail|merchandising|\bstore\b", ["merchandising","inventory control","customer service","staff scheduling","store operations"],
    bad=r"shopper|associate|part[- ]time|network|attribution|conveyance|inside sales|product specialist|bookstore store manag.* intern", cap1=r"assistant|operations manager")
add("P45", r"\brn\b|nurse|registered nurs|nursing|clinical associate", r"clinical|health|medical|first aid", ["nursing","patient care","medication administration","bls","medical records","first aid","health care"],
    bad=r"territory|representative|dishwasher|plumb|patrol|loss prevention|maintenance|production|ehs|dietitian|production associate")
add("P46", r"instructor|teacher|trainer|educat|curriculum|pedagog|instructional|training|formateur|learning|professor|lecturer", r"adult le|research and ped|quality enhancement|dean|montessori|guide",
    ["pedagogy","moodle","course design","learner assessment","training"], bad=r"motion|animator|graphic|designer|launch coordinator|php|housing|presentation|art director|content creator|sales|video|multimedia (designer|video)", cap1=r"multimedia|director|dean|dean|technical support|instructional multimedia")
add("P47", r"\bcook\b|chef|kitchen|food service (worker|technician)|food services", r"food|culinary|dining", ["cooking","food safety","hygiene","menu planning","stock management"],
    bad=r"dietitian|warehouse|procurement|stores|program director|logistics", cap1=r"executive|private|technician|supervisor food|operations manager|cyp")
add("P48", r"driver|\bcdl\b|truck", r"cargo handler|material handler|delivery and installation|delivery", ["heavy trucks","vehicle inspection","transport regulations","cargo handling","driving"],
    bad=r"cleaner|floor technician|concierge|diesel|groundman", cap1=r"non[- ]cdl|parcel|delivery driver|part time|warehouse|cargo|installation|furniture|driver iii|material handler")
add("P49", r"graphic designer|\bui\b|\bux\b|user experience|product designer|visual designer|web designer|interaction designer|designer", r"design|front ?end|ui developer|copywriter",
    ["photoshop","illustrator","figma","branding","ux research","sketch","adobe"], cap1=r"developer|copywriter|frontend|front end|product designer|interactive ui", bad=r"marketing campaign|shopify")
add("P50", r"paralegal|legal (assistant|administrative|research|secretary|contracts)|contract(s)? administrator|legal", r"compliance|contract|legal", ["legal research","document management","contract","compliance"],
    bad=r"attorney|associate|tax senior|financial services professional|public finance|research assistant|counsel", cap1=r"manager|director|consultant|compliance|contracts manager")

def toks(s): return [t.strip().lower() for t in (s or "").split(";") if t.strip()]
def hits(skills, keys):
    n = 0
    for k in keys:
        for t in skills:
            if t == k or (len(k) > 3 and k in t): n += 1; break
    return n

def exempt(match, rx):
    return bool(match and rx.search(match.group(0)))

def grade(pid, level, title, skills, targets=""):
    core, rel, keys, bad, cap1, entry = P[pid]
    t = title or ""
    if bad and bad.search(t): return 0, "hors sujet"
    sk = hits(toks(skills), keys)
    m = core.search(t)
    if m: base, why = 2, "titre = métier"
    elif rel and rel.search(t): base, why = (2 if sk >= 4 else 1), "titre voisin"
    else: base, why = (1 if sk >= 4 else 0), "seules les compétences"
    if base == 2 and not m and sk < 4: base = 1
    # compétences : un titre exact mais sans aucune compétence clé reste 2 ; titre voisin sans compétence = 1
    notes = [why, f"{sk} comp. clés"]
    heavy = HEAVY.search(t) and not exempt(m, HEAVY)
    senior = SENIOR.search(t) and not exempt(m, SENIOR)
    mgr = MANAGER.search(t) and not exempt(m, MANAGER) and "manager" not in targets.lower() and "responsable" not in targets.lower()
    junior = JUNIOR.search(t)
    if base:
        if heavy:
            if level <= 1: base = 0; notes.append("poste trop haut")
            elif level == 2: base = min(base, 1); notes.append("poste plus haut")
        if base and senior and level <= 1: base = min(base, 1); notes.append("plus senior")
        
        if base and INTERN.search(t) and level >= 2:
            base = min(base, 1); notes.append("stage pour un profil confirmé")
        elif base and junior and level >= 3:
            base = min(base, 1); notes.append("poste plus junior")
        if base and entry and not junior and level == 0: base = min(base, 1); notes.append("niveau stage")
        if base and cap1 and cap1.search(t): base = min(base, 1); notes.append("métier proche")
    return base, "; ".join(notes)

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    prof = {x['profile_id']: x for x in csv.DictReader(open(sys.argv[3], encoding='utf-8-sig'))}
    rows = list(csv.DictReader(open(src, encoding='utf-8-sig')))
    out = []
    for r in rows:
        g, why = grade(r['profile_id'], int(prof[r['profile_id']]['level_num']), r['offre_titre'], r['competences_offre'], prof[r['profile_id']]['targets'])
        r['note'] = str(g); r['_why'] = why; out.append(r)
    cols = [c for c in rows[0].keys() if c != '_why']
    with open(dst, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore', lineterminator="\n"); w.writeheader(); w.writerows(out)
    import json; json.dump([{k: r[k] for k in ('profile_id','item','offre_titre','note','_why')} for r in out], open('/home/claude/ann/review.json','w'))
    print(collections.Counter(r['note'] for r in out))
