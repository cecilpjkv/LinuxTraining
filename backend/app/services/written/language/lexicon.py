"""Word and phrase lists shared by the built-in language evaluator and the tone checks."""
import re


def rx(*patterns):
    return re.compile(r"\b(?:" + "|".join(patterns) + r")\b", re.IGNORECASE)


EMPATHY = [
    rx(r"(?:i|we) (?:completely |fully |totally |really )?understand"),
    rx(r"sorry", r"apologi[sz]e", r"apologies"),
    rx(r"frustrat\w*"),
    rx(r"inconvenien\w*"),
    rx(r"(?:appreciate|thank you for) your patience"),
    rx(r"(?:i|we) know how (?:important|stressful|frustrating|difficult|urgent)"),
    rx(r"stressful", r"worrying", r"difficult situation"),
    rx(r"(?:i|we) can (?:imagine|see how)"),
    rx(r"(?:i|we) reali[sz]e"),
]

ACKNOWLEDGE = rx(r"(?:i|we) (?:completely |fully |totally )?understand", r"sorry", r"apologi[sz]e", r"apologies",
                 r"thank you for (?:contacting|reaching|reporting|letting|your (?:message|patience|email))",
                 r"thanks for (?:contacting|reaching|reporting|letting)", r"i see that", r"we see that",
                 r"(?:i|we) know how", r"your concern", r"frustrat\w*", r"(?:i|we) can (?:imagine|see)")

REASSURANCE = rx(r"rest assured", r"(?:we|i) (?:are|am|'re|'m) (?:actively |currently )?(?:working|investigating|looking into|checking|on it|monitoring)",
                 r"(?:we|i) (?:will|'ll) (?:update|keep|notify|let you know|continue|monitor|make sure|ensure|fix|resolve|restore|get)",
                 r"(?:we|i) have (?:identified|found|located|confirmed|restored|resolved|fixed)",
                 r"top priority", r"high priority", r"(?:we|i) can (?:restore|fix|resolve|get)", r"don't worry", r"do not worry",
                 r"back online", r"working again")

NEXT_STEP = rx(r"next step", r"(?:we|i) (?:will|'ll)",
               r"will (?:monitor|update|check|keep|follow|contact|send|restore|apply|let|notify|confirm|continue|switch)", r"(?:we|i) (?:recommend|suggest|advise)",
               r"please (?:confirm|let us know|let me know|reply|contact|check|try|update|review|clear|restart|run|send|approve)",
               r"would you like (?:us|me) to", r"you (?:can|may) now", r"once (?:you|we) (?:confirm|have|receive)",
               r"if you (?:would like|prefer|agree)", r"shall (?:we|i)")

UPDATE_COMMITMENT = rx(r"update you", r"keep you (?:updated|informed|posted)", r"let you know", r"follow up",
                       r"get back to you", r"within (?:the next )?\d+ (?:minutes?|hours?|mins?)",
                       r"in the next \d+ (?:minutes?|hours?)", r"(?:next|further) update", r"report back")

BUSINESS = rx(r"business", r"revenue", r"sales", r"(?:your|their) customers", r"production", r"critical",
              r"impact\w*", r"downtime", r"costing", r"orders", r"important (?:it is|this is|for you)",
              r"livelihood", r"operations")

BLAME = rx(r"your fault", r"you (?:broke|caused|messed up|shouldn't have|should not have)",
           r"because of you(?:r \w+)?", r"(?:the )?developer(?:'s)? fault", r"(?:his|their) fault", r"your (?:own )?mistake",
           r"you (?:installed|changed) (?:a |the )?(?:bad|wrong|broken)", r"your \w+ (?:broke|caused|is broken)")

DISMISSIVE = rx(r"you (?:need|have) to wait", r"i (?:don't|do not) know", r"nothing (?:we|i) can do",
                r"(?:can't|cannot|can not) help", r"deal with it", r"that's how it is", r"it is what it is",
                r"no idea", r"not (?:my|our) (?:problem|job|fault|responsibility)", r"as i (?:already )?said",
                r"as (?:i|we) (?:already|previously) (?:mentioned|told you|explained)")

RUDE = rx(r"obviously", r"clearly you", r"you should have known", r"you need to understand", r"stupid", r"dumb",
          r"idiot\w*", r"ridiculous", r"calm down", r"what do you expect", r"read the (?:manual|docs|documentation) (?:first|yourself)",
          r"(?:i|we) told you")

SLANG = rx(r"gonna", r"wanna", r"gotta", r"kinda", r"sorta", r"ya", r"yeah", r"yep", r"nope", r"lol", r"omg", r"btw",
           r"thx", r"thanx", r"pls", r"plz", r"u", r"ur", r"dude", r"buddy", r"bro", r"no worries", r"asap", r"hey")

POLITE = rx(r"please", r"thank", r"happy to", r"glad to", r"appreciate", r"kind regards", r"best regards", r"regards")

GREETING = re.compile(r"^\s*(?:hi|hello|dear|good (?:morning|afternoon|evening)|greetings|thank you|thanks)\b", re.I)
CLOSING = re.compile(r"\b(?:regards|sincerely|best wishes|best|thank you|thanks|kind regards|cheers|"
                     r"(?:the )?\w+ (?:support )?team)\W*(?:\n.*){0,3}\s*$", re.I)

FILLER = {
    "in order to": "to", "due to the fact that": "because", "at this point in time": "now",
    "please be informed that": "", "kindly note that": "", "it is to be noted that": "",
    "for your kind information": "", "needless to say": "", "do the needful": "take the necessary action",
    "with regards to": "regarding", "please revert": "please reply", "kindly revert": "please reply",
    "as per your request": "as requested", "we would like to inform you that": "",
}

# Technical vocabulary used to judge jargon for non-technical customers and detail for technical ones.
JARGON = [
    "php-fpm", "fpm", "pm.max_children", "max_children", "fastcgi", "inode", "inodes", "iowait", "i/o",
    "load average", "oom", "oom-killer", "swap", "zombie", "sigterm", "sigkill", "systemctl", "systemd", "journalctl",
    "crontab", "cron", "kernel", "iptables", "firewalld", "nftables", "csf", "lfd", "modsecurity", "mod_security",
    "selinux", "chmod", "chown", "htaccess", ".htaccess", "mod_rewrite", "opcache", "stack trace", "segfault",
    "tcp", "udp", "sshd", "rdns", "ptr", "smtp", "imap", "pop3", "mta", "exim", "postfix", "dovecot", "spf", "dkim",
    "dmarc", "mx record", "a record", "cname", "ttl", "nameserver", "nameservers", "resolver", "httpd", "nginx",
    "apache", "upstream", "reverse proxy", "502", "503", "504", "500", "403", "max_connections", "innodb", "myisam",
    "slow query", "mysqld", "mariadb", "binlog", "dns", "ssl", "tls", "csr", "certbot", "letsencrypt", "imunify360",
    "cpguard", "clamav", "rkhunter", "whm", "cpanel", "lsof", "netstat", "ss -", "strace", "top", "htop", "vmstat",
    "iostat", "df -", "du -", "fail2ban", "brute-force", "ddos", "ip address", "ipv4", "ipv6", "port", "socket",
    "daemon", "process id", "pid", "runlevel", "grub", "lvm", "raid", "mdadm", "fsck", "ext4", "xfs", "nfs",
    "php.ini", "memory_limit", "max_execution_time", "error_log", "fatal error", "php 8", "pm.",
]
_JARGON_RX = [re.compile(r"(?<![\w.-])" + re.escape(j) + r"(?![\w-])", re.I) for j in JARGON]


def jargon_terms(text):
    return sorted({j for j, r in zip(JARGON, _JARGON_RX) if r.search(text)})


ACRONYMS = {"HTTP", "HTTPS", "PHP", "SSL", "TLS", "DNS", "SSH", "FTP", "SFTP", "SMTP", "IMAP", "POP3", "MX", "SPF",
            "DKIM", "DMARC", "CPU", "RAM", "VPS", "WHM", "API", "URL", "IP", "CMS", "SQL", "MYSQL", "CSF", "LFD",
            "TTL", "PTR", "DDOS", "ASAP", "FAQ", "NGINX", "FPM", "UTC", "GMT", "OK", "SLA", "ID", "PDF", "CSV",
            "AWS", "OS", "SSD", "HDD", "NVME", "LVM", "RAID", "WAF", "CDN", "CSR", "HTML", "CSS", "JSON", "XML",
            "UDP", "TCP", "ISP", "NS", "CNAME", "TXT", "AAAA", "IPV4", "IPV6", "CPANEL", "WP", "I", "A"}

SPELLING = {
    "recieve": "receive", "recieved": "received", "seperate": "separate", "seperately": "separately",
    "definately": "definitely", "occured": "occurred", "ocurred": "occurred", "occurence": "occurrence",
    "occuring": "occurring", "untill": "until", "wich": "which", "teh": "the", "becuase": "because",
    "becasue": "because", "beacuse": "because", "adress": "address", "accomodate": "accommodate", "acheive": "achieve",
    "apparantly": "apparently", "begining": "beginning", "beleive": "believe", "calender": "calendar",
    "commited": "committed", "completly": "completely", "enviroment": "environment", "existance": "existence",
    "finaly": "finally", "foward": "forward", "happend": "happened", "immediatly": "immediately",
    "imediately": "immediately", "immediatley": "immediately", "independant": "independent", "interupt": "interrupt",
    "knowlege": "knowledge", "lisence": "licence", "maintainance": "maintenance", "managment": "management",
    "neccessary": "necessary", "necesary": "necessary", "noticable": "noticeable", "persistant": "persistent",
    "prefered": "preferred", "recomend": "recommend", "recommand": "recommend", "refered": "referred",
    "relevent": "relevant", "responce": "response", "resposne": "response", "succesful": "successful",
    "successfull": "successful", "sucessful": "successful", "sucessfully": "successfully", "succesfully": "successfully",
    "suprise": "surprise", "temperary": "temporary", "tommorow": "tomorrow", "tomorow": "tomorrow",
    "truely": "truly", "unfortunatly": "unfortunately", "wierd": "weird", "writting": "writing", "isue": "issue",
    "probelm": "problem", "problme": "problem", "servr": "server", "sevrer": "server", "websit": "website",
    "webiste": "website", "dispaly": "display", "pasword": "password", "passwrod": "password", "acount": "account",
    "accout": "account", "conection": "connection", "configuraton": "configuration", "configration": "configuration",
    "databse": "database", "datbase": "database", "certficate": "certificate", "certifcate": "certificate",
    "domian": "domain", "doamin": "domain", "emial": "email", "emali": "email", "plese": "please", "thier": "their",
    "alredy": "already", "allready": "already", "aready": "already", "intermitent": "intermittent",
    "intermittant": "intermittent", "resloved": "resolved", "reslove": "resolve", "resovle": "resolve",
    "upgarde": "upgrade", "instaled": "installed", "installtion": "installation", "reqest": "request",
    "requst": "request", "inconvinience": "inconvenience", "inconvenince": "inconvenience",
    "appologize": "apologize", "apolgize": "apologize", "appologise": "apologise", "sincerly": "sincerely",
    "regrads": "regards", "reagrds": "regards", "thnak": "thank", "assistence": "assistance", "asistance": "assistance",
    "acces": "access", "accesible": "accessible", "permision": "permission", "permisson": "permission",
    "mesage": "message", "messsage": "message", "currenlty": "currently", "curently": "currently",
    "investgate": "investigate", "investigaton": "investigation", "proccess": "process", "procces": "process",
    "sucess": "success", "succes": "success", "comming": "coming", "gaurantee": "guarantee", "garantee": "guarantee",
    "guarentee": "guarantee", "experiance": "experience", "expirience": "experience", "lenght": "length",
    "loosing": "losing", "noone": "no one", "eachother": "each other", "infact": "in fact", "aswell": "as well",
    "atleast": "at least", "incase": "in case", "everytime": "every time", "alot": "a lot", "ofcourse": "of course",
    "upto": "up to", "wont": "won't", "dont": "don't", "doesnt": "doesn't", "didnt": "didn't", "cant": "can't",
    "isnt": "isn't", "wasnt": "wasn't", "havent": "haven't", "im": "I'm", "ive": "I've", "youre": "you're",
    "shoud": "should", "woud": "would", "coud": "could", "becuz": "because", "accross": "across",
    "adviced": "advised", "arguement": "argument", "basicly": "basically", "buisness": "business",
    "bussiness": "business", "busines": "business", "concious": "conscious", "critcal": "critical",
    "dependant": "dependent", "dissapear": "disappear", "embarass": "embarrass", "excercise": "exercise",
    "familar": "familiar", "freind": "friend", "goverment": "government", "grammer": "grammar", "harrass": "harass",
    "liase": "liaise", "libary": "library", "millenium": "millennium", "occassion": "occasion", "paralel": "parallel",
    "privelege": "privilege", "publically": "publicly", "questionaire": "questionnaire", "reccomend": "recommend",
    "rember": "remember", "rythm": "rhythm", "speach": "speech", "strenght": "strength", "tounge": "tongue",
    "transfered": "transferred", "undoubtably": "undoubtedly", "vaccuum": "vacuum", "visable": "visible",
    "wether": "whether", "whereever": "wherever", "yeild": "yield", "monitering": "monitoring", "moniter": "monitor",
    "restor": "restore", "restord": "restored", "compatable": "compatible", "compatibile": "compatible",
    "incompatable": "incompatible", "verison": "version", "vesion": "version", "pluggin": "plugin",
    "plugn": "plugin", "detials": "details", "deatils": "details", "infomation": "information",
    "informaton": "information", "imformation": "information", "unavailible": "unavailable", "availible": "available",
    "avaliable": "available", "temporarly": "temporarily", "temporarely": "temporarily", "previlege": "privilege",
}

STOPWORDS = set("""a an the and or but if then than so to of in on at by for with from as is are was were be been being
this that these those it its it's we our us you your yours i me my he she they them their there here have has had do does
did will would can could should may might must shall not no yes please thank thanks also just very more most some any all
each other into about after before once when while what which who whom whose how why where up down out over under again
further only own same too now new one two hello dear regards kind best team support""".split())
