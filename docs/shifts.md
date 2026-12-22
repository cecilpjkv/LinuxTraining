# Shifts: the mock support desk

A shift is a timed round of support work for a fictional hosting company. Tickets, live chats, monitoring alerts and
the company owner arrive in parallel, and the technician has to decide what comes first. It is the start page after
login; the single labs are still there under *Practice labs*.

## What arrives

| Work | What the technician does |
|---|---|
| Steps ticket | reads the findings and answers in writing; the client comes back with doubts, another problem or a long message |
| Server ticket | opens the Docker server, repairs it in the terminal and tells the client |
| Live chat | answers quickly, asks the right questions, solves it; a client who waits too long leaves |
| Monitoring alert | acknowledges it, opens the Docker server, repairs it and leaves a handover note |
| The owner, Raymond Cole | answers his questions and complaints and does the tasks he gives |
| Escalation | asks the owner to decide a billing, sales or other business request of a client, and tells the client the result |

Every item has a time limit for the first response and for the resolution. Clients who hear nothing ask for updates,
sooner when their frustration is set higher, and rate tickets and chats at the end.

**Escalations.** The owner wants the numbers, dates and the client's wish. He complains when something is missing, when
the kind is wrong, or when the technician should have solved the matter alone. Some cases he sends on to management:
the technician then escalates the same case to *Management*. Promising a client money or an exception without asking
is recorded as "Decided without asking the owner" and earns a complaint.

## Administration

- **Modes**: Newbie, Beginner, Learner, Trainee, Tech and Expert are created at the first start and can be changed,
  switched off or deleted; *Add a mode* starts from the one on screen. A mode sets the length, how much work arrives and how close together, the difficulty per
  kind of work, response and resolution times, client frustration and character, the owner, and how many servers may run at once.
  Changes apply to shifts started afterwards.
- **Shifts**: running shifts (*Watch* shows the technician's desk read-only) and finished ones with every conversation.
- **Performance**: results per technician, and the mode each of them has to work in (or their own choice).

The limits under *Settings* (labs at once, weight, queue) apply to shift servers too. Time spent waiting for a free lab
slot is not counted against the technician. If a lab cannot be started, that item does not count.

## Three opinions about the same work

1. **Internal QA** decides whether a shift is passed. Every item is worth 70 % quality and 30 % timeliness; server
   tickets and alerts count double. The check list per item says what was right: initial response in time, correct
   resolution, server fixed, language correct, client's questions answered (a check is passed from 70 %).
2. **Client rating**, one to five stars with a comment. It depends on quality and speed, but also on the client's
   character: *simple*, *helpful* (forgiving), *thorough*, *impatient* (speed first) or *demanding*. A client who has to
   write again too often takes a star off. Alerts and the owner give no stars.
3. **Owner's complaints**: badly handled tickets and chats, wrong or incomplete escalations, promises made without
   asking, and overall delay (at least three late items and a third of the work). They show on the desk during the
   shift, in the result and under *Performance*. They do not lower the QA score.

A mode can fix the client character or mix them. With angry clients (*Client frustration*) the mix gets harder.

Quality comes from `verify.sh` for labs and from word rules for written answers, so no outside service is used. The
rules recognise expected facts and wording; they do not understand free text the way a person does. Read the
conversation in the shift review before you judge somebody by a score.

## Changing the content

The content is part of the code, in `backend/app/content/`. There is no editor for it in the admin interface; rebuild
the backend after a change.

| File | Content |
|---|---|
| `cases/*.json` | steps tickets (from the TrainingResponsesSE project) |
| `chats.py` | live chats (from the mockchat project) |
| `alerts.py` | which lab scenarios can fire as an alert: host, check, severity, output |
| `followups.py` | what clients ask back |
| `business.py` | billing, sales and decision requests, and what the owner or management decides |
| `ratings.py`, `characters.py` | rating comments; the client characters, their patience and strictness |

Server tickets and alerts use the enabled scenarios of `scenarios/`. A scenario switched off under *Scenarios* is not
used. To let a new scenario fire as an alert, add its slug to `alerts.py`.

## Code

`services/shifts/planner.py` draws the work when a shift starts, `engine.py` moves it on (every scheduler tick and every
request), `dialogue.py`, `owner.py` and `escalation.py` hold the conversations, `scoring.py` the QA
score, `reviews.py` the check list, ratings and complaints.
`services/chat_engine.py` runs the live chats and `services/written/` grades written answers. The API is `api/shifts.py`.
