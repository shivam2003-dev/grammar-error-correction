"""Text preprocessing and sentence tokenisation.

Design rule: preprocessing for grammar correction must be *conservative*.
Classic NLP clean-up steps (lower-casing, stop-word removal, stemming,
lemmatisation, punctuation stripping) destroy exactly the signals a grammar
checker needs: tense suffixes, plural -s, articles, capitalisation and word
order.  We therefore only normalise the *encoding* of the text and never its
linguistic content.
"""
import re
import unicodedata

MAX_CHARS = 5000

_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"',
    "\u00b4": "'", "`": "'",
    "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " ",
}
_ABBREV = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e",
    "fig", "no", "inc", "ltd", "co", "dept", "approx", "u.s", "u.k", "a.m", "p.m",
}
_BOUNDARY = re.compile(r"([.!?]+[\"')\]]*)\s+(?=[\"'(\[]?[A-Z0-9])")


def normalize(text):
    """Encoding-level normalisation that preserves every grammatical signal."""
    for src, dst in _QUOTES.items():
        text = text.replace(src, dst)
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)                # collapse runs of spaces
    text = re.sub(r" +([,.;:!?])", r"\1", text)        # no space before punctuation
    text = re.sub(r"(?<=[a-z]{2})([.!?])(?=[A-Z])", r"\1 ", text)   # "University.What" -> "University. What"
    text = re.sub(r"(?<=[a-z]{2}),(?=[A-Za-z])", ", ", text)         # "know,my" -> "know, my"
    text = re.sub(r"\.\.\.(?=[A-Za-z])", "... ", text)
    text = re.sub(r" *\n+ *", "\n", text)              # tidy paragraph breaks
    return text.strip()


def split_sentences(text):
    """Rule-based sentence tokeniser.

    A statistical parser trained on well-formed text can mis-segment learner
    sentences, so boundaries are detected from punctuation: ., ! or ? followed
    by whitespace and an upper-case letter/digit, unless the token before the
    full stop is a known abbreviation or a single initial.
    """
    sentences = []
    for para in text.split("\n"):
        para = para.strip()
        if not para:
            continue
        start = 0
        for m in _BOUNDARY.finditer(para):
            chunk = para[start:m.end(1)]
            last = chunk.rstrip(".!?\"')]").split(" ")[-1].lower()
            if m.group(1).startswith(".") and (last in _ABBREV or (len(last) == 1 and last.isalpha() and last != "i")):
                continue
            sentences.append(chunk.strip())
            start = m.end()
        tail = para[start:].strip()
        if tail:
            sentences.append(tail)
    return sentences


def validate(text):
    """Return (clean_text, error_message)."""
    if not isinstance(text, str):
        return None, "The 'text' field must be a string."
    clean = normalize(text)
    if not clean:
        return None, "Please enter at least one sentence."
    if len(clean) > MAX_CHARS:
        return None, "Input is too long (limit: %d characters)." % MAX_CHARS
    if not re.search(r"[A-Za-z]", clean):
        return None, "Input must contain English text."
    return clean, None
