"""Local fact matching. One note is one document, even for reversed cards."""
from collections import Counter
from html import escape
from functools import cache
from hashlib import blake2s
from math import log
from pathlib import Path
import re
from unicodedata import normalize

from anki.utils import strip_html

LANGS = "en it es fr pt de hu pl".split()


def tokens(text):
    return re.findall(r"[^\W\d_]{3,}", normalize("NFC", text.casefold()))


@cache
def catalog():
    rows = []
    for line in Path(__file__).with_suffix(".txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        keywords, *phrases = line.split("|")
        assert len(phrases) == len(LANGS)
        rows.append((set(tokens(keywords)), phrases))
    return rows


def weights(documents, vocabulary):
    df, tf = Counter(), Counter()
    count = 0
    for fields in documents:
        count += 1
        terms = Counter(w for w in tokens(strip_html(fields)) if w in vocabulary)
        df.update(terms.keys())
        for word, freq in terms.items():
            tf[word] += 1 + log(freq)
    return {w: tf[w] * log((count + 1) / n) for w, n in df.items()}


def note_texts(col):
    # Bound memory even for large collections with long HTML fields.
    last = -1
    while batch := col.db.all("""
        select id, flds from notes n where id > ?
        and exists (select 1 from cards c where c.nid=n.id)
        order by id limit 512
    """, last):
        for last, fields in batch:
            yield fields


def ranked_facts(col, language, state):
    rows = catalog()
    if "scores" not in state:
        vocab = set().union(*(keys for keys, _ in rows))
        scores = weights(note_texts(col), vocab)
        state["scores"] = [sum(scores.get(w, 0) for w in keys) for keys, _ in rows]
    return localized_facts(language, state["scores"])


def localized_facts(language, scores=None):
    rows = catalog()
    if not scores or len(scores) != len(rows):
        scores = [0] * len(rows)
    scale = (len(rows) // 3 - 1) / max(scores) if max(scores) else 0
    language_index = LANGS.index(language)
    result = []
    for index in sorted(range(len(rows)), key=scores.__getitem__, reverse=True):
        phrases = rows[index][1]
        text = phrases[language_index]
        result.append(dict(id=blake2s(phrases[0].encode(), digest_size=12).hexdigest(),
                           text=text, preview=fact_preview(text),
                           alpha=1 + scale * scores[index], matched=scores[index] > 0))
    return result


# Keep the original phrases as stable history keys and plain-text fallbacks.
_FORMULA = re.compile(
    r"\\\((.+?)\\\)|\\\[(.+?)\\\]|\$\$(.+?)\$\$|\$([^$\n]+)\$|"
    r"\d+⁄\d+|\d+½|−1|\d[\d ]*[²³]|(?:[A-Z][₀-₉]*)+[₀-₉]"
)
_SUBSCRIPT = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def fact_preview(text):
    def formula(match):
        value = match[0]
        if match.lastindex:
            tex = match[match.lastindex]
        elif "⁄" in value:
            a, b = value.split("⁄")
            tex = rf"\frac{{{a}}}{{{b}}}"
        elif value.endswith("½"):
            tex = value[:-1] + r"\frac{1}{2}"
        elif value[0].isalpha():
            tex = re.sub("[₀-₉]+", lambda m: "_{" + m[0].translate(_SUBSCRIPT) + "}", value)
            tex = r"\mathrm{" + tex + "}"
        else:
            tex = value.replace("−", "-").replace("²", "^2").replace("³", "^3").replace(" ", r"\,")
        return '<span class="ba-tex">' + tex + "</span>"

    return _FORMULA.sub(formula, escape(text))
