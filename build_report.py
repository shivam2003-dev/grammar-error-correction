"""Generate the technical report from the saved evaluation results.

Writes report/Group162_Technical_Report.docx and, next to the project folder, a LaTeX version
(../report_tex/Group162_Technical_Report.tex plus figures) that compiles with xelatex.
"""
import csv
import json
import os

import re
import shutil

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(ROOT, "evaluation", "results")
SHOTS = os.path.join(ROOT, "screenshots")
OUT = os.path.join(ROOT, "report", "Group162_Technical_Report.docx")
# The LaTeX build is kept outside the application folder so that it is not part of the repository or the archive.
TEX_DIR = os.path.join(os.path.dirname(ROOT), "report_tex")
TEX_OUT = os.path.join(TEX_DIR, "Group162_Technical_Report.tex")
ARCH = os.path.join(ROOT, "report", "architecture.png")
REPO = "https://github.com/shivam2003-dev/grammar-error-correction"
PAGES = "https://shivam2003-dev.github.io/grammar-error-correction/"
LIVE = "https://shivam-kumar17-grammar-error-correction.hf.space"

# Names and BITS IDs are read from report/members.json, which is kept out of the public repository.
MEMBERS = [tuple(m) for m in json.load(open(os.path.join(ROOT, "report", "members.json")))]

custom = json.load(open(os.path.join(RES, "custom_metrics.json")))
bea = json.load(open(os.path.join(RES, "bea_metrics.json")))
sweep = json.load(open(os.path.join(RES, "threshold_sweep_tune.json")))
stats = list(csv.DictReader(open(os.path.join(ROOT, "data", "processed", "category_stats.csv"))))
samples = list(csv.DictReader(open(os.path.join(ROOT, "data", "processed", "category_samples.csv"))))
hyb = {r["id"]: r for r in csv.DictReader(open(os.path.join(RES, "custom_outputs_hybrid.csv")))}
per_mode = {m: {r["id"]: r for r in csv.DictReader(open(os.path.join(RES, "custom_outputs_%s.csv" % m)))}
            for m in ("rule", "model", "hybrid_noguard", "hybrid")}
MARGIN = custom["guard_margin"]
D = "D. Hybrid + over-correction guard"

doc = Document()
style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(11)
for s in doc.sections:
    s.left_margin = s.right_margin = Inches(0.9)
    s.top_margin = s.bottom_margin = Inches(0.8)


TEX = []  # body of the LaTeX version, filled by the same helper calls that build the .docx


def tex(text):
    """Escape plain text for LaTeX."""
    text = str(text).replace("\\", "\x00")
    text = re.sub(r"([&%$#_{}])", r"\\\1", text)
    text = text.replace("\x00", r"\textbackslash{}").replace("~", r"\textasciitilde{}").replace("^", r"\textasciicircum{}")
    text = re.sub(r'(^|[\s(\[{])"(?=\S)', r"\1``", text).replace('"', "''")
    text = text.replace("--", "-{}-").replace("->", r"\(\rightarrow\)").replace("<", r"\textless{}").replace(">", r"\textgreater{}")
    text = text.replace("|", r"\textbar{}").replace("/", r"/\allowbreak{}")
    return text


def tex_size(size):
    if not size:
        return ""
    for limit, cmd in ((8.4, r"\scriptsize"), (9.5, r"\footnotesize"), (10.9, r"\small"), (11.5, ""), (13, r"\large"),
                       (15, r"\Large"), (19, r"\LARGE")):
        if size <= limit:
            return cmd
    return r"\Huge"


def h(text, level=1):
    cmd = "section" if level == 1 else "subsection"
    TEX.append("\\%s*{%s}\n\\addcontentsline{toc}{%s}{%s}" % (cmd, tex(text), cmd, tex(text)))
    return doc.add_heading(text, level)


def p(text, bold=False, italic=False, size=None, align=None):
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.bold, run.italic = bold, italic
    if size:
        run.font.size = Pt(size)
    if align:
        para.alignment = align
    body = tex(text).replace("\n", r"\\ ")
    if bold:
        body = r"\textbf{%s}" % body
    if italic:
        body = r"\textit{%s}" % body
    body = "{%s %s\\par}" % (tex_size(size), body)
    if align == WD_ALIGN_PARAGRAPH.CENTER:
        body = r"{\centering %s}" % body
    if bold and re.match(r"Table \d+\.", text):  # table caption: keep it with its table
        after_heading = bool(TEX) and TEX[-1].lstrip().startswith(("\\section", "\\subsection"))
        body = "%s%s\n\\nopagebreak[4]" % ("" if after_heading else "\\needspace{7\\baselineskip}\n", body)
    TEX.append(body)
    return para


def bullets(items):
    for it in items:
        doc.add_paragraph(it, style="List Bullet")
    TEX.append("\\begin{itemize}\n%s\n\\end{itemize}" % "\n".join(r"\item " + tex(it) for it in items))


def code(text):
    """Code block: shaded, bordered, monospaced box that is never split across pages."""
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = t.rows[0].cells[0]
    cell.width = Inches(6.5)
    tc_pr = cell._tc.get_or_add_tcPr()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:color"), "auto")
    shade.set(qn("w:fill"), "F3F5F8")
    tc_pr.append(shade)
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement("w:" + side)
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "6")
        b.set(qn("w:color"), "B8C0CC")
        borders.append(b)
    tc_pr.append(borders)
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))
    para = cell.paragraphs[0]
    para.paragraph_format.space_before = para.paragraph_format.space_after = Pt(4)
    run = para.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(8.5)
    doc.add_paragraph()
    TEX.append("\\begin{codebox}\n%s\n\\end{codebox}" % text)
    return t


def table(header, rows, widths=None, size=9):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, text in enumerate(header):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(str(text))
        r.bold = True
        r.font.size = Pt(size)
    for row in rows:
        cells = t.add_row().cells
        for i, text in enumerate(row):
            cells[i].text = ""
            cells[i].paragraphs[0].add_run(str(text)).font.size = Pt(size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph()

    n = len(header)
    weights = widths or [min(40, max(6, max(len(str(r[i])) for r in [header] + list(rows)))) for i in range(n)]
    spec = "|".join("L{\\dimexpr %.4f\\textwidth-2\\tabcolsep\\relax}" % (0.985 * w / sum(weights)) for w in weights)
    cell_tex = lambda c: re.sub(r"(\\_|:)(?=\w)", r"\1\\allowbreak{}", tex(c))
    lines = ["\\begingroup%s\\setlength{\\tabcolsep}{4pt}\\renewcommand{\\arraystretch}{1.25}" % (tex_size(size) or r"\small"),
             "\\begin{longtable}{|%s|}" % spec, "\\hline\\rowcolor{tablehead}",
             " & ".join(r"\textbf{%s}" % tex(c) for c in header) + r" \\ \hline\endhead"]
    lines += [" & ".join(cell_tex(c) for c in row) + r" \\ \hline" for row in rows]
    TEX.append("\n".join(lines + ["\\end{longtable}\\endgroup"]))
    return t


def figure(name, caption, width=6.6, folder=SHOTS):
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return
    doc.add_picture(path, width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    TEX_FIGURES.append(path)
    TEX.append("\\begin{figure}[H]\\centering\n\\includegraphics[width=%.3f\\textwidth,height=0.8\\textheight,keepaspectratio]{figures/%s}\n"
               "\\par\\vspace{4pt}{\\footnotesize\\itshape %s\\par}\n\\end{figure}" % (min(1.0, width / 6.6), name, tex(caption)))
    cap = doc.add_paragraph()
    run = cap.add_run(caption)
    run.italic = True
    run.font.size = Pt(9)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)


TEX_FIGURES = []
TEX_PREAMBLE = r"""\documentclass[11pt]{article}
\usepackage[letterpaper,margin=0.9in,top=0.85in,bottom=0.9in]{geometry}
\usepackage{fontspec}
\usepackage[table]{xcolor}
\usepackage{graphicx,float,longtable,array,needspace,enumitem}
\usepackage[most]{tcolorbox}
\usepackage[hidelinks]{hyperref}
\definecolor{tablehead}{HTML}{DCE6F4}
\definecolor{codeback}{HTML}{F3F5F8}
\definecolor{codeframe}{HTML}{B8C0CC}
\definecolor{titleblue}{HTML}{26348B}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash\hspace{0pt}}p{#1}}
\newtcblisting{codebox}{listing only, colback=codeback, colframe=codeframe, boxrule=0.5pt, arc=2pt,
  left=6pt, right=6pt, top=2pt, bottom=2pt,
  listing options={basicstyle=\ttfamily\footnotesize, columns=fullflexible, keepspaces=true, breaklines=true, showstringspaces=false}}
\setlength{\parindent}{0pt}
\setlength{\parskip}{6pt}
\setlist[itemize]{topsep=2pt,itemsep=2pt,parsep=0pt}
\setlength{\LTpre}{2pt}
\setlength{\LTpost}{8pt}
\sloppy
\begin{document}
"""


def save_tex():
    os.makedirs(os.path.join(TEX_DIR, "figures"), exist_ok=True)
    for path in TEX_FIGURES:
        shutil.copy(path, os.path.join(TEX_DIR, "figures", os.path.basename(path)))
    with open(TEX_OUT, "w", encoding="utf-8") as f:
        f.write(TEX_PREAMBLE + "\n\n".join(TEX) + "\n\\end{document}\n")
    print("Saved", TEX_OUT)


def f3(x):
    return "%.3f" % x


def pct(x):
    return "%.1f%%" % (100 * x)


# ------------------------------------------------------------------ title page
t = doc.add_paragraph()
t.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = t.add_run("\n\nGrammar Error Detection and Correction Application")
r.bold = True
r.font.size = Pt(24)
r.font.color.rgb = RGBColor(0x26, 0x34, 0x8B)
TEX.append("\\thispagestyle{empty}\\vspace*{1.2in}\n{\\centering\\Huge\\bfseries\\color{titleblue} Grammar Error Detection and\\\\[4pt] Correction Application\\par}\\vspace{14pt}")
p("Technical Report", size=16, align=WD_ALIGN_PARAGRAPH.CENTER)
p("NLP Applications (AIMLCZG519) - Assignment 1 - Problem Statement E", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
p("Group 162", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_paragraph()
TEX.append("\\vspace{18pt}")
table(["Name", "BITS ID", "Contribution"], [(n, i, "100% (equal contribution)") for n, i in MEMBERS], [2.6, 1.6, 2.2], size=10.5)
p("Source code: %s\nLive application (Hugging Face Space, full hybrid engine): %s\nStatic demo of the interface: %s" % (REPO, LIVE, PAGES), size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
p("Implemented and run on the BITS Prayogshala lab (NLP Applications - AIMLCZG519); all screenshots in this report were taken on the lab VM.", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
p("Use of pretrained models: the T5 grammar-correction checkpoint and the spaCy English pipeline are used for "
  "inference only. No model was trained or fine-tuned in this project (see Section 4.8).", italic=True, size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_page_break()
TEX.append("\\newpage\n\\tableofcontents\n\\newpage")

# ------------------------------------------------------------------ 1
h("1. Problem definition and objectives")
p("Grammatical Error Detection (GED) decides whether and where a text contains grammatical errors; Grammatical Error "
  "Correction (GEC) rewrites the text so that it is grammatical while keeping the writer's meaning. The task is to build a "
  "web application in which a user types English sentences, a Flask REST API processes them, and the page shows the "
  "errors, their categories, the corrected sentences and an explanation for each correction.")
p("Objectives:")
bullets([
    "Three clearly separated layers: HTML/CSS/JavaScript frontend, Flask backend, NLP processing engine.",
    "Detect, classify and correct at least four error categories. The system covers all seven listed in the problem "
    "statement (subject-verb agreement, verb tense and aspect, article/determiner, preposition, pronoun, word order, "
    "singular/plural noun) plus verb form.",
    "Preserve meaning and leave grammatically correct sentences unchanged (over-correction prevention).",
    "Demonstrate context-dependent correction, not isolated word replacement.",
    "Evaluate with Precision, Recall, F0.5, GLEU and exact match, compare several configurations, and analyse failures honestly.",
])

# ------------------------------------------------------------------ 2
h("2. Dataset description and preprocessing (Task 1)")
p("Dataset. BEA-2019 shared-task data, W&I+LOCNESS v2.1 (Write & Improve learner essays at CEFR levels A, B, C plus "
  "LOCNESS native-speaker essays, N), obtained through the link in the doc-gec repository "
  "(github.com/chrisjbryant/doc-gec). We use the development portion ABCN.dev (4,384 sentences) with its gold ERRANT "
  "annotations in M2 format. The script data/prepare_dataset.py downloads the archive, reads the M2 file, detokenises "
  "the sentences (the M2 text is tokenised as \"do n't\", but a web user types \"don't\"), applies the gold edits to "
  "build the reference sentence, and maps each ERRANT edit type to an application category. The corpus licence does not "
  "permit redistribution, so the raw data is not included in the submission; the script recreates it.")
p("Role of the dataset in this project. Because no model is trained, the data is used for (i) studying which error "
  "categories occur and collecting examples for each, (ii) choosing one hyper-parameter, the guard threshold, on a "
  "200-sentence tuning split, and (iii) evaluation on a disjoint, unseen 300-sentence split (random split, seed 13).")
total_edits = sum(int(r["gold_edits"]) for r in stats)
p("Table 1. Distribution of the %d gold edits in BEA-2019 ABCN.dev by application category." % total_edits, bold=True, size=10)
table(["Category", "One of the 7 target categories", "Gold edits", "Share of edits", "Sentences"],
      [(r["category"], r["core_category"], r["gold_edits"], r["share_of_edits_%"] + "%", r["sentences_containing"]) for r in stats],
      [2.3, 1.6, 0.9, 1.0, 0.9])
p("1,565 of the 4,384 sentences (35.7%) contain no error at all. This matters for the design: more than a third of real "
  "input must be returned unchanged, so over-correction is as important as recall. \"Other\" (mostly word choice and "
  "rephrasing) and punctuation make up 47% of gold edits; these are largely stylistic and outside the scope of a grammar checker.")
p("Table 2. One BEA-2019 example for each target category (from data/processed/category_samples.csv).", bold=True, size=10)
seen, rows = set(), []
for s in samples:
    if s["category"] not in seen and len(s["source"]) < 115:
        seen.add(s["category"])
        rows.append((s["category"], s["source"], s["reference"]))
table(["Category", "Learner sentence", "Gold correction"], rows, [1.4, 2.6, 2.6], size=8.5)

h("Preprocessing and sentence tokenisation", 2)
p("Preprocessing for GEC must be conservative. The usual clean-up steps (lower-casing, stop-word removal, stemming, "
  "lemmatisation, punctuation removal) would delete exactly the evidence a grammar checker needs: the -s of \"goes\", the "
  "-ed of \"walked\", the articles \"a/an/the\", capital letters and the order of words. gec/preprocess.py therefore only "
  "normalises the encoding of the text:")
bullets([
    "Unicode NFKC normalisation; curly quotes, acute accents used as apostrophes and long dashes mapped to ASCII; control characters removed.",
    "Whitespace collapsed; spaces before punctuation removed; a missing space after sentence punctuation restored "
    "(\"University.What\" becomes \"University. What\").",
    "Validation: the input must be a non-empty string containing letters and at most 5,000 characters.",
    "Sentence tokenisation with a punctuation-based splitter (., ! or ? followed by whitespace and an upper-case letter or "
    "digit), protected against abbreviations (Dr., e.g., U.S.) and initials. A rule-based splitter was preferred to a "
    "statistical one because parsers trained on well-formed text mis-segment learner sentences.",
    "Tokenisation, part-of-speech tags, morphological tags (VBZ/VBP/VBD/VBN, NN/NNS) and the dependency parse come from "
    "spaCy en_core_web_sm. Tokens keep their original spelling, case and trailing whitespace, so tense, number, articles "
    "and word order are preserved, and the corrected sentence is rebuilt with the user's own spacing.",
])
p("Example on a raw learner essay (data/processed/preprocessing_demo.txt): the raw text \"...the exams at the "
  "University.What about you?What´s new in Brazil?As you know,my friend John...\" is segmented into \"What about you?\", "
  "\"What's new in Brazil?\", \"As you know, my friend John asked me to help him ...\".")

# ------------------------------------------------------------------ 3
h("3. System architecture")
p("The application has three layers that communicate only through a JSON REST interface.")
figure("architecture.png", "Architecture of the application: three layers, the JSON request/response path between "
       "them, and the four stages of the NLP engine.", width=6.3, folder=os.path.dirname(ARCH))

# ------------------------------------------------------------------ 4
h("4. NLP model and processing engine (Task 2B)")
h("4.1 Selected approach: a hybrid of rules and a pretrained Transformer", 2)
p("We chose the hybrid option of the problem statement. A first experiment showed why neither component is enough alone. "
  "The pretrained T5 model corrected 7 of the 9 erroneous illustrative sentences but left \"He bought an university book\" "
  "and \"I have seen him yesterday\" unchanged, and it cannot explain its output. Hand-written rules are precise and "
  "explainable but only cover the constructions someone wrote a rule for. The two are complementary, and the evaluation "
  "in Section 8 confirms that the combination beats both. Nothing in the system is trained or fine-tuned by us; "
  "Section 4.8 states exactly which parts are pretrained inference, which are hand-written and what was only tuned.")
h("4.2 Stage 1: rule-based detector and corrector (gec/rules.py)", 2)
p("Each rule inspects the dependency parse of the sentence, so its decision depends on syntactic context. Each rule "
  "returns the token span, the replacement, the error category and a natural-language explanation.")
table(["Rule family", "What is checked (context used)", "Example"], [
    ("Subject-verb agreement", "Finite verb or first auxiliary vs. the number/person of its grammatical subject (nsubj): pronouns, "
     "each/every, conjoined subjects, relative pronouns (antecedent), existential there. Subjunctive \"if I were\" and ambiguous "
     "collective/quantity subjects are skipped.", "The results of the experiment is -> are"),
    ("Verb tense and aspect", "Present perfect or simple present whose clause contains a definite past-time adverbial "
     "(yesterday, ... ago, last week, in 2018).", "I have seen him yesterday -> saw"),
    ("Verb form", "Base form after modals and do-support, past participle after have, base form after to.", "did not went -> go"),
    ("Article and determiner", "a/an chosen from the sound of the next word; this/that with plural nouns; much with plural nouns.", "an university -> a"),
    ("Preposition", "Collocation table keyed on the governing word, unnecessary preposition after transitive verbs, missing "
     "preposition after intransitive verbs, prepositions of time.", "discussed about -> discussed"),
    ("Pronoun", "Case from the grammatical role (subject vs. object of verb/preposition); reflexive agreement with the subject.", "She cut himself -> herself"),
    ("Word order", "Inverted indirect questions, position of enough, frequency adverbs, very much.", "where is he -> where he is"),
    ("Singular/plural noun", "Plural after many/several/numbers/one of the; singular after each/every; uncountable nouns.", "three brother -> brothers"),
], [1.4, 3.6, 1.6], size=8.5)
h("4.3 Stage 2: pretrained T5 model (gec/model.py)", 2)
p("Model: vennify/t5-base-grammar-correction from the Hugging Face hub: T5-base (about 220 million parameters, 12-layer "
  "encoder and 12-layer decoder) that its authors fine-tuned on the JFLEG fluency-correction corpus. The input is the "
  "sentence prefixed with \"grammar: \"; the output is generated with beam search (5 beams). We only run inference: "
  "generation, and forced-decoding to obtain log P(target | source) for the guard. We did not train or fine-tune it.")
h("4.4 Stage 3: over-correction prevention mechanism (gec/pipeline.py)", 2)
p("A sequence-to-sequence model regenerates the whole sentence and is free to paraphrase. Three checks are applied to "
  "the difference between the model's input and output, edit by edit (edits are extracted with ERRANT):")
bullets([
    "Edit-type whitelist. Only grammatical edit types are accepted (agreement, tense, verb form, determiner, preposition, "
    "pronoun, noun number, word order, morphology, spelling, orthography). Lexical substitutions (R:NOUN, R:VERB, R:ADJ, "
    "R:OTHER ...), insertion/deletion of content words and optional punctuation are rejected because they change meaning or style.",
    "Rewrite budget. If more than 50% of the tokens would change, the whole model output is rejected as a paraphrase or hallucination.",
    "Likelihood margin. For every remaining edit the T5 model scores the sentence with only that edit applied and the "
    "unchanged sentence. The edit is kept only if log P(edited | source) - log P(unchanged | source) >= %.1f. The model must "
    "be clearly more confident in the change than in leaving the sentence alone." % MARGIN,
])
p("Rejected suggestions are returned in the JSON (rejected_edits) and shown in the interface, so the mechanism is "
  "transparent. If no rule fires and no model edit survives, the sentence is returned unchanged and labelled \"No error\".")
p("Table 3. Choice of the likelihood margin on the 200-sentence BEA-2019 tuning split (hybrid configuration).", bold=True, size=10)
table(["Margin", "Precision", "Recall", "F0.5", "GLEU", "Over-correction rate"],
      [(r["margin"], f3(r["precision"]), f3(r["recall"]), f3(r["f0.5"]), f3(r["gleu"]), pct(r["overcorrection_rate"])) for r in sweep],
      [1.4, 1.0, 1.0, 1.0, 1.0, 1.5])
p("Selection rule fixed before looking at the evaluation split: the highest F0.5 with an over-correction rate of at most "
  "10%%, which gives margin = %.1f. Larger margins keep improving precision and over-correction but lose recall." % MARGIN)
h("4.5 Stage 4: error classification and explanation", 2)
p("The original and final sentences are aligned with ERRANT, which returns edit spans and linguistically motivated types "
  "such as R:VERB:SVA, R:VERB:TENSE, U:PREP, M:DET, R:NOUN:NUM or R:WO. gec/categories.py maps them to the application "
  "categories. Edits produced by a rule carry the rule's specific explanation; edits produced by the model receive a "
  "template explanation chosen by type and operation (missing / unnecessary / replace).")
h("4.6 Context-dependent correction (advanced requirement)", 2)
table(["Input", "Output", "Why the context decides"], [
    ("I have seen him yesterday.", "I saw him yesterday.", "The finished-time adverbial \"yesterday\" is incompatible with the present perfect."),
    ("I have seen him before.", "unchanged", "Same verb phrase, but \"before\" is not a definite past time: the present perfect is correct."),
    ("The results of the experiment is significant.", "... are significant.", "The verb agrees with the head noun \"results\", not the adjacent noun \"experiment\"."),
    ("The quality of these apples are poor.", "... is poor.", "Mirror case: the adjacent noun is plural, the head noun \"quality\" is singular."),
    ("He bought an university book. / She is a honest person.", "a university / an honest", "The article depends on the sound of the following word, not on its first letter."),
    ("She cut himself while cooking.", "... herself ...", "The reflexive pronoun must agree with its antecedent, the subject \"She\"."),
    ("I know what is the answer.", "I know what the answer is.", "Inversion is wrong only because the question is embedded under \"know\"."),
], [2.3, 1.6, 2.7], size=8.5)
h("4.7 Limitations of the selected approach", 2)
bullets([
    "Rules cover a finite list of constructions and depend on the parser; a wrong parse of an ungrammatical sentence can make a rule fire wrongly or not at all.",
    "The T5 checkpoint is T5-base tuned on JFLEG only (a small corpus); it is far from state-of-the-art GEC systems and misses many learner errors.",
    "Sentences are corrected one at a time, so errors that need the previous sentence (pronoun reference, tense consistency across sentences) are not handled.",
    "The guard trades recall for safety: real corrections that the model is not confident about are discarded.",
    "English only; the model runs on CPU at roughly 0.3 to 1 second per sentence.",
])

h("4.8 Pretrained inference versus training or fine-tuning", 2)
p("The assignment asks us to separate using a pretrained model for inference from training or fine-tuning a model. "
  "This project does inference only. No gradient step is ever taken, no weights are updated, and no training or "
  "fine-tuning script exists in the code base. Table 4 lists every component.")
p("Table 4. What is pretrained, what is trained by us, and what is only configured.", bold=True, size=10)
table(["Component", "Origin", "Trained / fine-tuned by us?", "How it is used here"], [
    ("T5-base grammar model (vennify/t5-base-grammar-correction)", "Pretrained by Google (T5), then fine-tuned on JFLEG by its authors (vennify)",
     "No", "Inference: beam-search generation and forced-decoding likelihood scores, weights frozen (model.eval(), torch.no_grad())"),
    ("spaCy en_core_web_sm (tagger, parser, lemmatiser)", "Pretrained, downloaded as a package", "No",
     "Inference: part-of-speech tags and dependency parse feed the rules"),
    ("ERRANT 3.0 (edit alignment and classification)", "Rule-based tool, no learned weights", "No", "Extracts and labels edits between original and corrected text"),
    ("lemminflect (word inflection)", "Pretrained lookup/statistical inflection library", "No", "Produces inflected forms for rule corrections"),
    ("8 grammar rule families (gec/rules.py)", "Written by us by hand", "Not a model: no learning", "Pattern rules over the dependency parse"),
    ("Over-correction guard (gec/pipeline.py)", "Written by us: edit-type whitelist, 50% rewrite budget, likelihood margin", "No learned parameters",
     "Reuses the frozen T5 probabilities to accept or reject each edit"),
], [1.7, 1.7, 1.1, 2.1], size=8)
p("What was tuned, and why it is not training. One hyper-parameter, the guard likelihood margin (0.5), was chosen by "
  "sweeping values on a 200-sentence BEA-2019 tuning split (Table 3). This is selecting a threshold, not updating model "
  "parameters. The 300-sentence BEA evaluation split and the 60-sentence custom test set were never used for this choice. "
  "BEA-2019 data is used for analysis, tuning of that one threshold and evaluation only; it is not used as training data.")
p("Consequence for the results. Because the T5 checkpoint was fine-tuned by others on JFLEG, not on BEA-2019, its recall on "
  "BEA-2019 is limited (Section 8.3). Fine-tuning on BEA-2019 training data is listed as future work (Section 9), not something done in this submission.")

# ------------------------------------------------------------------ 5
h("5. Flask API implementation (Task 2A)")
table(["Endpoint", "Purpose"], [
    ("GET /", "Serves the single-page frontend."),
    ("POST /correct", "Accepts {\"text\": \"...\", \"mode\": \"hybrid\"} and returns the analysis as JSON. mode is optional: hybrid (default), hybrid_noguard, model, rule."),
    ("GET /health", "Reports that the engine and model are loaded."),
], [1.5, 5.1])
p("Processing of a POST /correct request in app.py:")
bullets([
    "Receive and validate: the body must be JSON (else HTTP 415) with a string field text (else 400); empty, non-English or over-long input returns 400 with a clear message.",
    "Preprocess and split the text into sentences.",
    "For each sentence run the engine: detection, classification, correction, guard.",
    "Return JSON with, for each sentence: original, corrected, error_category, the list of errors (original_text, "
    "corrected_text, category, errant_type, explanation, source), highlighted segments for the frontend and the edits blocked by the guard; plus corrected_text and a summary.",
    "The spaCy pipeline and the T5 model are loaded once when the server starts, not per request.",
])
p("Example request and (abridged) response:", bold=True)
code('POST /correct\nContent-Type: application/json\n\n{ "text": "She go to college every day. They was playing cricket." }')
code("""{ "mode": "hybrid",
  "results": [
    { "original": "She go to college every day.",
      "error_category": "Subject-verb agreement",
      "corrected": "She goes to college every day.",
      "has_error": true,
      "errors": [
        { "original_text": "go",
          "corrected_text": "goes",
          "category": "Subject-verb agreement",
          "errant_type": "R:VERB:SVA",
          "explanation": "The subject 'She' is singular, so the verb must be 'goes', not 'go'.",
          "source": "rule" } ] },
    { "original": "They was playing cricket.",
      "error_category": "Subject-verb agreement",
      "corrected": "They were playing cricket.", ... } ],
  "corrected_text": "She goes to college every day. They were playing cricket.",
  "summary": { "sentences": 2, "sentences_with_errors": 2, "total_errors": 2 } }""")

# ------------------------------------------------------------------ 6
h("6. Frontend implementation (Task 3)")
bullets([
    "Input section: text area with character counter, example buttons, an engine selector (used for the comparative study), the \"Check Grammar\" button and the \"Clear\" button.",
    "Output section: summary counters; the original text and corrected text side by side; one card per sentence with the "
    "original sentence, the corrected sentence, category badges and a table listing each identified error, its correction, its category and the explanation.",
    "Highlighting: wrong spans are shown in red with strike-through in the original; corrected spans in green in the corrected "
    "text; missing words are marked with a caret and deleted words with an empty-set sign. Correct sentences get a green \"No error - left unchanged\" card.",
    "JavaScript integration: fetch() sends an HTTP POST to /correct with the header Content-Type: application/json and the body "
    "JSON.stringify({text, mode}); the JSON response is rendered by building DOM nodes, so the page never reloads. User text is inserted with textContent only, which prevents HTML injection.",
    "Error handling: empty input (message, no request sent); HTTP errors (the server's JSON error message is shown); invalid or "
    "malformed JSON (structure check); backend not reachable (TypeError from fetch); time-out with AbortController. The button is disabled with a spinner while waiting.",
    "Responsive design: CSS grid with a breakpoint at 720 px; on narrow screens the two columns stack and the error table becomes a list.",
])
figure("01_home.jpg", "Figure 1. Home page on the Prayogshala lab VM: input section with the Check Grammar and Clear buttons.")
figure("02_basic_correction.jpg", "Figure 2. Result for the example request of the problem statement.")
figure("04_context_dependent.jpg", "Figure 3. Context-dependent correction: \"have seen ... yesterday\" is changed, \"have seen ... before\" is not.")
figure("05_correct_sentences_unchanged.jpg", "Figure 4. Grammatically correct sentences are returned unchanged.")
figure("06_guard_blocks_model_edit.jpg", "Figure 5. The over-correction guard blocks a low-confidence model suggestion and reports it (Sentence 1).")
figure("07_empty_input_error.jpg", "Figure 6. Handling of empty input.")
figure("08_backend_connection_error.jpg", "Figure 7. Handling of a backend connection failure (Flask server stopped).")
figure("09_responsive_narrow_viewport.jpg", "Figure 8. Responsive layout in a 480 px wide viewport (Firefox Responsive Design Mode).")

# ------------------------------------------------------------------ 7
h("7. Sample input and output")
p("Table 5. Output of the default configuration on the ten illustrative test cases of the problem statement.", bold=True, size=10)
table(["No.", "Input sentence", "System output", "Detected category", "Result"],
      [(i, hyb["T%02d" % i]["source"], hyb["T%02d" % i]["output"], hyb["T%02d" % i]["predicted_category"],
        "Correct" if hyb["T%02d" % i]["exact_match"] == "True" else "Wrong") for i in range(1, 11)],
      [0.4, 2.1, 2.1, 1.4, 0.6], size=8.5)
figure("03_ten_illustrative_cases.jpg", "Figure 9. The ten illustrative sentences in the interface: 9 errors fixed, 1 sentence already correct.")

# ------------------------------------------------------------------ 8
h("8. Evaluation results (Task 4)")
h("8.1 Test data", 2)
n_ctrl = custom["results"][D]["control_sentences"]
p("Test set 1 (evaluation/test_sentences.json): 60 sentences = the 10 illustrative cases + 35 new erroneous sentences (5 for "
  "each of the 7 categories) + 15 new correct control sentences; %d sentences contain an error and %d are correct controls. "
  "The control sentences were chosen to be tempting to over-correct (subjunctive, collective nouns, \"a European\", "
  "\"The news is\"). The sentences were written before the evaluation and the system was not modified after seeing its "
  "results on them, so the failures below are genuine." % (60 - n_ctrl, n_ctrl))
p("Test set 2: 300 unseen sentences sampled from BEA-2019 ABCN.dev (100 of them contain no gold edit), disjoint from the "
  "200 tuning sentences. This is real learner text with several errors per sentence, including word-choice and punctuation "
  "edits that our system deliberately does not attempt.")
h("8.2 Metrics and why they were chosen", 2)
bullets([
    "Edit-level Precision, Recall and F0.5 (ERRANT methodology). The edits between source and system output are compared with "
    "the edits between source and gold reference. Precision = correct edits / proposed edits; Recall = correct edits / gold "
    "edits. F0.5 weights precision twice as much as recall and is the standard GEC metric (CoNLL-2014, BEA-2019): a wrong "
    "\"correction\" is more harmful to a user than a missed error.",
    "GLEU (Napoles et al., 2015). An n-gram metric like BLEU that additionally penalises n-grams kept from the source that the "
    "reference changed. It rewards fluent, complete sentences and does not depend on edit alignment.",
    "Exact-match accuracy. The share of sentences whose output is identical to the reference; strict and easy to interpret.",
    "Detection F0.5. Sentence-level: was a sentence with an error flagged, and was a correct sentence left alone.",
    "Over-correction rate. Share of correct control sentences that the system modified.",
])
h("8.3 Comparative analysis of four configurations", 2)


def comparison(res):
    return [(k, v["TP"], v["FP"], v["FN"], f3(v["precision"]), f3(v["recall"]), f3(v["f0.5"]), f3(v["gleu"]),
             pct(v["exact_match"]), "%d/%d (%s)" % (v["overcorrected"], v["control_sentences"], pct(v["overcorrection_rate"])))
            for k, v in res["results"].items()]


HEAD = ["Configuration", "TP", "FP", "FN", "P", "R", "F0.5", "GLEU", "Exact", "Over-corrected controls"]
W = [2.0, 0.4, 0.4, 0.4, 0.55, 0.55, 0.55, 0.55, 0.6, 1.2]
p("Table 6. Results on test set 1 (60 sentences).", bold=True, size=10)
table(HEAD, comparison(custom), W, size=8.5)
p("Table 7. Results on test set 2 (300 unseen BEA-2019 sentences).", bold=True, size=10)
table(HEAD, comparison(bea), W, size=8.5)
c, b = custom["results"], bea["results"]
A_, B_, C_ = "A. Rule-based only", "B. Pretrained T5 only", "C. Hybrid (rules + T5), no guard"
p("Observations:")
bullets([
    "Rules versus model. On test set 1 the rules reach F0.5 %s and the T5 model %s. The model has perfect precision here but "
    "recall of only %s: it missed all five word-order errors and most tense and pronoun errors. On real learner text the picture "
    "reverses: the rules fire rarely (recall %s) while the model reaches F0.5 %s. Rules are strong on the constructions they "
    "were written for and nearly blind elsewhere." % (f3(c[A_]["f0.5"]), f3(c[B_]["f0.5"]), f3(c[B_]["recall"]), f3(b[A_]["recall"]), f3(b[B_]["f0.5"])),
    "Hybrid. Combining both gives the best scores on test set 1 (F0.5 %s without guard, %s with guard; exact match %s and %s), "
    "higher than either component alone." % (f3(c[C_]["f0.5"]), f3(c[D]["f0.5"]), pct(c[C_]["exact_match"]), pct(c[D]["exact_match"])),
    "Effect of the over-correction guard. On BEA-2019 the unguarded systems modify %d of 100 correct sentences; with the guard "
    "only %d. Precision rises from %s to %s, but recall falls from %s to %s and F0.5 from %s to %s. The guard is therefore a "
    "deliberate trade: far fewer unnecessary changes for fewer corrections. On test set 1 it costs one true correction "
    "(F0.5 %s to %s)." % (b[C_]["overcorrected"], b[D]["overcorrected"], f3(b[C_]["precision"]), f3(b[D]["precision"]),
                         f3(b[C_]["recall"]), f3(b[D]["recall"]), f3(b[C_]["f0.5"]), f3(b[D]["f0.5"]), f3(c[C_]["f0.5"]), f3(c[D]["f0.5"])),
    "The absolute scores on BEA-2019 are low for every configuration. About half of the gold edits are word-choice, punctuation "
    "and rephrasing edits, and a T5-base model tuned only on JFLEG is much weaker than current GEC systems. The numbers on the "
    "two test sets should not be compared with each other: test set 1 contains one clear textbook error per sentence.",
])
dres = c[D]
p("Table 8. Default configuration on test set 1, by category (sentences corrected exactly as the reference).", bold=True, size=10)
table(["Category", "Exactly corrected"], sorted(dres["per_category_exact"].items()), [3.0, 1.6])
p("Error classification: for %s of the erroneous test sentences the category reported by the application matches the "
  "category of the test item. Sentence-level detection: precision %s, recall %s." % (
      pct(dres["category_accuracy"]), f3(dres["detection_precision"]), f3(dres["detection_recall"])))

h("8.4 Error analysis: failure cases", 2)
p("Table 9. Sentences of test set 1 that the default configuration did not handle correctly.", bold=True, size=10)
fails = [r for r in hyb.values() if r["exact_match"] != "True"]
table(["ID", "Input", "System output", "Expected", "Type of failure"],
      [(r["id"], r["source"], r["output"], r["reference"], r["outcome"]) for r in fails], [0.4, 1.7, 1.7, 1.7, 1.1], size=8)
p("(a) Grammatical errors not detected.", bold=True)
bullets([
    "T18 \"I am living in this city since 2015.\" and T19 \"When I arrived, he already left.\" need the present perfect "
    "continuous and the past perfect. Our tense rules only handle the opposite direction (perfect or present with a finished "
    "past time). The T5 model proposed no change: both sentences are locally fluent, and choosing the aspect requires reasoning about the relation between two events.",
    "T29 \"We arrived to the airport late.\" The collocation table has no entry for arrive because the right preposition depends "
    "on the object (at the airport, in India); the model accepts \"arrived to\", which is frequent in learner and web text.",
    "T37 \"She speaks very well English.\" and T38 \"Always he comes late to class.\" Word-order errors need tokens to be moved. "
    "The rules cover four fixed patterns only, and the T5 model corrected none of the five word-order items: seq2seq GEC models "
    "prefer local substitutions, and reordering is rare in their training data.",
    "T31 \"Me and my brother went to the park.\" The pronoun rule skips coordinated subjects on purpose, because the fix also "
    "requires reordering (\"My brother and I\").",
])
p("(b) Incorrect or meaning-changing corrections.", bold=True)
bullets([
    "T24 \"I need a information about the course.\" became \"I need an information ...\". The a/an rule looked only at the "
    "sound of the next word and produced a different error; it does not know that information is uncountable and takes no "
    "indefinite article. The model then proposed deleting the article, but the guard rejected that edit for low confidence. Two components interacted badly.",
    "BEA-2019: \"50 years is a very long time and people lives will definitely change ...\" became \"50 years are a very long "
    "time and people live will ...\". Two rule errors: a plural measure phrase (50 years) takes a singular verb, which the "
    "agreement rule does not model, and the tagger read the noun \"lives\" as a verb because the apostrophe of \"people's\" is "
    "missing. This output is worse than the input and shows the risk of rules that bypass the guard.",
    "BEA-2019: \"One of their jobs is to watch out their human family.\" became \"... watch out for their human family\" "
    "(reference: \"watch over\"). The inserted preposition is grammatical but changes the meaning from guarding to being careful about.",
])
p("(c) Unnecessary correction of a grammatically correct sentence.", bold=True)
bullets([
    "T53 \"He suggested that she take a short break.\" was changed to \"... she takes ...\". This is the mandative subjunctive, "
    "which requires the base form. The agreement rule has an exception for bare-infinitive complements, but the tagger "
    "labelled \"take\" as a present-tense verb (VBP), so the exception did not apply. Rule edits are not checked by the guard.",
    "BEA-2019: \"basketball is an outdoor activity.\" was capitalised to \"Basketball ...\". The gold annotation leaves it "
    "unchanged, so it counts as over-correction although most readers would accept the change.",
])
h("8.5 Over-correction analysis", 2)
p("Table 10. How often each configuration modifies a grammatically correct sentence.", bold=True, size=10)
table(["Configuration", "Test set 1 controls (16)", "BEA-2019 correct sentences (100)"],
      [(k, "%d (%s)" % (c[k]["overcorrected"], pct(c[k]["overcorrection_rate"])),
        "%d (%s)" % (b[k]["overcorrected"], pct(b[k]["overcorrection_rate"]))) for k in c], [2.8, 1.9, 1.9])
p("The unguarded neural model changes about one in six correct learner sentences (mostly added commas, article changes and "
  "rephrasing). The guard reduces this to %s. On test set 1 the single over-correction (T53) comes from a rule, not from "
  "the model." % pct(b[D]["overcorrection_rate"]))
p("Methods to reduce over-correction further:")
bullets([
    "Apply a confidence check to rule edits as well, for example require that the language model does not strongly prefer the original sentence.",
    "Add a grammaticality classifier (for example a model trained on CoLA) as a first gate, and skip correction for sentences judged acceptable.",
    "Raise the likelihood margin, or calibrate one margin per edit type (Table 3 shows the trade-off).",
    "Use a tagger and parser trained on learner text, or parse the model-corrected sentence, so that rules see fewer wrong analyses.",
    "Use a sequence-tagging GEC model such as GECToR, which has an explicit KEEP tag and a tunable keep-confidence bias.",
    "Never apply optional or stylistic edits automatically (commas, synonyms); show them as suggestions that the user may accept.",
])

# ------------------------------------------------------------------ 9
h("9. Limitations and future improvements")
table(["Limitation observed in the experiments", "Proposed improvement"], [
    ("Low recall on real learner text (BEA-2019 recall %s with the guard): the JFLEG-tuned T5-base model is weak and the guard discards uncertain edits." % f3(b[D]["recall"]),
     "Use or fine-tune a stronger model on BEA-2019 training data (W&I+LOCNESS train, FCE, cLang-8), e.g. T5-large or GECToR; calibrate the margin per edit type."),
    ("Rules bypass the guard and depend on a parser trained on correct text; wrong parses cause wrong corrections (T53, T24, the \"50 years\" case).",
     "Validate rule edits with the language model, add countability and measure-phrase knowledge, and resolve conflicts between rule and model edits jointly."),
    ("Tense/aspect choice and word order are weakly covered (4/6 and 3/5 on test set 1); sentences are processed in isolation.",
     "Give the model the preceding sentences as context (document-level GEC, as in the doc-gec paper) and add data-driven reordering."),
    ("Explanations for model edits are generic templates; a sentence with several interacting errors may get partial fixes.",
     "Generate explanations with a model trained on explanation data, or retrieve the relevant grammar rule for each ERRANT type."),
    ("CPU inference takes 0.3 to 1 s per sentence; a single Flask process.", "Batch sentences, quantise or distil the model, serve with gunicorn and a GPU."),
], [3.3, 3.3], size=9)

# ------------------------------------------------------------------ 10
h("10. Mandatory analytical questions")
h("Q1. How does the Flask application communicate with the NLP model? Request-response workflow.", 2)
p("The model lives inside the Flask process as an ordinary Python object. When app.py starts it builds one GrammarCorrector, "
  "which loads the spaCy pipeline, ERRANT and the T5 tokenizer and weights into memory once. The workflow of a request is:")
bullets([
    "1. The browser sends POST /correct with a JSON body {\"text\": ...}.",
    "2. Flask routes it to the correct() view, parses the JSON (request.get_json) and validates it; invalid input is answered immediately with a 4xx JSON error.",
    "3. The text is normalised and split into sentences.",
    "4. For each sentence the view calls corrector.correct_sentence(): spaCy parses it, the rules propose edits, the sentence is "
    "tokenised into sub-word ids and passed to model.generate(); the output ids are decoded to text; the guard scores candidate edits with a second forward pass.",
    "5. ERRANT aligns original and corrected sentence; edits are mapped to categories and explanations.",
    "6. The view assembles a Python dict and returns it with jsonify (HTTP 200, Content-Type: application/json).",
    "7. The browser receives the JSON and updates the page.",
])
p("Flask is thus the adapter between HTTP and Python function calls; loading the model once at start-up keeps each request fast.")
h("Q2. Role of JavaScript fetch(); why JSON?", 2)
p("fetch() is the browser API for asynchronous HTTP requests. In app.js it sends the POST request to /correct with the header "
  "Content-Type: application/json and the body JSON.stringify({text, mode}) and returns a Promise. With async/await the script "
  "waits for the response without blocking the page, checks response.ok, parses the body with response.json() and builds the "
  "result cards in the DOM. Because only data is exchanged, the page is never reloaded and the user's text stays in place. "
  "fetch() also exposes the failure modes we handle: a rejected promise for network errors, the status code for server errors and AbortController for time-outs.")
p("JSON is used because it is text-based, language-independent and maps directly to the native data structures on both sides: "
  "Python dicts and lists on the server (jsonify) and JavaScript objects and arrays in the browser. It represents the nested "
  "structure we need (sentences containing lists of errors) compactly, is human-readable for debugging, and is the standard "
  "format for REST APIs, so the same endpoint can serve other clients such as curl or a mobile app.")
h("Q3. How does a pretrained Transformer perform GEC? Contextual embeddings and sequence-to-sequence learning.", 2)
p("GEC is treated as monolingual translation from erroneous English to correct English. T5 is an encoder-decoder Transformer. "
  "The encoder turns each sub-word token into a contextual embedding: through stacked self-attention layers every token's "
  "vector is computed from all other tokens of the sentence. The vector for \"have\" in \"Each student have submitted\" therefore "
  "encodes that its subject is the singular \"student\" modified by \"each\", and the vector for \"seen\" in \"have seen him "
  "yesterday\" is influenced by \"yesterday\". A static embedding would give the same vector for \"have\" in every sentence and "
  "could not signal the error. The decoder generates the corrected sentence token by token; at each step it attends to the "
  "encoder's contextual embeddings (cross-attention) and to the tokens it has already produced, and outputs a probability "
  "distribution over the vocabulary. Beam search keeps the most probable output sequences. Most tokens are copied, and at an "
  "error position the correct form receives a higher probability than the copied one.")
p("Sequence-to-sequence learning: T5 was first pretrained on large unlabelled text with a span-corruption objective and then "
  "fine-tuned by its authors on pairs (erroneous sentence, corrected sentence) with teacher forcing, minimising the "
  "cross-entropy of the reference tokens. Because input and output lengths are independent, one model can replace, insert, "
  "delete and reorder words. In this project the model is used only at inference time; our guard reuses the same probability distribution to measure how confident the model is in each edit.")
h("Q4. How does the application distinguish incorrect sentences from valid sentences?", 2)
p("A sentence is reported as incorrect only when at least one edit survives the pipeline; otherwise it is returned unchanged "
  "with the label \"No error\". Four mechanisms keep valid sentences untouched: (1) rules require a positive syntactic "
  "configuration and contain explicit exceptions for valid constructions (subjunctive \"if I were\", collective and quantity "
  "subjects, \"a European\", present perfect with \"since\"); (2) the edit-type whitelist discards stylistic and lexical model "
  "edits; (3) the rewrite budget rejects paraphrases; (4) the likelihood margin accepts a model edit only when the model "
  "prefers the edited sentence to the unchanged one by at least %.1f in log-probability. For a correct sentence the unchanged "
  "copy is usually the most probable output, so no edit passes. Measured result: %d of %d control sentences in test set 1 and "
  "%d of 100 correct BEA-2019 sentences were modified, against %d of 100 without the guard." % (
      MARGIN, c[D]["overcorrected"], c[D]["control_sentences"], b[D]["overcorrected"], b[C_]["overcorrected"]))
h("Q5. Three limitations based on the experimental results, with improvements.", 2)
bullets([
    "Limited recall. On unseen BEA-2019 text the default system finds only %s of the gold edits (precision %s); on test set 1 it "
    "missed 6 of 44 erroneous sentences, mainly tense/aspect and word order. Improvement: a stronger GEC model fine-tuned on "
    "BEA-2019 training data, and per-type calibration of the guard instead of one global margin." % (pct(b[D]["recall"]), f3(b[D]["precision"])),
    "Rule errors caused by parsing ungrammatical text. T53 (subjunctive changed), T24 (\"an information\") and the \"50 years "
    "are\" case are all wrong rule edits, and rule edits skip the guard. Improvement: score rule edits with the language "
    "model too, add lexical knowledge (countability, measure phrases), and use learner-adapted taggers.",
    "No context beyond the sentence and only template explanations. Aspect errors such as T19 and pronoun reference across "
    "sentences cannot be solved sentence by sentence. Improvement: document-level correction with previous sentences as "
    "context, and model-generated explanations.",
])

# ------------------------------------------------------------------ 11
h("11. Implementation on the BITS Prayogshala lab and execution instructions")
lab_note = os.path.join(ROOT, "report", "lab_note.txt")
if os.path.exists(lab_note):
    p(open(lab_note).read().strip())
figure("00_lab_portal_session_running.jpg", "Figure 10. BITS Prayogshala portal: virtual lab session NLP APPLICATIONS - AIMLCZG519 in RUNNING state.")
figure("10_lab_terminal_api_test.jpg", "Figure 11. Prayogshala lab VM terminal: Flask server started and POST /correct tested with curl.")
p("Requirements: Python 3.9 or newer, internet access for the first run (pip packages and the T5 weights, about 900 MB).")
code("python3 -m venv .venv && source .venv/bin/activate\npip install -r requirements.txt\npython app.py            # then open http://127.0.0.1:5000\n\n"
     "python data/prepare_dataset.py --download     # Task 1: BEA-2019 preparation\npython evaluation/evaluate.py                 # Task 4: 60 test sentences\n"
     "python evaluation/evaluate.py --data bea      # Task 4: 300 BEA-2019 sentences\npython evaluation/evaluate.py --data tune --sweep   # guard threshold")
p("Public deployment. The same code also runs as a Docker container (Dockerfile: CPU-only PyTorch, gunicorn) on a "
  "Hugging Face Space: %s . It serves the full hybrid engine (rules + pretrained T5 + guard); the Space sleeps when idle "
  "and takes about a minute to wake up." % LIVE)
p("Deliverables in the submitted archive: app.py and gec/ (backend and NLP engine); templates/ and static/ (frontend); "
  "data/prepare_dataset.py and data/processed/ (dataset statistics and samples); evaluation/ (test sentences, metrics, "
  "evaluation script, results for every sentence and configuration); screenshots/; report/; README.md; requirements.txt.")

h("References")
bullets([
    "Bryant, C., Felice, M., Andersen, O., Briscoe, T. (2019). The BEA-2019 Shared Task on Grammatical Error Correction. BEA Workshop.",
    "Yuan, Z., Bryant, C. (2021). Document-level grammatical error correction. BEA Workshop. github.com/chrisjbryant/doc-gec",
    "Bryant, C., Felice, M., Briscoe, T. (2017). Automatic annotation and evaluation of error types for grammatical error correction (ERRANT). ACL.",
    "Raffel, C. et al. (2020). Exploring the limits of transfer learning with a unified text-to-text transformer (T5). JMLR.",
    "Napoles, C., Sakaguchi, K., Post, M., Tetreault, J. (2015). Ground truth for grammatical error correction metrics (GLEU). ACL.",
    "Napoles, C., Sakaguchi, K., Tetreault, J. (2017). JFLEG: A fluency corpus and benchmark for grammatical error correction. EACL.",
    "Model card: huggingface.co/vennify/t5-base-grammar-correction. Libraries: Flask, spaCy, Hugging Face Transformers, PyTorch, LemmInflect.",
])

os.makedirs(os.path.dirname(OUT), exist_ok=True)
doc.save(OUT)
print("Saved", OUT)
save_tex()
