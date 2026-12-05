"""Evaluation metrics for grammatical error correction."""
import collections
import math


def edit_set(annotator, src_doc, tgt_doc):
    """ERRANT edits as comparable keys: (start, end, correction)."""
    if src_doc.text == tgt_doc.text:
        return set()
    return {(e.o_start, e.o_end, e.c_str) for e in annotator.annotate(src_doc, tgt_doc)}


def prf(tp, fp, fn, beta=0.5):
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    f = (1 + beta ** 2) * p * r / (beta ** 2 * p + r) if p + r else 0.0
    return p, r, f


def _ngrams(tokens, n):
    return collections.Counter(tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1))


def gleu(sources, hypotheses, references, max_n=4):
    """Corpus-level GLEU (Napoles et al., 2015; single reference).

    Like BLEU against the reference, but n-grams that the hypothesis copied
    from the source although the reference changed them are *penalised*, so
    leaving an error uncorrected costs score.
    """
    num, den = [0] * max_n, [0] * max_n
    hyp_len = ref_len = 0
    for s, h, r in zip(sources, hypotheses, references):
        s, h, r = s.split(), h.split(), r.split()
        hyp_len += len(h)
        ref_len += len(r)
        for n in range(1, max_n + 1):
            hn, rn, sn = _ngrams(h, n), _ngrams(r, n), _ngrams(s, n)
            match = sum(min(c, rn[g]) for g, c in hn.items())
            penalty = sum(max(0, min(c, sn[g]) - min(c, rn[g])) for g, c in hn.items())
            num[n - 1] += max(0, match - penalty)
            den[n - 1] += max(sum(hn.values()), 0)
    if min(den) == 0 or hyp_len == 0:
        return 0.0
    log_p = sum(math.log(max(num[i], 1e-9) / den[i]) for i in range(max_n)) / max_n
    bp = 1.0 if hyp_len > ref_len else math.exp(1 - ref_len / hyp_len)
    return bp * math.exp(log_p)
