"""What ticket clients write back. {q} is a question, {msg} the client's own problem, {term} a word the technician used."""

TERM = ["You mentioned \"{term}\". Sorry, but what is that exactly, and do I have to do something about it?",
        "I don't understand the part about \"{term}\". Can you explain it in simple words?",
        "What do you mean by \"{term}\"? Is that something on my side or on yours?"]

# about a part of the solution the technician has not explained yet, by its category
POINT = {
    "technical": ["Thanks, but what exactly was wrong and what did you do about it? I have to explain it to my manager.",
                  "I still have a doubt. Could you tell me in more detail what you found and what was changed?"],
    "next_step": ["OK. And what should happen next, so that we don't have the same problem again in a month?",
                  "One doubt: is there anything you recommend we do from here?"],
}

# server tickets: (kind, question)
SERVER = [("cause", "Good to hear. But what was the cause? Did somebody on our side do something wrong?"),
          ("cause", "My manager wants to know why this happened. Can you explain it in a way I can forward?"),
          ("prevent", "Can this happen again? What did you do to prevent it?"),
          ("prevent", "Will it still work after the next reboot or update? I don't want to write to you again next week.")]

NEW_ISSUE = ["While I have you, there is something else. {msg}",
             "Also, a different problem, I hope you can look at it in the same ticket. {msg}",
             "One more thing that has nothing to do with this. {msg}"]

LONG_START = [
    "Hi again. Sorry for the long message, but I want to give you the whole picture, because every time I write to support I have to start from zero. "
    "We are a small company and I look after the website and the server next to my normal job, so I am not always sure which details matter. "
    "The person who set everything up left in spring and there is hardly any documentation, only a few notes and some passwords.",
    "Hello, I talked to my colleagues about your answer and now we have more questions than before. "
    "One of them says it has always been like this, another one is sure that it started after the last update, and our old agency told us to simply restart everything, which we did twice. "
    "It was better for about an hour and then we had the same picture again, so please don't tell us to restart it a third time.",
    "Good day. Before you continue I would like to explain our situation, because it is more complicated than one sentence. "
    "We have a campaign running since Monday, the newsletter went out to about nine thousand people, and since then my phone does not stop ringing. "
    "Half of the callers can't tell me what they see, the other half send me screenshots I don't understand.",
]
LONG_MIDDLE = ["Anyway, that is the background. What I really need to know is the following.",
               "I know this is a lot of text. My questions are these.",
               "Please read to the end, because I need an answer to all of this."]
LONG_END = ["Please answer every point, I have to report to my boss today.",
            "Sorry again for the long text, and thank you for reading it.",
            "I am in meetings all afternoon, so one complete answer would help me more than five short ones."]
LONG_OPENING = [
    "Hello support team,\n\nI hope I am writing to the right department, last time I was sent from one person to the next. "
    "We have been a customer for about six years and normally everything works, so I don't know your process very well. "
    "I already tried a few things that I found on the internet, cleared my browser and asked a friend who knows computers, but nothing changed.\n\n{msg}\n\n"
    "I don't know if it matters, but we also changed our office internet two weeks ago and a colleague works from home now. "
    "If you need any passwords or screenshots just tell me what exactly, I am not technical.",
    "Hi,\n\nfirst some background, because I think it is important. We moved to you last year from another provider, and the migration was done by a freelancer we can no longer reach. "
    "Since then small things happen from time to time and we usually live with them, but not this time.\n\n{msg}\n\n"
    "My colleague thinks it is the server, I think it is something we clicked, and our partner says it is normal. "
    "Could you please find out who is right and tell me what you did, step by step?",
]

AGAIN = ["Thank you, but that does not answer my question. {q}", "I think you missed what I asked: {q}", "Sorry, I still don't have an answer to this. {q}"]
THANKS = {"calm": ["Thank you very much, that answers everything. You can close the ticket.", "Perfect, thanks for your patience with me!"],
          "normal": ["Thanks, that's all I needed. You can close this.", "OK, understood. Thank you for the help."],
          "tense": ["Fine, that's clear now. Please close the ticket.", "All right. I hope it stays that way. Thanks."],
          "furious": ["Finally. Close the ticket, and I don't want to see this problem again.", "OK. That took far too long, but it's solved."]}

# Tickets that start with too little information: how the client hands over what they were asked for.
INFO_START = ["Here is what you asked for.", "Okay, I had a look.", "Sure.", "I hope this is what you need."]
INFO_MORE = "I have to look for the rest, one moment please."
INFO_AGAIN = "I already sent you that:"
INFO_UNCLEAR = ["I'm not sure what you need from me. What exactly should I send you?", "Sorry, I don't understand the question. What do you want to know?"]
INFO_MISSING = "How can this be solved? You did not even ask me what exactly happens, and it is still the same here. What do you need to know from me?"

# A client whose problem is not solved in time, and one whose server is still broken after the closing message.
CANCEL_WARNING = ["My problem is still not fixed. If this is not solved in the next {m} minutes, I will cancel.",
                  "It is still not working! You have {m} minutes, then I will cancel everything."]
CANCEL = ["It is still not fixed. I will cancel it and look for another provider. Please close this {what}.",
          "That was enough time. I am cancelling my contract, you can close this {what}."]
CANCEL_BROKEN = "I just checked and it is still not fixed. I will cancel it. You can close this {what}."

# Replies that read like they were pasted from a chatbot, or that only an engineer understands.
STYLE = {
    "robotic": ["This reads like it was written by ChatGPT. I want an answer from a real person who has looked at my problem.",
                "Did a robot write this? Please tell me in your own words what is going on.",
                "I can ask an AI myself. Please answer me personally and about my case."],
    "technical": ["I don't understand a word of this. Can you please say it in simple words?",
                  "This is far too technical for me. What does it mean, and what do I have to do?",
                  "Sorry, I am not an engineer. Please explain this so that I can follow it."],
}

# A fix the technician claims without showing that it works.
PROOF_WANTED = ["You say it is fixed, but you show me nothing. How do I know that you did anything? Please send me a proof, a test result for example.",
                "Anybody can write that it is fixed. Can you show me that it works, with the result of a check?"]
NO_PROOF = ["Still no proof. You did not fix anything, you are lying to me. I will put that in my rating.",
            "So you have nothing to show. I think you never fixed it and you are lying to me. Close this, I will rate it like that."]
