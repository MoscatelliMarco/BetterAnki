"""Multilingual direct voice commands across BetterAnki's supported languages."""

import re
import unicodedata
from functools import lru_cache

from .. import lookup
from . import phrases as p
from .audio import normalized


def fold(text):
    """Lowercase, strip punctuation, and fold diacritics for STT resilience."""
    words = normalized(text)
    if not words:
        return ""
    decomposed = unicodedata.normalize("NFKD", words)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.replace("ł", "l").replace("ß", "ss")


_ANSWER_MENTION_WORDS = frozenset(
    {
        "answer",
        "both",
        "back",
        "solution",
        "risposta",
        "entrambi",
        "retro",
        "soluzione",
        "respuesta",
        "ambos",
        "reverso",
        "dorso",
        "solucion",
        "reponse",
        "verso",
        "resposta",
        "solucao",
        "antwort",
        "beide",
        "ruckseite",
        "rueckseite",
        "losung",
        "loesung",
        "valasz",
        "valaszt",
        "valaszra",
        "valaszrol",
        "hatlap",
        "megoldas",
        "megoldast",
        "odpowiedz",
        "odpowiedzi",
        "obie",
        "tyl",
        "rozwiazanie",
        "rozwiazania",
    }
)


def mentions_answer(text):
    """Return True when spoken text explicitly references the answer or both sides."""
    folded = fold(text)
    if set(folded.split()) & _ANSWER_MENTION_WORDS:
        return True
    return any(
        phrase in folded
        for phrase in ("les deux", "mindket", "tutta la carta", "toda la tarjeta", "toute la carte")
    )


# Polish "SI" (Sztuczna Inteligencja) collides with IT/ES "si" ("yes"), so only accept
# it inside explicit Polish ask/search constructions.
_POLISH_AI_MARKERS = frozenset({"zapytaj", "zapytaj sie", "spytaj", "pytaj", "zapytac"})
_POLISH_SEARCH_CONNECTORS = frozenset(
    {
        "z",
        "ze",
        "uzywajac",
        "za pomoca",
        "przy uzyciu",
        "przy pomocy",
        "z uzyciem",
        "korzystajac z",
        "z wykorzystaniem",
    }
)

_HU_TARGET_SUFFIXES = (
    "segitsegevel",
    "hasznalataval",
    "et",
    "at",
    "t",
    "val",
    "vel",
    "mel",
    "mal",
    "dal",
    "kal",
    "kel",
    "tal",
    "nel",
)


def _match_site(text):
    compact = text.replace(" ", "")
    for site in lookup.CHATS:
        if compact == site.casefold():
            return site
    return None


def _strip_leading_phrase(text, phrases):
    for phrase in phrases:
        if text == phrase:
            return phrase, ""
        lead = phrase + " "
        if text.startswith(lead):
            return phrase, text[len(lead) :].strip()
    return None, text


def _strip_trailing_phrase(text, phrases):
    for phrase in phrases:
        if text == phrase:
            return phrase, ""
        tail = " " + phrase
        if text.endswith(tail):
            return phrase, text[: -len(tail)].strip()
    return None, text



# Whole utterances only. "Small", "large" and bare numbers can be card
# content, deck picks, or scroll distances, so require a size target.
_SIZE_NAMES = {
    "xs": ("xs", "x s", "extra small", "smallest", "minimum", "80", "eighty"),
    "s": ("s", "small", "90", "ninety"),
    "default": ("default", "normal", "medium", "regular", "100", "one hundred"),
    "l": ("l", "large", "110", "one hundred ten", "one hundred and ten"),
    "xl": ("xl", "x l", "extra large", "largest", "biggest", "maximum", "120",
           "one hundred twenty", "one hundred and twenty"),
}
_SIZE_ALIASES = {word: size for size, words in _SIZE_NAMES.items() for word in words}
_SIZE_TARGET = r"(?:(?:the|my) )?(?:(?:text|font|interface|ui|screen|display|app)(?: size)?|size(?: of (?:the )?(?:text|font|interface|ui))?|zoom)"
_SIZE_COMMANDS = {
    "it": (r"(?:aumenta|ingrandisci)", r"(?:riduci|diminuisci|rimpicciolisci)", "imposta", r"(?:il testo|la dimensione del testo|le dimensioni del testo|l interfaccia)"),
    "es": ("aumenta", r"(?:reduce|disminuye)", "ajusta", r"(?:el texto|el tamano del texto|la interfaz)"),
    "fr": ("augmente", r"(?:reduis|diminue)", "regle", r"(?:le texte|la taille du texte|l interface)"),
    "pt": ("aumente", r"(?:reduza|diminua)", "defina", r"(?:o texto|o tamanho do texto|a interface)"),
    "de": ("vergrossere", "verkleinere", "setze", r"(?:die schrift|den text|die schriftgrosse)"),
    "hu": ("noveld", "csokkentsd", "allitsd", r"(?:a betumeretet|a szoveg meretet)"),
    "pl": ("zwieksz", "zmniejsz", "ustaw", r"(?:tekst|rozmiar tekstu|rozmiar czcionki)"),
}


def size_command(words, code):
    if code in ("", "en"):
        request = re.sub(r"^(?:(?:can|could|would) you (?:please )?|i want you to |i d like you to )", "", words)
        for action, verbs, adjectives, direction in (
            ("increase", "increase|enlarge|raise", "bigger|larger", "in"),
            ("decrease", "decrease|shrink|reduce|lower", "smaller", "out"),
        ):
            if re.fullmatch(rf"(?:(?:{verbs}) {_SIZE_TARGET}|make {_SIZE_TARGET} (?:a bit )?(?:{adjectives})|zoom {direction})", request):
                return action
        if re.fullmatch(rf"reset {_SIZE_TARGET}(?: to (?:the )?default)?", request):
            return "default"
        if match := re.fullmatch(rf"(?:(?:set|change|make|switch) )?{_SIZE_TARGET} (?:to )?(.+?)(?: percent)?", request):
            return _SIZE_ALIASES.get(match[1])
    for language, (up, down, set_to, target) in _SIZE_COMMANDS.items():
        if code and code != language:
            continue
        if re.fullmatch(rf"{up} {target}", words):
            return "increase"
        if re.fullmatch(rf"{down} {target}", words):
            return "decrease"
        if match := re.fullmatch(rf"{set_to} {target} (?:a|al|auf|na|para) (xs|x s|s|l|xl|x l|80|90|100|110|120)", words):
            return _SIZE_ALIASES[match[1]]


def _alt(items):
    return "(?:" + "|".join(items) + ")" if items else "(?!)"


@lru_cache(maxsize=10)
def grammar(code):
    return Grammar(code)


class Grammar:
    """Build the command vocabulary once per language. Auto combines all phrase lists."""

    def __init__(self, code):
        self.code = code
        self.english = code in ("", "en")

        def terms(*tables):
            values = {
                word for table in tables for lang, words in table.items()
                if not code or lang == code or (lang == "*" and code in p.RATING_LABELS)
                for word in words
            }
            return tuple(sorted(values, key=len, reverse=True))

        def mapping(groups):
            return {word: name for name, table in groups.items() for word in terms(table)}

        self.polite_phrases = terms(p.POLITE_PHRASES)
        self.interrupt = terms(p.INTERRUPT)
        self.resume_audio = terms(p.RESUME_AUDIO)
        self.audio = mapping({"pause_audio": p.PAUSE_AUDIO, "replay_audio": p.REPLAY_AUDIO})
        self.browser_close = {fold(word) for word in terms(p.BROWSER_CLOSE)}
        self.scroll = {
            fold(template.format(alias)): (tool, direction)
            for lang, (directions, study, browser) in p.SCROLL_PHRASES.items()
            if not code or lang == code
            for tool, templates in (("scroll", study), ("browser_scroll", browser))
            for template in templates
            for direction, word in zip(("up", "down"), directions)
            for alias in ({"up": ("up", "above"), "down": ("down", "below")}.get(word, (word,)))
        }
        self.deck_phrases = mapping({
            "cancel": p.DECK_CANCEL, "previous": p.DECK_PREVIOUS, "open_deck": p.DECK_OPEN,
            "more": p.DECK_MORE, "confirm": p.DECK_CONFIRM,
        })
        self.deck_phrases = {fold(word): kind for word, kind in self.deck_phrases.items()}
        self.deck_numbers = {
            word: index for row in terms(p.DECK_NUMBERS) for index, word in enumerate(row.split())
        }
        self.deck_fillers = terms(p.DECK_FILLERS)
        self.deck_nouns = terms(p.DECK_NOUNS)
        self.rating_words = mapping({
            "again": p.RATING_WORDS_AGAIN, "hard": p.RATING_WORDS_HARD, "good": p.RATING_WORDS_GOOD,
            "easy": p.RATING_WORDS_EASY, "fail": p.RATING_WORDS_FAIL, "pass": p.RATING_WORDS_PASS,
        })
        self.rating_lead_ins = terms(p.RATING_LEAD_INS)
        self.show_phrases = terms(p.SHOW_PHRASES)
        self.undo_phrases = terms(p.UNDO_PHRASES)
        self.scope_map = mapping({
            "question": p.SCOPE_MAP_QUESTION, "answer": p.SCOPE_MAP_ANSWER,
            "both": p.SCOPE_MAP_BOTH, "selection": p.SCOPE_MAP_SELECTION,
        })
        self.only_tails = terms(p.ONLY_TAILS)
        self.scope_connectors = terms(p.SCOPE_CONNECTORS)
        self.card_refs = terms(p.CARD_REFS)
        self.web_markers = terms(p.WEB_MARKERS)
        self.search_verbs = terms(p.SEARCH_VERBS)
        self.search_verbs_final = terms(p.SEARCH_VERBS_FINAL)
        self.search_prefixes = terms(p.SEARCH_PREFIXES)
        self.standalone_search = terms(p.STANDALONE_SEARCH)
        self.ask_verbs = terms(p.ASK_VERBS)
        self.ask_verbs_final = terms(p.ASK_VERBS_FINAL)
        self.ai_search_connectors = terms(p.AI_SEARCH_CONNECTORS)
        self.target_prefixes = terms(p.TARGET_PREFIXES)
        self.generic_ai_targets = terms(p.GENERIC_AI_TARGETS)
        self.flag_color_words = mapping({
            "red": p.FLAG_COLOR_WORDS_RED, "orange": p.FLAG_COLOR_WORDS_ORANGE, "green": p.FLAG_COLOR_WORDS_GREEN,
            "blue": p.FLAG_COLOR_WORDS_BLUE, "pink": p.FLAG_COLOR_WORDS_PINK,
            "turquoise": p.FLAG_COLOR_WORDS_TURQUOISE, "purple": p.FLAG_COLOR_WORDS_PURPLE,
        })

        def alt(*tables):
            return _alt(terms(*tables))

        det = rf"(?:{alt(p.TARGET_DETS)} )?"
        pronoun = alt(p.CARD_TARGET_PRONOUNS)
        card = rf"(?:{det}{alt(p.CARD_TARGET_NOUNS)}|{pronoun})"
        note = rf"(?:{det}{alt(p.CARD_TARGET_NOUNS, p.NOTE_TARGET_NOUNS)}|{pronoun})"
        flag = alt(p.FLAG_NOUNS)
        color = _alt(self.flag_color_words)
        location = rf"(?: (?:{alt(p.LOC_PREPS)} )?{card})?"
        prep = rf"(?:{alt(p.AS_PREPS)} )?"
        all_flags = rf"(?:{alt(p.ALL_FLAGS)} )?"
        colored = rf"(?:{flag} (?P<c1>{color})|(?P<c2>{color}) {flag})"
        self.bare_color_set = re.compile(colored)

        def flag_patterns(verbs, suffixes, final, *, setting=False):
            before = prep if setting else ""
            after = rf"(?: {flag})?" if setting else rf" {flag}"
            return (
                re.compile(
                    rf"{alt(verbs)} (?:{card} )?{before}{det}"
                    rf"(?:{flag} {prep}(?P<c1>{color})|(?P<c2>{color}){after})"
                    rf"(?: {alt(suffixes)})?{location}"
                ),
                re.compile(rf"{det}{colored} {alt(verbs, final)}"),
            )

        self.flag_set = flag_patterns(p.FLAG_SET_VERBS, p.SET_END, p.SET_FINAL, setting=True)
        self.flag_toggle = flag_patterns(p.FLAG_TOGGLE_VERBS, p.TOGGLE_END, p.TOGGLE_FINAL)
        self.flag_remove = flag_patterns(p.FLAG_REMOVE_VERBS, p.REMOVE_END, p.REMOVE_FINAL)
        self.flag_clear = (
            re.compile(rf"{alt(p.FLAG_REMOVE_VERBS)} (?:{card} )?{all_flags}{det}{all_flags}"
                       rf"{flag}(?: {alt(p.REMOVE_END)})?{location}"),
            re.compile(rf"{det}{all_flags}{flag} {alt(p.FLAG_REMOVE_VERBS, p.REMOVE_FINAL)}"),
        )
        if self.english:
            self.flag_remove += (re.compile(rf"unflag {det}(?P<c1>{color}){location}"),)
            self.flag_clear += (re.compile(rf"unflag(?: {card})?"),)
        self.bury = (
            re.compile(rf"{alt(p.BURY_VERBS)} {card}"),
            re.compile(rf"{card} {alt(p.BURY_FINAL)}"),
        )
        if code in ("", "de"):
            self.bury += (re.compile(rf"(?:stelle|stell) {card} (?:zuruck|zurueck)"),)
        self.mark = (
            re.compile(rf"{alt(p.MARK_VERBS)} {note}"),
            re.compile(rf"{note} {alt(p.MARK_FINAL)}"),
        )
        self.unmark = (
            re.compile(rf"{alt(p.UNMARK_VERBS)} {note}"),
            re.compile(rf"{note} {alt(p.UNMARK_FINAL)}"),
        )

    def strip_polite(self, words):
        """Strip a single leading or trailing polite phrase when content remains."""
        for phrase in self.polite_phrases:
            prefix = phrase + " "
            if words.startswith(prefix) and words[len(prefix) :].strip():
                words = words[len(prefix) :].strip()
                break
        for phrase in self.polite_phrases:
            suffix = " " + phrase
            if words.endswith(suffix) and words[: -len(suffix)].strip():
                words = words[: -len(suffix)].strip()
                break
        return words

    def _strip_target_prefixes(self, text, *, allow_polish_si=False):
        changed = True
        while changed and text:
            # Stop before stripping an article letter off dotted acronyms like "a i", "l l m", or "l m".
            if text in self.generic_ai_targets or (allow_polish_si and text in ("si", "s i")):
                return text
            changed = False
            for prefix in self.target_prefixes:
                lead = prefix + " "
                if text.startswith(lead):
                    text = text[len(lead) :].strip()
                    changed = True
                    break
        return text

    def _match_ai_target(self, raw, *, allow_polish_si=False, allow_hu_suffix=False):
        raw = raw.strip()
        text = self._strip_target_prefixes(raw, allow_polish_si=allow_polish_si)
        if text in self.generic_ai_targets or (allow_polish_si and text in ("si", "s i")):
            return {}
        if site := _match_site(text):
            return {"provider": site}
        if allow_hu_suffix:
            tokens = raw.split()
            if len(tokens) > 1 and tokens[-1] in _HU_TARGET_SUFFIXES:
                base = self._strip_target_prefixes(" ".join(tokens[:-1]))
                if base in self.generic_ai_targets:
                    return {}
                if site := _match_site(base):
                    return {"provider": site}
        return None

    def _extract_scope(self, tail, *, allow_bare=False):
        """Parse optional scope qualifier (question/answer/both/selection).

        Returns (scope, matched) where matched=False means unrecognized extra words exist.
        """
        tail = tail.strip()
        if not tail:
            return None, True
        for only in self.only_tails:
            if tail.endswith(" " + only):
                tail = tail[: -len(only) - 1].strip()
                break
        if tail in self.card_refs:
            return None, True
        if allow_bare and tail in self.scope_map:
            return self.scope_map[tail], True
        for conn in self.scope_connectors:
            lead = conn + " "
            if tail.startswith(lead):
                rest = tail[len(lead) :].strip()
                if rest in self.scope_map:
                    return self.scope_map[rest], True
                if rest in self.card_refs:
                    return None, True
        return None, False

    def _parse_target_and_tail(self, rest, *, allow_polish_si=False, allow_hu_suffix=False):
        """Split target phrase from optional trailing online/card/scope text."""
        # Try longest leading target prefix that matches either a generic AI target or a chat site.
        tokens = rest.split()
        for end in range(len(tokens), 0, -1):
            candidate = " ".join(tokens[:end])
            target = self._match_ai_target(
                candidate, allow_polish_si=allow_polish_si, allow_hu_suffix=allow_hu_suffix
            )
            if target is None:
                continue
            tail = " ".join(tokens[end:]).strip()
            if not tail:
                return target, True
            # Allow optional card ref or web marker immediately after target ("search with AI online", "search with LLM this").
            card_hit = next((ref for ref in self.card_refs if tail == ref or tail.startswith(ref + " ")), None)
            if card_hit:
                tail = tail[len(card_hit) :].strip()
            web_hit, after_web = _strip_leading_phrase(tail, self.web_markers)
            if web_hit:
                tail = after_web
            if tail in self.card_refs:
                tail = ""
            scope, ok = self._extract_scope(tail, allow_bare=True)
            if ok:
                if scope:
                    return {**target, "scope": scope}, True
                return target, True
        return None, False

    def _strip_optional_middle(self, text):
        """Strip optional card ref and/or web marker before an AI connector."""
        changed = True
        while changed and text:
            changed = False
            for ref in self.card_refs:
                if text == ref:
                    return ""
                if text.startswith(ref + " "):
                    text = text[len(ref) + 1 :].strip()
                    changed = True
                    break
            for marker in self.web_markers:
                if text == marker:
                    return ""
                if text.startswith(marker + " "):
                    text = text[len(marker) + 1 :].strip()
                    changed = True
                    break
        return text

    def _match_hungarian_ai_search(self, words):
        """Match Hungarian postpositional/instrumental forms like 'keress AI-val' or 'LLM-mel keresés'."""
        search_verb, rest = _strip_leading_phrase(words, ("keress", "keresd meg", "keresd ki", "keresd", "keress ra", "keres", "kereses"))
        if search_verb is None:
            search_verb, rest = _strip_trailing_phrase(words, ("keress", "keresd meg", "keresd ki", "keresd", "kereses"))
            if search_verb is None:
                return None
        if not rest:
            return None
        rest = self._strip_optional_middle(rest)
        tokens = rest.split()
        if len(tokens) < 2:
            return None
            # e.g. "az ai val", "llm mel", "ai segitsegevel", "mesterseges intelligenciaval"
        for end in range(len(tokens), 0, -1):
            head = " ".join(tokens[:end])
            last = tokens[end - 1]
            if last not in _HU_TARGET_SUFFIXES and last not in (
                "intelligenciaval",
                "intelligenciat",
                "modellel",
                "modellt",
            ):
                continue
            target = self._match_ai_target(head, allow_hu_suffix=True)
            if target is None:
                continue
            tail = " ".join(tokens[end:]).strip()
            tail = self._strip_optional_middle(tail)
            scope, ok = self._extract_scope(tail, allow_bare=True)
            if ok:
                return {**target, "scope": scope} if scope else target
        return None

    def match_ask(self, words):
        """Return ('ask', args) for multilingual Ask AI / Ask LLM / Search with AI/LLM/LM commands."""
        # 1. Explicit ask verbs ("ask AI", "chiedi all'IA", "zapytaj LLM", "kérdezd az AI-t").
        ask_verb, rest = _strip_leading_phrase(words, self.ask_verbs)
        if ask_verb and rest:
            allow_si = ask_verb in _POLISH_AI_MARKERS
            allow_hu = ask_verb.startswith("kerdez") or ask_verb == "hasznald"
            target, ok = self._parse_target_and_tail(
                rest, allow_polish_si=allow_si, allow_hu_suffix=allow_hu
            )
            if ok:
                return "ask", target

        # 2. Search verb + AI/LLM/LM connector ("search using LLM", "search with LM", "search online with AI", "cerca con AI", "szukaj za pomoca LLM").
        search_verb, rest = _strip_leading_phrase(words, self.search_verbs)
        if search_verb and rest:
            mid = self._strip_optional_middle(rest)
            conn, after_conn = _strip_leading_phrase(mid, self.ai_search_connectors)
            if conn and after_conn:
                allow_si = conn in _POLISH_SEARCH_CONNECTORS
                target, ok = self._parse_target_and_tail(after_conn, allow_polish_si=allow_si)
                if ok:
                    return "ask", target
            # Scope before AI connector ("search the answer with AI", "search question using LLM").
            for conn_phrase in self.ai_search_connectors:
                needle = " " + conn_phrase + " "
                if needle in mid:
                    before, after = mid.split(needle, 1)
                    scope_before, scope_ok = self._extract_scope(before.strip(), allow_bare=True)
                    if scope_ok and scope_before:
                        allow_si = conn_phrase in _POLISH_SEARCH_CONNECTORS
                        target, target_ok = self._parse_target_and_tail(after.strip(), allow_polish_si=allow_si)
                        if target_ok:
                            return "ask", {**target, "scope": scope_before}

        # 3. German / Hungarian verb-final forms ("KI fragen", "mit KI suchen", "mit dem LLM die Frage suchen", "ChatGPT fragen").
        final_ask, before_ask = _strip_trailing_phrase(words, self.ask_verbs_final)
        if final_ask and before_ask:
            target, ok = self._parse_target_and_tail(before_ask, allow_hu_suffix=final_ask.startswith("kerdez"))
            if ok:
                return "ask", target
        final_search, before_search = _strip_trailing_phrase(words, self.search_verbs_final)
        if self.code in ("", "de") and final_search and before_search:
            conn, after_conn = _strip_leading_phrase(before_search, self.ai_search_connectors)
            if conn and after_conn:
                target, ok = self._parse_target_and_tail(after_conn)
                if ok:
                    return "ask", target

        # 4. Hungarian instrumental/postpositional search ("keress AI-val", "LLM-mel keresés").
        hu_target = self._match_hungarian_ai_search(words) if self.code in ("", "hu") else None
        if hu_target is not None:
            return "ask", hu_target

        return None

    def match_ai_selection(self, text):
        """Keep the original card phrase when a search ends with an AI destination."""
        if not self.english or re.search(r"\b(?:do not|don t|never|not)\b", fold(text)):
            return None
        match = re.fullmatch(
            r"(?:please\s+)?(?:search(?:\s+for)?|look\s+up)\s+(.+)\s+"
            r"(?:with|using|via)\s+(?:such\s+)?(.+)",
            text.strip(), re.IGNORECASE,
        )
        if not match:
            return None
        target = self._match_ai_target(self.strip_polite(fold(match[2])))
        if target is None:
            return None
        selection = match[1].strip(" ,")
        if not selection or any(_match_site(fold(part)) for part in re.split(
            r"\s+(?:with|using|via|and|or)\s+", selection, flags=re.IGNORECASE
        )):
            return None
        return "ask", {**target, "scope": "selection", "selection": selection}

    def match_search(self, words):
        """Return ('search', args) for multilingual web search commands (plain, question, answer, selection)."""
        if words in self.standalone_search:
            return "search", {}

        # 1. Verb + web marker + optional scope ("search online", "search online question", "search online (answer)").
        verb, rest = _strip_leading_phrase(words, self.search_verbs)
        if verb and rest:
            # Optional leading card reference before web marker ("search this online", "cerca questa carta online").
            card_lead = next((ref for ref in self.card_refs if rest == ref or rest.startswith(ref + " ")), None)
            trimmed = rest[len(card_lead) :].strip() if card_lead else rest
            marker, after_marker = _strip_leading_phrase(trimmed, self.web_markers)
            if marker is not None:
                scope, ok = self._extract_scope(after_marker, allow_bare=True)
                if ok:
                    return "search", ({"scope": scope} if scope else {})
            # Verb + scope + optional web marker ("search the question online", "search answer", "search selected text").
            # Try longest trailing web marker first so "search the answer online" splits cleanly.
            marker_tail, before_marker = _strip_trailing_phrase(rest, self.web_markers)
            candidate = before_marker if marker_tail is not None else rest
            scope, ok = self._extract_scope(candidate, allow_bare=True)
            if ok and scope:
                return "search", {"scope": scope}
            # German/Spanish/etc. "suche online nach der antwort" already handled; also handle "cerca sulla rete la domanda".
            if marker_tail is not None and (not before_marker or before_marker in self.card_refs):
                return "search", {}
            # "search for the question online" when connector sits before card ref
            if marker_tail is not None:
                for conn in self.scope_connectors:
                    if before_marker.startswith(conn + " ") and before_marker[len(conn) + 1 :].strip() in self.card_refs:
                        return "search", {}
            # Standalone "search for this" / "cerca questa carta" (never turn bare "find this" into web search).
            if verb != "find" and card_lead:
                scope_only, ok = self._extract_scope(rest, allow_bare=True)
                if ok and not scope_only:
                    return "search", {}

        # 2. German / Hungarian verb-final web search ("online suchen", "im Internet die Frage suchen", "az interneten keresés").
        final_verb, before_verb = _strip_trailing_phrase(words, self.search_verbs_final)
        if final_verb and before_verb:
            marker, after_marker = _strip_leading_phrase(before_verb, self.web_markers)
            if marker is not None:
                scope, ok = self._extract_scope(after_marker, allow_bare=True)
                if ok:
                    return "search", ({"scope": scope} if scope else {})
            marker_tail, before_marker = _strip_trailing_phrase(before_verb, self.web_markers)
            if marker_tail is not None:
                scope, ok = self._extract_scope(before_marker, allow_bare=True)
                if ok:
                    return "search", ({"scope": scope} if scope else {})

        # 3. Noun-phrase web search ("web search question", "ricerca online risposta", "online kereses valasz").
        for prefix in self.search_prefixes:
            if words.startswith(prefix + " "):
                scope, ok = self._extract_scope(words[len(prefix) + 1 :].strip(), allow_bare=True)
                if ok:
                    return "search", ({"scope": scope} if scope else {})

        return None

    def match_rating(self, words, *, raw_words=""):
        """Return ('rate', {'rating': canonical}) for multilingual rating utterances."""
        if self.english:
            words = words.removesuffix(" thank you").removesuffix(" thanks")
            if words in ("good good", "easy easy"):
                words = words.split()[0]
        # Keep French "raté" accent-sensitive so English "rate" alone does not grade Fail.
        if self.code in ("", "fr") and (raw_words == "raté" or raw_words.endswith(" raté")):
            if raw_words == "raté":
                return "rate", {"rating": "fail"}
            prefix_raw = raw_words[: -len(" raté")].strip()
            if fold(prefix_raw) in self.rating_lead_ins:
                return "rate", {"rating": "fail"}
        if words in self.rating_words:
            return "rate", {"rating": self.rating_words[words]}
        if self.english:
            # "Say good" alone can mean repeat a word. Require a review target.
            spoken = re.fullmatch(
                r"(?:(?:i (?:want|wanted|need) you to|you have to|please) )?"
                r"(?:say|write|put|answer) (\w+) (?:(?:to|for|on) (?:this|the|my) "
                r"(?:answer|question|card|flash ?card)|here)", words,
            )
            if spoken and spoken[1] in self.rating_words:
                return "rate", {"rating": self.rating_words[spoken[1]]}
            match = re.fullmatch(
                r"(?:rate|grade|score|mark) (?:this|the|that|the current) (?:flash ?card|card|answer)"
                r"(?: as)? (\w+)", words
            )
            if match and match[1] in self.rating_words:
                return "rate", {"rating": self.rating_words[match[1]]}
            match = re.fullmatch(
                r"(?:the )?(?:score|grade|rating) (?:of|for) "
                r"(?:this|the|the current) (?:flash ?card|card) (?:has to|should|must) be (\w+)",
                words,
            )
            if match and match[1] in self.rating_words:
                return "rate", {"rating": self.rating_words[match[1]]}
        for lead in self.rating_lead_ins:
            prefix = lead + " "
            if words.startswith(prefix):
                rest = words[len(prefix) :].strip()
                if rest in self.rating_words:
                    return "rate", {"rating": self.rating_words[rest]}
                # Allow a second short lead-in like "ok this was good" or "okay mark it as easy".
                for second in self.rating_lead_ins:
                    prefix2 = second + " "
                    if rest.startswith(prefix2):
                        rest2 = rest[len(prefix2) :].strip()
                        if rest2 in self.rating_words:
                            return "rate", {"rating": self.rating_words[rest2]}
        return None

    def mentions_show(self, text):
        words = " " + fold(text) + " "
        return any(f" {phrase} " in words for phrase in self.show_phrases) or (
            self.english and bool(set(words.split()).intersection({"flip", "turn", "back", "see"}))
        )

    def match_show(self, words):
        if words in self.show_phrases:
            return "show", {}
        return None

    def match_undo(self, words):
        if words in self.undo_phrases:
            return "undo", {}
        if not self.english:
            return None
        # Keep the entire request anchored. A mention of undo alone is insufficient.
        request = re.sub(
            r"^(?:(?:no )?(?:please )?(?:i (?:m|am) )+saying (?:to you )?(?:that )?)?"
            r"(?:i want you to |i d like you to |can you |could you |would you )?(?:please )?",
            "",
            words,
        )
        if re.fullmatch(
            r"undo(?: (?:that|it|what i (?:just|previously) said|"
            r"(?:my |the )?(?:last |previous )?(?:action|answer|rating|grade|review|card|search|browser action)))?"
            r"|(?:(?:go back|take me back|return) to (?:the )?(?:previous|last)|previous) (?:flash ?card|card)",
            request,
        ):
            return "undo", {}
        return None

    def _match_flag_regex(self, words, patterns):
        for pattern in patterns:
            if match := pattern.fullmatch(words):
                raw_color = match.groupdict().get("c1") or match.groupdict().get("c2")
                return self.flag_color_words[raw_color]
        return None

    def match_card_command(self, words):
        """Match multilingual flag (set/add/remove/toggle), bury, and mark/unmark commands."""
        # Check toggle and remove before set so "toggle red flag" / "remove red flag" are never treated as set.
        if color := self._match_flag_regex(words, self.flag_toggle):
            return "set_flag", {"color": color, "mode": "toggle"}
        if color := self._match_flag_regex(words, self.flag_remove):
            return "set_flag", {"color": "none", "if_flag": color}
        if any(p.fullmatch(words) for p in self.flag_clear):
            return "set_flag", {"color": "none"}
        if color := self._match_flag_regex(words, self.flag_set):
            return "set_flag", {"color": color}
        if color := self._match_flag_regex(words, (self.bare_color_set,)):
            return "set_flag", {"color": color}
        if any(p.fullmatch(words) for p in self.bury):
            return "bury_card", {}
        if any(p.fullmatch(words) for p in self.unmark):
            return "mark_card", {"action": "unmark"}
        if any(p.fullmatch(words) for p in self.mark):
            return "mark_card", {"action": "mark"}
        return None
