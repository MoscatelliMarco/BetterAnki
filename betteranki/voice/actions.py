"""Translate permitted commands into existing Anki actions, on the UI thread."""

import json
import re
import time
from difflib import SequenceMatcher
from datetime import date

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.qt import QTimer

from .. import lookup
from . import study_stats
from .audio import normalized
from .commands import fold, grammar, mentions_answer, size_command
from .phrases import RATING_LABELS
from .providers import FLAGS, language_base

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
    stats="Study statistics",
    search="Search",
    ask="Ask AI",
    scroll="Scroll",
    browser_open="Open browser",
    browser_scroll="Scroll browser",
    browser_close="Close browser",
    set_size="Interface size",
    get_settings="Read settings",
    update_settings="Change settings",
    close="Close voice assistant",
)
SCROLL_AMOUNTS = {"small": 0.30, "medium": 0.65, "large": 0.92}
RATINGS = {"again": 1, "hard": 2, "good": 3, "easy": 4}
BINARY = {"pass": 3, "fail": 1}
CONFIRM_BLOCKERS = {
    "but", "not", "no", "none", "never", "wrong", "maybe", "perhaps", "unsure",
    "wait", "hold", "forse", "vielleicht", "quizas", "talvez", "except",
    "neither", "other", "different", "more", "again", "instead", "search",
}


def _strip_fillers(words, commands):
    changed = True
    while changed and words:
        changed = False
        for lead in commands.deck_fillers:
            if words.startswith(lead + " "):
                words = words[len(lead) + 1 :].strip()
                changed = True
                break
        for tail in ("please", "thanks", "thank you", "then") if commands.english else ():
            if words.endswith(" " + tail):
                words = words[: -len(tail) - 1].strip()
                changed = True
                break
    return words


def _is_question_or_quote(text):
    raw = text.strip()
    return "?" in raw or bool(re.fullmatch(r"[\"'“”‘’].*[\"'“”‘’]", raw))


_REJECT_DECKS = re.compile(
    r"^(?:no |nope )?(?:it s |it is |that s |it was )?none of (?:these|them|those)\b"
)


# Match a rejection of deck navigation, not a rejection of one particular deck.
# Patterns operate on folded transcripts, including speech without punctuation.
_DECK_EXIT = {
    "en": r"(?:(?:wait|no|stop|actually|hold on) )*"
          r"(?:(?:this|that|it) (?:is|was) not a deck(?: ending)? question )?"
          r"(?:i )?(?:(?:do|did)(?: not|n t)|dont|didnt) "
          r"(?:want|mean)(?:(?: you)? to (?:go (?:to|into)|switch to|open|choose|select|study|enter|find|search for))? "
          r"(?:(?:a|any|another|the|some|new) )*decks?",
    "it": r"(?:(?:aspetta|no) )*non (?:voglio|volevo) (?:(?:andare|entrare) (?:in|su)|aprire|scegliere)?"
          r" ?(?:(?:un|nessun|alcun|il) )?mazzo",
    "es": r"(?:(?:espera|no) )*no (?:quiero|queria) (?:(?:ir a|entrar en|abrir|elegir) )?(?:(?:un|ningun|el) )?mazo",
    "fr": r"(?:(?:attends|non) )*je (?:ne )?(?:veux|voulais) pas (?:(?:aller dans|ouvrir|choisir) )?(?:(?:de|un|le) )?paquet",
    "pt": r"(?:(?:espera|nao) )*nao (?:quero|queria) (?:(?:ir para|abrir|escolher) )?(?:(?:um|nenhum|o) )?baralho",
    "de": r"(?:(?:warte|nein) )*ich (?:will|wollte|mochte) (?:nicht (?:zu einem|in einen)|keinen) stapel(?: offnen| wechseln)?",
    "hu": r"(?:varj )?nem (?:akarok|akartam) paklit (?:nyitni|valasztani)",
    "pl": r"(?:poczekaj )?nie chce (?:otwierac talii|wybierac talii|przejsc do talii)",
}


def deck_correction(text, choosing, language=""):
    """Return the replacement request, an empty dismissal, or None for normal routing."""
    if _is_question_or_quote(text):
        return None
    code = language_base(language)
    words = fold(text)
    for lang, pattern in _DECK_EXIT.items():
        if code and code != lang:
            continue
        match = re.match(pattern + r"\b", words)
        if match:
            break
    else:
        if not choosing or code not in ("", "en"):
            return None
        match = _REJECT_DECKS.match(words) or re.match(r"^(?:no wait|no|wait|nope)\b", words)
        if not match:
            return None
        if match.group() == "no" and not re.match(r"no[,!.:]", text.strip(), re.I):
            return None
        # "No, Portuguese" and "none of those, try again" are still deck refinements.
        tail = words[match.end():].strip()
        if not tail or not (direct(tail, False, language) or explicit_rating(tail, language)
                            or re.match(r"i (?:actually |just )?(?:want|wanted|meant) (?:you )?to ", tail)):
            return None
    count = len(match.group().split())
    end = list(re.finditer(r"\w+", text))[count - 1].end()
    request = text[end:].lstrip(" ,.!;:–—-")
    if code in ("", "en"):
        request = re.sub(
            r"^(?:(?:instead|actually|but)[, ]+)*(?:i (?:just |actually )?(?:want|wanted|meant) (?:you )?to )?",
            "", request, flags=re.I,
        )
    return request


def retry_decks(text, language=""):
    """A rejection with a follow-up needs a new search, never a numbered selection."""
    commands = grammar(language_base(language))
    words = commands.strip_polite(fold(text))
    match = _REJECT_DECKS.match(words)
    return bool(commands.english and match and match.end() < len(words) and not _is_question_or_quote(text))


def _deck_choice(text, language=""):
    if _is_question_or_quote(text):
        return None
    commands = grammar(language_base(language))
    words = commands.strip_polite(fold(text))
    if not words:
        return None
    trimmed = _strip_fillers(words, commands)
    if commands.english and _REJECT_DECKS.match(words):
        if _REJECT_DECKS.fullmatch(trimmed) or _REJECT_DECKS.fullmatch(words):
            return ("cancel", None, True)
        return None
    kind = commands.deck_phrases.get(words) or commands.deck_phrases.get(trimmed)
    if kind == "confirm" and set(words.split()) & CONFIRM_BLOCKERS:
        return None
    if kind:
        return (kind, None, True)
    if commands.english and trimmed.startswith("no "):
        rest = trimmed.removeprefix("no ")
        if rest != "no" and commands.deck_phrases.get(rest) == "cancel":
            return ("cancel", None, True)
    if commands.english and (
        not re.search(r"\b(?:search for|try searching for|find|named|called)\s+(?!this\b|that\b|it\b|more\b|again\b)\w+", words)
        and re.search(
            r"\b(?:search(?: this| it)? (?:more|again)|keep searching|try (?:to )?search(?: this| it)? (?:more|again)|"
            r"not the (?:right )?(?:deck|document|one)|"
            r"this is not the (?:right )?(?:deck|document|one)|show (?:more|other|different) (?:decks|options))\b",
            words,
        )
    ):
        return ("more", None, True)
    # Allow explicit selection/correction prefixes, never bare "no " or "not " before a number.
    choice, marker = words, False
    if commands.english:
        prefix = re.match(
            r"^(?:(?:ok(?:ay)?|actually|sorry|wait|oops|well) |no (?:i meant |actually |sorry |wait ))*"
            r"(?:(?:i meant|i wanted|i want|i d like|give me|choose|pick|select|open|study|take|try|go with|let s (?:do|go with|pick|open|choose|take)|show(?: me)?|say) )?"
            r"(?P<marker>option |number |choice |deck |the )?",
            words,
        )
        marker = bool(prefix.group("marker"))
        choice = words[prefix.end() :]
    for noun in commands.deck_nouns:
        if choice.endswith(" " + noun):
            stem = choice[: -len(noun) - 1]
            if stem in commands.deck_numbers or stem.isdecimal():
                choice = stem
                marker = True
                break
    if choice in commands.deck_numbers:
        return ("index", commands.deck_numbers[choice], marker)
    if choice.isdecimal():
        return ("index", int(choice) - 1, marker)
    # Fallback for minor STT slips around an explicit option marker (e.g. "Day 2nd option.").
    if commands.english and not _is_negated(text) and not re.match(r"^(?:no|not|never|don t|do not)\b", words):
        explicit_pattern = (
            r"\b(?:(?:option|number|choice|deck)\s+(10|[1-9]|one|two|three|four|five|six|seven|eight|nine|ten)|"
            r"(1st|2nd|3rd|[4-9]th|10th|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+"
            r"(?:option|choice|deck|one|item|entry))\b"
        )
        hits = list(re.finditer(explicit_pattern, words))
        if len(hits) == 1:
            token = hits[0].group(1) or hits[0].group(2)
            idx = int(token) - 1 if token.isdecimal() else commands.deck_numbers[token]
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
CARD = r"(?:(?:the |this |these |current |the current )?(?:flash)?cards?|it|this|these|this one)"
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
        rf"unflag(?: {CARD})?|(?:clear|remove|delete) (?:all )?(?:the |a |its |this |these |current |{CARD} s )?"
        rf"flags?(?: (?:from|on) {CARD})?",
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


_SWE = re.compile(r"\b(?:it(?: s|s| is) (?:v|vee)|s w e|swe)\b")


def _deck_terms(text):
    return _SWE.sub("software engineering", normalized(text))


def direct(text, choosing, language=""):
    commands = grammar(language_base(language))
    if commands.english:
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
            "stop listening": "close",
            "close voice assistant": "close",
            "close assistant": "close",
            "start studying": "start",
            "how am i doing": "stats",
            "daily stats": "stats",
        }
        if re.fullmatch(
            r"(?:(?:can|could|would) you (?:please )?)?open (?:the )?"
            r"(?:(?:llm|l l m|lm|l m|ai|a i) )?(?:side )?browser", words
        ):
            return "browser_open", {}
        if words in simple:
            return simple[words], {}
        if words in ("show decks", "show all decks", "list decks", "open deck menu"):
            return "decks", {"query": ""}
        if words in ("find deck", "find a deck", "open deck finder", "deck finder"):
            return "find_deck", {}
        if not _is_question_or_quote(text) and re.fullmatch(
            rf"(?:(?:open|study|find|switch to|go to) (?:the |my )?)?{_SWE.pattern}(?: deck)?", words
        ):
            return "decks", {"query": "software engineering"}
    raw_words = commands.strip_polite(normalized(text))
    folded = commands.strip_polite(fold(text))
    if not _is_question_or_quote(text) or (text.endswith("?") and folded.startswith(("could you ", "can you ", "would you "))):
        if size := size_command(folded, commands.code):
            return "set_size", {"size": size}
    if commands.english and folded.startswith("stop show "):
        folded = folded.removeprefix("stop ")
    if not _is_question_or_quote(text):
        if folded in commands.browser_close:
            return "browser_close", {}
        if folded in commands.scroll:
            tool, direction = commands.scroll[folded]
            return tool, {"direction": direction, "amount": "small"}
        if folded in commands.resume_audio:
            return "pause_audio", {}
        if folded in commands.audio:
            return commands.audio[folded], {}
        if card_multi := commands.match_card_command(folded):
            return card_multi
        # Match AI/LLM commands before web search so "search with AI/LLM/LM" always routes to ask.
        if ask := commands.match_ask(folded):
            return ask
        if ask := commands.match_ai_selection(text):
            return ask
        if search := commands.match_search(folded):
            return search
        if show := commands.match_show(folded):
            return show
    if choosing:
        picked = _deck_choice(text, language)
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
    if not _is_question_or_quote(text):
        if undo := commands.match_undo(folded):
            return undo
        if rating := commands.match_rating(folded, raw_words=raw_words):
            return rating
    if not commands.english:
        return None
    mode = re.fullmatch(r"(?:turn (on|off)|enable|disable) (?:the )?pass (?:or )?fail(?: mode)?", words)
    if mode:
        return "update_settings", {
            "name": "passFail",
            "value": "false" if words.startswith(("disable", "turn off")) else "true",
        }


def explicit_rating(text, language=""):
    """Require independent evidence for a controller grade in the current utterance."""
    if _is_question_or_quote(text):
        return None
    commands = grammar(language_base(language))
    words = commands.strip_polite(fold(text))
    direct_rating = commands.match_rating(words, raw_words=commands.strip_polite(normalized(text)))
    if direct_rating:
        return direct_rating[1]["rating"]
    if not commands.english:
        return None
    # A clipped final consonant is only repairable inside an explicit rating request.
    if re.fullmatch(r"answer (?:good|goo) (?:to |for )?(?:this|the) (?:question|card)", words):
        return "good"
    # Accept a request for a specific button, never a mention in conversation,
    # a conditional or an assessment inferred from what the learner answered.
    target = r"(?:it|this|that|(?:this|that|the|the current|my) (?:one|card|flash ?card|answer|review))"
    request = re.fullmatch(
        r"(?:(?:ok|okay|actually|please|now) )*"
        r"(?:(?:(?:can|could|would|will) you|i (?:want|need) you to|i d like you to|go ahead and) )?"
        r"(?:please |i would |i d |i ll )?"
        rf"(?:(?:mark|rate|grade|score|record|count|log)(?: {target})?(?: (?:as|a|an|as a|as an))? "
        rf"|give {target} (?:a |an |the rating of )?|(?:press|hit|choose|select|click|pick) (?:the )?"
        r"|(?:i ll |let s )?go with |(?:my |the )?(?:grade|rating|score) (?:is|should be) )"
        r"(?P<label>\w+)(?: button| rating)?(?: for (?:me|this one|this card|this flashcard))?",
        words,
    )
    if request:
        return commands.rating_words.get(request["label"])
    return None


def matches(query, decks):
    norm_query = _deck_terms(query)
    parts = norm_query.split()
    if not parts:
        return decks if not query.strip() else []

    def score(name):
        norm_name = _deck_terms(name)
        tokens = norm_name.split()
        leaf = _deck_terms(name.rsplit("::", 1)[-1])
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

    def context(self, text="", *, stats=None, deck_rejected=False):
        local = date.today()
        data = {
            "local_date": str(local),
            "study_day": str(study_stats.study_day(mw.col)),
            "weekday": local.strftime("%A"),
            "page": self.current_page(),
        }
        if stats:
            return dict(data, stats_result=stats)
        p = self.app.prefs()
        data.update({
            "side": mw.reviewer.state if self.current_page() == "review" else "",
            "ratings": list(BINARY if p["passFail"] else RATINGS),
        })
        if not deck_rejected and self.allowed("decks"):
            data["choices"] = []
            retry = self.decks and retry_decks(text, self.config.get("language"))
            if self.decks:
                data["deck_query"] = getattr(self, "_decks_query", "")[:300]
            if retry:
                data["retry_deck_search"] = True
            budget = 1200
            for _, name in self.decks[:24]:
                size = len(json.dumps(name, ensure_ascii=False).encode())
                if size > budget:
                    break
                data["choices"].append(name)
                budget -= size
            if len(data["choices"]) < len(self.decks):
                data["choice_count"] = len(self.decks)
            terms = {t for t in _deck_terms(text).split() if len(t) >= 3}
            excluded = getattr(self, "_decks_excluded", set()) if retry else set()
            names = [d.name for d in mw.col.decks.all_names_and_ids() if d.id not in excluded]
            deck_match = any(terms.intersection(_deck_terms(name).split()) for name in names) if terms else False
            if (
                re.search(r"\b(decks?|subdecks?|study|practice|revise|find|learn|review)\b", text, re.I)
                or self.decks
                or deck_match
            ):
                # Prioritize spoken terms so large collections fit local context windows.
                names.sort(key=lambda name: len(terms.intersection(_deck_terms(name).split())), reverse=True)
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

    def clear_browser_history(self):
        for _, _, _, event in self.browser_history:
            if event:
                event["canUndo"] = False
        self.browser_history.clear()
        if not self.dead:
            self.panel.refresh()

    def remember_browser(self, kind):
        if not self.allowed("undo"):
            return
        event = self.pending if self.pending and self.pending["tool"] == kind else None
        if self.browser_history:
            previous = self.browser_history[-1][3]
            if previous:
                previous["canUndo"] = False
        self.browser_history.append((time.monotonic(), kind, self.app.lookup_panel.snapshot(), event))
        del self.browser_history[:-32]
        if event:
            event["canUndo"] = True
        else:
            self.panel.refresh()

    def undo_action(self, entry, spoken, target):
        words = fold(spoken)
        rating = target == "rate" or re.search(
            r"\b(answer|rating|grade|review|card|flashcard|risposta|valutazione|ripasso|voto|"
            r"respuesta|calificacion|repaso|reponse|evaluation|note|revision|resposta|avaliacao|"
            r"revisao|antwort|bewertung|wiederholung|valaszt?|ertekelest?|ismetlest?|odpowiedz|ocene|powtorke)\b",
            words,
        )
        browser = target in ("search", "browser_open", "browser_close") or re.search(r"\b(search|browser)\b", words)
        history = self.browser_history
        if rating or (not browser and (not history or self.last_grade and self.grade_time > history[-1][0])):
            return self.undo_grade(entry)
        if not history or self.current_page() != "review" or not self.app.lookup_panel:
            raise ValueError("There is no recent browser action to undo.")
        _, kind, state, previous = history[-1]
        if (target and target != kind) or ("search" in words and kind != "search"):
            raise ValueError("Undo the newer browser action first.")
        self.app.lookup_panel.restore(state)
        history.pop()
        if previous:
            previous.update(canUndo=False, status="undone")
            self.record(previous)
        if history and history[-1][3]:
            history[-1][3]["canUndo"] = True
        self.finish(entry, "Previous page restored" if state[0] else "Browser closed")

    def execute(self, name, args, spoken="", *, undo_target=None):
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
                if explicit_rating(spoken, self.config.get("language")) != rating:
                    raise ValueError("Say the rating you want to apply.")
                scale = BINARY if self.app.prefs()["passFail"] else RATINGS
                if rating not in scale:
                    labels = RATING_LABELS.get(language_base(self.config.get("language")), RATING_LABELS["en"])
                    choices = labels[4:] if scale is BINARY else labels[:4]
                    raise ValueError("Say " + ", ".join(choices) + ".")
                entry["label"] = "Rate card"
                if scale[rating] > mw.col.sched.answerButtons(mw.reviewer.card):
                    raise ValueError("That rating is not available on this card.")
                self.wait_for(entry, "rate")
                mw.reviewer._answerCard(scale[rating])
                return
            if name == "undo":
                if spoken and direct(spoken, False, self.config.get("language")) != ("undo", {}):
                    raise ValueError("Say undo to reverse the last action.")
                return self.undo_action(entry, spoken, undo_target)
            if name == "stats":
                calls = None
                if args.get("metric") == "mcp":
                    settings = self.app.mcp.settings()
                    calls = {tool["name"]: settings["counts"].get(tool["name"], 0) for tool in settings["tools"]}

                def ready(message):
                    if self.pending is not entry or not self.allowed("stats"):
                        return
                    if not spoken or not args:
                        self.finish(entry, message, display=True)
                        return
                    self.finish(entry, message, answered=True)
                    self.answer(spoken, stats=message)

                return (
                    QueryOp(parent=mw, op=lambda col: study_stats.report(col, args, calls), success=ready)
                    .failure(lambda exc: self.fail(entry, exc) if self.pending is entry else None)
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
                self.app.study_browser().open_browser()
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
                        const top=Math.max(0,Math.min(el.scrollHeight-el.clientHeight,{target_js}));
                        // Smooth scrolling starts after this script returns.
                        if(Math.abs(top-el.scrollTop)<1)return false;
                        el.scrollTo({{top,behavior:'smooth'}});
                        return true;
                        }})()""",
                        1,
                        lambda ok: self.finish(entry, desc if ok else "Scroll limit reached"),
                    )
            if name == "set_size":
                return self.finish(entry, self.app.change_size(args["size"]), display=True)
            if name == "get_settings":
                key = args.get("name")
                prefs = {**self.app.prefs(), "mcpEnabled": bool(self.app.mcp.settings()["enabled"])}
                available = {**self.app_options, "mcpEnabled": (False, True)}
                if key:
                    if key not in available:
                        raise ValueError("That BetterAnki setting is unavailable.")
                    return self.finish(entry, f"{key} · {prefs[key]}", display=True)
                summary = ", ".join(f"{k}: {prefs[k]}" for k in available)
                return self.finish(entry, summary, display=True)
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
                if key == "uiSize":
                    if not self.allowed("set_size"):
                        raise ValueError("Enable set_size in Voice settings to change the interface size.")
                    return self.finish(entry, self.app.change_size(value), display=True)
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
            commands = grammar(language_base(self.config.get("language")))
            resume = "resume" in normalized(spoken).split() or commands.strip_polite(fold(spoken)) in commands.resume_audio
            if resume:
                entry["label"] = "Resume audio"
            if not self.audio.has_player():
                raise ValueError("No card audio is playing.")
            if resume == self.audio.paused:
                reviewer.on_pause_audio()
            return self.finish(entry)
        if name in CARD_WRITES and direct(spoken, False, self.config.get("language")) != (name, args):
            raise ValueError("Say the card action and any flag color explicitly.")
        card = reviewer.card
        if name == "get_flag" or "if_flag" in args:
            if not self.allowed("get_flag"):
                raise ValueError("Enable get_flag in Voice settings to check the flag.")
            current = FLAGS[card.user_flag()]
            detail = "No flag" if current == "none" else current.title() + " flag"
            if name == "get_flag":
                return self.finish(entry, detail, display=True)
            expected = args["if_flag"]
            if expected != current and not (expected == "flagged" and current != "none"):
                if name == "set_flag" and args["color"] == "none" and expected in FLAGS[1:]:
                    if current == "none":
                        return self.finish(
                            entry, f"{expected.title()} flag is already removed · No change", display=True
                        )
                    return self.finish(
                        entry, f"{detail} · No {expected} flag · No change", display=True
                    )
                return self.finish(entry, f"{detail} · No change", display=True)
        if name == "set_flag":
            color = args["color"]
            flag = FLAGS.index(color)
            current_flag = card.user_flag()
            current_color = FLAGS[current_flag] if 0 <= current_flag < len(FLAGS) else "none"
            if args.get("mode") == "toggle":
                if color == "none":
                    raise ValueError("Specify a flag color to toggle.")
                # Toggle the requested color off when already set; otherwise switch to it.
                if current_flag == flag:
                    return self._apply_flag(entry, card.id, 0, current_flag, f"{color.title()} flag removed.")
                detail = (
                    f"{color.title()} flag."
                    if current_color == "none"
                    else f"{color.title()} flag (replaced {current_color} flag)."
                )
                return self._apply_flag(entry, card.id, flag, current_flag, detail)
            if color == "none":
                if current_flag == 0:
                    return self.finish(entry, "No flag is set — already removed.", display=True)
                return self._apply_flag(entry, card.id, 0, current_flag, f"{current_color.title()} flag removed.")
            if current_flag == flag:
                return self.finish(entry, f"Already has a {color} flag.", display=True)
            detail = (
                f"{color.title()} flag."
                if current_color == "none"
                else f"{color.title()} flag (replaced {current_color} flag)."
            )
            return self._apply_flag(entry, card.id, flag, current_flag, detail)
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

    def _apply_flag(self, entry, card_id, new_flag, previous_flag, detail):
        def apply(col):
            if self.pending is not entry or not self.allowed("set_flag"):
                raise ValueError("Flag change cancelled.")
            return col.set_user_flag_for_cards(new_flag, [card_id])

        def applied(_changes):
            if self.dead:
                return
            status = mw.col.undo_status()
            if status.undo:
                entry.update(
                    canUndo=self.allowed("undo"),
                    undo_step=int(status.last_step),
                    card_id=int(card_id),
                    previous_flag=int(previous_flag),
                    new_flag=int(new_flag),
                )
            self.finish(entry, detail, display=True)

        CollectionOp(parent=mw, op=apply).success(applied).failure(
            lambda exc: self.fail(entry, exc)
        ).run_in_background()

    def revert_flag_event(self, event_id, *, live_entry=None, on_done=None, on_error=None):
        def report_error(message):
            if on_error:
                on_error(message)
            else:
                self.error(message)

        if self.dead:
            return
        if not self.allowed("undo"):
            return report_error("Enable Voice control and undo in Voice settings to revert this action.")
        if (
            self.pending
            or self.processing
            or getattr(self, "_reverting_event", None) is not None
            or self.app.syncing
            or mw.app.activeModalWidget()
        ):
            return report_error("Finish the current operation before reverting.")
        if not mw.col:
            return report_error("Open a collection before reverting.")

        session = None
        saved = None
        store = getattr(self, "store", None)
        if store is not None and event_id is not None:
            if isinstance(event_id, bool):
                return report_error("This flag change is no longer in history.")
            try:
                event_id = int(event_id)
            except (TypeError, ValueError):
                return report_error("This flag change is no longer in history.")
            row = store.db.execute("SELECT session, data FROM events WHERE id=?", (event_id,)).fetchone()
            if not row:
                return report_error("This flag change is no longer in history.")
            session, raw = row
            saved = json.loads(raw)
        elif live_entry is not None:
            saved = dict(live_entry)
        else:
            return report_error("This flag change is no longer in history.")

        if saved.get("tool") != "set_flag" or "undo_step" not in saved:
            return report_error("This action cannot be reverted.")
        if saved.get("status") == "undone" or not saved.get("canUndo"):
            return report_error("This flag change has already been reverted.")

        step = int(saved["undo_step"])
        previous_flag = int(saved.get("previous_flag", 0))
        prev_label = (
            "no flag"
            if not (0 < previous_flag < len(FLAGS))
            else f"{FLAGS[previous_flag]} flag"
        )
        self._reverting_event = event_id if event_id is not None else id(live_entry)

        def reverse(col):
            if self.dead or not self.allowed("undo"):
                raise ValueError("Undo cancelled.")
            status = col.undo_status()
            if not status.undo:
                raise ValueError("Cannot revert this flag change because it is no longer in Anki’s undo history.")
            if status.last_step != step:
                raise ValueError("Cannot revert this flag change because a more recent action was performed.")
            return col.undo()

        def reverted(changes):
            self._reverting_event = None
            gui_hooks.state_did_undo(changes)
            if self.dead:
                return
            base = str(saved.get("detail") or "").rstrip(".")
            reverted_detail = f"{base} · Reverted to {prev_label}" if base else f"Reverted to {prev_label}"
            saved.update(status="undone", canUndo=False, detail=reverted_detail)
            if store is not None and session is not None:
                store.log(session, saved)
            updated_ids = set()
            targets = []
            if live_entry is not None:
                targets.append(live_entry)
            if hasattr(self.panel, "calls") and hasattr(self.panel, "trace"):
                for container in (self.panel.calls.entries, self.panel.trace.entries):
                    for item in container:
                        if event_id is not None and item.get("id") == int(event_id):
                            targets.append(item)
            for item in targets:
                if id(item) not in updated_ids:
                    updated_ids.add(id(item))
                    item.update(status="undone", canUndo=False, detail=reverted_detail)
            if hasattr(self.panel, "refresh"):
                self.panel.refresh()
            self.history_dirty = True
            if on_done:
                on_done(dict(saved, session=session))
            elif self.active:
                self.respond(f"Reverted to {prev_label}.")

        def failed(exc):
            self._reverting_event = None
            if self.dead:
                return
            report_error(str(exc) or "Could not revert this flag change.")

        CollectionOp(parent=mw, op=reverse).success(reverted).failure(failed).run_in_background()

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
        self.grade_time = time.monotonic()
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
                    return self.finish(entry, f"Back to {name}.", display=True)
                return self.study(entry, did, preview=page != "review")
        if self.current_page() != "Decks" and not self.secondary_page and not self.app.settings_open:
            self.app.go("Decks")
        return self.finish(entry, "Back to the deck list.", display=True)

    def study(self, entry, did, *, preview=False):
        if self.secondary_page or self.app.settings_open or self.app.pending_page or self.app.selecting_deck:
            raise ValueError("Close Settings or finish opening the deck first.")
        name = mw.col.decks.name(int(did))
        self._clear_decks(selected=did)

        if preview and self.app.prefs().get("showDeckOverview"):
            # A themed overview lives on the dashboard. Anki selects the deck
            # only when Study is pressed, so check the visible deck instead.
            self.wait_for(entry, "overview")
            self.app.go(f"overview:{did}")

            def check_page():
                if self.dead or self.pending is not entry:
                    return
                page = self.current_page()
                if ((page == "Deck" and self.dashboard_deck == int(did))
                        or (page == "overview" and self.app.is_native()
                            and not self.app.selecting_deck and mw.col.decks.get_current_id() == int(did))):
                    return self.finish(entry, name)
                QTimer.singleShot(50, check_page)

            check_page()
            return

        def opened(error=None):
            if self.dead:
                return
            if error or mw.col.decks.get_current_id() != int(did):
                return self.fail(entry, error or "Anki did not open the requested deck.")
            self.finish(entry, name)

        self.app.study(str(did), opened, valid=lambda: self.pending is entry and self.allowed(entry["tool"]))

    def deck_prompt(self):
        return "Study this deck?"

    def choose_deck(self, entry, query, spoken="", suggestions=None):
        decks = [(d.id, d.name) for d in mw.col.decks.all_names_and_ids()]
        query_text = normalized(query)
        exact_query = [d for d in decks if normalized(d[1]) == query_text]
        choice = _deck_choice(query)
        spoken_choice = _deck_choice(spoken, self.config.get("language")) if spoken.strip() else None
        current_context = (self.current_page(), getattr(mw.reviewer.card, "id", None))
        if self.decks and getattr(self, "_decks_context", None) not in (None, current_context):
            self._clear_decks()
            if choice:
                raise ValueError("The screen changed. Say the deck name again.")
        if self.decks and retry_decks(spoken, self.config.get("language")):
            # A fresh search must never open or recycle a rejected option, even
            # if a controller returns the old path or an option number.
            excluded = self._decks_excluded
            decks = [d for d in decks if d[0] not in excluded]
            if choice or not query_text:
                query = self._decks_query
                query_text = normalized(query)
            choice = None
            exact_query = [d for d in decks if normalized(d[1]) == query_text]
            self.decks = []
            self.panel.choices([])
        else:
            excluded = set()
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
                            "forget", "never", "dismiss", "close", "skip", "leave", "cancel", "none of",
                            "lascia", "dimentica", "olvida", "laisse", "vergiss", "esquece",
                        )
                    )
                    detail = "Okay, got it." if forget else "Okay, got it. Which deck should I look for?"
                    return self.finish(entry, detail, display=True)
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
                    more = matches(base_query, remaining)
                    if not more:
                        self._clear_decks()
                        return self.finish(
                            entry, "No more decks to show. Say another deck name or topic.", display=True
                        )
                    self.decks = more[:5]
                    self._decks_excluded = excluded | {did for did, _ in self.decks}
                    self._decks_context = current_context
                    entry["options"] = [f"{i}. {n}" for i, (_, n) in enumerate(self.decks, 1)]
                    self.panel.choices(self.decks)
                    return self.finish(
                        entry,
                        self.deck_prompt() if len(self.decks) == 1 else "Here are some more decks. Which one did you mean?",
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
                            entry, "Which deck did you mean? Say a number or name.", display=True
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
                        return self.finish(entry, self.deck_prompt(), display=True)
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
        # A named deck takes precedence over loosely related model suggestions.
        # Keep duplicate leaf names so the user can choose the right parent.
        exact = []
        if refined and (spoken or suggestions is not None or not exact_query):
            target = _deck_terms(refined)
            exact = [
                d for d in decks
                if target in (_deck_terms(d[1]), _deck_terms(d[1].rsplit("::", 1)[-1]))
            ]
        results = narrowed or exact or proposed or matches(refined, decks)
        if not results and self.decks:
            raise ValueError("No matching decks. Say a displayed number or try another name.")
        if not self.decks:
            self._decks_previous = self._previous_view()
            self._decks_excluded = excluded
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
            entry, self.deck_prompt() if len(self.decks) == 1 else "Which deck did you mean?", display=True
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
            and not mentions_answer(spoken)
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
