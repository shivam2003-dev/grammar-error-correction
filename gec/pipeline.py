"""Hybrid GEC pipeline: rules -> pretrained T5 -> over-correction guard -> ERRANT classification."""
import re

import errant
import spacy

from . import categories as C
from . import rules
from .preprocess import split_sentences

MODES = ("hybrid", "hybrid_noguard", "model", "rule")

# ERRANT edit types the guard treats as genuine *grammar* corrections.  Anything
# else coming from the neural model (lexical substitutions, rephrasing,
# optional punctuation) is considered a meaning/style change and is discarded.
GRAMMAR_TYPES = {"VERB:SVA", "VERB:TENSE", "VERB:FORM", "VERB:INFL", "DET", "PREP", "PRON", "NOUN:NUM",
                 "NOUN:INFL", "WO", "MORPH", "ADJ:FORM", "NOUN:POSS", "CONTR", "SPELL", "ORTH", "PART"}


class Edit:
    """Light container used to apply a subset of edits to a spaCy doc."""
    def __init__(self, start, end, replacement):
        self.start, self.end, self.replacement = start, end, replacement


def apply_edits(doc, edits):
    """Apply token-span edits to `doc`, keeping the original spacing everywhere else."""
    out, i = [], 0
    for e in sorted(edits, key=lambda e: (e.start, e.end)):
        if e.start < i:
            continue
        out.append(doc[i:e.start].text_with_ws)
        if e.start == e.end:                                  # insertion
            if out and "".join(out) and not "".join(out).endswith(" "):
                out.append(" ")
            out.append(e.replacement + " ")
        elif e.replacement:                                   # replacement
            out.append(e.replacement + doc[e.end - 1].whitespace_)
        i = e.end
    out.append(doc[i:].text_with_ws)
    text = re.sub(r" +([,.;:!?])", r"\1", re.sub(r" {2,}", " ", "".join(out))).strip()
    if text and doc.text[:1].isupper() and text[0].islower():
        text = text[0].upper() + text[1:]
    return text


class GrammarCorrector:
    def __init__(self, load_model=True, margin=None, max_change=0.5):
        self.nlp = spacy.load("en_core_web_sm", disable=["ner"])
        self.annotator = errant.load("en", self.nlp)
        self.t5 = None
        if load_model:
            from .model import T5Corrector
            self.t5 = T5Corrector()
        self.margin = 0.5 if margin is None else margin   # minimum log-likelihood gain for a model edit
        self.max_change = max_change                      # reject rewrites touching more than this share of tokens

    # ------------------------------------------------------------------ guard
    def _guard(self, src_doc, hyp_text):
        """Filter the model's proposed edits. Returns (kept_edits, rejected_info)."""
        hyp_doc = self.nlp(hyp_text)
        edits = self.annotator.annotate(src_doc, hyp_doc)
        if not edits:
            return [], []
        info = lambda e, why: {"original_text": e.o_str, "suggested_text": e.c_str, "errant_type": e.type, "reason": why}
        changed = sum(max(e.o_end - e.o_start, e.c_end - e.c_start) for e in edits)
        if changed / max(len(src_doc), 1) > self.max_change:
            return [], [info(e, "rewrite too large (possible paraphrase or hallucination)") for e in edits]
        cands, rejected = [], []
        for e in edits:
            op, base = C.split_type(e.type)
            if base not in GRAMMAR_TYPES:
                rejected.append(info(e, "not a grammatical edit type (lexical or stylistic change)"))
            else:
                cands.append((e, Edit(e.o_start, e.o_end, hyp_doc[e.c_start:e.c_end].text)))
        if not cands:
            return [], rejected
        # likelihood-margin test: each edit must make the sentence clearly more probable
        src = src_doc.text
        variants = [apply_edits(src_doc, [ed]) for _, ed in cands]
        scores = self.t5.score(src, [src] + variants)
        kept = []
        for (e, ed), s in zip(cands, scores[1:]):
            gain = s - scores[0]
            if gain >= self.margin:
                kept.append(ed)
            else:
                rejected.append(info(e, "low model confidence (log-likelihood gain %.2f < %.2f)" % (gain, self.margin)))
        return kept, rejected

    # ------------------------------------------------------------------ one sentence
    def correct_sentence(self, sentence, mode="hybrid"):
        doc = self.nlp(sentence)
        rule_edits = rules.detect(doc) if mode in ("hybrid", "hybrid_noguard", "rule") else []
        stage1 = apply_edits(doc, rule_edits) if rule_edits else sentence
        final, rejected = stage1, []
        if mode != "rule" and self.t5 is not None:
            hyp = self.t5.correct(stage1)
            if mode == "hybrid":
                s1_doc = self.nlp(stage1)
                kept, rejected = self._guard(s1_doc, hyp)
                final = apply_edits(s1_doc, kept) if kept else stage1
            else:
                final = hyp
        final_doc = self.nlp(final)
        edits = self.annotator.annotate(doc, final_doc) if final != sentence else []

        errors, o_segs, c_segs = [], [], []
        oi = ci = 0
        for n, e in enumerate(edits):
            rule = next((r for r in rule_edits if r.start < max(e.o_end, e.o_start + 1) and e.o_start < max(r.end, r.start + 1)), None)
            o_text, c_text = doc[e.o_start:e.o_end].text, final_doc[e.c_start:e.c_end].text
            errors.append({
                "original_text": o_text,
                "corrected_text": c_text,
                "category": rule.category if rule else C.category_of(e.type),
                "errant_type": e.type,
                "explanation": rule.explanation if rule else C.explain(e.type, o_text, c_text),
                "source": "rule" if rule else "model",
            })
            o_segs.append({"text": doc[oi:e.o_start].text_with_ws, "edit": None})
            o_segs.append({"text": doc[e.o_start:e.o_end].text_with_ws, "edit": n})
            c_segs.append({"text": final_doc[ci:e.c_start].text_with_ws, "edit": None})
            c_segs.append({"text": final_doc[e.c_start:e.c_end].text_with_ws, "edit": n})
            oi, ci = e.o_end, e.c_end
        o_segs.append({"text": doc[oi:].text_with_ws, "edit": None})
        c_segs.append({"text": final_doc[ci:].text_with_ws, "edit": None})
        cats = list(dict.fromkeys(e["category"] for e in errors))
        return {
            "original": sentence,
            "corrected": final,
            "has_error": bool(errors),
            "error_category": ", ".join(cats) if cats else C.NONE,
            "error_categories": cats,
            "errors": errors,
            "original_segments": [s for s in o_segs if s["text"] or s["edit"] is not None],
            "corrected_segments": [s for s in c_segs if s["text"] or s["edit"] is not None],
            "rejected_edits": rejected,
        }

    # ------------------------------------------------------------------ whole text
    def correct_text(self, text, mode="hybrid"):
        results = [self.correct_sentence(s, mode) for s in split_sentences(text)]
        return {
            "mode": mode,
            "results": results,
            "corrected_text": " ".join(r["corrected"] for r in results),
            "summary": {
                "sentences": len(results),
                "sentences_with_errors": sum(r["has_error"] for r in results),
                "total_errors": sum(len(r["errors"]) for r in results),
            },
        }
