"""Error categories and the mapping from ERRANT edit types to them."""

SVA = "Subject-verb agreement"
TENSE = "Verb tense and aspect"
VFORM = "Verb form"
DET = "Article and determiner"
PREP = "Preposition"
PRON = "Pronoun"
WO = "Word order"
NUM = "Singular/plural noun"
SPELL = "Spelling"
ORTH = "Capitalisation and spacing"
PUNCT = "Punctuation"
MORPH = "Word form"
OTHER = "Other"
NONE = "No error"

# ERRANT type (without the M:/R:/U: operation prefix) -> application category
ERRANT_TO_CATEGORY = {
    "VERB:SVA": SVA,
    "VERB:TENSE": TENSE,
    "VERB:FORM": VFORM,
    "VERB:INFL": VFORM,
    "DET": DET,
    "PREP": PREP,
    "PRON": PRON,
    "WO": WO,
    "NOUN:NUM": NUM,
    "NOUN:INFL": NUM,
    "SPELL": SPELL,
    "ORTH": ORTH,
    "PUNCT": PUNCT,
    "MORPH": MORPH,
    "ADJ:FORM": MORPH,
    "NOUN:POSS": MORPH,
    "CONTR": MORPH,
}

# The seven categories named in the problem statement.
CORE_CATEGORIES = [SVA, TENSE, DET, PREP, PRON, WO, NUM]


def split_type(errant_type):
    """'R:VERB:SVA' -> ('R', 'VERB:SVA')."""
    if ":" in errant_type and errant_type[0] in "MRU" and errant_type[1] == ":":
        return errant_type[0], errant_type[2:]
    return "R", errant_type


def category_of(errant_type):
    return ERRANT_TO_CATEGORY.get(split_type(errant_type)[1], OTHER)


_TEMPLATES = {
    SVA: "The verb must agree with its subject in number and person: use '{c}' instead of '{o}'.",
    TENSE: "The tense/aspect of '{o}' does not fit the time reference of the sentence: use '{c}'.",
    VFORM: "Wrong verb form: '{o}' should be '{c}' in this construction.",
    NUM: "The noun number is wrong here: use '{c}' instead of '{o}'.",
    SPELL: "'{o}' is misspelled: the correct spelling is '{c}'.",
    ORTH: "Capitalisation or spacing problem: write '{c}' instead of '{o}'.",
    MORPH: "Wrong word form: use '{c}' instead of '{o}'.",
    WO: "The words are in the wrong order: '{o}' should be '{c}'.",
}
_BY_OP = {
    DET: {"M": "A determiner/article is required here: insert '{c}'.",
          "U": "The article/determiner '{o}' is not needed here: remove it.",
          "R": "Wrong article/determiner: use '{c}' instead of '{o}'."},
    PREP: {"M": "A preposition is missing: insert '{c}'.",
           "U": "The preposition '{o}' is unnecessary here: remove it.",
           "R": "Wrong preposition: use '{c}' instead of '{o}'."},
    PRON: {"M": "A pronoun is missing: insert '{c}'.",
           "U": "The pronoun '{o}' is unnecessary: remove it.",
           "R": "Wrong pronoun form: use '{c}' instead of '{o}'."},
    PUNCT: {"M": "Punctuation is missing: insert '{c}'.",
            "U": "Remove the unnecessary punctuation '{o}'.",
            "R": "Wrong punctuation: use '{c}' instead of '{o}'."},
}
_GENERIC = {"M": "Insert '{c}'.", "U": "Remove '{o}'.", "R": "Replace '{o}' with '{c}'."}


def explain(errant_type, o, c):
    """Template explanation for an edit that did not come from a hand-written rule."""
    op, _ = split_type(errant_type)
    cat = category_of(errant_type)
    if cat in _BY_OP:
        tpl = _BY_OP[cat][op]
    elif cat in _TEMPLATES and op == "R":
        tpl = _TEMPLATES[cat]
    else:
        tpl = _GENERIC[op]
    return tpl.format(o=o, c=c)
