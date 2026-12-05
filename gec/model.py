"""Wrapper around a pretrained T5 grammar-correction model (inference only)."""
import os

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

DEFAULT_MODEL = os.environ.get("GEC_MODEL", "vennify/t5-base-grammar-correction")
PREFIX = "grammar: "


class T5Corrector:
    """Sequence-to-sequence corrector.

    The checkpoint is a T5-base model that its authors fine-tuned on the JFLEG
    corpus.  This application does NOT train or fine-tune it: weights are
    downloaded and used for inference only (generation and likelihood scoring).
    """

    def __init__(self, name=DEFAULT_MODEL, device=None):
        self.name = name
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(name).to(self.device).eval()
        self._gen_cache = {}
        self._score_cache = {}

    @torch.no_grad()
    def correct(self, sentence, num_beams=5):
        """Return the model's corrected version of one sentence."""
        if sentence in self._gen_cache:
            return self._gen_cache[sentence]
        enc = self.tokenizer([PREFIX + sentence], return_tensors="pt", truncation=True, max_length=256).to(self.device)
        max_new = min(256, int(enc["input_ids"].shape[1] * 1.5) + 10)
        out = self.model.generate(**enc, num_beams=num_beams, max_new_tokens=max_new, early_stopping=True)
        text = self.tokenizer.decode(out[0], skip_special_tokens=True).strip()
        self._gen_cache[sentence] = text
        return text

    @torch.no_grad()
    def score(self, source, targets):
        """log P(target | source) for each target, by forced decoding.

        Used by the over-correction guard: an edit is only trusted when the
        model itself assigns the edited sentence a clearly higher likelihood
        than the unchanged sentence.
        """
        todo = [t for t in dict.fromkeys(targets) if (source, t) not in self._score_cache]
        if todo:
            enc = self.tokenizer([PREFIX + source] * len(todo), return_tensors="pt", truncation=True, max_length=256).to(self.device)
            lab = self.tokenizer(text_target=todo, return_tensors="pt", padding=True, truncation=True, max_length=256).input_ids.to(self.device)
            mask = lab != self.tokenizer.pad_token_id
            logits = self.model(**enc, labels=lab.masked_fill(~mask, -100)).logits
            logp = torch.log_softmax(logits, dim=-1).gather(-1, lab.unsqueeze(-1)).squeeze(-1)
            sums = (logp * mask).sum(dim=1).tolist()
            for t, s in zip(todo, sums):
                self._score_cache[(source, t)] = s
        return [self._score_cache[(source, t)] for t in targets]
