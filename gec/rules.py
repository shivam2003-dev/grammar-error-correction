"""Rule-based grammatical error detector/corrector.

Every rule works on a spaCy dependency parse, so decisions are driven by the
syntactic *context* of a word (its subject, its governing verb, its time
adverbial, the sound of the following word ...) and not by isolated string
replacement.  Each rule returns `RuleEdit` objects carrying the error category
and a human-readable explanation that the frontend shows to the user.
"""
import datetime
import re
from dataclasses import dataclass

from lemminflect import getInflection

from . import categories as C


@dataclass
class RuleEdit:
    start: int          # token span [start, end) in the sentence doc
    end: int            # start == end means insertion
    replacement: str    # "" means deletion
    category: str
    rule: str
    explanation: str


# --------------------------------------------------------------------------- helpers
def inflect(lemma, tag):
    forms = getInflection(lemma, tag=tag)
    return forms[0] if forms else None


def match_case(new, old):
    return new[0].upper() + new[1:] if old[:1].isupper() and old != "I" and new else new


def governing_verb(tok):
    """Nearest verbal ancestor: the clause a modifier belongs to."""
    h = tok.head
    while h.pos_ not in ("VERB", "AUX") and h.head.i != h.i:
        h = h.head
    return h


def auxiliaries(verb):
    return sorted([c for c in verb.children if c.dep_ in ("aux", "auxpass")], key=lambda t: t.i)


def subject_of(verb):
    for c in verb.children:
        if c.dep_ in ("nsubj", "nsubjpass"):
            return c
    return None


WEEKDAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
MONTHS = {"january", "february", "march", "april", "june", "july", "august", "september",
          "october", "november", "december"}
PAST_UNITS = {"night", "week", "month", "year", "weekend", "summer", "winter", "spring", "autumn",
              "semester", "evening", "decade", "century"} | WEEKDAYS | MONTHS


def past_time_marker(verb):
    """Return a definite past-time adverbial attached to `verb`'s clause, if any."""
    year_now = datetime.date.today().year
    for t in verb.subtree:
        if t.pos_ in ("VERB", "AUX") or governing_verb(t).i != verb.i:
            continue
        w = t.lower_
        if w == "yesterday" and t.dep_ in ("npadvmod", "advmod"):
            return "yesterday"
        if w == "ago":
            return " ".join(x.text for x in t.subtree)
        if w == "last" and t.head.lower_ in PAST_UNITS and t.head.dep_ in ("npadvmod", "pobj"):
            return "last " + t.head.text
        if t.dep_ == "pobj" and t.head.lower_ == "in" and re.fullmatch(r"(1[0-9]|20)\d\d", t.text) and int(t.text) < year_now:
            return "in " + t.text
    return None


# --------------------------------------------------------------------------- subject-verb agreement
SG_PRON = {"he", "she", "it", "this", "that", "everyone", "everybody", "everything", "someone",
           "somebody", "something", "anyone", "anybody", "anything", "nobody", "nothing",
           "each", "either", "neither", "one", "another", "much", "little"}
PL_PRON = {"we", "you", "they", "these", "those", "both", "many", "few", "several"}
PL_QUANT = {"many", "several", "few", "both", "these", "those", "various", "numerous", "two", "three",
            "four", "five", "six", "seven", "eight", "nine", "ten", "some", "all", "most"}
AMBIG_SUBJ = {"lot", "number", "majority", "most", "all", "some", "half", "rest", "none", "any", "couple",
              "variety", "pair", "group", "team", "family", "staff", "data", "media", "percent", "kind",
              "sort", "type", "series", "species", "means", "statistics", "plenty", "bunch", "total"}
SG_S_NOUNS = {"news", "mathematics", "maths", "physics", "economics", "politics", "linguistics", "athletics"}
PL_NO_S = {"people", "police", "children", "men", "women", "cattle", "feet", "teeth", "mice"}
SAME_PAST = {"put", "cut", "read", "hit", "let", "set", "shut", "cost", "hurt", "quit", "spread", "beat",
             "bet", "burst", "cast", "fit", "shed", "split", "upset"}


def subject_number(subj):
    """'1sg' | '3sg' | 'pl' | None (None = do not judge agreement)."""
    w = subj.lower_
    kids = list(subj.children)
    if subj.tag_ in ("WDT", "WP") or w in ("who", "which", "what"):
        clause = subj.head
        if clause.dep_ == "relcl" and clause.head.pos_ in ("NOUN", "PROPN"):
            return subject_number(clause.head)
        return None
    if any(k.dep_ == "cc" for k in kids):
        return "pl" if all(k.lower_ == "and" for k in kids if k.dep_ == "cc") else None
    if any(k.dep_ in ("appos",) for k in kids):
        return None
    if w == "i":
        return "1sg"
    if subj.pos_ == "PRON" or subj.tag_ == "DT":
        if w in PL_PRON:
            return "pl"
        if w in SG_PRON:
            # "each of the students" is singular; "one of ..." is singular too
            return "3sg"
        return None
    if subj.pos_ in ("NOUN", "PROPN"):
        if subj.lemma_.lower() in AMBIG_SUBJ or w in AMBIG_SUBJ:
            return None
        mods = {k.lower_ for k in kids if k.dep_ in ("det", "amod", "nummod")}
        if mods & {"each", "every"}:
            return "3sg"
        if w in PL_NO_S:
            return "pl"
        if w in SG_S_NOUNS:
            return "3sg"
        if subj.tag_ == "NNS":
            return "pl"
        if subj.tag_ == "NN":
            # a plural quantifier means the noun itself is the error ("many student are")
            if mods & PL_QUANT or any(k.dep_ == "nummod" and k.lower_ not in ("one", "1") for k in kids):
                return "pl"
            return "3sg"
        if subj.tag_ == "NNP":
            return "3sg"
    return None


def rule_sva(doc):
    edits = []
    for verb in doc:
        if verb.pos_ not in ("VERB", "AUX"):
            continue
        subj = subject_of(verb)
        number = subject_number(subj) if subj is not None else None
        if subj is None:
            # existential "There is/are + NP": the verb agrees with the following noun
            if verb.lemma_ == "be" and any(c.dep_ == "expl" for c in verb.children):
                attr = next((c for c in verb.children if c.dep_ == "attr" and c.pos_ == "NOUN"), None)
                if attr is not None and not any(k.dep_ in ("cc", "conj") for k in attr.children):
                    subj, number = attr, subject_number(attr)
            if subj is None:
                continue
        if number is None:
            continue
        left = subj.left_edge.i
        if subj.i < verb.i and left > 0 and doc[left - 1].tag_ == "IN" and doc[left - 1].lower_ == "of":
            continue                          # "the attire of the waitresses makes": parser picked the wrong subject
        auxs = auxiliaries(verb)
        fin = auxs[0] if auxs else verb
        if fin.tag_ == "MD" or not fin.text.isalpha() or any(a.tag_ in ("MD", "TO") for a in auxs):
            continue
        lemma, low = fin.lemma_.lower(), fin.lower_
        want = None
        if lemma == "be":
            if low in ("am", "is", "are"):
                want = {"1sg": "am", "3sg": "is", "pl": "are"}[number]
            elif low == "was" and number == "pl":
                want = "were"
            elif low == "were" and number != "pl":
                # keep the subjunctive: "if I were you", "I wish she were here"
                if not any(t.lower_ in ("if", "wish", "wishes", "wished", "though", "suppose") for t in doc[:fin.i]):
                    want = "was"
        elif fin.tag_ in ("VBZ", "VBP") or (fin.tag_ == "VB" and not auxs and fin.dep_ == "ROOT"):
            if low in SAME_PAST and fin.tag_ != "VBZ":
                continue                      # "She put ..." may simply be past tense
            if fin.dep_ in ("ccomp", "xcomp") and fin.tag_ == "VB":
                continue                      # bare infinitive / subjunctive complement
            want = inflect(lemma, "VBZ") if number == "3sg" else lemma
        if not want or want.lower() == low:
            continue
        between = [t for t in doc[min(subj.i, fin.i) + 1:max(subj.i, fin.i)] if t.pos_ in ("NOUN", "PROPN")]
        desc = {"1sg": "first-person singular", "3sg": "singular", "pl": "plural"}[number]
        subj_text = " ".join(t.text for t in doc[subj.left_edge.i:subj.i + 1]) if subj.i - subj.left_edge.i < 3 else subj.text
        msg = "The subject '%s' is %s, so the verb must be '%s', not '%s'." % (subj_text, desc, want, fin.text)
        if any(k.dep_ == "conj" for k in subj.children):
            msg = "A compound subject joined by 'and' ('%s') is plural, so the verb must be '%s', not '%s'." % (
                doc[subj.left_edge.i:subj.right_edge.i + 1].text, want, fin.text)
        elif between and subj.i < fin.i:
            msg += " The verb agrees with the head noun '%s', not with the nearer noun '%s'." % (subj.text, between[-1].text)
        edits.append(RuleEdit(fin.i, fin.i + 1, match_case(want, fin.text), C.SVA, "sva", msg))
    return edits


# --------------------------------------------------------------------------- tense and aspect
def rule_tense(doc):
    edits = []
    for verb in doc:
        if verb.pos_ not in ("VERB", "AUX"):
            continue
        auxs = auxiliaries(verb)
        marker = None
        # (a) present perfect + definite past time  ->  simple past
        if (len(auxs) == 1 and auxs[0].lemma_.lower() == "have" and auxs[0].tag_ in ("VBZ", "VBP")
                and auxs[0].text.isalpha() and verb.tag_ in ("VBN", "VBD")
                and not any(c.dep_ == "neg" for c in verb.children)
                and not any(t.lower_ == "since" for t in verb.subtree)):
            marker = past_time_marker(verb)
            if marker:
                lemma = verb.lemma_.lower()
                if lemma == "be":
                    subj = subject_of(verb)
                    num = subject_number(subj) if subj is not None else None
                    past = "were" if num == "pl" else "was"
                else:
                    past = inflect(lemma, "VBD")
                if past:
                    aux = auxs[0]
                    msg = ("The present perfect ('%s %s') cannot be used with the finished-time expression '%s'; "
                           "the simple past '%s' is required." % (aux.text, verb.text, marker, past))
                    if aux.i + 1 == verb.i:
                        edits.append(RuleEdit(aux.i, verb.i + 1, match_case(past, aux.text), C.TENSE, "perfect_with_past_time", msg))
                    else:
                        edits.append(RuleEdit(aux.i, aux.i + 1, "", C.TENSE, "perfect_with_past_time", msg))
                        edits.append(RuleEdit(verb.i, verb.i + 1, past, C.TENSE, "perfect_with_past_time", msg))
            continue
        # (b) simple present + definite past time  ->  simple past
        if not auxs and verb.tag_ in ("VBZ", "VBP") and verb.text.isalpha() and verb.dep_ in ("ROOT", "conj"):
            marker = past_time_marker(verb)
            if marker:
                lemma = verb.lemma_.lower()
                if lemma == "be":
                    past = "were" if verb.lower_ == "are" else "was"
                else:
                    past = inflect(lemma, "VBD")
                if past and past.lower() != verb.lower_:
                    msg = "The time expression '%s' refers to the past, so the verb must be in the simple past: '%s' instead of '%s'." % (marker, past, verb.text)
                    edits.append(RuleEdit(verb.i, verb.i + 1, match_case(past, verb.text), C.TENSE, "present_with_past_time", msg))
    return edits


# --------------------------------------------------------------------------- verb form
def rule_verb_form(doc):
    edits = []
    for verb in doc:
        if verb.pos_ not in ("VERB", "AUX") or not verb.text.isalpha():
            continue
        lemma, low = verb.lemma_.lower(), verb.lower_
        auxs = auxiliaries(verb)
        prev = doc[verb.i - 1] if verb.i > 0 else None
        if not auxs:
            if prev is not None and prev.tag_ == "TO" and verb.tag_ in ("VBD", "VBZ") and lemma != low:
                msg = "After 'to', the infinitive needs the base form of the verb: '%s' instead of '%s'." % (lemma, verb.text)
                edits.append(RuleEdit(verb.i, verb.i + 1, lemma, C.VFORM, "to_infinitive", msg))
            continue
        last = auxs[-1]
        if lemma == low:
            continue
        if last.tag_ == "MD" and len(auxs) == 1 and verb.tag_ in ("VBZ", "VBD", "VBN", "VBG") and last.lower_ not in ("ca", "wo", "sha"):
            msg = "A modal verb ('%s') must be followed by the base form of the verb: '%s' instead of '%s'." % (last.text, lemma, verb.text)
            edits.append(RuleEdit(verb.i, verb.i + 1, lemma, C.VFORM, "modal_base", msg))
        elif last.lemma_.lower() == "do" and len(auxs) == 1 and verb.tag_ in ("VBZ", "VBD", "VBN"):
            msg = "After the auxiliary '%s', the main verb must be in its base form: '%s' instead of '%s'." % (last.text, lemma, verb.text)
            edits.append(RuleEdit(verb.i, verb.i + 1, lemma, C.VFORM, "do_support_base", msg))
        elif last.lemma_.lower() == "have" and len(auxs) == 1:
            vbd, vbn = inflect(lemma, "VBD"), inflect(lemma, "VBN")
            if vbd and vbn and vbd != vbn and low == vbd:
                msg = "The perfect aspect ('%s' + verb) needs the past participle '%s', not the past tense '%s'." % (last.text, vbn, verb.text)
                edits.append(RuleEdit(verb.i, verb.i + 1, vbn, C.VFORM, "perfect_participle", msg))
    return edits


# --------------------------------------------------------------------------- articles and determiners
CONSONANT_SOUND = re.compile(r"^(uni(?![nm])|use|usu|usa|eu|ewe|one\b|once|ut[aeio]|ura|ubiq|uk)", re.I)
VOWEL_SOUND = re.compile(r"^(hour|honest|honou?r|heir)", re.I)
VOWEL_ACRONYMS = {"MBA", "MRI", "FBI", "HR", "HTML", "NLP", "MP", "MSC", "SMS", "NGO", "RNA", "LSTM", "ML",
                  "MLP", "RNN", "HMM", "SVM", "XML", "LED", "SUV", "MP3", "NER", "X-RAY", "FAQ", "HIV", "SOS"}
CONSONANT_ACRONYMS = {"UN", "USB", "UK", "US", "USA", "EU", "UFO", "URL", "UI", "UX"}


def starts_with_vowel_sound(word):
    """True / False / None (None = unknown, do not touch)."""
    up = word.upper()
    if up in VOWEL_ACRONYMS:
        return True
    if up in CONSONANT_ACRONYMS:
        return False
    if not word[:1].isalpha() or (word.isupper() and len(word) > 1):
        return None
    if VOWEL_SOUND.match(word):
        return True
    if CONSONANT_SOUND.match(word):
        return False
    return word[0].lower() in "aeiou"


def rule_article(doc):
    edits = []
    for tok in doc[:-1]:
        low = tok.lower_
        nxt = doc[tok.i + 1]
        if low in ("a", "an") and tok.pos_ == "DET":
            vowel = starts_with_vowel_sound(nxt.text)
            if vowel is None:
                continue
            want = "an" if vowel else "a"
            if want != low:
                sound = "vowel" if vowel else "consonant"
                msg = ("'%s' begins with a %s sound, so the indefinite article must be '%s', not '%s'. "
                       "The choice depends on pronunciation of the next word, not on its first letter." % (nxt.text, sound, want, tok.text))
                edits.append(RuleEdit(tok.i, tok.i + 1, match_case(want, tok.text), C.DET, "a_an", msg))
        elif low in ("this", "that") and tok.dep_ == "det" and tok.head.tag_ == "NNS" and tok.head.i == tok.i + 1 \
                and tok.head.lower_ not in SG_S_NOUNS and tok.head.lemma_.lower() != tok.head.lower_:
            want = "these" if low == "this" else "those"
            msg = "The demonstrative must agree in number with the plural noun '%s': use '%s' instead of '%s'." % (tok.head.text, want, tok.text)
            edits.append(RuleEdit(tok.i, tok.i + 1, match_case(want, tok.text), C.DET, "demonstrative_number", msg))
        elif low == "much" and tok.dep_ in ("amod", "det") and tok.head.tag_ == "NNS" and tok.head.i == tok.i + 1:
            msg = "'much' is used with uncountable nouns; the countable plural '%s' needs 'many'." % tok.head.text
            edits.append(RuleEdit(tok.i, tok.i + 1, match_case("many", tok.text), C.DET, "much_many", msg))
    return edits


# --------------------------------------------------------------------------- prepositions
WRONG_PREP = {  # (governor lemma, wrong preposition) -> correct preposition
    ("interested", "on"): "in", ("interested", "at"): "in", ("interested", "about"): "in", ("interested", "for"): "in",
    ("interest", "on"): "in",
    ("depend", "of"): "on", ("depend", "in"): "on", ("depend", "from"): "on",
    ("rely", "in"): "on", ("rely", "of"): "on",
    ("married", "with"): "to", ("consist", "from"): "of", ("consist", "on"): "of",
    ("afraid", "from"): "of", ("responsible", "of"): "for", ("similar", "with"): "to",
    ("congratulate", "for"): "on", ("insist", "in"): "on", ("participate", "on"): "in", ("participate", "at"): "in",
    ("accord", "with"): "to", ("fond", "for"): "of", ("proud", "for"): "of", ("proud", "on"): "of",
    ("aware", "about"): "of", ("suffer", "of"): "from", ("accuse", "for"): "of",
    ("superior", "than"): "to", ("inferior", "than"): "to", ("senior", "than"): "to", ("junior", "than"): "to",
    ("comply", "to"): "with", ("addicted", "with"): "to", ("angry", "on"): "with", ("full", "with"): "of",
    ("capable", "to"): "of", ("listen", "at"): "to", ("good", "in"): "at", ("bad", "in"): "at",
    ("satisfied", "from"): "with", ("different", "to"): "from", ("prefer", "than"): "to",
}
UNNEEDED_PREP = {  # transitive verbs that take a direct object
    "discuss": {"about", "on"}, "emphasize": {"on"}, "emphasise": {"on"}, "mention": {"about"},
    "describe": {"about"}, "reach": {"to", "at"}, "approach": {"to"}, "resemble": {"with", "to"},
    "lack": {"of"}, "request": {"for"}, "await": {"for"}, "contact": {"with", "to"}, "answer": {"to"},
    "marry": {"with", "to"}, "comprise": {"of"}, "consider": {"about"}, "explain": {"about"},
    "regret": {"for"}, "accompany": {"with"},
}
MISSING_PREP = {"listen": "to", "wait": "for", "reply": "to", "belong": "to", "apologize": "for", "apologise": "for"}


def rule_preposition(doc):
    edits = []
    for tok in doc:
        low = tok.lower_
        prev = doc[tok.i - 1] if tok.i > 0 else None
        nxt = doc[tok.i + 1] if tok.i + 1 < len(doc) else None
        if tok.tag_ in ("IN", "TO", "RP") and prev is not None and nxt is not None:
            plemma = prev.lemma_.lower()
            # (a) unnecessary preposition after a transitive verb
            if (prev.pos_ == "VERB" and low in UNNEEDED_PREP.get(plemma, ())
                    and nxt.pos_ not in ("PUNCT", "VERB", "AUX", "SCONJ")
                    and not any(c.dep_ == "auxpass" for c in prev.children)
                    and not (plemma == "marry" and (prev.head.lemma_ == "be" or any(c.lemma_ == "be" for c in prev.children)))):
                msg = "'%s' is a transitive verb and takes a direct object, so the preposition '%s' must be removed." % (plemma, tok.text)
                edits.append(RuleEdit(tok.i, tok.i + 1, "", C.PREP, "unnecessary_prep", msg))
                continue
            if low == "of" and prev.lower_ == "despite":
                edits.append(RuleEdit(tok.i, tok.i + 1, "", C.PREP, "despite_of", "'despite' is never followed by 'of' (compare 'in spite of')."))
                continue
            # (b) wrong preposition in a fixed collocation
            keys = [(prev.lower_, low), (plemma, low)]
            if tok.dep_ == "prep":
                keys += [(tok.head.lower_, low), (tok.head.lemma_.lower(), low)]
            want = next((WRONG_PREP[k] for k in keys if k in WRONG_PREP), None)
            if want:
                gov = prev.text if (prev.lower_, low) in WRONG_PREP or (plemma, low) in WRONG_PREP else tok.head.text
                msg = "'%s' collocates with the preposition '%s', not '%s'." % (gov, want, tok.text)
                edits.append(RuleEdit(tok.i, tok.i + 1, want, C.PREP, "collocation", msg))
                continue
            # (c) prepositions of time
            if tok.dep_ == "prep" and nxt.dep_ == "pobj" and nxt.head.i == tok.i:
                nl = nxt.lower_
                after = doc[nxt.i + 1] if nxt.i + 1 < len(doc) else None
                want = None
                if low in ("in", "at") and nl in WEEKDAYS and not (after is not None and after.pos_ == "NOUN"):
                    want, why = "on", "days of the week take 'on'"
                elif low in ("on", "at") and re.fullmatch(r"(1[0-9]|20)\d\d", nxt.text):
                    want, why = "in", "years take 'in'"
                elif low in ("on", "at") and nl in MONTHS and not (after is not None and after.like_num) and not any(c.like_num for c in nxt.children):
                    want, why = "in", "months take 'in'"
                elif low == "in" and nl == "night" and not list(nxt.children):
                    want, why = "at", "the fixed expression is 'at night'"
                if want:
                    msg = "Wrong preposition of time: %s, so use '%s %s' instead of '%s %s'." % (why, want, nxt.text, tok.text, nxt.text)
                    edits.append(RuleEdit(tok.i, tok.i + 1, match_case(want, tok.text), C.PREP, "time_prep", msg))
        # (d) missing preposition after an intransitive verb
        if tok.pos_ == "VERB" and tok.lemma_.lower() in MISSING_PREP and nxt is not None:
            obj = next((c for c in tok.children if c.dep_ == "dobj" and c.i > tok.i), None)
            if obj is not None and obj.left_edge.i == tok.i + 1 and obj.pos_ in ("NOUN", "PROPN", "PRON"):
                want = MISSING_PREP[tok.lemma_.lower()]
                msg = "'%s' is intransitive: its object must be introduced by the preposition '%s'." % (tok.lemma_.lower(), want)
                edits.append(RuleEdit(tok.i + 1, tok.i + 1, want, C.PREP, "missing_prep", msg))
    return edits


# --------------------------------------------------------------------------- noun number
UNCOUNTABLE = {"information", "advice", "furniture", "equipment", "research", "homework", "knowledge",
               "evidence", "software", "money", "luggage", "news", "work", "water", "traffic", "music",
               "data", "staff", "people", "police", "fish", "sheep", "deer", "series", "species", "percent",
               "feedback", "progress", "weather", "hardware", "stuff", "training", "experience", "time",
               "interest", "attention", "electricity", "rice", "milk", "air", "love", "happiness", "courage"}
UNCOUNTABLE_PLURALS = {"informations": "information", "advices": "advice", "furnitures": "furniture",
                       "equipments": "equipment", "homeworks": "homework", "knowledges": "knowledge",
                       "luggages": "luggage", "softwares": "software", "feedbacks": "feedback",
                       "evidences": "evidence", "stuffs": "stuff", "sceneries": "scenery"}
NUM_UNITS = {"hundred", "thousand", "million", "billion", "dozen", "percent", "per"}
PLURAL_TRIGGERS = {"many", "several", "few", "both", "these", "those", "various", "numerous", "multiple"}
NUMBER_WORDS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                "twenty", "thirty", "fifty", "hundred", "thousand"}


def _countable_singular(noun):
    return (noun.tag_ == "NN" and noun.is_alpha and len(noun.text) > 2 and noun.lemma_.lower() not in UNCOUNTABLE
            and noun.lower_ not in UNCOUNTABLE and noun.lower_ not in NUM_UNITS and noun.dep_ != "compound"
            and not (noun.i + 1 < len(noun.doc) and noun.doc[noun.i + 1].pos_ in ("NOUN", "PROPN"))
            and not (noun.i + 1 < len(noun.doc) and noun.doc[noun.i + 1].text == "-"))


def rule_noun_number(doc):
    edits, done = [], set()

    def pluralise(noun, why):
        plural = inflect(noun.lemma_.lower(), "NNS")
        if plural and plural.lower() != noun.lower_ and noun.i not in done:
            done.add(noun.i)
            edits.append(RuleEdit(noun.i, noun.i + 1, match_case(plural, noun.text), C.NUM, "noun_plural",
                                  "%s, so the countable noun must be plural: '%s' instead of '%s'." % (why, plural, noun.text)))

    for tok in doc:
        low = tok.lower_
        head = tok.head
        if tok.dep_ in ("amod", "det", "nummod", "quantmod") or low in PLURAL_TRIGGERS:
            is_number = (tok.like_num and low not in ("one", "1", "a") and "." not in low and "/" not in low
                         and (low in NUMBER_WORDS or (low.isdigit() and int(low) > 1)))
            if (low in PLURAL_TRIGGERS or (is_number and tok.dep_ == "nummod")) and head.i > tok.i and _countable_singular(head):
                if is_number and tok.i > 0 and doc[tok.i - 1].lower_ in ("a", "an"):
                    continue                              # "a five year plan"
                pluralise(head, "'%s' refers to more than one item" % tok.text)
            elif low in ("each", "every", "another") and tok.dep_ == "det" and head.tag_ == "NNS" and head.i == tok.i + 1 \
                    and head.lemma_.lower() != head.lower_ and head.lower_ not in SG_S_NOUNS:
                edits.append(RuleEdit(head.i, head.i + 1, head.lemma_, C.NUM, "noun_singular",
                                      "'%s' is followed by a singular noun: '%s' instead of '%s'." % (tok.text, head.lemma_, head.text)))
        # "one of the + plural noun"
        if low == "one" and tok.i + 2 < len(doc) and doc[tok.i + 1].lower_ == "of":
            of = doc[tok.i + 1]
            pobj = next((c for c in of.children if c.dep_ == "pobj"), None)
            if pobj is not None and _countable_singular(pobj) and any(c.dep_ in ("det", "poss") for c in pobj.children):
                pluralise(pobj, "'one of' selects one member from a group")
        if tok.tag_ == "NNS" and low in UNCOUNTABLE_PLURALS:
            sg = UNCOUNTABLE_PLURALS[low]
            msg = "'%s' is an uncountable noun and has no plural form." % sg
            if tok.i > 0 and doc[tok.i - 1].lower_ == "many":
                many = doc[tok.i - 1]
                edits.append(RuleEdit(many.i, tok.i + 1, match_case("much", many.text) + " " + sg, C.NUM, "uncountable",
                                      msg + " Uncountable nouns take 'much', not 'many'."))
            else:
                edits.append(RuleEdit(tok.i, tok.i + 1, match_case(sg, tok.text), C.NUM, "uncountable", msg))
    return edits


# --------------------------------------------------------------------------- pronouns
TO_SUBJECT = {"me": "I", "him": "he", "her": "she", "them": "they", "us": "we"}
TO_OBJECT = {"i": "me", "he": "him", "she": "her", "they": "them", "we": "us"}
REFLEXIVE = {"i": "myself", "you": "yourself", "he": "himself", "she": "herself", "it": "itself",
             "we": "ourselves", "they": "themselves"}
BAD_REFLEXIVE = {"hisself": "himself", "theirselves": "themselves", "theirself": "themselves",
                 "ourself": "ourselves", "themself": "themselves"}
ALL_REFLEXIVES = set(REFLEXIVE.values()) | {"yourselves"}


def rule_pronoun(doc):
    edits = []
    for tok in doc:
        low = tok.lower_
        nxt = doc[tok.i + 1] if tok.i + 1 < len(doc) else None
        if low in BAD_REFLEXIVE:
            edits.append(RuleEdit(tok.i, tok.i + 1, match_case(BAD_REFLEXIVE[low], tok.text), C.PRON, "reflexive_form",
                                  "'%s' is not a standard reflexive pronoun: use '%s'." % (tok.text, BAD_REFLEXIVE[low])))
        elif low in TO_SUBJECT and tok.tag_ == "PRP" and tok.dep_ == "nsubj" and tok.head.pos_ in ("VERB", "AUX") \
                and tok.i < tok.head.i and not any(c.dep_ in ("cc", "conj") for c in tok.children) \
                and tok.head.dep_ in ("ROOT", "conj") and (tok.i == 0 or doc[tok.i - 1].pos_ in ("PUNCT", "CCONJ", "SCONJ", "ADV")):
            want = TO_SUBJECT[low]
            edits.append(RuleEdit(tok.i, tok.i + 1, want if want == "I" else match_case(want, tok.text), C.PRON, "pronoun_case",
                                  "'%s' is the subject of '%s', so the subject form '%s' is required instead of the object form '%s'." % (tok.text, tok.head.text, want, tok.text)))
        elif low in TO_OBJECT and tok.tag_ == "PRP" and not (nxt is not None and nxt.pos_ in ("VERB", "AUX")):
            role = tok.dep_
            if role == "conj" and tok.head.dep_ in ("pobj", "dobj", "dative"):
                role = tok.head.dep_
            if role in ("pobj", "dobj", "dative") and tok.i > 0:
                want = TO_OBJECT[low]
                what = "a preposition" if role == "pobj" else "a verb"
                edits.append(RuleEdit(tok.i, tok.i + 1, want, C.PRON, "pronoun_case",
                                      "A pronoun that is the object of %s must be in the object form: '%s' instead of '%s'." % (what, want, tok.text)))
        elif low in ALL_REFLEXIVES and tok.dep_ in ("dobj", "pobj", "dative"):
            verb = governing_verb(tok)
            subj = subject_of(verb)
            if subj is not None and subj.lower_ in REFLEXIVE and subj.lower_ != "you" \
                    and not any(c.dep_ in ("cc", "conj") for c in subj.children):
                want = REFLEXIVE[subj.lower_]
                if want != low:
                    edits.append(RuleEdit(tok.i, tok.i + 1, want, C.PRON, "reflexive_agreement",
                                          "A reflexive pronoun must agree with its antecedent '%s': use '%s' instead of '%s'." % (subj.text, want, tok.text)))
    return edits


# --------------------------------------------------------------------------- word order
EMBED_TRIGGERS = {"know", "wonder", "tell", "ask", "explain", "understand", "remember", "idea", "sure",
                  "show", "say", "find", "learn", "decide", "see", "guess", "forget"}
WH_WORDS = {"what", "where", "when", "why", "how", "who", "whom"}
INV_AUX = {"is", "are", "was", "were", "can", "could", "will", "would", "should", "has", "have", "had", "must"}
SUBJ_PRON = {"he", "she", "it", "they", "we", "you", "i", "this", "that"}
FREQ_ADV = {"always", "never", "usually", "rarely", "seldom", "hardly"}


def rule_word_order(doc):
    edits = []
    n = len(doc)
    for tok in doc:
        i, low = tok.i, tok.lower_
        # (a) indirect question keeps statement order: "where is he" -> "where he is"
        if low in WH_WORDS and 0 < i < n - 2 and doc[i - 1].pos_ != "PUNCT" and doc[i + 1].lower_ in INV_AUX \
                and any(t.lemma_.lower() in EMBED_TRIGGERS for t in doc[max(0, i - 3):i]):
            aux, s = doc[i + 1], doc[i + 2]
            end = None
            if s.lower_ in SUBJ_PRON and s.pos_ == "PRON":
                end = s.i + 1
            elif s.pos_ == "DET" or s.tag_ == "PRP$":
                j = s.i + 1
                while j < n and j - s.i <= 3 and doc[j].pos_ in ("ADJ", "NOUN", "PROPN"):
                    j += 1
                if j > s.i + 1 and doc[j - 1].pos_ in ("NOUN", "PROPN"):
                    end = j
            if end is not None:
                subj_text = doc[i + 2:end].text
                msg = ("An embedded (indirect) question uses statement word order, subject before verb: "
                       "'%s %s %s' instead of '%s %s %s'." % (tok.text, subj_text, aux.text, tok.text, aux.text, subj_text))
                edits.append(RuleEdit(i + 1, end, subj_text + " " + aux.text, C.WO, "indirect_question", msg))
        # (b) "enough" follows the adjective it modifies
        if low == "enough" and i + 1 < n and doc[i + 1].tag_ in ("JJ", "RB") and doc[i + 1].lower_ not in ("to", "for") \
                and not (i + 2 < n and doc[i + 2].pos_ in ("NOUN", "PROPN")):
            adj = doc[i + 1]
            msg = "'enough' comes after the adjective or adverb it modifies: '%s enough' instead of 'enough %s'." % (adj.text, adj.text)
            edits.append(RuleEdit(i, i + 2, adj.text + " " + tok.text, C.WO, "enough_position", msg))
        # (c) adverbs of frequency go before the main verb
        if low in FREQ_ADV and 0 < i < n - 1 and doc[i - 1].pos_ == "VERB" and doc[i - 1].tag_ in ("VBP", "VBZ", "VBD") \
                and tok.head.i == i - 1 and doc[i + 1].pos_ != "PUNCT" and not auxiliaries(doc[i - 1]):
            verb = doc[i - 1]
            msg = "Adverbs of frequency are placed before the main verb: '%s %s' instead of '%s %s'." % (tok.text, verb.text, verb.text, tok.text)
            edits.append(RuleEdit(verb.i, i + 1, tok.text + " " + verb.text, C.WO, "frequency_adverb", msg))
        # (d) "very much" cannot separate a verb from its object
        if low == "very" and i + 2 < n and doc[i + 1].lower_ == "much" and i > 0 and doc[i - 1].pos_ == "VERB":
            verb = doc[i - 1]
            obj = next((c for c in verb.children if c.dep_ == "dobj" and c.i > i + 1), None)
            if obj is not None and obj.left_edge.i == i + 2:
                obj_text = doc[i + 2:obj.right_edge.i + 1].text
                msg = "A verb and its direct object should not be separated: put 'very much' after the object ('%s very much')." % obj_text
                edits.append(RuleEdit(i, obj.right_edge.i + 1, obj_text + " very much", C.WO, "very_much_position", msg))
    return edits


# --------------------------------------------------------------------------- driver
RULES = [rule_word_order, rule_tense, rule_verb_form, rule_noun_number, rule_sva,
         rule_article, rule_preposition, rule_pronoun]


def detect(doc):
    """Run all rules and return non-overlapping edits (earlier rules win)."""
    chosen, taken = [], set()
    for rule in RULES:
        for e in rule(doc):
            span = set(range(e.start, e.end)) if e.end > e.start else {("ins", e.start)}
            if span & taken:
                continue
            taken |= span
            chosen.append(e)
    return sorted(chosen, key=lambda e: (e.start, e.end))
