"""The written tickets, chats and alerts, and the clients who have to be asked, complain about the wording, or cancel."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml
from app.content import library
from app.content.alerts import ALERTS
from app.content.chats import SCENARIOS as CHATS
from app.db import SessionLocal
from app.models import Scenario, ScenarioVersion, Score, Shift, TrainingAttempt, User, WorkItem
from app.services import chat_engine, grading, written
from app.services.shifts import dialogue, engine, planner, reviews
from app.services.written import constants, matching
from test_shifts import act, begin_shift, labs, set_attempt, tick, view  # noqa: F401

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
GOOD = "Hello, I am sorry for the trouble and I understand this is important. {facts}. It has been fixed. Please tell us if you need more help. Kind regards, Support"


def answer(case):
    return GOOD.format(facts=". ".join(p["description"] for p in case["resolution_points"]))


def only_item(c, sid, n=0):
    return view(c, sid)["items"][n]


def change(sid, n=0, **state):
    """Moves the client's next message to now, or changes other parts of an item's state."""
    with SessionLocal() as db:
        i = db.get(Shift, sid).items[n]
        i.state = {**i.state, **state}
        db.commit()


def client_writes(c, sid, n=0):
    change(sid, n, client_at=(engine.clock() - timedelta(seconds=1)).isoformat())
    return only_item(c, sid, n)


def ticket(title, **cfg):
    """A shift with exactly this ticket."""
    case = next(t for t in library.tickets() if t["title"] == title)
    sid = begin_shift(steps=1, **cfg)
    with SessionLocal() as db:
        i = db.get(Shift, sid).items[0]
        i.content, i.subject = {**case, "character": "simple"}, title
        i.messages[0].body = case["customer_message"]
        db.commit()
    return sid, case


# --- the content ---

def test_library_is_complete():
    tickets, titles = library.tickets(), Counter(c["title"] for c in planner.cases())
    assert len(tickets) == 262 and len(CHATS) == 213 and len(ALERTS) == 100
    assert max(titles.values()) == 1 and max(Counter(c["title"] for c in CHATS).values()) == 1
    assert sum(bool(t["info"]) for t in tickets) == 62
    covered = {library.ticket_subject(c) for c in planner.cases()} & {library.chat_subject(c) for c in CHATS}
    assert covered == set(library.SUBJECTS)


@pytest.mark.parametrize("case", library.tickets(), ids=lambda c: c["title"])
def test_ticket_can_be_solved(case):
    assert {*case["personality"]} <= {k for k, _ in constants.PERSONALITIES} and case["technical_level"] in {k for k, _ in constants.TECH_LEVELS}
    for p in case["resolution_points"]:
        assert matching.match(p["match_method"], p["match_value"], p["description"]).passed, p["description"]
    r = written.evaluate(answer(case), case, 60, 900)
    assert r["total"] >= 75, [i["description"] for i in r["items"] if not i["passed"]]


@pytest.mark.parametrize("chat", CHATS[50:], ids=lambda c: c["title"])
def test_chat_understands_plain_wording(chat):
    f, st = chat["facts"], chat_engine.new_state(chat["facts"])
    for card in list(f["evidence"].values())[:f["minimum_evidence"]]:
        chat_engine.reply(f, st, f"Can you provide a detail about {card['triggers'][0]}?", T0, T0)
    chat_engine.reply(f, st, f["root_cause"], T0, T0)
    chat_engine.reply(f, st, f"{f['correct_technical_resolution']} That will prevent this in future.", T0, T0)
    assert st["status"] == "completed", [e["type"] for e in st["events"]]


def test_good_answers_are_neither_robotic_nor_too_technical():
    for case in planner.cases():
        item = WorkItem(kind="steps", content=case, messages=[])
        assert not dialogue.style_faults(item, answer(case)), case["title"]


# --- the client gives the details when asked ---

QUESTIONS = {"domain": "Which website is it?", "error": "What is the exact error message?", "when": "When did it start?", "change": "Was anything changed before?",
             "scope": "Does it happen to everyone?", "headers": "Could you send us the headers of one of the mails?", "people": "Which address is the sender and who is the recipient?",
             "dns": "Which nameservers does the domain use?", "client": "Which mail program do you use?", "browser": "Is it the same in another browser?",
             "ip": "What is your IP address?", "server": "Which server is it?", "logs": "Please send us the log.", "order": "Which invoice is it?", "size": "How big is the file?"}


def test_every_server_lab_is_used_and_no_devops_lab():
    """Straight from the scenario packages: what the desk may hand out as a ticket."""
    labs = {f.parent.name: yaml.safe_load(f.read_text())["category"] for f in (Path(__file__).parents[2] / "scenarios").glob("*/scenario.yaml")}
    used = {slug for slug, category in labs.items() if library.is_server_issue(category, slug)}
    assert len(labs) == 156 and len(used) == 143
    assert set(ALERTS) <= used and not any(slug.startswith(("docker-", "ansible-", "git-")) for slug in used)
    assert all(library.lab_subjects(labs[slug], slug) <= set(library.SUBJECTS) for slug in used)


def test_every_detail_can_be_asked_for():
    assert set(QUESTIONS) == set(library.INFO)
    for t in library.tickets():
        for i in t["info"]:
            assert i["key"] in dialogue.requested(t["info"], QUESTIONS[i["key"]]), (t["title"], i["key"])
    assert dialogue.requested(t["info"], "We are looking into the error now and we checked the logs.") == []


def test_plain_question_finds_the_right_detail_in_the_new_chats():
    ask = {"dns": "Can you show me the DNS records?", "logs": "Can you send me the log?", "timeline": "When did it start?", "scope": "Who else is affected?",
           "symptom": "What is the exact error message?"}
    for sc in CHATS[150:]:
        for key, q in ask.items():
            if key in sc["facts"]["evidence"]:
                found = chat_engine._wanted(q.lower(), sc["facts"], {"asked": []}) or chat_engine.R.matching_question(q, sc["facts"])
                assert found[0] in (key, "symptom"), (sc["title"], key)


def test_ask_the_client_until_it_is_solved(tech):
    sid, case = ticket("Customers do not get our mails", ticket_questions=0)
    item = only_item(tech, sid)
    assert item["needs_info"] and item["findings"] == []
    facts = {i["key"]: i["answer"] for i in case["info"]}
    act(tech, sid, item, "reply", body="Hello, I am sorry about this. When did it start, and what is the exact error message? Who was the recipient?")
    first = client_writes(tech, sid)["messages"][-1]["body"]  # two details, the rest a moment later
    second = client_writes(tech, sid)
    both = first + second["messages"][-1]["body"]
    assert all(facts[k] in both for k in ("when", "error", "people")) and facts["scope"] not in both and "rest" in first
    assert not second["needs_info"] and len(second["findings"]) == 3
    act(tech, sid, item, "reply", body="Could you send me the exact error message again please?")
    assert client_writes(tech, sid)["messages"][-1]["body"].startswith("I already sent you that")
    act(tech, sid, item, "resolve", body=answer(case))
    assert only_item(tech, sid)["outcome"] == "resolved"
    r = view(tech, sid)["items"][0]["result"]
    qa = {c["key"]: c for c in r["qa"]}
    assert r["info"]["percent"] == 100 and qa["information"]["passed"] and qa["resolution"]["passed"]


def test_a_guess_without_asking_is_sent_back_once(tech):
    sid, case = ticket("Website does not work", ticket_questions=0)
    item = only_item(tech, sid)
    act(tech, sid, item, "resolve", body=answer(case))
    item = client_writes(tech, sid)
    assert item["status"] == "customer_reply" and "did not even ask" in item["messages"][-1]["body"] and not item["solution_sent"]
    act(tech, sid, item, "resolve", body=answer(case))
    r = only_item(tech, sid)
    assert r["outcome"] == "resolved" and not next(c for c in r["result"]["qa"] if c["key"] == "information")["passed"]


def test_unclear_question(tech):
    sid, _ = ticket("Website does not work")
    act(tech, sid, only_item(tech, sid), "reply", body="Hello, what do you think about this?")
    assert "What" in client_writes(tech, sid)["messages"][-1]["body"]


# --- wording ---

ROBOT = "**Summary**\nI hope this message finds you well! Here's a breakdown of the issue. Rest assured, please don't hesitate to reach out."


@pytest.mark.parametrize("text", [ROBOT, "As an AI language model I cannot look at your server.", "Dear [Customer Name], your site works again.",
                                  "Certainly! Here is a professional response you can send to the client."])
def test_sounds_like_a_chatbot(text):
    assert written.ai_signs(text)


@pytest.mark.parametrize("text", ["Hi Eva, I found it: the disk was full. I deleted old logs and the shop is online again. Rest assured, it is monitored now.",
                                  "Hello,\n\n1. Open cPanel\n2. Click on Email Accounts\n3. Choose Check Email\n\nTell me if you need help."])
def test_does_not_sound_like_a_chatbot(text):
    assert not written.ai_signs(text)


def test_too_technical_depends_on_the_client():
    text = "The php-fpm pool hit max_children, so nginx returned 502. I ran systemctl restart php8.2-fpm, checked /var/log/nginx/error.log and tuned the kernel sockets and the cache."
    assert written.too_technical(text, "non_technical") and not written.too_technical(text, "highly_technical")
    assert not written.too_technical("Your website is online again. The disk of the server was full and I removed old files.", "non_technical")


def test_client_owner_and_management_complain_about_a_robotic_answer(tech):
    sid, case = ticket("Mail address does not exist", owner=1, ticket_questions=0)
    act(tech, sid, only_item(tech, sid), "reply", body=ROBOT + " Which mailbox is it and what is the exact error message?")
    item = client_writes(tech, sid)
    item = client_writes(tech, sid)
    q = next(a["q"] for a in _state(sid)["asks"] if a["kind"] == "style")
    assert q in [m["body"] for m in item["messages"]]
    with SessionLocal() as db:
        planned = [(i.state["topic"], i.customer_name) for i in db.get(Shift, sid).items if i.state.get("topic")]
    assert [p[0] for p in planned] == ["wording", "management_wording"] and planned[1][1] == "Management"
    tick(sid, 1.2)
    boss = next(i for i in view(tech, sid)["items"] if i["kind"] == "owner" and "ChatGPT" in i["messages"][0]["body"])
    assert "management" in boss["messages"][0]["body"]
    act(tech, sid, boss, "reply", body="Sorry, I was busy and copied a text. From now on I will write every answer myself.")
    boss = next(i for i in view(tech, sid)["items"] if i["id"] == boss["id"])
    assert boss["outcome"] == "resolved"
    act(tech, sid, item, "resolve", body=answer(case))
    item = only_item(tech, sid) if only_item(tech, sid)["status"] == "closed" else client_writes(tech, sid)
    assert item["outcome"] == "resolved" and item["rating"]["stars"] <= 4
    tech.post(f"/api/shifts/{sid}/end")
    s = view(tech, sid)
    done = next(i for i in s["items"] if i["kind"] == "steps")
    assert done["result"]["wording"][0]["kind"] == "robotic" and not next(c for c in done["result"]["qa"] if c["key"] == "wording")["passed"]
    assert any(c["kind"] == "wording" and "management" in c["text"] for c in s["summary"]["complaints"])


def _state(sid, n=0):
    with SessionLocal() as db:
        return db.get(Shift, sid).items[n].state


# --- clients who cancel ---

def test_client_cancels_a_ticket_that_is_not_solved(tech):
    sid, _ = ticket("Website is slow", ticket_resolve=10, cancel_after=5)
    act(tech, sid, only_item(tech, sid), "reply", body="Hello, I am looking at it now.")
    tick(sid, 10.1)
    item = only_item(tech, sid)
    assert "cancel" in item["messages"][-1]["body"] and item["status"] != "closed"
    tick(sid, 15.2)
    item = only_item(tech, sid)
    assert item["outcome"] == "cancelled" and "close this ticket" in item["messages"][-1]["body"] and item["rating"]["stars"] == 1
    assert any("cancelled" in c["text"] for c in view(tech, sid)["complaints"])


def test_client_waits_for_minutes_that_were_agreed_and_never_cancels_if_switched_off(tech):
    sid, _ = ticket("Website is slow", ticket_resolve=10, cancel_after=2)
    tick(sid, 10.1)
    with SessionLocal() as db:
        i = db.get(Shift, sid).items[0]
        i.state, i.next_nudge_at = {**i.state, "promise": 9}, i.shift.started_at + timedelta(minutes=19)
        db.commit()
    tick(sid, 18)
    assert only_item(tech, sid)["status"] != "closed"
    tick(sid, 21)
    assert only_item(tech, sid)["outcome"] == "cancelled"


def test_no_cancelling_when_switched_off(tech):
    sid, _ = ticket("Website is slow", ticket_resolve=10, cancel_after=0)
    tick(sid, 40)
    assert only_item(tech, sid)["status"] != "closed"


# --- websites on a lab server, in the chat ---

@pytest.fixture
def website():
    with SessionLocal() as db:
        for slug in ("nginx-stopped", "apache-stopped", "mariadb-stopped"):
            sc = Scenario(slug=slug, name=slug, description="The website does not open.", category={"n": "Nginx", "a": "Apache", "m": "MariaDB"}[slug[0]],
                          difficulty="easy", docker_image="x", time_limit=15)
            sc.versions = [ScenarioVersion(version=1, setup_script="", verify_script="", score_config={}, extra={})]
            db.add(sc)
            db.flush()
            sc.current_version_id = sc.versions[0].id
        db.commit()


@pytest.fixture
def broken(monkeypatch):
    """The check finds that the server was not repaired."""
    def begin(aid, status, reason):
        with SessionLocal() as db:
            a = db.get(TrainingAttempt, aid)
            a.status = status
            db.add(Score(attempt_id=aid, total=20, maximum=100, passed=False, breakdown=[]))
            db.commit()
        return True
    monkeypatch.setattr(grading, "begin", begin)


def test_website_chats_use_website_servers(tech, website):
    sid = begin_shift(web_chats=2, ticket_questions=0)
    tick(sid, 50)
    with SessionLocal() as db:
        assert {i.content_key for i in db.get(Shift, sid).items} == {"lab:nginx-stopped", "lab:apache-stopped"}
    items = view(tech, sid)["items"]
    assert all(i["channel"] == "chat" and i["number"].startswith("C-") for i in items)


def test_website_chat_is_cancelled_when_the_server_is_not_fixed(tech, website, broken):
    sid = begin_shift(web_chats=1, ticket_questions=0)
    item = only_item(tech, sid)
    assert item["status"] == "ringing" and item["department"] == "Live chat"
    act(tech, sid, item, "server", 409)
    act(tech, sid, item, "accept")
    act(tech, sid, item, "reply", body="On it")
    act(tech, sid, item, "server")
    item = only_item(tech, sid)
    set_attempt(item["attempt_id"], status="ready", started_at=engine.clock(), deadline_at=engine.clock() + timedelta(minutes=15))
    act(tech, sid, item, "resolve", body="The web server is running again.")
    item = only_item(tech, sid)
    assert item["outcome"] == "cancelled" and "still not fixed" in item["messages"][-1]["body"]


def test_two_servers_at_once_is_the_default(tech, website):
    sid = begin_shift(server=3)
    tick(sid, 50)
    items = [i for i in view(tech, sid)["items"] if i["status"] != "closed"]
    assert len(items) == 3
    act(tech, sid, items[0], "server")
    act(tech, sid, items[1], "server")
    act(tech, sid, items[2], "server", 409)


# --- training profiles ---

def test_training_profiles(admin, make_user, client):
    d = admin.get("/api/admin/training-profiles").json()
    assert [(p["name"], p["is_default"], len(p["subjects"])) for p in d["profiles"]] == [("General", True, len(library.SUBJECTS))]
    assert all(s["tickets"] and s["chats"] for s in d["subjects"])
    general = d["profiles"][0]
    assert admin.post("/api/admin/training-profiles", json={"name": "X", "subjects": []}).status_code == 422
    assert admin.post("/api/admin/training-profiles", json={"name": "General", "subjects": ["email"]}).status_code == 409
    mail = admin.post("/api/admin/training-profiles", json={"name": "Mail", "subjects": ["dns", "email"]}).json()
    assert mail["subjects"] == ["email", "dns"] and not mail["is_default"]
    assert admin.delete(f"/api/admin/training-profiles/{general['id']}").status_code == 409
    make_user("mailer")
    with SessionLocal() as db:
        uid = db.query(User).filter_by(username="mailer").one().id
    assert admin.put(f"/api/admin/technicians/{uid}/training", json={"training_id": mail["id"]}).status_code == 204
    assert next(t for t in admin.get("/api/admin/performance").json() if t["id"] == uid)["training_id"] == mail["id"]
    from conftest import TECH_PW, login
    login(client, "mailer", TECH_PW)
    assert client.get("/api/shifts/training").json()["name"] == "Mail"
    trainee = next(p for p in client.get("/api/shifts/profiles").json() if p["name"] == "Trainee")
    sid = client.post("/api/shifts", json={"profile_id": trainee["id"]}).json()["id"]
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        assert s.config["training"] == "Mail"
        cases = {c["title"]: c for c in planner.cases()}
        chats = {f"chat:{c['scenario_id']}": c for c in CHATS}
        work = [library.ticket_subject(cases[i.subject]) if i.kind == "steps" else library.chat_subject(chats[i.content_key])
                for i in s.items if i.kind in ("steps", "chat")]
        assert len(work) == 6 and set(work) <= {"email", "dns"}
    login(client, "admin", "admin-password-1")
    assert admin.put(f"/api/admin/training-profiles/{mail['id']}", json={"name": "Mail", "subjects": ["email"], "is_default": True}).status_code == 200
    assert admin.delete(f"/api/admin/training-profiles/{general['id']}").status_code == 204


def test_complaint_kinds():
    assert set(reviews.WORDING) == {"robotic", "technical"}


def test_admin_switches_copy_and_paste(admin, client):
    from conftest import TECH_PW, login
    login(client, "tech", TECH_PW)
    sid = begin_shift(steps=1)
    assert view(client, sid)["copy_paste"] is False
    login(client, "admin", "admin-password-1")
    assert admin.put("/api/admin/settings", json={"desk_copy_paste": 1}).status_code == 200
    login(client, "tech", TECH_PW)
    assert view(client, sid)["copy_paste"] is True


# --- proof of the fix ---

def test_client_calls_a_fix_without_proof_a_lie(tech):
    sid, case = ticket("Website does not work", ticket_questions=0, proof="yes")
    act(tech, sid, only_item(tech, sid), "reply", body="Which website is it and what is the exact error?")
    item = client_writes(tech, sid)
    assert "HTTP/2 200" in item["check_result"] and "www.fahrrad-specht.example" in item["check_result"]
    act(tech, sid, item, "resolve", body=answer(case))
    assert "show" in client_writes(tech, sid)["messages"][-1]["body"]
    act(tech, sid, item, "reply", body="Believe me, it is really fixed now.")
    item = client_writes(tech, sid)
    assert item["status"] == "closed" and "lying" in item["messages"][-1]["body"]
    item = only_item(tech, sid)
    assert item["rating"]["stars"] == 1 and "lied" in item["rating"]["comment"]
    assert any("lying" in c["text"] for c in view(tech, sid)["complaints"])


@pytest.mark.parametrize("late", [False, True])
def test_attached_proof(tech, late):
    sid, case = ticket("Website does not work", ticket_questions=0, proof="yes")
    act(tech, sid, only_item(tech, sid), "reply", body="Which website is it and what is the exact error?")
    item = client_writes(tech, sid)
    act(tech, sid, item, "resolve", body=answer(case), proof="" if late else item["check_result"])
    if late:
        client_writes(tech, sid)
        act(tech, sid, item, "reply", body="Here is the result of my test.", proof=item["check_result"])
        client_writes(tech, sid)
    item = only_item(tech, sid)
    assert item["outcome"] == "resolved" and item["rating"]["stars"] >= 3 and any(m["sender"] == "proof" for m in item["messages"])
    with SessionLocal() as db:
        qa = {c["key"]: c for c in db.get(Shift, sid).items[0].result["qa"]}
    assert qa["proof"]["percent"] == (50 if late else 100)


@pytest.mark.parametrize("text,ok", [
    ("I tested it with curl and the site answers again.", True), ("curl -I returns HTTP/1.1 200 OK", True), ("$ systemctl is-active httpd\nactive", True),
    ("I sent a test mail: 250 2.0.0 OK", True), ("It is fixed now, please check.", False), ("We restarted the web server and it works.", False)])
def test_what_counts_as_proof(text, ok):
    from app.services.shifts import proof
    assert proof.shown(text) is ok


def test_a_question_needs_no_proof(tech):
    sid, case = ticket("Is RAID a backup", ticket_questions=0, proof="yes")
    act(tech, sid, only_item(tech, sid), "resolve", body=answer(case))
    assert only_item(tech, sid)["outcome"] == "resolved" and "proof" not in [c["key"] for c in _qa(sid)]


def _qa(sid):
    with SessionLocal() as db:
        return db.get(Shift, sid).items[0].result["qa"]


# --- abilities and advice ---

def test_abilities_and_what_to_improve(tech, admin, client):
    from conftest import TECH_PW, login
    login(client, "tech", TECH_PW)
    sid, case = ticket("Website does not work", ticket_questions=0, proof="yes")
    act(client, sid, only_item(client, sid), "reply", body="Which website is it and what is the exact error?", typed=100, typed_ms=60000)
    client_writes(client, sid)
    act(client, sid, only_item(client, sid), "resolve", body=answer(case), typed=100, typed_ms=60000)
    client_writes(client, sid)
    act(client, sid, only_item(client, sid), "reply", body="Believe me, it works.")
    client_writes(client, sid)
    m = view(client, sid)["summary"]
    assert m["skills"]["analytical"] == 100 and m["skills"]["technical"] >= 70
    assert m["skills"]["typing"]["words"] == 40 and m["skills"]["typing"]["speed"] == 20
    assert any("proof" in a for a in m["advice"]["improve"]) and any("typing" in a for a in m["advice"]["faster"])
    login(client, "admin", "admin-password-1")
    row = next(t for t in client.get("/api/admin/performance").json() if t["shifts"])
    assert row["skills"]["typing"]["speed"] == 20 and row["advice"]["improve"]


def test_advice_only_where_it_is_needed():
    from app.services.shifts import skills
    good = {k: {"passed": 9, "count": 10} for k in reviews.CHECKS}
    assert skills.advice(good, {"typing": {"speed": 60}, "solved": {}}, 10, 1, 2, 5, 5) == {"improve": [], "faster": []}
    bad = {k: {"passed": 1, "count": 10} for k in reviews.CHECKS}
    a = skills.advice(bad, {"typing": {"speed": 20}, "solved": {"chat": {"count": 2, "late": 2}}}, 10, 8, 20, 1, 5)
    assert len(a["improve"]) == 3 and a["faster"][0].startswith("Send a short first answer") and "chats" in a["faster"][1]
