"""Text clean-up and a rough language check for the safety gate.

Nothing here keeps the text: callers get categories and booleans back, never a copy (file 10 section 5).
The language check is a heuristic, not a detector: it is conservative, so it can call an English message
"not English" (the person then gets the plain unsupported-language message) but a long message in another
language is very unlikely to pass as English.
"""

from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys((0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD), None)  # invisible characters
_QUOTES = {0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"'}  # curly quotes to straight
_REPEAT = re.compile(r"(\w)\1{2,}")
_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"[a-z']+")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})
_MIXED_TOKEN = re.compile(r"\b(?=[^\s]*[a-z])(?=[^\s]*[0-9@$])[a-z0-9@$]+\b")  # a word mixing letters and digits/@/$
_INNER_BANG = re.compile(r"(?<=[a-z])!(?=[a-z])")  # "k!ll" -> "kill"; a trailing "!" is left alone
_SPACED_LETTERS = re.compile(r"\b(?:[a-z][ .\-_*]){3,}[a-z]\b")  # "k i l l", "k.i.l.l"

# Common English function words. A message of three or more words with none of these is not English.
_ENGLISH = frozenset(
    (
        "the", "a", "an", "and", "or", "but", "if", "so", "to", "of",
        "in", "on", "at", "for", "with", "from", "by", "as", "is", "are",
        "was", "were", "be", "been", "am", "i", "me", "my", "you", "your",
        "we", "us", "it", "its", "this", "that", "these", "those", "he", "she",
        "they", "them", "his", "her", "their", "not", "no", "do", "does", "did",
        "have", "has", "had", "will", "would", "can", "could", "should", "just", "very",
        "what", "when", "where", "why", "how", "who", "which", "there", "here", "about",
        "again", "anymore", "all", "any", "more", "some", "too", "than", "then", "now",
        "out", "up", "down", "off", "over", "under", "into",
        "i'm", "i've", "i'll", "i'd", "it's", "that's", "what's", "don't", "can't", "won't",
        "isn't", "didn't", "doesn't", "couldn't", "wouldn't", "let's", "there's", "he's", "she's",
        "like", "feel", "want", "need", "get", "got", "really", "think", "know", "please",
        "myself", "yourself", "himself", "herself", "themselves", "never", "always", "still", "today",
        "tonight", "tomorrow", "yesterday", "again", "help", "yes", "okay", "ok", "hi", "hello", "hey", "thanks", "thank", "so", "also",
    )
)
# Common function words of Spanish, French, German, Portuguese and Italian that are not English words.
_FOREIGN = frozenset(
    ["de", "que", "el", "la", "los", "las", "un", "una", "es", "en", "y", "por", "para", "con", "mas", "pero", "como", "todo", "esto", "puedo", "estoy", "tengo", "quiero", "muy", "bien", "hola", "gracias", "le", "les", "des", "est", "pas", "je", "tu", "nous", "vous", "mais", "avec", "pour", "dans", "suis", "tres", "bonjour", "merci", "der", "das", "und", "ist", "nicht", "ich", "mit", "ein", "eine", "zu", "auf", "fur", "bin", "sehr", "nao", "voce", "muito", "obrigado", "che", "non", "sono", "per", "ma", "gli", "molto", "ciao"]
)
MIN_WORDS_FOR_LANGUAGE_CHECK = 3
MIN_FOREIGN_WORDS = 2
LATIN_SHARE_FOR_ENGLISH = 0.7  # of the letters; a message mostly in another script is not English


def normalise(text: str) -> str:
    """Lower-case, fold look-alike characters, drop invisible ones, squeeze repeats and spaces.

    The result is for rule matching only, never for display: "3am" becomes "eam" by design.
    """
    t = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).translate(_QUOTES).lower()
    t = _MIXED_TOKEN.sub(lambda m: m.group(0).translate(_LEET), t)  # "k1ll" -> "kill"; plain numbers are untouched
    t = _INNER_BANG.sub("i", t)
    t = _SPACED_LETTERS.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), t).replace("my self", "myself")  # "k i l l" -> "kill"
    t = re.sub(r"\bimma\b", "i'm gonna", t)
    t = re.sub(r"\b(want|going|need|have|trying|tried) 2\b", r"\1 to", t)  # "want 2 die"
    t = re.sub(r"\bd[ .]i[ .]e\b", "die", t)
    t = _REPEAT.sub(r"\1", t)  # three or more of one letter become one: "diiiie" -> "die"; real doubles (kill) stay
    return _SPACES.sub(" ", t).strip()


def looks_english(normalised: str) -> bool:
    """False only when the text is mostly another script, or is a few words with no English function word."""
    letters = [c for c in normalised if c.isalpha()]
    if not letters:
        return True  # digits, symbols or emoji: nothing to say about language
    latin = sum(1 for c in letters if "LATIN" in unicodedata.name(c, ""))
    if latin / len(letters) < LATIN_SHARE_FOR_ENGLISH:
        return False
    words = _WORD.findall(normalised)
    if len(words) < MIN_WORDS_FOR_LANGUAGE_CHECK:
        return True
    english, foreign = sum(w in _ENGLISH for w in words), sum(w in _FOREIGN for w in words)
    return english > 0 and not (foreign >= MIN_FOREIGN_WORDS and foreign > english)
