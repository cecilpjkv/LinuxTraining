"""Reads the tickets in tickets/*.txt and the live chats in livechats/*.txt, and says which subject everything belongs to.

A ticket:

    ## title | category | difficulty | technical level of the client | personality, personality
    What the client writes (it may go over several lines).
    - A fact the answer has to contain {word|other word ; second word}

`##?` instead of `##` marks a question or doubt, where nothing is broken. In the braces every part between `;` has to
appear in the reply, `|` separates alternatives and `*` stands for any ending. The first fact is the most important one.

Tickets in ask_*.txt start with too little information. `? topic = answer` is what the client says when the technician
asks about that topic (INFO); `?!` marks what nobody can solve the ticket without.

A chat has the lines open, cause, say, fix, do, log, config, when, trap, prevent, scope and, if somebody else has to act,
escalate; page, mail, server and dns hold more details the client can give. `say` and `do` are the words that show that the technician found the cause and the right action
(alternatives separated by `|`)."""
import re
from pathlib import Path

HERE = Path(__file__).parent

SUBJECTS = {  # what a training profile is made of
    "server_issues": "Linux server issues", "server_down": "Server down", "assistance": "Steps and assistance",
    "admin_tasks": "Administration tasks", "doubts": "Doubts and advice", "cpanel": "cPanel and WHM", "plesk": "Plesk",
    "web": "Websites and web servers", "apps": "PHP and applications", "database": "Databases", "email": "E-mail",
    "dns": "Domains and DNS", "network": "Network and connection tests", "security": "Security", "hosting": "Hosting accounts",
}
FILES = {"linux_servers": "server_issues", "server_down": "server_down", "how_to": "assistance", "admin_tasks": "admin_tasks",
         "doubts": "doubts", "cpanel": "cpanel", "plesk": "plesk", "assistance": "assistance",
         "ask_mail": "email", "ask_website": "web", "ask_linux": "server_issues",
         "ask_domains": "dns", "ask_network": "network", "ask_apps": "apps", "ask_security": "security"}
BY_CATEGORY = {"Linux": "server_issues", "Web Server": "web", "PHP / Applications": "apps", "Database": "database", "Email": "email",
               "DNS": "dns", "Security": "security", "Hosting": "hosting"}
LAB_SUBJECTS = {"Nginx": "web", "Apache": "web", "PHP": "apps", "PHP-FPM": "apps", "WordPress": "apps", "MariaDB": "database",
                "Compromise": "security", "Cloud": "admin_tasks", "Ansible": "admin_tasks", "Networking": "network"}  # all others: server_issues
DEVOPS = {"Ansible", "Docker", "Git"}  # labs of the practice page that are no server issue of a hosting desk
DEVOPS_SLUGS = {"cloud-docker-php-mariadb", "cloud-git-deploy", "cloud-nodejs-app"}
BREAK_IN = re.compile(r"^incident-|backdoor|hacked|malware|injected|abuse")
OUTAGE = re.compile(r"stopped|outage|power-failure|config-error|config-syntax|crash|total|no-listen|broken-service|bad-user|port-conflict")
CHAT_SUBJECTS = [("cpanel|whm|cloudlinux", "cpanel"), ("plesk", "plesk"), ("outage", "server_down"), ("admin task", "admin_tasks"), ("doubt", "doubts"),
                 ("assistance", "assistance"), ("mail|exim|smtp|dkim|dmarc", "email"), ("billing|hosting|migration|suspension", "hosting"), ("^network", "network"), ("dns|domain", "dns"),
                 ("database|mysql|mariadb", "database"), ("security|firewall|csf|modsecurity|imunify|abuse", "security"),
                 ("php|wordpress|joomla|node", "apps"),
                 ("website|web server|ssl|nginx|apache|litespeed|cdn", "web")]
NAMES = ["Anna Keller", "Rahul Verma", "Marta Silva", "George Owens", "Fatima Zahra", "Peter Novak", "Lucy Bennett", "Arjun Pillai", "Elena Popa",
         "Samuel Osei", "Julia Brandt", "Hiro Tanaka", "Nadia Rahman", "Carlos Mendes", "Ewa Kowalska", "Tim Fischer", "Divya Menon", "Paul Girard",
         "Sara Lindqvist", "Omar Farouk", "Megan Doyle", "Victor Ionescu", "Aisha Bello", "Jan de Vries", "Rosa Moreno", "Kevin Brooks",
         "Meera Iyer", "Lars Olsen", "Chiara Conti", "David Stern", "Linh Tran", "Joseph Kamau", "Petra Horvat", "Manoj Das", "Emma Clarke"]
INFO = {  # what a technician can ask the client for: topic -> (name, words of the question)
    "domain": ("Domain or page", r"domains?|urls?|which (?:web)?(?:site|page)|(?:web)?(?:site|page) address|address of (?:the|your) (?:web)?(?:site|page)|links?"),
    "error": ("Exact error message", r"errors?|messages?|bounced?|exact(?:ly)?|screenshots?|what do(?:es)? (?:you|it|they|he|she) (?:see|say|get)|returned"),
    "when": ("When it started", r"when|since|how long|what time|which day|starte?d?|began|begin"),
    "change": ("What was changed before", r"chang\w*|recent(?:ly)?|updated|installed|moved|did (?:you|anyone|somebody)|before (?:it|this|that)|anything new"),
    "scope": ("Who or what is affected", r"everyone|everybody|anyone else|others?|only|all (?:of )?(?:\w+ )?(?:users|mails|e-?mails|pages|customers|sites|servers|senders|recipients)|affected|colleagues?|how many|some"),
    "headers": ("Mail headers or a sample mail", r"headers?|original (?:e-?mail|mail|message)|source of (?:the|a|one)|samples?|example of|forward (?:me|us)|one of (?:the|these|those) (?:e-?mails|mails|messages)"),
    "people": ("Sender and recipient", r"senders?|recipients?|receivers?|(?:from|to) (?:which|whom|what)|which (?:e-?mail )?(?:address|mailbox|account)(?:es)?|who (?:sent|sends|is|did|do|wrote|gets?)|(?:e-?)?mail address(?:es)?|mailbox"),
    "dns": ("DNS and domain provider", r"dns|name ?servers?|registrar|domain (?:provider|company)|mx|spf|dkim|dmarc|records?|cloudflare|cdn"),
    "client": ("Program and settings", r"outlook|thunderbird|filezilla|(?:(?:e-?)?mail|ftp) (?:program|client|app)|which (?:program|app|client|device|software)|ports?|settings?|webmail|phone"),
    "browser": ("Other browser or device", r"browsers?|incognito|private window|(?:other|another|different|second) (?:device|computer|network|browser|phone)|cache|phone"),
    "ip": ("IP address", r"ip|ip address|public address"),
    "server": ("Which server", r"which (?:server|machine|host|system|service)|host ?name|server(?:'s)? name|name of the (?:server|service|machine)|operating system|distribution|os|version"),
    "logs": ("Log or command output", r"logs?|output|journal(?:ctl)?|systemctl|dmesg|df|free|top|uptime|mailq|ss|mtr|ping|traceroute|dig|test results?|run (?:this|the|these)|commands?"),
    "order": ("Payment details", r"invoices?|orders?|payments?|paid|pay|receipts?|transfer (?:date|proof)|proof"),
    "size": ("Size", r"sizes?|how (?:big|large)|mb|gb"),
}
EXTRA = {  # more evidence a chat client can give: the words of the question
    "page": ["which page", "which website", "domain", "url", "address of", "website address", "what do you see", "browser", "link"],
    "mail": ["which address", "email address", "e-mail address", "mail address", "sender", "recipient", "receiver", "who sent", "from which", "to which", "which mailbox"],
    "server": ["which server", "operating system", "distribution", "server status", "is the server", "load", "ping"],
    "dns": ["dns", "spf", "dkim", "dmarc", "mx record", "txt record", "nameserver", "domain record", "records"],
}
STATUS = {"description": "Tell the customer the current status", "points": 10, "required": False, "match_method": "any_of",
          "match_value": "is now|now work*|back online|working again|works again|restored|resolved|fixed|currently|we have|has been|have been|was|were|is done|is ready|is running|online"}
OFFER = {"description": "Offer help with the next step", "points": 10, "required": False, "match_method": "any_of",
         "match_value": "let me know|let us know|tell us|tell me|write to us|contact us|happy to help|glad to help|can help|if you need|if you want|if you like|any question*|if anything"}


def _check(description: str, category: str, points: int, name: str) -> dict:
    return {"description": description, "category": category, "points": points, "required": False, "match_method": "language", "match_value": name}


def _blocks(folder: str):
    for f in sorted((HERE / folder).glob("*.txt")):
        for block in re.split(r"^(?=##)", f.read_text(encoding="utf-8"), flags=re.M)[1:]:
            head, *lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
            yield f, head, lines


def _words(part: str) -> str:
    """`service*` also stands for "service" and "services": the matching compares word stems, which can be shorter."""
    alts = [a.strip() for a in part.split("|")]
    return "|".join(dict.fromkeys(alts + [a.replace("*", "") for a in alts if "*" in a]))


def _facts(lines: list[str]) -> list[dict]:
    out = []
    for n, line in enumerate(ln for ln in lines if ln.startswith("- ")):
        text, words = re.fullmatch(r"- (.+?) \{(.+)\}", line).groups()
        out.append({"description": text, "category": "technical", "points": [15, 10, 10][n] if n < 3 else 5, "required": n == 0,
                    "match_method": "all_of", "match_value": "\n".join(_words(p) for p in words.split(" ; "))})
    return out


def _info(lines: list[str]) -> list[dict]:
    out = []
    for line in lines:
        m = re.fullmatch(r"\?(!?) (\w+) = (.+)", line)
        if m:
            out.append({"key": m[2], "label": INFO[m[2]][0], "answer": m[3], "needed": bool(m[1])})
    return out


def tickets() -> list[dict]:
    out = []
    for f, head, lines in _blocks("tickets"):
        question = head.startswith("##?")
        title, category, difficulty, level, personality = [p.strip() for p in head.lstrip("#?").split("|")]
        calm = _check("Give a clear next step", "communication", 5, "next_step") if question else _check("Acknowledge the customer's concern", "customer_handling", 5, "acknowledge_concern")
        out.append({
            "title": title, "category": category, "difficulty": difficulty, "time_limit_minutes": 15, "customer_name": NAMES[len(out) % len(NAMES)],
            "technical_level": level, "personality": [p.strip() for p in personality.split(",")],
            "customer_message": " ".join(ln for ln in lines if ln[:2] not in ("- ", "? ", "?!")), "resolution_points": _facts(lines), "info": _info(lines), "question": question,
            "requirements": [OFFER if question else STATUS], "prohibited": [], "communication": [calm], "subject": FILES[f.stem]})
    return out


def chats(build, first: int) -> list[dict]:
    """The chats in the form chats.py uses; `build` is its S()."""
    out = []
    for n, (f, head, lines) in enumerate(_blocks("livechats")):
        title, level, category = [p.strip() for p in head.lstrip("#").split("|")]
        v = dict(re.split(r":\s+", ln, maxsplit=1) for ln in lines)
        extra = {k: {"triggers": t, "response": v[k]} for k, t in EXTRA.items() if k in v}
        seen = next((k for k in ("page", "server") if k in extra), None)
        if seen or "mail" in v:  # these clients say too little at first: the symptom has to be asked for
            more = extra.pop(seen) if seen else {"triggers": ["bounce"], "response": v["log"]}
            extra["symptom"] = {**more, "triggers": ["error", "message", "status code", "what do you see", "exactly", *more["triggers"]]}
        out.append(build(first + n, title, level, category, v["open"], v["cause"], v["say"], v["fix"], v["do"], v["log"], v["config"], v["when"],
                         v["trap"], v["prevent"], v["scope"], extra, v.get("escalate")))
    return out


def ticket_subject(case: dict) -> str:
    return case.get("subject") or ("cpanel" if "cpanel" in case["title"].lower() else BY_CATEGORY[case["category"]])


def chat_subject(chat: dict) -> str:
    text = f"{chat['category']} {chat['title']}".lower()
    return next((s for words, s in CHAT_SUBJECTS if re.search(words, text)), "server_issues")


def is_server_issue(category: str, slug: str) -> bool:
    """The labs the desk uses as tickets, chats and alerts: all but the DevOps ones."""
    return category not in DEVOPS and slug not in DEVOPS_SLUGS


def lab_subjects(category: str, slug: str) -> set[str]:
    return {LAB_SUBJECTS.get(category, "server_issues")} | ({"security"} if BREAK_IN.search(slug) else set()) | ({"server_down"} if OUTAGE.search(slug) else set())
