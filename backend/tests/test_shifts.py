import json
from datetime import timedelta

import pytest
from app.content.alerts import ALERTS
from app.content.chats import SCENARIOS as CHATS
from app.db import SessionLocal
from app.models import Scenario, ScenarioVersion, Score, Shift, TrainingAttempt, User, WorkItem
from app.services import chat_engine, grading, written
from app.services.shifts import engine, monitoring, planner, profiles
from conftest import TECH_PW, login


@pytest.fixture
def labs(monkeypatch):
    """Server scenarios without Docker: provisioning and grading are done by the test."""
    with SessionLocal() as db:
        for slug in ("nginx-stopped", "mariadb-stopped", "ssh-service-stopped"):
            sc = Scenario(slug=slug, name=slug, description=f"Repair {slug}.", category="Linux", difficulty="easy", docker_image="x", time_limit=15)
            sc.versions = [ScenarioVersion(version=1, setup_script="", verify_script="", score_config={}, extra={})]
            db.add(sc)
            db.flush()
            sc.current_version_id = sc.versions[0].id
        db.commit()
    graded = []

    def begin(aid, status, reason):
        with SessionLocal() as db:
            a = db.get(TrainingAttempt, aid)
            if a.status != "ready":
                return False
            a.status = status
            db.add(Score(attempt_id=aid, total=100, maximum=100, passed=True, breakdown=[]))
            db.commit()
        graded.append(aid)
        return True
    monkeypatch.setattr(grading, "begin", begin)
    return graded


@pytest.fixture(autouse=True)
def complete_tickets(monkeypatch):
    """Without the tickets whose client must be asked for details first; those are in test_shift_library.py."""
    cases = [c for c in planner.cases() if not c.get("info")]
    monkeypatch.setattr(planner, "cases", lambda: cases)


def begin_shift(**cfg):
    base = dict(steps=0, server=0, chat=0, alert=0, minutes=60, ticket_questions=0, owner=0, business=0, client_character="simple", web_chats=0, proof="no")
    with SessionLocal() as db:
        user = db.query(User).filter_by(username="tech").one()
        return engine.start(db, user, "Test", profiles.clean({**base, **cfg})).id


def tick(sid, minutes):
    """The shift as it is `minutes` after its start."""
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        engine.advance(db, sid, s.started_at + timedelta(minutes=minutes))


def view(c, sid):
    r = c.get(f"/api/shifts/{sid}")
    assert r.status_code == 200, r.text
    return r.json()


def act(c, sid, item, action, code=204, **body):
    r = c.post(f"/api/shifts/{sid}/items/{item['id']}/{action}", json=body)
    assert r.status_code == code, r.text


def set_attempt(aid, **values):
    with SessionLocal() as db:
        a = db.get(TrainingAttempt, aid)
        for k, v in values.items():
            setattr(a, k, v)
        db.commit()


# --- profiles ---

def test_admin_sets_the_mix_and_the_difficulty(admin, client):
    d = admin.get("/api/admin/shift-profiles").json()
    assert [p["name"] for p in d["profiles"]] == ["Newbie", "Beginner", "Learner", "Trainee", "Tech", "Expert"]
    p = d["profiles"][3]
    cfg = {**p["config"], "owner": 0, "steps": 2, "server": 0, "alert": 0, "chat": 1, "steps_level": "hard", "chat_level": "easy"}
    assert admin.put(f"/api/admin/shift-profiles/{p['id']}", json={**p, "config": cfg}).status_code == 200
    for bad in ({"steps": -1}, {"chat_level": "brutal"}, {"chat_mood": "sad"}, {"ticket_reply": 0}, {"bogus": 1}, {"steps": 0, "chat": 0, "web_chats": 0}):
        assert admin.put(f"/api/admin/shift-profiles/{p['id']}", json={**p, "config": {**cfg, **bad}}).status_code == 422, bad
    assert admin.post("/api/admin/shift-profiles", json={"name": "Expert", "config": cfg}).status_code == 409
    off = d["profiles"][2]
    admin.put(f"/api/admin/shift-profiles/{off['id']}", json={**off, "enabled": False})
    admin.post("/api/auth/logout")
    login(client, "tech", TECH_PW)
    assert client.get("/api/admin/shift-profiles").status_code == 403
    assert client.post("/api/shifts", json={"profile_id": off["id"]}).status_code == 404
    sid = client.post("/api/shifts", json={"profile_id": p["id"]}).json()["id"]
    assert client.post("/api/shifts", json={"profile_id": p["id"]}).status_code == 409  # one at a time
    with SessionLocal() as db:
        items = db.query(WorkItem).filter_by(shift_id=sid).all()
        assert sorted(i.kind for i in items) == ["chat", "steps", "steps"]
        assert all(i.content["difficulty"] in ("hard", "expert") for i in items if i.kind == "steps")
        assert all(i.content["difficulty"] == "Beginner" for i in items if i.kind == "chat")


def test_assigned_mode_is_the_only_one(admin, client):
    modes = admin.get("/api/admin/shift-profiles").json()["profiles"]
    with SessionLocal() as db:
        uid = db.query(User).filter_by(username="tech").one().id
    assert admin.put(f"/api/admin/technicians/{uid}/mode", json={"mode_id": modes[0]["id"]}).status_code == 204
    admin.post("/api/auth/logout")
    login(client, "tech", TECH_PW)
    assert [p["name"] for p in client.get("/api/shifts/profiles").json()] == ["Newbie"]
    assert client.post("/api/shifts", json={"profile_id": modes[1]["id"]}).status_code == 404
    assert client.post("/api/shifts", json={"profile_id": modes[0]["id"]}).status_code == 201


def test_time_targets_and_mood_come_from_the_mode(tech, labs):
    sid = begin_shift(steps=3, server=1, chat=1, alert=1, ticket_mood="furious", chat_mood="furious", ticket_reply=4, ticket_resolve=9,
                      server_resolve=21, chat_reply=20, chat_resolve=7, alert_reply=2, alert_resolve=22)
    with SessionLocal() as db:
        for i in db.query(WorkItem).filter_by(shift_id=sid):
            reply, due = (i.reply_due_at - i.arrives_at).total_seconds(), (i.due_at - i.arrives_at).total_seconds() / 60
            assert (reply, due) == {"steps": (120, 9), "server": (120, 21), "chat": (20, 7), "alert": (120, 22)}[i.kind]
            if i.kind == "steps":
                assert "extremely_angry" in i.content["personality"] and i.priority == "urgent"
            if i.kind == "chat":
                assert i.state["stage"] == 3
        calm = begin_calm(db)
        assert not any(planner.UPSET & set(i.content["personality"]) for i in calm)


def begin_calm(db):
    db.query(Shift).update({"status": "completed"})
    db.commit()
    return db.query(WorkItem).filter_by(shift_id=begin_shift(steps=10, ticket_mood="calm")).all()


def test_every_alert_is_a_known_scenario(admin):
    admin.post("/api/admin/scenarios/seed")
    slugs = {s["slug"] for s in admin.get("/api/admin/scenarios").json()}
    assert set(ALERTS) <= slugs


# --- tickets ---

def test_steps_ticket_client_chases_and_answer_is_scored(tech):
    sid = begin_shift(steps=1)
    t = view(tech, sid)["items"][0]
    assert t["status"] == "open" and t["findings"] and "result" not in t and "match_value" not in json.dumps(t)
    tick(sid, 16)  # past every first-reply target
    t = view(tech, sid)["items"][0]
    assert t["nudges"] == 1 and t["messages"][-1]["sender"] == "customer" and t["unread"]
    act(tech, sid, t, "reply", 422, body="ok")
    act(tech, sid, t, "reply", body="Thank you for your patience, I am checking this now. I will update you in 15 minutes.")
    t = view(tech, sid)["items"][0]
    assert t["status"] == "answered"
    with SessionLocal() as db:
        i = db.get(WorkItem, t["id"])
        assert i.next_nudge_at - i.first_reply_at == timedelta(minutes=15)  # the client waits as long as promised
        engine.advance(db, sid, i.next_nudge_at + timedelta(seconds=1))
    t = view(tech, sid)["items"][0]
    assert t["status"] == "customer_reply" and "15 minutes" in t["messages"][-1]["body"]
    act(tech, sid, t, "resolve", body="Hello, I am sorry for the trouble. " + " ".join(t["findings"]) + " Kind regards, Support")
    s = view(tech, sid)
    assert s["status"] == "completed" and s["end_reason"] == "all work done"
    t = s["items"][0]
    assert t["outcome"] == "resolved" and t["quality"] > 40 and t["result"]["categories"] and s["score"] == t["score"]
    act(tech, sid, t, "reply", 409, body="one more thing")


def test_unanswered_work_scores_nothing(tech):
    sid = begin_shift(steps=2, chat=1)
    tick(sid, 60)
    s = view(tech, sid)
    assert s["status"] == "completed" and s["score"] == 0 and s["passed"] is False
    assert {i["outcome"] for i in s["items"]} == {"missed"} and s["summary"]["lost_chats"] == 1


def client_turn(sid, iid):
    """The client writes the message that is due."""
    with SessionLocal() as db:
        i = db.get(WorkItem, iid)
        assert i.state["client_at"], "the client has nothing to say"
        engine.advance(db, sid, engine.datetime.fromisoformat(i.state["client_at"]))


@pytest.mark.parametrize("level", ["easy", "mixed", "hard"])
def test_ticket_goes_back_and_forth(tech, level):
    sid = begin_shift(steps=1, steps_level=level, ticket_questions=4)
    get = lambda: view(tech, sid)["items"][0]
    t = get()
    act(tech, sid, t, "resolve", body="Hello, we found the problem and it is fixed now. Kind regards")
    assert get()["status"] == "answered" and get()["solution_sent"]  # not closed: the client reads it first
    asked = 0
    while True:
        client_turn(sid, t["id"])
        t = get()
        if t["status"] == "closed":
            break
        assert t["status"] == "customer_reply" and t["unread"]
        with SessionLocal() as db:
            asks = [a for a in db.get(WorkItem, t["id"]).state["asks"] if not a.get("done")]
        asked += len(asks)
        assert asks
        # an answer that says everything the client wants to know
        with SessionLocal() as db:
            rules = " ".join(alt.split("|")[0].strip("*") for a in asks for _, v in a.get("rules", []) for alt in v.split("\n"))
            rules += ". " + ". ".join(e for a in asks if a.get("rules") for e in a["expected"])
        terms = " ".join(f"{a['term']} is a part of the server." for a in asks if a["kind"] == "term")
        act(tech, sid, t, "reply", body=f"It happened because of a wrong setting and we changed it to prevent it again. {rules}. {terms}")
    s = view(tech, sid)
    t = s["items"][0]
    assert s["status"] == "completed" and t["outcome"] == "resolved" and t["messages"][-1]["sender"] == "customer"
    assert len(t["result"]["asks"]) == asked >= 4 and all(a["percent"] >= 50 for a in t["result"]["asks"])


def test_ignored_question_is_repeated_once_and_costs_points(tech):
    sid = begin_shift(steps=1, steps_level="easy", ticket_questions=1)
    t = view(tech, sid)["items"][0]
    act(tech, sid, t, "resolve", body="Hello, it is working again now. Kind regards")
    client_turn(sid, t["id"])
    question = view(tech, sid)["items"][0]["messages"][-1]["body"]
    act(tech, sid, t, "reply", body="Please give me 10 minutes to look this up.")
    with SessionLocal() as db:
        i = db.get(WorkItem, t["id"])
        assert not i.state["client_at"] and i.next_nudge_at > engine.clock() + timedelta(minutes=9)  # they wait
    act(tech, sid, t, "reply", body="Have a nice day everyone")
    client_turn(sid, t["id"])
    t = view(tech, sid)["items"][0]
    assert question in t["messages"][-1]["body"] or t["second_issue"]
    act(tech, sid, t, "reply", body="Have a nice evening everyone")
    client_turn(sid, t["id"])
    t = view(tech, sid)["items"][0]
    assert t["status"] == "closed" and t["result"]["asks"][0]["percent"] == 0


def test_long_message_holds_several_questions(tech):
    import random
    sid = begin_shift(steps=1, steps_level="hard", ticket_questions=5)
    from app.services.shifts import dialogue
    with SessionLocal() as db:
        i = db.query(WorkItem).filter_by(shift_id=sid).one()
        body, asks = dialogue.compose(i, "long", "It is fixed.", random.Random(1))
    assert len(body.split()) > 90 and len(asks) == 2 and all(a["q"] in body for a in asks)


def test_client_rates_response_and_resolution(tech):
    sid = begin_shift(steps=2, chat=1)
    good, bad = _until(tech, sid, "steps")
    act(tech, sid, good, "resolve", body="Hello, I am sorry for the trouble and I understand how important this is. " + " ".join(good["findings"])
        + " Everything is working again now. I will keep monitoring it and update you tomorrow. Kind regards, Support")
    act(tech, sid, bad, "resolve", body="This is not our problem, calm down.")
    items = {i["id"]: i for i in view(tech, sid)["items"]}
    good, bad = items[good["id"]]["rating"], items[bad["id"]]["rating"]
    assert good["stars"] >= 4 and "found and solved" in good["comment"]
    assert bad["stars"] <= 2 and "not solved" in bad["comment"] and "spoken to" in bad["comment"]
    tick(sid, 60)
    s = view(tech, sid)
    chat = next(i for i in s["items"] if i["kind"] == "chat")
    assert chat["rating"]["stars"] == 1 and chat["rating"]["comment"] == "Nobody ever answered me. Very disappointing."
    assert 1 < s["summary"]["rating"] < 4


def test_a_finding_told_word_for_word_counts():
    from app.services.written import matching, quotes
    points = [p for c in planner.cases() for p in c["resolution_points"]]
    missed = [p["description"] for p in points if not matching.match(p["match_method"], p["match_value"], p["description"]).passed
              and not quotes(p["description"], f"Hello, {p['description']}. Kind regards")]
    assert len(missed) < 0.01 * len(points), missed
    assert not quotes("Permissions were set to 700 on ~/.ssh and 600 on authorized_keys", "Permissions were changed, please try again")


def test_same_work_is_rated_by_character():
    from types import SimpleNamespace as N
    from app.services.shifts import reviews
    at = engine.clock()

    def stars(character, nudges=0, quality=80, timeliness=80):
        return reviews.rate(N(result={"late": False}, content={"character": character}, outcome="resolved", quality=quality, timeliness=timeliness,
                              first_reply_at=at, reply_due_at=at, nudges=nudges, state={"asks": []}, kind="steps", shift=N(config={})))
    assert stars("helpful")["stars"] == 5 > stars("simple")["stars"] == 4 and stars("demanding", quality=60)["stars"] == 3
    assert stars("impatient", timeliness=30)["stars"] < stars("thorough", timeliness=30)["stars"]
    again = stars("simple", nudges=3)
    assert again["stars"] == 3 and "far too many times" in again["comment"] and stars("helpful", nudges=2)["stars"] == 5


def test_qa_checks_are_separate_from_the_client(tech):
    sid = begin_shift(steps=1)
    t = view(tech, sid)["items"][0]
    act(tech, sid, t, "resolve", body="Hello, " + " ".join(t["findings"]) + " Kind regards, Support")
    s = view(tech, sid)
    qa = {c["key"]: c for c in s["items"][0]["result"]["qa"]}
    assert set(qa) == {"response", "resolution", "language", "wording"} and all(c["passed"] for c in qa.values()), qa
    assert s["summary"]["qa"]["resolution"] == {"label": "Correct resolution given", "passed": 1, "count": 1} and s["complaints"] == []


def test_owner_files_complaints(tech):
    sid = begin_shift(steps=2, chat=2)
    t = view(tech, sid)["items"][0]
    escalate(tech, sid, t, "decision", "Please solve this ticket for me, I don't know what to do")
    assert [c["kind"] for c in view(tech, sid)["complaints"]] == ["escalation"]  # at once
    tick(sid, 60)
    s = view(tech, sid)
    kinds = [c["kind"] for c in s["summary"]["complaints"]]
    assert kinds.count("handling") == 4 and kinds.count("escalation") == 1 and kinds.count("delay") == 1
    assert "4 of 4 first responses" in s["complaints"][-1]["text"]


def test_owner_asks_about_the_delay(tech):
    from app.services.shifts import owner
    sid = begin_shift(chat=4, owner=1)
    tick(sid, 58)
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        o = next(i for i in s.items if i.kind == "owner")
        o.state = {}
        assert owner.topic(s, o, engine.clock(), __import__("random").Random(1)) == ("delay", None)
        assert "4 of 4" in owner.opening("delay", None, "normal", __import__("random"), (4, 4))


# --- the owner ---

def owner_of(s):
    return next(i for i in s["items"] if i["kind"] == "owner")


def test_owner_complains_about_a_neglected_ticket(tech):
    sid = begin_shift(steps=1, owner=1)
    tick(sid, 55)
    s = view(tech, sid)
    o, t = owner_of(s), next(i for i in s["items"] if i["kind"] == "steps")
    assert t["number"] in o["messages"][0]["body"] and o["status"] == "customer_reply"
    act(tech, sid, o, "reply", body="Hello Raymond")
    assert owner_of(view(tech, sid))["status"] == "customer_reply"  # that was no answer
    act(tech, sid, o, "reply", body=f"I am sorry, {t['number']} had to wait because I was busy with an urgent alert. I will answer the client now.")
    o = owner_of(view(tech, sid))
    assert o["outcome"] == "resolved" and o["rating"] is None
    with SessionLocal() as db:
        assert db.get(WorkItem, o["id"]).quality == 100


@pytest.mark.parametrize("does_it", [True, False])
def test_owner_checks_that_the_task_was_done(tech, does_it):
    from app.services.shifts import owner
    sid = begin_shift(steps=1, owner=1)
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        o, t = (next(i for i in s.items if i.kind == k) for k in ("owner", "steps"))
        assert owner.topic(s, o, s.started_at, __import__("random").Random(1)) == ("priority", t)
        o.arrives_at = s.started_at
        db.commit()
    s = view(tech, sid)
    o, t = owner_of(s), next(i for i in s["items"] if i["kind"] == "steps")
    act(tech, sid, o, "reply", body="Yes, I will do it right away.")
    if does_it:
        act(tech, sid, t, "reply", body="Hello, I am looking into this for you now.")
    with SessionLocal() as db:
        engine.advance(db, sid, engine.clock() + timedelta(minutes=6))
    s = view(tech, sid)
    assert owner_of(s)["outcome"] == ("resolved" if does_it else "ended")
    assert ("answered" if does_it else "disappointed") in owner_of(s)["messages"][-1]["body"]


def test_owner_wants_the_right_number():
    from app.services.shifts import owner
    s = Shift(items=[WorkItem(id=n, kind="steps", status="open", subject=f"Problem {n}", customer_name=f"Client{n} X", content={}) for n in (1, 2, 3)])
    assert owner.check("summary", s, None, "We have 3 open, I am working on T-10002 first") == {"count", "ref"}
    assert owner.check("summary", s, None, "three tickets") == {"count"}
    assert owner.check("summary", s, None, "2 tickets, done in 3 minutes") == set()


def test_ignored_owner_gives_up_and_never_blocks_the_end(tech):
    sid = begin_shift(steps=1, owner=2)
    t = view(tech, sid)["items"][0]
    act(tech, sid, t, "resolve", body="Hello, everything is solved now. Kind regards")
    s = view(tech, sid)
    assert owner_of(s)["status"] == "customer_reply"  # no other work left: the owner comes at once
    with SessionLocal() as db:
        for n in range(1, 40):
            engine.advance(db, sid, engine.clock() + timedelta(minutes=n))
    s = view(tech, sid)
    assert s["status"] == "completed" and [i["outcome"] for i in s["items"] if i["kind"] == "owner"] == ["missed", "missed"]


# --- escalations ---

def business_ticket(tech, monkeypatch, n):
    from app.content.business import BUSINESS
    monkeypatch.setattr(planner, "BUSINESS", [BUSINESS[n]])
    sid = begin_shift(steps=1, business=1)
    t = view(tech, sid)["items"][0]
    act(tech, sid, t, "resolve", body="Hello, the problem is solved now. Kind regards")
    client_turn(sid, t["id"])
    t = view(tech, sid)["items"][0]
    assert t["messages"][-1]["body"] == BUSINESS[n]["q"]
    return sid, t


def escalate(c, sid, t, category, body, code=204):
    r = c.post(f"/api/shifts/{sid}/escalate", json={"item_id": t["id"], "category": category, "body": body})
    assert r.status_code == code, r.text
    return [i for i in view(c, sid)["items"] if i["kind"] == "owner"][-1] if code == 204 else None


def test_billing_escalation_is_decided_by_the_owner(tech, monkeypatch):
    sid, t = business_ticket(tech, monkeypatch, 0)
    act(tech, sid, t, "reply", body="I will check this with our billing team and get back to you.")
    e = escalate(tech, sid, t, "sales", "A client wants money, please help")
    assert e["status"] == "customer_reply" and "billing matter" in e["messages"][-1]["body"] and "invoice number" in e["messages"][-1]["body"]
    escalate(tech, sid, t, "billing", "again", 409)
    act(tech, sid, e, "reply", body="Invoice 20817 over 49 EUR was charged twice, they want a refund.")
    e = [i for i in view(tech, sid)["items"] if i["kind"] == "owner"][-1]
    assert e["outcome"] == "resolved" and "Refund the 49 EUR" in e["messages"][-1]["body"]
    act(tech, sid, t, "reply", body="We refund the 49 EUR, you will have it in 3 to 5 working days.")
    client_turn(sid, t["id"])
    s = view(tech, sid)
    t, e = s["items"][0], s["items"][1]
    assert t["result"]["asks"][0]["percent"] == 100 and {c["key"]: c["points"] for c in e["result"]["categories"]} == {"case": 40, "category": 0, "info": 20}


def test_owner_sends_it_on_to_management(tech, monkeypatch):
    sid, t = business_ticket(tech, monkeypatch, 4)
    text = "They want to move 4 more servers here and ask for a discount for 3 years."
    e = escalate(tech, sid, t, "management", text)
    assert e["outcome"] == "ended" and "Raymond" in e["messages"][-1]["body"]  # not without the owner
    e = escalate(tech, sid, t, "sales", text)
    assert e["outcome"] == "resolved" and "escalate it to management" in e["messages"][-1]["body"]
    e = escalate(tech, sid, t, "management", text)
    assert e["customer_name"] == "Management" and e["status"] == "answered"
    with SessionLocal() as db:
        engine.advance(db, sid, engine.clock() + timedelta(seconds=90))
    e = [i for i in view(tech, sid)["items"] if i["kind"] == "owner"][-1]
    assert e["outcome"] == "resolved" and "15 percent" in e["messages"][-1]["body"]


def test_wrong_escalation_and_promise_without_approval(tech, monkeypatch):
    sid = begin_shift(steps=1)
    t = view(tech, sid)["items"][0]
    e = escalate(tech, sid, t, "decision", "Please solve this ticket for me, I don't know what to do")
    assert e["outcome"] == "ended" and "your job" in e["messages"][-1]["body"]
    with SessionLocal() as db:
        assert db.get(WorkItem, e["id"]).quality == 0
        engine.end(db, sid, "test")
    sid, t = business_ticket(tech, monkeypatch, 0)
    act(tech, sid, t, "reply", body="Of course, you will get a full refund today.")
    client_turn(sid, t["id"])
    s = view(tech, sid)
    assert s["items"][0]["result"]["asks"][0]["unapproved"] and s["summary"]["unapproved"] == 1


def test_every_business_request_can_be_escalated():
    from app.content.business import BUSINESS
    from app.services.shifts import dialogue, escalation
    for b in BUSINESS:
        assert not escalation.missing(b, b["q"]), b["q"]  # everything the owner wants to know is in the client's message
        assert escalation.missing(b, "The client has a request, please decide."), b["q"]
        assert dialogue.grade({"kind": "business", "rules": [["any_of", b["tell"]]]}, b["decision"]) == 1, b["q"]


# --- chats ---

def test_chat_rings_client_gives_up(tech):
    sid = begin_shift(chat=1, steps=1)
    chat = next(i for i in _until(tech, sid, "chat"))
    assert chat["status"] == "ringing" and chat["subject"] == "Live chat"  # the title would give the cause away
    act(tech, sid, chat, "reply", 409, body="Hello, how can I help?")
    act(tech, sid, chat, "accept")
    with SessionLocal() as db:
        at = db.get(WorkItem, chat["id"]).first_reply_at
        for n in range(1, 40):
            engine.advance(db, sid, at + timedelta(seconds=15 * n))
    chat = next(i for i in view(tech, sid)["items"] if i["kind"] == "chat")
    assert chat["outcome"] == "left" and "still there" in chat["messages"][1]["body"]


def _until(c, sid, kind):
    """Moves the shift's work to now and returns the items of a kind."""
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        for i in s.items:
            if i.status == "scheduled":
                d = i.arrives_at - s.started_at
                i.arrives_at, i.reply_due_at, i.due_at = i.arrives_at - d, i.reply_due_at - d, i.due_at - d
        db.commit()
    return [i for i in view(c, sid)["items"] if i["kind"] == kind]


def test_every_chat_can_be_solved(tech):
    from datetime import datetime, timezone
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for sc in CHATS:
        f, st = sc["facts"], chat_engine.new_state(sc["facts"])
        for card in list(f["evidence"].values())[:f["minimum_evidence"]]:
            chat_engine.reply(f, st, f"Can you provide a detail about {card['triggers'][0]}?", t0, t0)
            assert st["status"] == "active", sc["title"]
        chat_engine.reply(f, st, f"I recommend {f['solution_terms'][0]}; we should prevent recurrence and document ticket notes.", t0, t0)
        chat_engine.reply(f, st, f"The root cause is {f['diagnosis_terms'][0]}.", t0, t0)
        assert st["status"] == "completed", sc["title"]
        assert chat_engine.assess(f, st)["total"] >= 60, sc["title"]


def test_hold_is_an_update_not_a_question():
    f, st = CHATS[0]["facts"], chat_engine.new_state(CHATS[0]["facts"])
    from datetime import datetime, timezone
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    chat_engine.reply(f, st, "Please give me 5 minutes to go through the logs.", t0, t0, hold=True)
    assert st["asked"] == [] and [e["type"] for e in st["events"]] == ["status_update"]


@pytest.mark.parametrize("text,minutes", [
    ("I will update you in 10 minutes.", 10), ("Give me 5-10 min please", 10), ("I need a few minutes to check", 3),
    ("The site was down in the last 10 minutes", None), ("It failed 5 minutes ago", None), ("I am checking the logs", None),
    ("Please hold on for 2 minutes", 2)])
def test_promised_minutes(text, minutes):
    assert engine.promised_minutes(text) == minutes


# --- Docker repairs ---

def test_alert_opens_a_server_and_is_repaired(tech, labs):
    sid = begin_shift(alert=1)
    s = view(tech, sid)
    a = s["items"][0]
    assert a["status"] == "firing" and a["runbook"] == ""
    host = next(h for h in s["hosts"] if h["host"] == a["host"])
    assert host["state"] == "critical" and host["item_id"] == a["id"] and sum(h["state"] == "ok" for h in s["hosts"]) >= 5
    act(tech, sid, a, "server", 409)  # acknowledge first
    act(tech, sid, a, "accept")
    act(tech, sid, a, "resolve", 409, body="restarted the service and checked it")  # nothing was repaired
    act(tech, sid, a, "server")
    a = view(tech, sid)["items"][0]
    assert a["server"]["status"] == "queued" and a["runbook"]
    set_attempt(a["attempt_id"], status="ready", started_at=engine.clock(), deadline_at=engine.clock() + timedelta(hours=5))
    s = view(tech, sid)
    assert s["items"][0]["server"]["deadline_at"] == s["ends_at"]  # never longer than the shift
    act(tech, sid, a, "resolve", body="nginx was stopped and disabled; started and enabled it, the site answers again")
    assert labs == [a["attempt_id"]]
    s = view(tech, sid)
    assert s["status"] == "completed" and s["score"] >= 98 and all(c["passed"] for c in s["items"][0]["result"]["qa"])


def test_one_server_at_a_time_and_failed_lab_does_not_count(tech, labs):
    sid = begin_shift(server=2, servers_at_once=1)
    first, second = _until(tech, sid, "server")
    act(tech, sid, first, "server")
    act(tech, sid, second, "server", 409)
    first = next(i for i in view(tech, sid)["items"] if i["id"] == first["id"])
    set_attempt(first["attempt_id"], status="failed", ended_at=engine.clock())
    first = next(i for i in view(tech, sid)["items"] if i["id"] == first["id"])
    assert first["outcome"] == "lab_failed"
    act(tech, sid, second, "server")
    second = next(i for i in view(tech, sid)["items"] if i["id"] == second["id"])
    set_attempt(second["attempt_id"], status="ready", started_at=engine.clock(), deadline_at=engine.clock())
    assert tech.post(f"/api/shifts/{sid}/end").json()["status"] == "completed"
    s = view(tech, sid)
    assert labs == [second["attempt_id"]] and s["summary"]["items"] == 2
    done = {i["id"]: i for i in s["items"]}
    assert done[first["id"]]["score"] is None and done[second["id"]]["quality"] == 80  # repaired, but the client was never told


def test_desk_open_keeps_the_server_alive(tech, labs):
    sid = begin_shift(alert=1)
    a = view(tech, sid)["items"][0]
    act(tech, sid, a, "accept")
    act(tech, sid, a, "server")
    aid = view(tech, sid)["items"][0]["attempt_id"]
    old = engine.clock() - timedelta(minutes=30)
    set_attempt(aid, status="ready", started_at=old, last_seen_at=old, deadline_at=engine.clock() + timedelta(minutes=10))
    view(tech, sid)
    with SessionLocal() as db:
        assert engine.clock() - db.get(TrainingAttempt, aid).last_seen_at < timedelta(minutes=1)


def test_cpu_alert_shows_on_the_graph():
    now = engine.clock()
    item = WorkItem(id=1, kind="alert", status="firing", arrives_at=now - timedelta(minutes=5),
                    content={"host": "metrics01", "check": "CPU load", "severity": "critical", "output": "CPU at 100%"})
    h = next(h for h in monitoring.hosts([item], now) if h["host"] == "metrics01")
    assert h["cpu"][-1] >= 90 > h["cpu"][0]


def test_right_order_counts_the_most_urgent_first():
    t = engine.clock()
    m = lambda n: t + timedelta(minutes=n)
    low = WorkItem(kind="steps", priority="low", arrives_at=t, first_reply_at=m(3), closed_at=m(9))
    urgent = WorkItem(kind="alert", priority="urgent", arrives_at=m(1), first_reply_at=m(4), closed_at=m(9))
    last = WorkItem(kind="chat", priority="urgent", arrives_at=m(5), first_reply_at=m(6), closed_at=m(9))
    from app.services.shifts.scoring import right_order
    assert right_order([low, urgent, last]) == (0, 1)  # the ticket was answered while the alert was waiting
    urgent.first_reply_at = m(2)
    assert right_order([low, urgent, last]) == (1, 1)


# --- access and the administrator's view ---

def test_admin_watches_and_reviews(client, make_user):
    sid = begin_shift(steps=1, chat=1)
    make_user("other")
    login(client, "other", TECH_PW)
    assert client.get(f"/api/shifts/{sid}").status_code == 404
    client.post("/api/auth/logout")
    login(client, "admin", "admin-password-1")
    row = client.get("/api/admin/shifts").json()[0]
    assert row["technician"] == "tech" and row["live"] == {"tickets": 1, "chats": 0, "alerts": 0, "waiting": 1}
    t = view(client, sid)["items"][0]
    assert client.post(f"/api/shifts/{sid}/items/{t['id']}/reply", json={"body": "I am the administrator"}).status_code == 403
    assert client.post(f"/api/admin/shifts/{sid}/end").json()["status"] == "completed"
    p = next(r for r in client.get("/api/admin/performance").json() if r["technician"] == "tech")
    assert p["shifts"] == 1 and p["passed"] == 0 and len(p["trend"]) == 1 and p["replies_on_time"] == 0


def test_language_rules_deduct_in_updates_too():
    assert written.conduct("Please calm down, this is not our problem.")
    assert not written.conduct("I am sorry for the trouble, I am checking the server now.")


def test_plan_prefers_new_work_and_fits_the_level(tech):
    seen = set()
    for _ in range(3):
        sid = begin_shift(steps=20, steps_level="easy")
        with SessionLocal() as db:
            keys = {i.content_key for i in db.query(WorkItem).filter_by(shift_id=sid)}
            assert len(keys) == 20 and not keys & seen
            seen |= keys
            engine.end(db, sid, "test")
            s = db.get(Shift, sid)
            s.status = "completed"
            # ended early: only what had arrived stays, the rest would come back; keep the keys as seen
            for k in keys - {i.content_key for i in s.items}:
                s.items.append(WorkItem(kind="steps", content_key=k, subject=k, status="closed", arrives_at=s.started_at,
                                        reply_due_at=s.started_at, due_at=s.started_at))
            db.commit()
    assert len(planner.cases()) == 410


# --- frequency, limits and reviews ---

def arrivals(sid):
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        return {k: sorted(round((i.arrives_at - s.started_at).total_seconds() / 60) for i in s.items if i.kind == k) for k in ("steps", "server", "chat", "alert")}


def test_admin_sets_how_often_work_comes(tech, labs):
    got = arrivals(begin_shift(steps=4, server=1, chat=2, alert=1, ticket_every=8, chat_every=20, alert_every=10))
    assert sorted(got["steps"] + got["server"]) == [0, 8, 16, 24, 32] and got["server"] == [16]
    assert got["chat"] == [10, 30] and got["alert"] == [5]


def test_frequency_must_fit_into_the_shift():
    with pytest.raises(ValueError, match="6 of them do not fit into 60 minutes. Choose 9 or less"):
        profiles.clean({"steps": 5, "server": 1, "ticket_every": 15, "minutes": 60})
    assert profiles.clean({"alert": 0, "alert_every": 120})["alert_every"] == 120


def test_next_ticket_waits_until_there_is_room(tech):
    sid = begin_shift(steps=3, chat=1, ticket_every=5, chat_every=4, tickets_open=2, cancel_after=0)
    tick(sid, 20)
    items = view(tech, sid)["items"]
    assert [i["kind"] for i in items].count("steps") == 2 and [i["kind"] for i in items].count("chat") == 1
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        engine.close(next(i for i in s.items if i.kind == "steps"), "missed", s.started_at + timedelta(minutes=20))
        db.commit()
    tick(sid, 21)
    with SessionLocal() as db:
        s = db.get(Shift, sid)
        last = max((i for i in s.items if i.kind == "steps"), key=lambda i: i.arrives_at)
        assert last.status == "open" and last.arrives_at == s.started_at + timedelta(minutes=21)
        assert last.reply_due_at > last.arrives_at and last.due_at - last.arrives_at == timedelta(minutes=25)


def test_admin_reviews_what_was_handled(admin, client):
    sid = begin_shift(steps=1, chat=1, chat_every=1)
    tick(sid, 2)
    assert admin.get("/api/admin/work").json() == []
    tick(sid, 61)
    assert {w["type"] for w in admin.get("/api/admin/work").json()} == {"ticket", "chat"}
    work = admin.get("/api/admin/work?kind=ticket").json()
    assert len(work) == 1 and work[0]["shift_id"] == sid and work[0]["outcome"] == "missed"
    assert admin.put(f"/api/admin/work/{work[0]['id']}/review", json={"comment": " Answer sooner. "}).status_code == 200
    assert [w["type"] for w in admin.get("/api/admin/work?reviewed=false").json()] == ["chat"]
    login(client, "tech", "tech-password-1")
    seen = next(i for i in view(client, sid)["items"] if i["id"] == work[0]["id"])
    assert seen["review"]["comment"] == "Answer sooner."
    assert client.get("/api/admin/work").status_code == 403
