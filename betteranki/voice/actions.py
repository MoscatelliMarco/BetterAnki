"""Translate permitted commands into existing Anki actions, on the UI thread."""

import json
import re
from difflib import SequenceMatcher

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.qt import QTimer

from .. import collection, lookup
from .audio import normalized
from .providers import FLAGS

LABELS = dict(
    decks="Choose deck",
    find_deck="Find deck",
    start="Study",
    show="Show answer",
    rate="Rate card",
    undo="Undo the action",
    replay_audio="Replay audio",
    pause_audio="Pause audio",
    get_flag="Current flag",
    set_flag="Set flag",
    mark_card="Mark note",
    bury_card="Bury card",
    stats="Today",
    search="Search",
    ask="Ask AI",
    scroll="Scroll",
    browser_open="Open browser",
    browser_scroll="Scroll browser",
    browser_close="Close browser",
    get_settings="Read settings",
    update_settings="Change settings",
    close="Close voice assistant",
)
SCROLL_AMOUNTS = {"small": 0.30, "medium": 0.65, "large": 0.92}
RATINGS = {"again": 1, "hard": 2, "good": 3, "easy": 4}
BINARY = {"pass": 3, "fail": 1}
NUMBERS = "one two three four five six seven eight nine ten".split()
ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
DIGIT_ORDINALS = {
    "1st": 0, "2nd": 1, "3rd": 2, "4th": 3, "5th": 4,
    "6th": 5, "7th": 6, "8th": 7, "9th": 8, "10th": 9,
}
MULTILINGUAL_INDEXES = {
    **{w: i for i, w in enumerate(NUMBERS)},
    **{w: i for i, w in enumerate(ORDINALS)},
    **DIGIT_ORDINALS,
    # Common 1..5 cardinals and ordinals across supported European languages.
    "uno": 0, "due": 1, "tre": 2, "quattro": 3, "cinque": 4,
    "primo": 0, "secondo": 1, "terzo": 2, "quarto": 3, "quinto": 4,
    "eins": 0, "zwei": 1, "drei": 2, "vier": 3, "funf": 4, "fünf": 4,
    "erste": 0, "zweite": 1, "dritte": 2, "vierte": 3, "funfte": 4, "fünfte": 4,
    "deux": 1, "trois": 2, "quatre": 3, "cinq": 4,
    "premier": 0, "deuxieme": 1, "deuxième": 1, "troisieme": 2, "troisième": 2,
    "quatrieme": 3, "quatrième": 3, "cinquieme": 4, "cinquième": 4,
    "dos": 1, "tres": 2, "cuatro": 3, "cinco": 4,
    "primero": 0, "segundo": 1, "tercero": 2, "cuarto": 3, "quinto": 4,
    "dois": 1, "três": 2,
}
CANCEL_PHRASES = {
    "no", "nope", "nah", "cancel", "dismiss", "never mind", "nevermind",
    "forget it", "forget about it", "forget about the deck", "forget the deck",
    "skip it", "leave it", "no thanks", "no thank you",
    "don t open it", "do not open it", "don t open any deck", "do not open any deck",
    "stop looking", "stop looking for a deck",
    "close the menu", "close the deck menu", "close deck menu",
    "lascia stare", "dimentica", "lasciamo perdere", "annulla",
    "olvidalo", "olvídalo", "dejalo", "déjalo", "cancelar",
    "laisse tomber", "annuler", "non",
    "vergiss es", "abbrechen", "nein",
    "nao", "não", "esquece", "deixa pra la",
    "нет", "отмена", "いいえ", "やめて", "取消", "不用了", "아니", "아니요", "취소",
}
PREVIOUS_PHRASES = {
    "previous", "open the previous deck", "open previous deck", "previous deck",
    "go back to the deck", "return to the deck", "back to the deck",
    "go back to the previous deck", "back to the previous deck",
    "return to the previous deck", "open the last deck", "reopen the deck",
    "go back", "back to decks", "back to the decks", "back to the deck list",
    "return to decks", "return to the deck list", "show the deck list",
    "go back to the list", "return to the list", "list of decks",
    "torna al mazzo", "torna ai mazzi", "volver al mazo", "retour au paquet",
    "zuruck zum stapel", "zurück zum stapel",
}
OPEN_DECK_PHRASES = {"open the deck", "open deck"}
SEARCH_MORE_PHRASES = {
    "more", "next", "search more", "search this more", "keep searching",
    "search again", "try searching again", "try again",
    "show more", "show more decks", "show more options",
    "other decks", "other options", "different decks", "different options",
    "more decks", "more options", "none of these", "none of them",
    "not these", "not those", "not them", "not what i meant",
    "this is not the deck", "this is not the right deck", "this is not the document",
    "that s not the deck", "that s not the right deck", "that s not the one",
    "not the right one", "these are not the decks", "none of those",
}
CONFIRM_PHRASES = {
    "yes", "yeah", "yep", "yup", "aye", "sure", "sure thing", "ok", "okay",
    "alright", "all right", "fine", "great", "good", "perfect",
    "sounds good", "sounds great", "sounds right", "sounds fine", "looks good",
    "that works", "this works", "works for me", "it works",
    "that s fine", "that s great", "that s good", "that s right",
    "that s the one", "that is the one", "this is the one", "this one", "that one",
    "go ahead", "go for it", "do it", "let s do it", "let s do that", "let s go",
    "proceed", "open it", "open that", "open that one", "open this", "open this one",
    "study it", "study that", "study this", "confirm", "confirmed",
    "correct", "right", "exact", "exactly", "absolutely", "definitely",
    "of course", "by all means", "for sure", "enter",
    # Multilingual affirmatives
    "si", "sì", "va bene", "bene", "perfetto", "certo", "vai", "vai avanti",
    "procedi", "procediamo", "aprilo", "aprila", "apri questo", "apri quello",
    "quello", "questa", "questo", "esatto", "giusto", "d accordo", "daccordo",
    "ottimo", "benissimo", "andiamo", "funziona", "mi va bene",
    "vale", "claro", "perfecto", "adelante", "abrelo", "ábrelo", "abrela", "ábrela",
    "de acuerdo", "eso funciona", "me sirve", "me va bien", "bueno", "listo",
    "vamos", "ese", "esa", "correcto", "exacto", "por supuesto",
    "oui", "ouais", "parfait", "vas y", "allons y", "ouvre le", "ouvre la",
    "c est bon", "ca marche", "ça marche", "tres bien", "très bien",
    "exactement", "bien sur", "bien sûr", "on y va", "celui la", "celle la",
    "ja", "klar", "gut", "perfekt", "in ordnung", "passt", "passts", "das passt",
    "mach das", "mach es", "machs", "los", "weiter", "offne es", "öffne es",
    "offne das", "öffne das", "genau", "richtig", "gerne", "alles klar", "einverstanden",
    "sim", "perfeito", "pode abrir", "abre", "tudo bem", "esta bom", "está bom",
    "beleza", "isso", "isso mesmo", "exato", "combinado", "pode ser",
    "prima", "goed", "akkoord", "doe maar", "tak", "dobrze", "swietnie", "świetnie",
    "да", "хорошо", "давай", "конечно", "открой", "открывай",
    "tamam", "evet", "olur", "peki", "harika", "bra", "absolut", "javisst",
    "好", "好的", "是的", "可以", "行", "没问题", "打开",
    "はい", "いいよ", "お願いします", "開いて", "了解",
    "네", "예", "좋아", "좋아요", "열어", "그래",
    "نعم", "حسنا", "موافق", "افتح", "हां", "हाँ", "ठीक है", "चलो", "खोलो",
}
CONFIRM_BLOCKERS = {
    "but", "not", "no", "none", "never", "wrong", "maybe", "perhaps", "unsure",
    "wait", "hold", "forse", "vielleicht", "quizas", "talvez", "except",
    "neither", "other", "different", "more", "again", "instead", "search",
}
FILLER_LEAD = (
    "ok", "okay", "yeah", "yes", "yep", "sure", "well", "um", "uh", "alright",
    "all right", "please", "actually", "sorry", "si", "sì", "ja", "oui", "sim",
    "no thanks",
)
FILLER_TAIL = ("please", "thanks", "thank you", "then")
CHOICE_NOUNS = ("one", "option", "choice", "deck", "item", "entry")


def _strip_fillers(words):
    changed = True
    while changed and words:
        changed = False
        for lead in FILLER_LEAD:
            if words.startswith(lead + " "):
                words = words[len(lead) + 1 :].strip()
                changed = True
                break
        for tail in FILLER_TAIL:
            if words.endswith(" " + tail):
                words = words[: -len(tail) - 1].strip()
                changed = True
                break
    return words


def _is_question_or_quote(text):
    raw = text.strip()
    return "?" in raw or bool(re.fullmatch(r"[\"'“”‘’].*[\"'“”‘’]", raw))


def _deck_choice(text):
    if _is_question_or_quote(text):
        return None
    words = normalized(text).removeprefix("please ").removesuffix(" please")
    if not words:
        return None
    tokens = words.split()
    # Explicit deck-menu commands: cancel/forget, previous view, open the deck, search more.
    trimmed = _strip_fillers(words)
    no_tail = trimmed.removeprefix("no ").strip() if trimmed.startswith("no ") else ""
    if words in CANCEL_PHRASES or (
        trimmed in CANCEL_PHRASES and not (
            words.startswith("no ") and trimmed == "no"
        )
    ) or (no_tail in CANCEL_PHRASES and no_tail != "no"):
        return ("cancel", None, True)
    if trimmed in PREVIOUS_PHRASES or words in PREVIOUS_PHRASES:
        return ("previous", None, True)
    if trimmed in OPEN_DECK_PHRASES or words in OPEN_DECK_PHRASES:
        return ("open_deck", None, True)
    if trimmed in SEARCH_MORE_PHRASES or words in SEARCH_MORE_PHRASES or (
        not re.search(r"\b(?:search for|try searching for|find|named|called)\s+(?!this\b|that\b|it\b|more\b|again\b)\w+", words)
        and re.search(
            r"\b(?:search(?: this| it)? (?:more|again)|keep searching|try (?:to )?search(?: this| it)? (?:more|again)|"
            r"none of (?:these|them|those)|not the (?:right )?(?:deck|document|one)|"
            r"this is not the (?:right )?(?:deck|document|one)|show (?:more|other|different) (?:decks|options))\b",
            words,
        )
    ):
        return ("more", None, True)
    if (
        (words in CONFIRM_PHRASES or trimmed in CONFIRM_PHRASES)
        and not (set(tokens) & CONFIRM_BLOCKERS)
        and "peut etre" not in words
        and "don t" not in words
        and "do not" not in words
    ):
        return ("confirm", None, True)
    # Allow explicit selection/correction prefixes, never bare "no " or "not " before a number.
    prefix = re.match(
        r"^(?:(?:ok(?:ay)?|actually|sorry|wait|oops|well) |no (?:i meant |actually |sorry |wait ))*"
        r"(?:(?:i meant|i wanted|i want|i d like|give me|choose|pick|select|open|study|take|try|go with|let s (?:do|go with|pick|open|choose|take)|show(?: me)?|say) )?"
        r"(?P<marker>option |number |choice |deck |the )?",
        words,
    )
    marker = bool(prefix.group("marker"))
    choice = words[prefix.end() :]
    for noun in CHOICE_NOUNS:
        if choice.endswith(" " + noun):
            stem = choice[: -len(noun) - 1]
            if stem in MULTILINGUAL_INDEXES or stem.isdecimal():
                choice = stem
                marker = True
                break
    if choice in MULTILINGUAL_INDEXES:
        return ("index", MULTILINGUAL_INDEXES[choice], marker)
    if choice.isdecimal():
        return ("index", int(choice) - 1, marker)
    # Fallback for minor STT slips around an explicit option marker (e.g. "Day 2nd option.").
    if not _is_negated(text) and not re.match(r"^(?:no|not|never|don t|do not)\b", words):
        explicit_pattern = (
            r"\b(?:(?:option|number|choice|deck)\s+(10|[1-9]|one|two|three|four|five|six|seven|eight|nine|ten)|"
            r"(1st|2nd|3rd|[4-9]th|10th|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+"
            r"(?:option|choice|deck|one|item|entry))\b"
        )
        hits = list(re.finditer(explicit_pattern, words))
        if len(hits) == 1:
            token = hits[0].group(1) or hits[0].group(2)
            idx = int(token) - 1 if token.isdecimal() else MULTILINGUAL_INDEXES[token]
            return ("index", idx, True)
    return None


def _is_negated(text):
    raw = text.strip()
    return "," not in raw and bool(
        re.match(r"^(?:(?:no|actually|sorry|wait) )?(?:not|don t|do not|never)\b", normalized(raw))
    )


def _refine_deck_query(query, *, exact_exists=False):
    raw = query.strip()
    lower = normalized(raw)
    if exact_exists:
        return lower, False
    if _is_negated(raw):
        return "", True
    correction = bool(
        re.match(
            r"^(?:no|actually|sorry|wait|oops|wrong(?: one)?|never ?mind|i meant|under|the one (?:under|in|from)|not)\b",
            lower,
        )
        or lower.endswith(" instead")
        or re.fullmatch(r"the .+ one", lower)
    )
    if not correction:
        return lower, False
    if "," in raw and re.match(r"^(?:no|not|actually|sorry|wait|wrong)\b", lower):
        after = raw.rsplit(",", 1)[1].strip()
        if not normalized(after):
            return "", True
        raw = after
    text = re.sub(r" instead$", "", normalized(raw))
    text = re.sub(
        r"^(?:(?:no|actually|sorry|wait|oops|wrong(?: one)?|never ?mind) )*"
        r"(?:(?:i meant|i want|switch to|change to|show|search for|open|study|choose|pick) )?"
        r"(?:the one )?(?:under |in |from )?(?:the )?",
        "",
        text,
    )
    if text.endswith(" one") and len(text.split()) > 1:
        text = text.removesuffix(" one")
    text = text.strip()
    if not text:
        return "", True
    return text, False


CARD_WRITES = ("set_flag", "mark_card", "bury_card")
CARD_ACTIONS = (*CARD_WRITES, "get_flag", "replay_audio", "pause_audio")
CARD = r"(?:(?:the |this |current |the current )?(?:flash)?card|it|this|this one)"
COLOR = "|".join(FLAGS[1:])
FLAG_CONDITION = (
    rf"if (?:(?:{CARD}|the flag|its flag) (?:is|s|has)|it s) "
    rf"(?:flagged |a )?({COLOR}|no|unflagged|flagged|flag)(?: flag)?"
)


def card_command(words):
    """Match the entire command, including any condition, before changing a card."""
    words = re.sub(r"^(?:(?:can|could|would) you (?:please )?|please )", "", words)
    if re.fullmatch(r"(?:replay|play) (?:the )?(?:card )?audio(?: again)?", words):
        return "replay_audio", {}
    if re.fullmatch(r"(?:pause|resume) (?:the )?(?:card )?audio", words):
        return "pause_audio", {}
    if re.fullmatch(
        rf"(?:what|which) (?:color |colour )?(?:is |s )?(?:the |this |current |the current )?"
        rf"(?:card s |card )?flag(?: (?:color|colour|is on {CARD}|does {CARD} have|(?:of|on) {CARD}))?"
        rf"|(?:read|check|show|tell me) (?:the )?(?:current )?flag(?: color)?"
        rf"|(?:is {CARD} flagged|what (?:color|colour) is {CARD} flagged)",
        words,
    ):
        return "get_flag", {}
    args = {}
    condition = re.match(FLAG_CONDITION + r" (?:then )?", words)
    if condition:
        words = words[condition.end():]
    else:
        condition = re.search(" " + FLAG_CONDITION + "$", words)
        if condition:
            words = words[:condition.start()]
    if condition:
        color = condition[1]
        if color in ("flagged", "flag"):
            args["if_flag"] = "flagged"
        else:
            args["if_flag"] = color if color in FLAGS else "none"
    if re.fullmatch(rf"bury {CARD}", words):
        return "bury_card", args
    if mark := re.fullmatch(rf"(mark|unmark) (?:{CARD}|(?:the |this )?note)", words):
        return "mark_card", dict(action=mark[1], **args)
    if condition and words in ("remove it", "clear it"):
        words = "remove the flag"
    if re.fullmatch(
        rf"unflag(?: {CARD})?|(?:clear|remove|delete) (?:the |a |its |this |current |{CARD} s )?"
        rf"flag(?: (?:from|on) {CARD})?",
        words,
    ):
        return "set_flag", dict(color="none", **args)
    if condition:
        words = re.sub(r"^(?:change|set) it to ", "set flag to ", words)
    flag = re.fullmatch(
        rf"(?:(?:flag|mark)(?: {CARD})?(?: as| in| with(?: a)?)?|(?:set|change) (?:the |its )?flag(?: to)?)"
        rf" ({COLOR})(?: flag)?",
        words,
    ) or re.fullmatch(
        rf"(?:add|apply|give {CARD}|put) (?:a |the )?({COLOR}) flag(?: (?:to|on) {CARD})?",
        words,
    )
    if flag:
        return "set_flag", dict(color=flag[1], **args)


def direct(text, choosing):
    words = normalized(text).removeprefix("please ").removesuffix(" please")
    if words.startswith("stop show "):
        words = words.removeprefix("stop ")
    card = card_command(words)
    if card and (
        card[0] not in CARD_WRITES
        or not _is_question_or_quote(text)
        or (text.endswith("?") and words.startswith(("can you ", "could you ", "would you ")))
    ):
        return card
    simple = {
        "ask ai": "ask",
        "ask the ai": "ask",
        "search": "search",
        "search the web": "search",
        "show answer": "show",
        "show the answer": "show",
        "reveal answer": "show",
        "close browser": "browser_close",
        "stop listening": "close",
        "close voice assistant": "close",
        "close assistant": "close",
        "start studying": "start",
        "how am i doing": "stats",
        "daily stats": "stats",
    }
    if re.fullmatch(r"open (?:the )?(?:side )?browser", words):
        return "browser_open", {}
    if words in simple:
        return simple[words], {}
    if words in ("show decks", "show all decks", "list decks", "open deck menu"):
        return "decks", {"query": ""}
    if words in ("find deck", "find a deck", "open deck finder", "deck finder"):
        return "find_deck", {}
    if not _is_question_or_quote(text) and re.fullmatch(
        r"undo(?: (?:that|it|(?:my |the )?(?:last |previous )?(?:action|answer|rating|grade|review|card)))?",
        words,
    ):
        return "undo", {}
    compact = words.replace(" ", "")
    for site in ["AI", *lookup.CHATS]:
        target = "ask" + site.casefold()
        args = {"provider": site} if site != "AI" else {}
        if compact == target:
            return "ask", args
        if compact.startswith(target + "about"):
            part = compact[len(target + "about") :].removeprefix("the").removesuffix("only")
            scope = {
                "answer": "answer",
                "question": "question",
                "both": "both",
                "bothsides": "both",
                "selectedtext": "selection",
                "thisselection": "selection",
            }.get(part)
            if scope:
                return "ask", {"scope": scope, **args}
    if words in ("search selected text", "search the selected text"):
        return "search", {"scope": "selection"}
    if choosing:
        picked = _deck_choice(text)
        if picked:
            kind, value, _ = picked
            if kind == "index":
                return "decks", {"query": str(value + 1)}
            return "decks", {"query": {
                "confirm": "yes",
                "cancel": "no",
                "more": "more",
                "previous": "previous",
                "open_deck": "open the deck",
            }[kind]}
    if not _is_question_or_quote(text) and re.fullmatch(
        r"(?:ok(?:ay)? |i think )?(?:this (?:one )?(?:was|is) |that (?:one )?(?:was|is) |mark (?:it |this )?(?:as )?|rate (?:it |this )?(?:as )?|i d say )?"
        r"(again|hard|good|easy|pass|fail)",
        words,
    ):
        return "rate", {"rating": words.split()[-1]}
    mode = re.fullmatch(r"(?:turn (on|off)|enable|disable) (?:the )?pass (?:or )?fail(?: mode)?", words)
    if mode:
        return "update_settings", {
            "name": "passFail",
            "value": "false" if words.startswith(("disable", "turn off")) else "true",
        }
    if re.fullmatch(r"scroll (?:(?:the )?(?:side )?browser )?(up|down)", words):
        return ("browser_scroll" if "browser" in words else "scroll"), {"direction": words.split()[-1]}


def matches(query, decks):
    norm_query = normalized(query)
    parts = norm_query.split()
    if not parts:
        return decks if not query.strip() else []

    def score(name):
        norm_name = normalized(name)
        tokens = norm_name.split()
        leaf = normalized(name.rsplit("::", 1)[-1])
        coverage = sum(any(t == p if len(p) == 1 else t.startswith(p) for t in tokens) for p in parts) / len(
            parts
        )
        ratio = max(
            SequenceMatcher(None, norm_name, norm_query).ratio(),
            SequenceMatcher(None, leaf, norm_query).ratio(),
        )
        return (int(norm_name == norm_query), coverage, ratio)

    ranked = [(score(name), (did, name)) for did, name in decks]
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [item for (_, coverage, ratio), item in ranked if coverage == 1 or ratio > 0.72]


def check_lookup(name, args, text):
    """Keep the destination and hidden card content under the learner's control."""
    words = normalized(text)
    if re.search(r"\b(?:do not|don t|never|not)\b", words):
        raise ValueError("Say which text you want to share.")
    if name == "search":
        if not re.search(r"\b(?:search|look up|google|find online)\b", words):
            raise ValueError("Say Search to use the web search tool.")
        if re.search(r"\b(?:answer|both sides)\b", words) and not re.search(
            r"\b(?:selected|selection)\b", words
        ):
            raise ValueError("Search the question or select visible text.")
        return
    named = [site for site in lookup.CHATS if site.casefold() in words.replace(" ", "")]
    if len(named) > 1:
        raise ValueError("Choose one chat site per request.")
    if not re.search(r"\b(?:ask|send|consult|look up|use)\b", words) or not (
        named or re.search(r"\b(?:ai|a i|llm|chatbot|assistant)\b", words)
    ):
        raise ValueError("Say Ask AI or name a chat site to share the card.")
    if named:
        args["provider"] = named[0]
    else:
        args.pop("provider", None)


def today(col):
    h = collection.history(col, include_future=False)
    row = next((r for r in h["rows"] if r[0] == h["today"]), [None] + [0] * 9)
    root = col.sched.deck_due_tree()
    due = sum(d.review_count + d.learn_count + d.new_count for d in root.children)
    recall = f" · {row[4] / row[3]:.0%} review recall" if row[3] else ""
    return f"{row[1]} reviews · {row[9]} cards · {row[2] / 60000:.1f} min{recall} · {due} remaining"


class Actions:
    secondary_page = None
    dashboard_page = "Decks"
    dashboard_deck = None

    def current_page(self):
        if self.secondary_page:
            return self.secondary_page
        if self.app.settings_open or self.app.pending_page == "Settings":
            return "Settings"
        if (self.app.pending_page or "").startswith("edit:"):
            return "Edit"
        if mw.state == "deckBrowser" and not self.app.is_native():
            return self.dashboard_page
        return mw.state

    def snapshot(self):
        card = mw.reviewer.card
        return (
            self.current_page(),
            self.dashboard_deck if self.current_page() == "Deck" else None,
            getattr(card, "id", None),
            mw.reviewer.state,
            self.app.transition,
            tuple(self.decks),
            self.app.settings_open,
            self.app.conf.get("passFail"),
        )

    def context(self, text=""):
        p = self.app.prefs()
        data = {
            "page": self.current_page(),
            "side": mw.reviewer.state if self.current_page() == "review" else "",
            "ratings": list(BINARY if p["passFail"] else RATINGS),
        }
        if self.allowed("decks"):
            data["choices"] = []
            budget = 1200
            for _, name in self.decks[:24]:
                size = len(json.dumps(name, ensure_ascii=False).encode())
                if size > budget:
                    break
                data["choices"].append(name)
                budget -= size
            if len(data["choices"]) < len(self.decks):
                data["choice_count"] = len(self.decks)
            terms = {t for t in normalized(text).split() if len(t) >= 3}
            names = [d.name for d in mw.col.decks.all_names_and_ids()]
            deck_match = any(terms.intersection(normalized(name).split()) for name in names) if terms else False
            if (
                re.search(r"\b(decks?|subdecks?|study|practice|revise|find|learn|review)\b", text, re.I)
                or self.decks
                or deck_match
            ):
                # Prioritize spoken terms so large collections fit local context windows.
                names.sort(key=lambda name: len(terms.intersection(normalized(name).split())), reverse=True)
                budget = 4800
                data["available_decks"] = []
                for name in names:
                    size = len(json.dumps(name, ensure_ascii=False).encode()) + 1
                    if size <= budget:
                        data["available_decks"].append(name)
                        budget -= size
            data["deck_search"] = "Use query to search all decks, including outside these choices."
        if self.allowed("ask"):
            data["sites"] = [v for k, v in lookup.targets(p) if k != "web"]
        if self.allowed("get_settings") or self.allowed("update_settings"):
            data["options"] = {**self.app_options, "mcpEnabled": (False, True)}
            data["values"] = {
                **{key: p[key] for key in self.app_options},
                "mcpEnabled": bool(self.app.mcp.settings()["enabled"]),
            }
        return data

    def execute(self, name, args, spoken=""):
        if name == "reply":
            return self.respond(args["text"])
        entry = self.begin(name, args)
        try:
            if not self.allowed(name):
                raise ValueError("This tool is disabled in Voice settings.")
            if mw.app.activeModalWidget() or self.app.syncing:
                raise ValueError("Finish the current operation first.")
            if name in (
                *CARD_ACTIONS,
                "rate",
                "show",
                "ask",
                "search",
                "scroll",
                "browser_open",
                "browser_close",
                "browser_scroll",
            ):
                if (
                    self.current_page() != "review"
                    or not mw.reviewer.card
                    or self.app.pending_page
                    or self.app.settings_open
                ):
                    raise ValueError("Open a card in Study first.")
            if name in CARD_ACTIONS:
                return self.card_action(entry, name, args, spoken)
            if self.secondary_page and name in ("find_deck", "start", "undo"):
                raise ValueError("Return to the main Anki window first.")
            if name == "close":
                self.finish(entry)
                return self.close()
            if name == "show":
                if mw.reviewer.state != "question":
                    raise ValueError("The answer is already visible.")
                self.wait_for(entry, "show")
                mw.reviewer.onEnterKey()
                return
            if name == "rate":
                rating = args["rating"].lower()
                entry["label"] = "Rate card · " + rating.title()
                if mw.reviewer.state != "answer":
                    raise ValueError("Unavailable — show the answer first.")
                if direct(spoken, False) != ("rate", {"rating": rating}):
                    raise ValueError("Say the rating you want to apply.")
                scale = BINARY if self.app.prefs()["passFail"] else RATINGS
                if rating not in scale:
                    raise ValueError("Say " + ", ".join(scale) + ".")
                entry["label"] = "Rate card"
                if scale[rating] > mw.col.sched.answerButtons(mw.reviewer.card):
                    raise ValueError("That rating is not available on this card.")
                self.wait_for(entry, "rate")
                self.audio.interrupt()
                mw.reviewer._answerCard(scale[rating])
                return
            if name == "undo":
                if spoken and direct(spoken, False) != ("undo", {}):
                    raise ValueError("Say undo to reverse the last rating.")
                return self.undo_grade(entry)
            if name == "stats":
                return (
                    QueryOp(parent=mw, op=today, success=lambda msg: self.finish(entry, msg, read=True))
                    .failure(lambda exc: self.fail(entry, exc))
                    .run_in_background()
                )
            if name == "decks":
                return self.choose_deck(entry, args["query"], spoken, args.get("suggestions"))
            if name == "find_deck":
                self.app.find_deck()
                return self.finish(entry, "Opened Deck Finder")
            if name == "start":
                if self.decks:
                    raise ValueError("Choose a displayed deck first.")
                if mw.state not in ("deckBrowser", "overview"):
                    raise ValueError("Already studying.")
                did = self.dashboard_deck if self.current_page() == "Deck" else mw.col.decks.get_current_id()
                return self.study(entry, did)
            if name in ("ask", "search"):
                return self.lookup_card(entry, name, args, spoken)
            if name == "browser_open":
                browser = self.app.study_browser()
                if not browser.isVisible():
                    browser.arrange()
                    browser.show()
                browser.site.setFocus()
                return self.finish(entry)
            if name in ("browser_scroll", "browser_close", "scroll"):
                browser = self.app.lookup_panel
                if name != "scroll" and (not browser or not browser.isVisible()):
                    raise ValueError("The side browser is closed.")
                if name == "browser_close":
                    browser.dismiss()
                else:
                    direction = args["direction"]
                    if direction not in ("up", "down"):
                        raise ValueError("Specify up or down.")
                    amount = args.get("amount") or "medium"
                    if amount not in (*SCROLL_AMOUNTS, "top", "bottom"):
                        raise ValueError("Invalid scroll amount.")
                    page = (mw.web if name == "scroll" else browser.browser).page()
                    sign = 1 if direction == "down" else -1
                    if amount == "top":
                        target_js = "0"
                        desc = "top"
                    elif amount == "bottom":
                        target_js = "el.scrollHeight"
                        desc = "bottom"
                    else:
                        frac = SCROLL_AMOUNTS[amount]
                        target_js = f"el.scrollTop + {sign} * el.clientHeight * {frac}"
                        desc = direction if amount == "medium" else f"{direction} ({amount})"
                    return page.runJavaScript(
                        f"""(()=>{{const root=document.scrollingElement;
                        const targets=[root,...document.querySelectorAll('main,article,section,div')];
                        const list=targets.filter(e=>e && e.clientHeight>80 && e.scrollHeight>e.clientHeight+1 &&
                            (e===root || /auto|scroll/.test(getComputedStyle(e).overflowY)));
                        const el=list.sort((a,b)=>b.clientHeight-a.clientHeight)[0];
                        if(!el)return false;
                        const old=el.scrollTop;el.scrollTop={target_js};return el.scrollTop!==old;
                        }})()""",
                        1,
                        lambda ok: self.finish(entry, desc if ok else "Scroll limit reached"),
                    )
            if name == "get_settings":
                key = args.get("name")
                prefs = {**self.app.prefs(), "mcpEnabled": bool(self.app.mcp.settings()["enabled"])}
                available = {**self.app_options, "mcpEnabled": (False, True)}
                if key:
                    if key not in available:
                        raise ValueError("That BetterAnki setting is unavailable.")
                    return self.finish(entry, f"{key} · {prefs[key]}", read=True)
                summary = ", ".join(f"{k}: {prefs[k]}" for k in available)
                return self.finish(entry, summary, read=True)
            if name == "update_settings":
                key = args["name"]
                if key == "mcpEnabled":
                    value = args["value"].casefold()
                    if value not in ("true", "false", "on", "off"):
                        raise ValueError("Specify true or false.")
                    enabled = value in ("true", "on")
                    self.app.mcp.configure("server", enabled)
                    self.app.send("settings", self.app.dashboard_prefs(self.app.prefs()))
                    return self.finish(entry, f"mcpEnabled · {enabled}")
                if key not in self.app_options:
                    raise ValueError("That BetterAnki setting is unavailable.")
                value = next(
                    (v for v in self.app_options[key] if str(v).casefold() == args["value"].casefold()),
                    None,
                )
                if value is None:
                    raise ValueError("Unknown setting value.")
                self.app.apply_pref(key, value, voice=True)
                return self.finish(entry, f"{key} · {self.app.prefs()[key]}")
            self.finish(entry)
        except Exception as exc:
            self.fail(entry, exc)

    def card_action(self, entry, name, args, spoken):
        reviewer = mw.reviewer
        if name == "replay_audio":
            reviewer.replayAudio()
            return self.finish(entry)
        if name == "pause_audio":
            resume = "resume" in normalized(spoken).split()
            if resume:
                entry["label"] = "Resume audio"
            if not self.audio.has_player():
                raise ValueError("No card audio is playing.")
            if resume == self.audio.paused:
                reviewer.on_pause_audio()
            return self.finish(entry)
        if name in CARD_WRITES and direct(spoken, False) != (name, args):
            raise ValueError("Say the card action and any flag color explicitly.")
        card = reviewer.card
        if name == "get_flag" or "if_flag" in args:
            if not self.allowed("get_flag"):
                raise ValueError("Enable get_flag in Voice settings to check the flag.")
            current = FLAGS[card.user_flag()]
            detail = "No flag" if current == "none" else current.title() + " flag"
            if name == "get_flag":
                return self.finish(entry, detail, read=True)
            expected = args["if_flag"]
            if expected != current and not (expected == "flagged" and current != "none"):
                return self.finish(entry, f"{detail} · No change", read=True)
        if name == "set_flag":
            flag = FLAGS.index(args["color"])
            # Anki toggles an existing flag off when the same color is requested.
            if card.user_flag() != flag:
                reviewer.set_flag_on_current_card(flag)
            return self.finish(entry, args["color"].title())
        if name == "mark_card":
            mark = args["action"] == "mark"
            if not mark:
                entry["label"] = "Unmark note"
            if card.note().has_tag("marked") != mark:
                reviewer.toggle_mark_on_current_note()
            return self.finish(entry)
        if name == "bury_card":
            reviewer.bury_current_card()
            return self.finish(entry)
        raise ValueError("Unknown card action.")

    def wait_for(self, entry, kind):
        self.awaiting = (kind, entry)

        def expire():
            if self.awaiting == (kind, entry):
                self.fail(entry, "Anki did not confirm the action.")

        QTimer.singleShot(8000, expire)

    def graded(self, reviewer, card, ease):
        if self.last_grade:
            self.last_grade[2]["canUndo"] = False
            self.panel.refresh()
        self.last_grade = None
        if not self.config["enabled"]:
            return
        entry = self.awaiting[1] if self.awaiting and self.awaiting[0] == "rate" else None
        self.last_grade = (
            mw.col.undo_status().last_step,
            card.id,
            entry or {},
            mw.col.decks.get_current_id(),
        )
        if entry:
            entry["canUndo"] = self.allowed("undo")
            names = BINARY if self.app.prefs()["passFail"] else RATINGS
            self.finish(entry, next((k.title() for k, v in names.items() if v == ease), str(ease)))

    def side(self, side, card):
        self.touch()
        self.audio.interrupt()
        if self.awaiting:
            kind, entry = self.awaiting
            if kind == "show" and side == "answer":
                self.finish(entry)
            elif kind == "undo" and side == "question":
                if card.id == self.restoring:
                    self.finish(entry, "Question restored")
                else:
                    self.fail(entry, "Review reversed but Anki returned a different card.")

    def undo_grade(self, entry):
        if mw.state not in ("review", "overview"):
            raise ValueError("Return to the reviewed deck before undoing.")
        if not self.last_grade:
            raise ValueError("There is no recent rating to undo.")
        step, card_id, previous, deck_id = self.last_grade
        if mw.col.decks.get_current_id() != deck_id:
            raise ValueError("Return to the reviewed deck before undoing.")

        def reverse(col):
            if self.pending is not entry or not self.allowed("undo"):
                raise ValueError("Undo cancelled.")
            status = col.undo_status()
            if not status.undo or status.last_step != step:
                raise ValueError("A newer edit prevents undoing this rating.")
            return col.undo()

        def restored(changes):
            gui_hooks.state_did_undo(changes)
            if self.dead:
                return
            self.last_grade = None
            if previous:
                previous.update(canUndo=False, status="undone")
                self.record(previous)
                self.panel.refresh()
            self.restoring = card_id
            self.wait_for(entry, "undo")
            if mw.state == "overview":
                mw.moveToState("review")

        CollectionOp(parent=mw, op=reverse).success(restored).failure(
            lambda exc: self.fail(entry, exc)
        ).run_in_background()

    def _clear_decks(self, *, selected=None):
        self.decks = []
        self._decks_context = None
        self._decks_previous = None
        self._decks_query = ""
        self._decks_excluded = set()
        self.panel.choices([], selected=selected)

    def _previous_view(self):
        page = self.current_page()
        if page == "Deck":
            return (page, self.dashboard_deck)
        if page in ("review", "overview"):
            return (page, mw.col.decks.get_current_id())
        return (page, None)

    def _restore_previous_view(self, entry, previous):
        page, did = previous or (self.current_page(), None)
        self._clear_decks(selected="no")
        if page in ("review", "overview", "Deck") and did is not None:
            decks = dict((d.id, d.name) for d in mw.col.decks.all_names_and_ids())
            if int(did) in decks:
                name = decks[int(did)]
                if self.current_page() == page and (page != "Deck" or self.dashboard_deck == int(did)):
                    return self.finish(entry, f"Back to {name}.", read=True, display=True)
                return self.study(entry, did)
        if self.current_page() != "Decks" and not self.secondary_page and not self.app.settings_open:
            self.app.go("Decks")
        return self.finish(entry, "Back to the deck list.", read=True, display=True)

    def study(self, entry, did):
        if self.secondary_page or self.app.settings_open or self.app.pending_page or self.app.selecting_deck:
            raise ValueError("Close Settings or finish opening the deck first.")
        name = mw.col.decks.name(int(did))
        self._clear_decks(selected=did)

        def opened(error=None):
            if self.dead:
                return
            if error or mw.col.decks.get_current_id() != int(did):
                return self.fail(entry, error or "Anki did not open the requested deck.")
            self.finish(entry, name)

        self.app.study(str(did), opened, valid=lambda: self.pending is entry and self.allowed(entry["tool"]))

    def choose_deck(self, entry, query, spoken="", suggestions=None):
        decks = [(d.id, d.name) for d in mw.col.decks.all_names_and_ids()]
        query_text = normalized(query)
        exact_query = [d for d in decks if normalized(d[1]) == query_text]
        choice = _deck_choice(query)
        spoken_choice = _deck_choice(spoken) if spoken.strip() else None
        current_context = (self.current_page(), getattr(mw.reviewer.card, "id", None))
        if self.decks and getattr(self, "_decks_context", None) not in (None, current_context):
            self._clear_decks()
            if choice:
                raise ValueError("The screen changed. Say the deck name again.")
        if choice and not self.decks:
            # A bare number can also be the literal name of a deck.
            if choice[0] != "index" or not exact_query or choice[2] or (spoken_choice and spoken_choice[2]):
                raise ValueError("No deck choices are shown. Say a deck name first.")
        if self.decks:
            idx = None
            if choice:
                kind, value, _ = choice
                if kind == "cancel":
                    self._clear_decks(selected="no")
                    source = normalized(spoken or query)
                    forget = any(
                        w in source
                        for w in (
                            "forget", "never", "dismiss", "close", "skip", "leave", "cancel",
                            "lascia", "dimentica", "olvida", "laisse", "vergiss", "esquece",
                        )
                    )
                    detail = "Okay, got it." if forget else "Okay, got it. Which deck should I look for?"
                    return self.finish(entry, detail, read=True, display=True)
                if kind == "previous":
                    return self._restore_previous_view(entry, getattr(self, "_decks_previous", None))
                if kind == "open_deck":
                    if len(self.decks) == 1:
                        return self.study(entry, self.decks[0][0])
                    return self._restore_previous_view(entry, getattr(self, "_decks_previous", None))
                if kind == "more":
                    excluded = set(getattr(self, "_decks_excluded", set()))
                    excluded.update(did for did, _ in self.decks)
                    remaining = [d for d in decks if d[0] not in excluded]
                    base_query = getattr(self, "_decks_query", "")
                    more = matches(base_query, remaining) if base_query else []
                    if not more and remaining:
                        terms = set(normalized(base_query).split())
                        more = sorted(
                            remaining,
                            key=lambda item: (
                                len(terms.intersection(normalized(item[1]).split())),
                                SequenceMatcher(None, normalized(item[1]), normalized(base_query)).ratio(),
                            ),
                            reverse=True,
                        )
                    if not more:
                        self._clear_decks()
                        return self.finish(
                            entry, "No more decks to show. Say another deck name or topic.", read=True, display=True
                        )
                    self.decks = more[:5]
                    self._decks_excluded = excluded | {did for did, _ in self.decks}
                    self._decks_context = current_context
                    entry["options"] = [f"{i}. {n}" for i, (_, n) in enumerate(self.decks, 1)]
                    self.panel.choices(self.decks)
                    return self.finish(
                        entry,
                        "Study this deck?" if len(self.decks) == 1 else "Here are some more decks. Which one did you mean?",
                        read=True,
                        display=True,
                    )
                if kind == "confirm":
                    if (
                        spoken.strip()
                        and (not spoken_choice or spoken_choice[0] not in ("confirm", "open_deck"))
                        and not any(normalized(n) == normalized(spoken) for _, n in self.decks)
                    ):
                        raise ValueError("Say yes or the deck name to confirm.")
                    if len(self.decks) != 1:
                        entry["options"] = [f"{i}. {n}" for i, (_, n) in enumerate(self.decks, 1)]
                        return self.finish(
                            entry, "Which deck did you mean? Say a number or name.", read=True, display=True
                        )
                    idx = 0
                elif kind == "index":
                    if spoken.strip() and (
                        not spoken_choice or spoken_choice[0] != "index" or spoken_choice[1] != value
                    ):
                        raise ValueError("Say the deck number to choose from the list.")
                    idx = value
            else:
                exact = [i for i, (_, n) in enumerate(self.decks) if normalized(n) == query_text]
                if not exact and len(self.decks) > 1 and spoken.strip():
                    exact = [
                        i for i, (_, name) in enumerate(self.decks)
                        if normalized(name.rsplit("::", 1)[-1]) == query_text
                    ]
                if len(exact) == 1:
                    if spoken.strip() and _is_negated(spoken):
                        raise ValueError("Say which deck you want instead.")
                    if spoken.strip() and (
                        _is_question_or_quote(spoken) or query_text not in normalized(spoken)
                    ):
                        self.decks = [self.decks[exact[0]]]
                        self._decks_context = current_context
                        entry["options"] = [f"1. {self.decks[0][1]}"]
                        self.panel.choices(self.decks)
                        return self.finish(entry, "Study this deck?", read=True, display=True)
                    idx = exact[0]
            if idx is not None:
                if not set(self.decks).issubset(decks):
                    self._clear_decks()
                    raise ValueError("The deck list changed. Say the deck name again.")
                if not 0 <= idx < len(self.decks):
                    raise ValueError("That deck number is unavailable.")
                return self.study(entry, self.decks[idx][0])
        refined, is_negation = _refine_deck_query(query, exact_exists=bool(exact_query))
        if is_negation:
            raise ValueError("Say which deck you want instead.")
        if not refined and query.strip():
            self._clear_decks()
            raise ValueError("No matching decks. Try another name.")
        if self.decks and refined != query_text:
            narrowed = matches(refined, self.decks)
        else:
            narrowed = []
        available = {name: (did, name) for did, name in decks}
        proposed = [available[name] for name in dict.fromkeys(suggestions or []) if name in available]
        results = narrowed or proposed or matches(refined, decks)
        if not results and self.decks:
            raise ValueError("No matching decks. Say a displayed number or try another name.")
        if not self.decks:
            self._decks_previous = self._previous_view()
            self._decks_excluded = set()
        self._decks_query = refined
        self.decks = results[:5]
        self._decks_excluded = set(getattr(self, "_decks_excluded", set())) | {did for did, _ in self.decks}
        self._decks_context = current_context if self.decks else None
        if self.decks:
            entry["options"] = [f"{i}. {n}" for i, (_, n) in enumerate(self.decks, 1)]
        self.panel.choices(self.decks)
        if not self.decks:
            raise ValueError("No matching decks. Try another name.")
        self.finish(
            entry, "Study this deck?" if len(self.decks) == 1 else "Which deck did you mean?", read=True, display=True
        )

    def lookup_card(self, entry, name, args, spoken=""):
        prefs = self.app.prefs()
        scope = args.get("scope", "auto")
        card = mw.reviewer.card
        targets = dict(lookup.targets(prefs))
        if name == "search":
            provider = targets.get("web")
            if scope in ("answer", "both"):
                raise ValueError("Search the question or select visible text.")
        else:
            explicit = args.get("provider")
            sites = [v for k, v in targets.items() if k != "web"]
            if explicit:
                provider = next((v for v in sites if v.casefold() == explicit.casefold()), None)
            else:
                default = self.config["askDefault"]
                provider = (
                    next((v for v in sites if v.casefold() == default.casefold()), None)
                    if default
                    else None
                ) or next(iter(sites), None)
        if not provider:
            raise ValueError("This provider is unavailable. Check Study settings.")
        revealed = mw.reviewer.state == "answer"
        if (
            name == "ask"
            and not revealed
            and scope in ("answer", "both")
            and spoken.strip()
            and not re.search(r"\b(?:answer|both|back|solution)\b", normalized(spoken))
        ):
            raise ValueError("Show the answer or ask about the answer explicitly.")

        def send(selection):
            if entry is not self.pending or self.dead:
                return
            if (
                not self.active
                or self.current_page() != "review"
                or card is not mw.reviewer.card
                or mw.reviewer.state != ("answer" if revealed else "question")
                or self.app.pending_page
                or self.app.settings_open
                or mw.app.activeModalWidget()
                or self.app.syncing
                or not self.allowed(name)
            ):
                return self.fail(entry, "The current card or permissions changed.")
            current_targets = dict(lookup.targets(self.app.prefs()))
            still_allowed = (
                current_targets.get("web") == provider
                if name == "search"
                else provider in [v for k, v in current_targets.items() if k != "web"]
            )
            if not still_allowed:
                return self.fail(entry, "This provider is unavailable. Check Study settings.")
            if scope == "selection" and not args.get("selection") and not selection:
                self.selection_request = (self.snapshot(), name, dict(args, provider=provider))
                return self.finish(entry, "Say the words to highlight.", display=True)
            if not selection and (args.get("selection") or scope == "selection"):
                return self.fail(entry, "Select an exact phrase on the visible card.")
            if scope in ("question", "answer", "both"):
                selection = ""
            both = scope == "both" or (scope in ("auto", "selection") and revealed)
            desc = (
                "Question"
                if name == "search"
                else ("Answer" if scope == "answer" else "Question and answer" if both else "Question")
            )
            if selection:
                desc = "Selected text" if name == "search" else desc + " · Selected text"
            try:
                self.app.lookup(provider, selection, card, scope=scope, voice=True)
                self.finish(entry, provider + " · " + desc, display=True)
                panel = self.app.lookup_panel
                if name == "ask" and panel:
                    self.watch_login(panel, entry, panel.request_id, self.epoch)
            except Exception as exc:
                self.fail(entry, exc)

        if args.get("selection"):
            code = """(()=>{const selection=getSelection();selection.removeAllRanges();
              const qa=document.querySelector('#qa');
              if(!qa)return '';
              selection.collapse(qa,0);
              if(!window.find(%s,false,false,false,false,false,false) || !qa.contains(selection.anchorNode)){
                selection.removeAllRanges();return '';
              }
              return selection.toString().trim()})()""" % json.dumps(args["selection"])
            mw.web.page().runJavaScript(code, 1, send)
        else:
            send(mw.web.selectedText().strip())

    def watch_login(self, panel, entry, request_id, epoch, attempt=0):
        def current():
            return (
                not self.dead
                and self.active
                and panel is self.app.lookup_panel
                and not panel.isHidden()
                and self.epoch == epoch
                and panel.request_id == request_id
                and not panel.prompt_inserted
            )

        def checked(blocker):
            if not current():
                return
            if blocker == "cookies":
                self.fail(entry, "Choose your cookie preferences in the browser, then try again.")
            elif blocker == "login":
                self.fail(entry, "Sign in manually in the browser, then try again.")
            elif panel.draft_error:
                self.fail(entry, panel.draft_error)
            elif attempt >= 15:
                self.fail(entry, "Couldn’t insert the draft. Check the browser for cookie choices or sign-in.")
            else:
                self.watch_login(panel, entry, request_id, epoch, attempt + 1)

        def run():
            if current():
                panel.browser.page().runJavaScript(
                    r"""(() => {
                      const visible = selector => [...document.querySelectorAll(selector)]
                          .some(e => e.getClientRects().length);
                      if (/\/(login|signin|sign-in|auth)(\/|$)/i.test(location.pathname)
                          || visible('input[type=password]')) return 'login';
                      if (visible('iframe[src*="consent" i],iframe[title*="consent" i]') ||
                          /manage cookies|before you continue to google|reject all cookies/i.test(
                              document.body?.innerText || '')) return 'cookies';
                      if (visible('textarea,[contenteditable=true]')) return '';
                      if (visible('input[type=tel],input[autocomplete=tel],input[placeholder*="mobile number" i]'))
                          return 'login';
                      return '';
                    })()""",
                    1,
                    checked,
                )

        QTimer.singleShot(800, run)
