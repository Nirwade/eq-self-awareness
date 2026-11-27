"""Small, readable word lists. Deliberately simple: a first, testable version, not a final emotion model."""

STATE_WORDS: dict[str, tuple[str, ...]] = {
    "stress": ("stressed", "stress", "overwhelmed", "pressure", "swamped", "deadline", "burnt", "burned"),
    "anxiety": ("anxious", "worried", "nervous", "panicking", "scared", "afraid", "dread"),
    "sadness": ("sad", "down", "lonely", "hopeless", "empty", "crying", "depressed"),
    "anger": ("angry", "furious", "annoyed", "irritated", "frustrated", "mad"),
    "joy": ("happy", "excited", "glad", "thrilled", "proud", "relieved"),
    "calm": ("calm", "relaxed", "peaceful", "fine", "okay"),
}

INTENSIFIERS = {"very": 1.3, "so": 1.2, "really": 1.2, "extremely": 1.5, "totally": 1.3}
NEGATIONS = {"not", "no", "never", "n't", "isnt", "wasnt", "dont", "cant"}
SELF_REPORT = ("i feel", "i am", "i'm", "im", "i was", "feeling")

CAUSE_WORDS: dict[str, tuple[str, ...]] = {
    "work": ("work", "boss", "deadline", "meeting", "job", "manager", "project", "colleague"),
    "sleep": ("sleep", "tired", "insomnia", "exhausted", "awake"),
    "relationship": ("partner", "wife", "husband", "friend", "family", "mother", "father", "breakup"),
    "health": ("sick", "pain", "doctor", "illness", "headache", "hospital"),
    "money": ("money", "rent", "bills", "debt", "salary", "loan"),
    "time pressure": ("late", "deadline", "rushed", "no time", "behind schedule"),
}
