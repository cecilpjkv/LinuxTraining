"""Proof of a fix: the console output the technician attaches, or a test result they write in the reply. For tickets without a
server the desk offers the result of a check, which the technician has to attach themselves."""
import re

from ...models import WorkItem

RESULT = re.compile(r"\bHTTP(?:/\d(?:\.\d)?)?\W{0,3}(?:status |code )*(?:of )?[23]\d\d\b|\b200 OK\b|\b(?:status|code|returns?|answers? with|got|shows?) (?:an? )?(?:HTTP )?200\b"
                    r"|\bactive \(running\)|\b250[ -]2\.\d\.\d|\bis alive\b|\bsyntax is ok\b|\b0% packet loss|^\s*[$#] \S.*\n\s*\S", re.I | re.M)
TESTED = re.compile(r"\b(?:tested|checked|verified|confirmed)\b[^.!?\n]{0,80}\b(?:curl|wget|dig|ping|telnet|openssl|ssh|browser|test (?:e-?)?mail|test order|test login|webmail|gmail)\b", re.I)
_DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+(?:example|com|net|org|de|io|test)\b", re.I)
_CHECKS = {
    "web": "$ curl -sI https://{domain}/ | head -2\nHTTP/2 200\ncontent-type: text/html; charset=UTF-8",
    "Email": "$ tail -1 /var/log/maillog\nstatus=sent (250 2.0.0 OK) to=<test@gmail.com>, from=<check@{domain}>",
    "DNS": "$ dig +short {domain} A\n203.0.113.10\n$ dig +short {domain} NS\nns1.hosting.example.\nns2.hosting.example.",
    "Database": "$ mysqladmin ping\nmysqld is alive\n$ mysql -e 'SELECT 1'\n1",
    "Security": "$ clamscan -ri /var/www | tail -3\nScanned files: 18342\nInfected files: 0",
    "Linux": "$ systemctl is-system-running\nrunning\n$ uptime\nload average: 0.21, 0.18, 0.15",
}


def needed(item: WorkItem) -> bool:
    """Something was repaired, so the client wants to see that it works. Questions and doubts have nothing to prove."""
    c = item.content
    if item.shift.config.get("proof") != "yes" or item.kind not in ("steps", "server"):
        return False
    return item.kind == "server" or not (c.get("question") or c["title"].lower().startswith(("how ", "question")))


def given(item: WorkItem) -> bool:
    return any(m.sender == "proof" or (m.sender == "staff" and shown(m.body)) for m in item.messages)


def shown(text: str) -> bool:
    return bool(RESULT.search(text) or TESTED.search(text))


def check_result(item: WorkItem) -> str:
    """What a check of a repaired steps ticket shows."""
    c = item.content
    text = " ".join([i["answer"] for i in c.get("info", []) if i["key"] == "domain"] + [c["customer_message"]] + [p["description"] for p in c["resolution_points"]]
                    + [i["answer"] for i in c.get("info", [])])
    m = _DOMAIN.search(text)
    return _CHECKS.get(c["category"], _CHECKS["web"]).format(domain=m.group(0).lower() if m else "www.example.com")
