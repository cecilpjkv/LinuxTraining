"""What kind of person a client is. It decides how patient they are and how they rate the same work.

speed      share of the rating that depends on speed; the rest is the quality of the help
bonus      percentage points they add to, or take off, what they experienced
follow_ups how often they may have to write again (chase, or repeat a question) before it costs a star
patience   how long they wait before they chase, compared to others"""

CHARACTERS = {
    "simple": {"label": "Simple", "about": "wants plain words and no fuss", "speed": 0.4, "bonus": 0, "follow_ups": 1, "patience": 1.0},
    "helpful": {"label": "Helpful", "about": "friendly and forgiving", "speed": 0.3, "bonus": 10, "follow_ups": 2, "patience": 1.3},
    "thorough": {"label": "Thorough", "about": "wants every question answered", "speed": 0.2, "bonus": 0, "follow_ups": 1, "patience": 1.0},
    "impatient": {"label": "Impatient", "about": "speed matters most", "speed": 0.7, "bonus": -5, "follow_ups": 1, "patience": 0.7},
    "demanding": {"label": "Demanding", "about": "hard to please", "speed": 0.5, "bonus": -10, "follow_ups": 0, "patience": 0.8},
}
BY_MOOD = {  # who turns up when the mode says "mixed"
    "calm": ["simple", "helpful", "helpful", "thorough"], "normal": ["simple", "helpful", "thorough", "impatient"],
    "tense": ["simple", "thorough", "impatient", "demanding"], "furious": ["impatient", "demanding"],
}
UPSET = ["impatient", "demanding"]  # clients whose ticket is already written in anger
