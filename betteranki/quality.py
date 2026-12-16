"""Read-only checks on note fields for the Browse sidebar."""

from collections import defaultdict
from html import unescape
import os
import re
import unicodedata
from urllib.parse import unquote

from anki.utils import strip_html


try:
    from rapidfuzz.distance.Levenshtein import distance
except ImportError:
    if __package__:
        from ._rapidfuzz import distance
    else:
        from _rapidfuzz import distance


def edit_limit(length):
    # Relax from 98% similarity to 94% over the first 120 characters.
    return length * (60 + min(length, 120)) // 3000


def normalized_side(html):
    html = re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", "", html, flags=re.I | re.S)
    html = re.sub(r"""<img\b[^>]*\bsrc=["']?([^"'>]+)[^>]*>""", r" image:\1 ", html, flags=re.I)
    text = unicodedata.normalize("NFKC", unescape(strip_html(html))).casefold()
    return " ".join(text.split())


def similar(a, b):
    if a == b:
        return True
    limit = edit_limit(max(len(a), len(b)))
    if not limit or abs(len(a) - len(b)) > limit:
        return False
    return distance(a, b, score_cutoff=limit) <= limit


_NUMBERS = re.compile(r"[-−+]?\d+(?:[.,]\d+)*")


def duplicate_cards(rows):
    """Compare ordered sides. A card can never match its own note's siblings."""
    groups = defaultdict(list)
    for cid, nid, front, back in rows:
        question, answer = normalized_side(front), normalized_side(back)
        if question and answer:
            groups[question, answer].append((cid, nid))
    flagged = set()
    # Shared boilerplate can obscure a changed coefficient, date or percentage.
    buckets = defaultdict(list)
    for sides, members in groups.items():
        numbers = tuple(tuple(_NUMBERS.findall(side)) for side in sides)
        buckets[numbers].append(sides)
        if len({nid for _, nid in members}) > 1:
            flagged.update(cid for cid, _ in members)
    for bucket in buckets.values():
        if len(bucket) > 1:
            flag_near_matches(bucket, groups, flagged)
    return flagged


def flag_near_matches(bucket, groups, flagged):
    index = defaultdict(set)
    for sides in sorted(bucket, key=lambda pair: len(pair[0])):
        question, answer = sides
        members = groups[sides]
        # With k edits one of k+1 disjoint chunks must survive unchanged.
        # Index every substring of the minimum chunk size (up to 8).
        length = len(question)
        parts = edit_limit(length) + 1
        width = min(8, length // parts)
        candidates = set()
        for i in range(parts):
            start = i * length // parts
            candidates.update(index.get(question[start:start + width], ()))
        for other in candidates:
            if not similar(question, other[0]) or not similar(answer, other[1]):
                continue
            for cid, nid in members:
                for other_id, other_nid in groups[other]:
                    if nid != other_nid:
                        flagged.update((cid, other_id))
        # Shorter keys with no allowed edits only need their full prefix.
        for size in {width, 8}:
            for i in range(length - size + 1):
                index[question[i:i + size]].add(sides)


def rendered_cards(col):
    for cid, nid in col.db.all("select id, nid from cards"):
        rendered = col.get_card(cid).render_output(browser=True)
        question, answer = rendered.question_text, rendered.answer_text
        divider = re.search(r"""<hr\b[^>]*\bid\s*=\s*["']?answer\b[^>]*>""", answer, re.I)
        if divider:
            answer = answer[divider.end():]
        elif question and answer.startswith(question) and answer[len(question):].startswith(("<br", "\n")):
            answer = answer[len(question):]
        yield cid, nid, question, answer


_TOKENS = re.compile(r"\\(?:[()\[\]]|(?:begin|end)\{[^{}]+\}|(?:text(?:rm|it|bf|sf|tt|normal)?|mbox)\s*\{|[{}\\])|\$\$|\[/?(?:latex|\$\$?)\]|[{}]", re.I)
_CLOSE = {r"\(": r"\)", r"\[": r"\]", "$$": "$$", "[latex]": "[/latex]", "[$]": "[/$]", "[$$]": "[/$$]"}


def broken_math(field):
    stack = []
    field = re.sub(r"<(?:pre|code)\b[^>]*>.*?</(?:pre|code)>|```.*?```|`[^`\n]*`", "", field, flags=re.S | re.I)
    for match in _TOKENS.finditer(unescape(strip_html(field))):
        token = match[0]
        if token.startswith("["):
            token = token.lower()
        if token == "}" and stack and stack[-1] == "text":
            stack.pop()
        elif stack and token == stack[-1]:
            stack.pop()
        elif token in _CLOSE:
            # Text inside a formula may switch back to inline math.
            if stack and not (token == r"\(" and stack[-1] == "text"):
                return True
            stack.append(_CLOSE[token])
        elif token in _CLOSE.values():
            return True
        elif stack:
            if token == "{":
                stack.append("text" if stack[-1] == "text" else "}")
            elif token != "\\{" and token.endswith("{"):
                stack.append("text")
            elif token.startswith(r"\begin{"):
                stack.append(token.replace("begin", "end", 1))
            elif token == "}" or token.startswith(r"\end{"):
                return True
    return bool(stack)


def flagged_notes(col, check, cache=None):
    revision = col.db.scalar("select mod from col")
    media_stamp = os.stat(col.media.dir()).st_mtime_ns if check == "inconsistencies" else None
    key = revision, media_stamp
    if cache is not None and check in cache and cache[check][0] == key:
        return cache[check][1]
    result = scan_notes(col, check)
    if cache is not None:
        cache[check] = key, result
    return result


def scan_notes(col, check):
    if check == "duplicates":
        return duplicate_cards(rendered_cards(col))
    rows = col.db.all("select id, flds from notes")
    directory = col.media.dir()
    media = set(os.listdir(directory))

    def exists(name):
        # Let the volume resolve case and Unicode variants on a cache miss.
        return name in media or (
            name == os.path.basename(name) and "\x00" not in name
            and os.path.isfile(os.path.join(directory, name))
        )

    def inconsistent(fields):
        for field in fields.split("\x1f"):
            if broken_math(field):
                return True
            for pattern in col.media.regexps:
                for match in re.finditer(pattern, field):
                    name = unescape(match["fname"]).strip()
                    if not name or name.startswith("#"):
                        continue
                    if re.match(r"^(?:[a-z][\w+.-]*:|//)", name, re.I):
                        continue
                    filename = re.split("[?#]", name)[0].removeprefix("./")
                    if not any(exists(item) for item in (name, filename, unquote(filename))):
                        return True
        return False
    return {nid for nid, fields in rows if inconsistent(fields)}
