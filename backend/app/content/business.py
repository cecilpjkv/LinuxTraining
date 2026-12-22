"""What clients ask that a technician must not decide: billing, sales and exceptions. The technician escalates to the owner.

category   the right kind of escalation
q          the client's request
needs      what the owner must be told: (label, regular expression)
management the owner passes it on: the technician has to escalate it to management
decision   the answer of the owner or management
tell       words of the decision that the client has to hear (any_of pattern of services/written/matching.py)"""

BUSINESS = [
    {"category": "billing", "q": "And please look at my bill: invoice 20817 was charged twice, 49 EUR each time. I want one of the payments back.",
     "needs": [("the invoice number", r"20817"), ("the amount", r"\b49\b"), ("what the client wants", r"\b(refund|back|return|twice|double)\w*")],
     "management": False, "decision": "I checked it, it really was charged twice. Refund the 49 EUR. The client has it in 3 to 5 working days.", "tell": "refund*|3 to 5|working days|money back"},
    {"category": "billing", "q": "One more thing about invoice 21140: you billed me 120 EUR for a backup option I never ordered. Please cancel it and correct the invoice.",
     "needs": [("the invoice number", r"21140"), ("the amount", r"\b120\b"), ("what it was charged for", r"\bbackup")],
     "management": False, "decision": "The option was added by mistake. We cancel it and send a corrected invoice today.", "tell": "corrected invoice|cancel*|new invoice"},
    {"category": "billing", "q": "Also, our accounting needs another 30 days to pay invoice 20995 over 640 EUR. Please don't suspend our server in the meantime.",
     "needs": [("the invoice number", r"20995"), ("the amount", r"\b640\b"), ("how much time they need", r"\b(30 days|month)\b")],
     "management": True, "decision": "They may have 14 more days, not 30. The server stays online until then.", "tell": "14 days|14 more days|two weeks|fourteen"},
    {"category": "billing", "q": "By the way, I cancelled in October and you still took 89 EUR in November, invoice 21302. I expect a full refund.",
     "needs": [("the invoice number", r"21302"), ("the amount", r"\b89\b"), ("that they cancelled in October", r"\b(cancel\w*|october)\b")],
     "management": False, "decision": "The cancellation arrived one day late, so the contract ran one month longer. No refund, but there will be no further charges.", "tell": "no refund|not refund|cannot refund|no further|one day late"},
    {"category": "sales", "q": "Another question: we want to move 4 more servers to you. What discount do we get if we sign for 3 years?",
     "needs": [("how many servers", r"\b(4|four)\b"), ("the contract length", r"\b(3|three)[ -]years?"), ("that it is about a discount", r"\b(discount|price|offer|deal)\b")],
     "management": True, "decision": "15 percent on all servers for a 3-year contract. Sales sends the offer tomorrow.", "tell": "15 percent|15%|15 %"},
    {"category": "sales", "q": "Also, we have outgrown our plan. How much would a dedicated server with 64 GB RAM cost us per month, and can we have it by Friday?",
     "needs": [("the size they need", r"\b64\b"), ("the date they need it", r"\bfriday\b"), ("that they want a dedicated server", r"\bdedicated\b")],
     "management": False, "decision": "179 EUR per month, no setup fee. We can deliver it on Thursday.", "tell": "179|thursday"},
    {"category": "sales", "q": "One more thing: a competitor offers us the same package for 35 EUR a month, we pay 52 EUR. Can you match that? Otherwise we will move.",
     "needs": [("the competitor's price", r"\b35\b"), ("what they pay now", r"\b52\b"), ("that they may leave", r"\b(match|move|leave|cancel|competitor|compete)\w*")],
     "management": False, "decision": "Offer them 42 EUR a month for 12 months. That is my last word.", "tell": "42"},
    {"category": "decision", "q": "And something else: your outage last Tuesday lasted 5 hours and our shop lost about 900 EUR. What compensation do we get?",
     "needs": [("when the outage was", r"\btuesday\b"), ("how long it lasted", r"\b(5|five)[ -]hours?"), ("the loss they claim", r"\b900\b")],
     "management": True, "decision": "No payment for lost sales, that is in our terms. As a goodwill gesture they get one month free.", "tell": "month free|free month|one month|goodwill"},
    {"category": "decision", "q": "Also, I need the e-mails of a former employee, mailbox j.meyer. He left on Monday and does not want to give us the password. Just give me access.",
     "needs": [("which mailbox", r"meyer"), ("who wants access and why", r"\b(former|employee|left|access)\b")],
     "management": True, "decision": "Only with a written request signed by the managing director of the client's company. Until then nobody gets access.", "tell": "written request|signed|in writing|managing director"},
    {"category": "decision", "q": "Another thing: our developer deleted a folder three weeks ago. I know that you only keep backups for 14 days, but can you make an exception and search for older ones?",
     "needs": [("how long ago it was", r"\b(three|3) weeks\b"), ("the 14 days of our backups", r"\b14\b"), ("what was deleted", r"\b(folder|deleted?|backups?)\b")],
     "management": False, "decision": "There is an offsite copy from the first of the month. We restore it once for 60 EUR if the client agrees.", "tell": "60|offsite|first of the month"},
    {"category": "decision", "q": "And could one of your people come to our office on Saturday to help with the new network? We would pay for it, up to 400 EUR.",
     "needs": [("the day", r"\bsaturday\b"), ("what the help is for", r"\bnetwork\b"), ("their budget", r"\b400\b")],
     "management": False, "decision": "No. We do not offer visits, but we can help them remotely on Saturday for 80 EUR an hour.", "tell": "remote*|80"},
]
