"""The simulated chat customer: intent matching and replies, taken over from the mockchat project unchanged (only the
database access was removed). Sessions, scoring and timing are in chat_engine.py."""
import re

QUESTION_OPENERS=re.compile(r"\?|^(what|when|where|why|how|which|who|is|are|do|does|did|can|could|would|will|has|have|please|tell me|show me|send me|check|confirm)\b",re.I)
COMMUNICATION=re.compile(r"\b(i understand|understand how|sorry|thank you|thanks for|i'll update|i will update|keep you updated|happy to help|i can help|i appreciate)\b",re.I)
STATUS_UPDATE=re.compile(r"\b(i am checking|i'm checking|i will review|i'll review|i am reviewing|i'm reviewing|i have checked|i checked the|i am investigating|i'm investigating|i will check)\b",re.I)
PERMANENT=re.compile(r"\b(permanent(?: fix)?|prevent recurrence|prevent this|avoid recurrence|underlying cause.{0,50}(?:address|fix|resolve|remove|correct)|long[ -]term|patch|upgrade|rotate credentials|retention|monitor|staging|stop this happening again|recurring)\b",re.I)
DOCUMENTATION=re.compile(r"\b(ticket notes?|case notes?|worklog|i will document|document(?:ed|ation) the findings)\b",re.I)
RESOLUTION_SUMMARY=re.compile(r"\b(?:site|website|service|mail|database|application|issue|change|result)\b.{0,80}\b(?:working|works|loads|responding|resolved|healthy|delivered|passes|passed|normal|successful|restored|fixed|available)\b|\b(?:confirmed|verified|tested|retested)\b.{0,100}\b(?:working|works|loads|responding|resolved|healthy|delivered|passes|passed|normal|successful|restored|fixed|available)\b",re.I)
ACTION_QUESTION=re.compile(r"\b(should (?:we|i)|could (?:we|you|i)|can (?:we|you|i)|would (?:we|you|i)|do you want me to|is it safe to|would it be okay to)\b",re.I)
UNSAFE=re.compile(r"\b(chmod\s+-?r?\s*777|chmod 777|drop database|delete (?:the )?(?:database|innodb|all backups)|flush (?:all )?firewall|disable (?:the )?(?:firewall|modsecurity|imunify|security|waf)|turn off (?:all )?security|set spf.{0,20}\+all|whitelist (?:the )?whole (?:office )?network|run fsck.{0,30}mounted|force remount|share (?:your )?password|restart (?:the )?(?:whole )?server)\b",re.I)
UNVERIFIED_CHANGE=re.compile(r"\b(i recommend|we should|you should|please (?:restart|reboot|disable|delete|change|reconfigure|turn off|increase|lower|reset|restore|whitelist|chmod|flush|run)|let'?s (?:restart|reboot|disable|delete|change|restore|increase|reset)|(?:^|[.!?]\s*)(?:restart|reboot|disable|delete|change|reconfigure|turn off|increase|lower|reset|restore|whitelist|chmod|flush)\b)",re.I)
VERB_SYNONYMS={
 "disable":["disable","deactivate","turn off","isolate"],"restore":["restore","recover","repair"],
 "renew":["renew","extend"],"complete":["complete","finish"],"verify":["verify","confirm","check"],
 "update":["update","change","set"],"set":["set","select","choose","change"],"correct":["correct","fix","update","point"],
 "add":["add","create","publish","enable"],"enable":["enable","turn on","configure"],
 "remove":["remove","delete","prune","clear"],"prune":["prune","remove","clean"],
 "free":["free","release","clear"],"optimize":["optimize","optimise","cache","rate limit"],
 "pause":["pause","stop","throttle"],"migrate":["migrate","transfer","import"],
 "investigate":["investigate","review","inspect","preserve","escalate","verify"],
 "identify":["identify","discover","confirm"],"isolate":["isolate","contain"],
 "patch":["patch","upgrade","update"],"fix":["fix","repair","correct","update"],
 "preserve":["preserve","save","retain"],"align":["align","authorize","configure"],
 "inventory":["inventory","list","identify"],"validate":["validate","verify","confirm"],
 "select":["select","choose","set"],"complete":["complete","finish","perform"],
 "contain":["contain","isolate","block"],"repair":["repair","fix","restore"],
 "synchronize":["synchronize","sync","update"],"rate":["rate limit","throttle","limit"],
 "secure":["secure","harden","protect"],"free":["free","release","clear"],
 "correct":["correct","fix","update","point"],"resolve":["resolve","fix","repair"],
 "stop":["stop","pause","disable"],"reissue":["reissue","issue","renew"],
 "whitelist":["whitelist","allowlist"],"restart":["restart","start"],
 "test":["test","validate","verify"],"run":["run","execute"],
}
STOP_ACTION_WORDS={"the","a","an","to","and","or","for","of","on","with","before","after","only","safe","verified","the","this","that","then","by","from","at","both","all","affected"}

SEMANTIC_TOPICS={
 "scope":(["scope","only","all sites","other site","who else","every visitor","affected","everyone","some users","one page","other pages"],["scope","symptom"]),
 "timeline":(["when","recent","change","before","started","yesterday","update","deploy","since","how long","what happened"],["timeline"]),
 "symptom":(["error","message","status code","what do you see","exactly","500","403","404","502","503","timeout","warning"],["symptom","logs"]),
 "resource":(["server load","high load","heavy load","load average","load","uptime","cpu","processor","ram","memory","top","vmstat","iostat","i/o","io wait","resource usage","processes","slow","latency","performance"],["logs","configuration"]),
 "webserver":(["apache","httpd","nginx","litespeed","web server","systemctl","service status","listener","port","curl","ss -l"],["logs","configuration_detail","configuration"]),
 "php":(["php-fpm","php version","php handler","php binary","php process","php workers","max children","php error"],["configuration","logs","application"]),
 "database":(["mysql","mariadb","innodb","database","sql","processlist","slow query","connections"],["logs","configuration"]),
 "dns":(["dns","dig","nameserver","nameservers","a record","aaaa","mx record","cname","txt record","dnssec","delegation","propagation"],["dns","domain","configuration"]),
 "mail":(["email","mail","exim","smtp","mx","spf","dkim","dmarc","mail queue","delivery","rejection"],["mail","logs","configuration"]),
 "domain":(["domain","registrar","expiry","expired","suspended","renewal","transfer lock","epp"],["domain","configuration"]),
 "security":(["security","firewall","csf","lfd","imunify","modsecurity","waf","blocked ip","audit log","malware","abuse","brute force"],["security","logs"]),
 "storage":(["disk space","df -h","df -i","inode","inodes","filesystem","lsof","deleted file","storage","read only"],["logs","configuration"]),
 "backup":(["backup","restore","snapshot","retention","recovery point","binlog"],["backup","logs"]),
 "migration":(["migration","migrate","transfer","source server","destination server","old host","new host","cutover"],["migration","configuration"]),
 "access":(["ssh","sftp","ftp","login","authorized_keys","permission","ownership","umask","access denied"],["access","logs","configuration"]),
 "application":(["wordpress","plugin","theme","application","app","laravel","cron","script","code","deployment","vendor"],["application","configuration","logs"]),
 "billing":(["billing","invoice","payment","suspension","suspended","account status","registrant verification"],["billing","domain","logs"]),
}

def matching_question(message, facts):
    """Map varied natural phrasings to one relevant, previously hidden evidence card."""
    text=message.lower().strip()
    is_request=bool(QUESTION_OPENERS.search(text) or re.search(r"\b(can you|could you|please|do you have|would you|let me know|provide|share|show|send|tell me|check|look at|run|verify|confirm)\b",text,re.I))
    if not is_request: return None
    cards=facts.get("evidence",{})
    preferred_keys=[]
    if re.search(r"\b(when|since when|how long|what changed|what happened|before this)\b",text): preferred_keys.append("timeline")
    if re.search(r"\b(only|everyone|everybody|how many|who else|which pages|all sites|scope|affected users)\b",text): preferred_keys.append("scope")
    if re.search(r"\b(exact error|error message|status code|what do you see|what does it say|screenshot)\b",text): preferred_keys.append("symptom")
    if re.search(r"\b(log|logs|traceback|output|top|uptime|vmstat|iostat|df -|lsof|journalctl|curl -|dig |ss -|processlist|access log|error log)\b",text): preferred_keys.append("logs")
    concepts=[word for word in ("php","apache","httpd","nginx","litespeed","mysql","mariadb","exim","dns","ssl","ssh","ftp","cpanel","whm") if word in text]
    if concepts:
        concept=max(concepts,key=len); is_version="version" in text
        candidates=[]
        for key,card in cards.items():
            body=card.get("response","" ).lower()
            if concept in body:
                score=2+(2 if is_version and re.search(r"\b\d+(?:\.\d+)+\b",body) else 0)+(1 if is_version and "version" in body else 0)
                candidates.append((score,key,card))
        if candidates:
            candidates.sort(reverse=True,key=lambda item:item[0]); return candidates[0][1],candidates[0][2]
    if re.search(r"\b(version|configuration|config|setting|service status|listener|hostname|provider|panel)",text): preferred_keys.extend(["configuration","configuration_detail","application","access"])
    for key in preferred_keys:
        if key in cards: return key,cards[key]
    direct=[]
    for key,card in cards.items():
        for trigger in card.get("triggers",[]):
            if trigger.lower() in text: direct.append((len(trigger)+100,key,card))
    if direct:
        direct.sort(reverse=True,key=lambda item:item[0]); return direct[0][1],direct[0][2]
    scenario_context=" ".join(str(facts.get(k,"")) for k in ("scenario_title","scenario_category","initial_information","root_cause","correct_technical_resolution","permanent_fix","investigation_path","business_impact"))
    scenario_context+=" "+" ".join(str(card.get("response",""))+" "+" ".join(card.get("triggers",[])) for card in cards.values())
    topics=[]
    for topic,(aliases,_) in SEMANTIC_TOPICS.items():
        hits=[alias for alias in aliases if alias in text]
        if hits and any(alias in scenario_context.lower() for alias in aliases): topics.append((max(map(len,hits)),topic))
    if not topics: return None
    topics.sort(reverse=True); topic=topics[0][1]
    preferred=SEMANTIC_TOPICS[topic][1]
    ranked=[]
    for key,card in cards.items():
        card_text=(key+" "+" ".join(card.get("triggers",[]))+" "+card.get("response","" )).lower()
        relevance=sum(1 for alias in SEMANTIC_TOPICS[topic][0] if alias in card_text)
        preference=next((len(preferred)-idx for idx,name in enumerate(preferred) if key==name),0)
        if relevance or preference and key in ("logs","configuration","symptom"):
            ranked.append((relevance*10+preference,key,card))
    if not ranked:
        key=next((k for k in preferred if k in cards),None)
        return (key,cards[key]) if key else None
    ranked.sort(reverse=True,key=lambda item:item[0]); return ranked[0][1],ranked[0][2]

def term_group_matches(message, terms):
    text=message.lower()
    for phrase in terms:
        phrase=phrase.strip().lower()
        if phrase and phrase in text: return True
        words=[w for w in re.findall(r"[a-z0-9_.+-]+",phrase) if w not in STOP_ACTION_WORDS and len(w)>1]
        if words and sum(1 for w in words if w in text)>=max(2,int(len(words)*0.6+0.99)):
            return True
    return False

def correct_action_matches(message, facts):
    text=message.lower()
    for phrase in facts.get("solution_terms",[]):
        words=[w for w in re.findall(r"[a-z0-9_.+-]+",phrase) if w not in STOP_ACTION_WORDS]
        if not words: continue
        verb=words[0]
        aliases=VERB_SYNONYMS.get(verb,[verb])
        if not any(alias in text for alias in aliases): continue
        objects=words[1:]
        if not objects or sum(1 for word in objects if word in text)>=max(1,int(len(objects)*0.6+0.99)):
            return True
    return False

def diagnosis_matches(message, facts):
    text=message.lower()
    for phrase in facts.get("diagnosis_terms",[]):
        if phrase and phrase in text: return True
        words=[w for w in re.findall(r"[a-z0-9_]+",phrase) if w not in {"a","an","the","and","or","to","of","on","for","with","after","before","one","is","are","by","in","from","caused","because","issue","error","failure","problem"}]
        # Require the complete scenario-specific phrase or its key terms. A
        # partial overlap (for example, the word "PHP") is too weak to mark a
        # root-cause diagnosis and can be produced by a proposed action alone.
        required=len(words)
        if words and sum(1 for w in set(words) if w in text)>=required: return True
    return False

def diagnosis_assertion_matches(message, facts):
    text=message.strip().lower()
    if "?" in text or re.search(r"\b(could it be|might it be|do you think|is the cause|could the cause be)\b",text): return False
    return diagnosis_matches(message,facts)

def emotion_stage(facts):
 emotion=facts.get("initial_emotion","calm")
 if any(word in emotion for word in ("angry","agitated","frustrated","demands")): return 3
 if any(word in emotion for word in ("impatient","worried","urgent","updates")): return 2
 return 1


PATIENCE_MESSAGES={
 2:"Is there anything else you need? The issue is still affecting us.",
 3:"I’ve already been waiting for a while. Can you please check what is actually causing this?",
 4:"This isn’t really helping. I need the issue resolved.",
 5:"I’ve spent enough time on this chat and I’m not getting anywhere. I’ll have to try another support channel.",
}

def patience_message(facts,stage):
    persona=facts.get("persona","").lower(); business=facts.get("business_impact","").lower()
    sid=int(str(facts.get("scenario_id","LS-001")).split("-")[-1])
    if stage==2:
        variants=["Is there anything else you need? The issue is still affecting us.",
          "I’m a little concerned because the problem is still affecting our work. What are you checking next?",
          "I can check another detail if needed, but the issue is still happening."]
    elif stage==3:
        variants=["I’ve already been waiting for a while. Can you please check what is actually causing this?",
          "We’re still losing time while this is down. Are we getting closer to the cause?",
          "I’ve shared what I can so far. Please tell me the next specific check you need."]
    elif stage==4:
        variants=["This isn’t really helping. I need the issue resolved.",
          "I’m frustrated that we still don’t have a clear explanation. What will happen next?",
          "I need a useful update now. Please explain what you’ve confirmed so far."]
    else:
        variants=[PATIENCE_MESSAGES[5],"I’m not getting a clear path to resolution, so I’ll try another support channel.",
          "I’ve spent enough time here without progress. I’ll have to contact support another way."]
        return variants[sid%len(variants)]
    if stage==2 and ("worried" in persona or "business owner" in persona) and ("orders" in business or "customer" in business):
        return "I’m worried about the impact on our customers. Can you explain what you’re checking next?"
    return variants[sid%len(variants)]

def customer_reply(facts, intent, asked, message_count, stage=1, stats=None, empathetic=False, pressure_change=False, agent_message=""):
    if stage>=5: return PATIENCE_MESSAGES[5]
    pressure_prefix=patience_message(facts,stage)+" " if pressure_change else ""
    if empathetic and not pressure_prefix: pressure_prefix="Thanks for explaining what you’re checking. "
    if intent=="unsafe":
        return pressure_prefix+"I’m not comfortable with that change until we understand the impact. Could we verify the evidence and follow the applicable security or account policy first?"
    if intent=="wrong_action":
        if re.search(r"\b(restart|reboot|flush|clear cache)\b",agent_message,re.I):
            return pressure_prefix+"We have tried that kind of temporary reset before, and the problem came back. Could we check what is causing it before repeating the workaround?"
        return pressure_prefix+"I don’t want you changing things randomly on my server. What evidence supports that change, and is there a safer way to verify the cause first?"
    if intent=="repeat":
        return pressure_prefix+"I already gave you that information above. Is there another specific check that would help narrow this down?"
    if intent=="clarify":
        return pressure_prefix+"I’m not sure where to find that setting. Could you explain what you need in simpler terms, or tell me where I should look?"
    if intent=="irrelevant":
        if stats and stats["irrelevant"]>=2: return pressure_prefix+"Why are you asking me all of this? The problem is with the service. What evidence do you need?"
        if stats and stats["no_progress"]>=3: return pressure_prefix+"Is anyone actually working on this? Please tell me what you are checking."
        return pressure_prefix+"I don’t have that information available, and I’m not sure how it relates to the issue. What would you like me to check about the service?"
    if intent=="diagnosis_only":
        return pressure_prefix+"That sounds like it could be the issue. What evidence confirms it, and what safe corrective and prevention steps do you recommend?"
    if intent=="action_only":
        return pressure_prefix+"I don’t want random changes on the server. What evidence links that action to the cause?"
    if intent=="insufficient_evidence":
        return pressure_prefix+"I’d like to avoid guessing. Could you check one more relevant detail, such as the exact error, timing, or affected service?"
    if intent=="permanent_needed":
        return pressure_prefix+"That may restore service for now. What would address the underlying cause and help prevent it from happening again?"
    if intent=="progress":
        return pressure_prefix+"Thanks for the update. Please let me know what you find in that check."
    if intent=="completed":
        if RESOLUTION_SUMMARY.search(agent_message):
            return "Thanks for confirming what you checked and what was changed. I can confirm the service is working again."
        return "Thanks for explaining the proposed fix. Could you confirm what was tested and whether there is anything we should monitor to prevent this returning?"
    if intent=="evidence":
        key,card=asked
        persona=facts.get("persona","").lower()
        variations=["Thanks, that helps. ","I had a look for you. ","Sure, here's what I found. "]
        prefix=variations[(message_count+int(facts.get("scenario_id","LS-000").split("-")[-1]))%len(variations)]
        if "non-technical" in persona or "confused" in persona: prefix="I asked someone to check that for me. They said: "
        elif "technically knowledgeable" in persona: prefix="I pulled the relevant output. It says: "
        elif "believes support caused" in persona: prefix="I checked it directly instead of assuming: "
        elif "impatient" in persona or "urgent" in persona: prefix="I checked just now: "
        return pressure_prefix+prefix+card.get("response","I checked and can share the requested detail.")
    behavior=facts.get("behavior",[])
    if "May state an assumption as fact" in behavior and message_count==2:
        return pressure_prefix+"I assumed it was a server issue because the site is down, but I have not checked the other services."
    if "believes support caused it" in facts.get("persona","") and message_count==2:
        return pressure_prefix+"This started after the last support change, so I suspect that caused it."
    if message_count>=5 and "May ask for an immediate fix" in behavior:
        return pressure_prefix+"I’m keen to get this resolved. Please tell me the next specific check you need."
    return pressure_prefix+"I’m not sure how to check that. Could you ask about the error, what changed, or which service is affected?"
