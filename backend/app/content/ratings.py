"""What clients write when they rate a ticket or chat: the reasons they had, then a closing line by the number of stars."""

REASONS = {
    "missed": "Nobody ever answered me.",
    "left": "I gave up because I was left waiting in the chat.",
    "no_proof": "The technician claimed that it was fixed and could not prove it. I was lied to.",
    "cancelled": "It was not fixed in time, so I cancelled.",
    "robotic": "The answers sounded like a chatbot and not like a person.",
    "technical": "The answers were too technical for me.",
    "unsolved": "My problem was not solved.",
    "partly": "The answer I got was incomplete.",
    "rude": "I did not like the way I was spoken to.",
    "slow_first": "It took far too long until somebody responded.",
    "follow_ups": "I had to write to you far too many times.",
    "late": "It took longer than it should to get this solved.",
    "unanswered": "Not all of my questions were answered.",
    "fast": "I got a quick first response.",
    "informed": "I always knew what was happening.",
    "solved": "The problem was found and solved.",
    "explained": "All my questions were answered in a way I could follow.",
}
CLOSING = {1: "Very disappointing.", 2: "I expected better support.", 3: "It was all right, but there is room to improve.",
           4: "Good support, thank you.", 5: "Excellent support, thank you!"}
