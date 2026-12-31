"""BetterAnki MCP tool catalog, argument checks and collection operations."""

from html import escape
import json

from anki.deck_config_pb2 import UpdateDeckConfigsRequest

from . import collection as db
from .forecast import scheduled_reviews


ID = {"type": "string", "pattern": "^[1-9][0-9]{0,18}$"}
TEXT = {"type": "string", "maxLength": 4096}
FIELDS = {"type": "object", "minProperties": 1,
          "additionalProperties": {"type": "string", "maxLength": 65536},
          "description": "Map exact field names to plain text. Line breaks are preserved."}
DECK = dict(ID, description="Deck ID including its subdecks. Omit for all decks.")
DECK_NAME = dict(TEXT, description="Full deck name. Use :: between parent and child names.")
LIMIT = {"type": ["integer", "null"], "minimum": 0, "maximum": 9999,
         "description": "Use null to clear a deck or today override."}
SETTING = dict(TEXT, description="A General or Study key such as uiSize, voice.<option>, "
               "voice.controllerModel, voice.speechModel, voice.thinking or voice.tools.<tool>.")


def tool(description, properties=None, required=(), *, write=False, destructive=False):
    return dict(description=description, inputSchema=dict(
        type="object", properties=properties or {}, required=list(required), additionalProperties=False,
    ), annotations=dict(readOnlyHint=not write, destructiveHint=destructive, openWorldHint=False))


TOOLS = {
    "list_decks": tool("List decks, IDs and remaining counts."),
    "list_note_types": tool("List note types, IDs and field names."),
    "search_cards": tool("Search cards with Anki syntax. Returns 25 results per page.",
                         dict(query=TEXT, page={"type": "integer", "minimum": 1}), ["query"]),
    "get_current_card": tool("Read the current study card and its visible side."),
    "get_card": tool("Read a card’s note fields, tags and revision.", dict(card_id=ID), ["card_id"]),
    "get_review_history": tool("Read daily review totals and study times.", dict(deck_id=DECK)),
    "get_review_schedule": tool("Read scheduled reviews and estimated times.", dict(deck_id=DECK)),
    "get_daily_limits": tool("Read preset, deck and today limits, plus global limit switches.",
                             dict(deck_id=ID), ["deck_id"]),
    "add_note": tool("Create a note and its cards.", dict(deck_id=ID, note_type_id=ID, fields=FIELDS,
                     tags=dict(TEXT, description="Space-separated tags.")),
                     ["deck_id", "note_type_id", "fields"], write=True),
    "update_note": tool("Replace selected fields on a note and all its cards.",
                        dict(card_id=ID, revision=dict(TEXT, description="Revision from get_card."),
                             fields=FIELDS), ["card_id", "revision", "fields"], write=True, destructive=True),
    "delete_note": tool("Delete a note and all its cards. Get note_id from get_card.",
                        dict(note_id=ID), ["note_id"], write=True, destructive=True),
    "add_deck": tool("Create a regular deck.", dict(name=DECK_NAME), ["name"], write=True),
    "rename_deck": tool("Rename or move a deck and its subdecks.",
                        dict(deck_id=ID, name=DECK_NAME), ["deck_id", "name"], write=True),
    "delete_deck": tool("Delete a deck, its subdecks and their cards using Anki's deck removal.",
                        dict(deck_id=ID), ["deck_id"], write=True, destructive=True),
    "update_daily_limits": tool(
        "Update selected limits or global switches. Preset changes affect every deck using that preset.",
        dict(deck_id=ID, scope={"enum": ["preset", "deck", "today"],
                                "description": "Required when changing a numeric limit."},
             new_cards_per_day=LIMIT, maximum_reviews_per_day=LIMIT,
             new_cards_ignore_review_limit={"type": "boolean", "description": "Collection-wide."},
             limits_start_from_top={"type": "boolean", "description": "Collection-wide."}),
        ["deck_id"], write=True, destructive=True),
    "get_settings": tool("Read General, Study and Voice preferences.",
                         dict(name=dict(SETTING, description="Omit to list settings and their choices."))),
    "set_settings": tool("Change a General, Study or Voice preference.",
                         dict(name=SETTING, value={"type": ["string", "boolean", "integer"], "maxLength": 4096,
                              "description": "Use the type shown by get_settings. uiSize accepts xs, s, default, l or xl."}),
                         ["name", "value"], write=True),
}
READ_ONLY = {name for name, spec in TOOLS.items() if spec["annotations"]["readOnlyHint"]}


def validate(name, args):
    schema = TOOLS[name]["inputSchema"]
    if (not isinstance(args, dict) or args.keys() - schema["properties"].keys()
            or not args.keys() >= set(schema["required"])):
        raise ValueError("Check required and unexpected tool arguments.")
    for key, value in args.items():
        spec = schema["properties"][key]
        if "pattern" in spec:
            valid = (isinstance(value, str) and value.isascii() and value.isdigit()
                     and 0 < len(value) <= 19 and not value.startswith("0") and int(value) < 2**63)
        elif "enum" in spec:
            valid = value in spec["enum"]
        elif spec["type"] == ["string", "boolean", "integer"]:
            valid = type(value) in (bool, int) or (isinstance(value, str) and len(value) <= spec["maxLength"])
        elif spec["type"] == "object":
            valid = isinstance(value, dict) and value and all(
                isinstance(v, str) and len(v) <= spec["additionalProperties"]["maxLength"] for v in value.values())
        elif spec["type"] == ["integer", "null"]:
            valid = value is None or (type(value) is int and spec["minimum"] <= value <= spec["maximum"])
        elif spec["type"] == "boolean":
            valid = type(value) is bool
        elif spec["type"] == "integer":
            valid = type(value) is int and value >= spec["minimum"]
        else:
            valid = isinstance(value, str) and len(value) <= spec["maxLength"]
        if not valid:
            raise ValueError(f"Invalid argument: {key}")


def daily_limits(col, name, args):
    did = int(args["deck_id"])
    if col.decks.get(did, default=False)["dyn"]:
        raise ValueError("Choose a regular deck.")
    options = col.decks.get_deck_configs_for_update(did)
    preset = next(item.config for item in options.all_config
                  if item.config.id == options.current_deck.config_id)
    limits = options.current_deck.limits
    fields = (("new_cards_per_day", "new", "new_per_day"),
              ("maximum_reviews_per_day", "review", "reviews_per_day"))
    switches = (("new_cards_ignore_review_limit", "new_cards_ignore_review_limit"),
                ("limits_start_from_top", "apply_all_parent_limits"))
    if name == "get_daily_limits":
        return {
            "deck_id": str(did),
            "preset": {"id": str(preset.id), "name": preset.name,
                       **{key: getattr(preset.config, attr) for key, _, attr in fields}},
            "deck": {key: getattr(limits, attr) if limits.HasField(attr) else None
                     for key, attr, _ in fields},
            "today": {key: getattr(limits, attr + "_today") if getattr(limits, attr + "_today_active") else None
                      for key, attr, _ in fields},
            **{key: getattr(options, attr) for key, attr in switches},
        }

    scope = args.get("scope")
    if not any(key in args for key, *_ in (*fields, *switches)):
        raise ValueError("Provide at least one limit or global switch to update.")
    # Anki returns expired values for its UI to remember. Sending one back would reactivate it.
    for key, attr, preset_attr in fields:
        today = attr + "_today"
        if not getattr(limits, today + "_active"):
            limits.ClearField(today)
        if key not in args:
            continue
        if scope is None:
            raise ValueError("Choose preset, deck or today when updating a limit.")
        value = args[key]
        if scope == "preset":
            if value is None:
                raise ValueError("Preset limits require a number.")
            setattr(preset.config, preset_attr, value)
        else:
            field = today if scope == "today" else attr
            if value is None:
                limits.ClearField(field)
            else:
                setattr(limits, field, value)
    return col.decks.update_deck_configs(UpdateDeckConfigsRequest(
        target_deck_id=did, configs=[preset], limits=limits,
        card_state_customizer=options.card_state_customizer,
        fsrs=options.fsrs, fsrs_health_check=options.fsrs_health_check,
        **{attr: args.get(key, getattr(options, attr)) for key, attr in switches},
    ))


def run(col, name, args):
    """Return tool data for queries, or Anki's undoable operation result for writes."""
    deck = args.get("deck_id")
    if deck and not col.decks.get(int(deck), default=False):
        raise ValueError("Deck not found.")
    if name in ("get_daily_limits", "update_daily_limits"):
        return daily_limits(col, name, args)
    if name in ("add_deck", "rename_deck"):
        new_name = args["name"].strip()
        if not new_name:
            raise ValueError("Enter a deck name.")
        existing = col.decks.id(new_name, create=False)
        if existing and (not deck or existing != int(deck)):
            raise ValueError("A deck with that name already exists.")
        if name == "add_deck":
            return col.decks.add_normal_deck_with_name(new_name)
        return col.decks.rename(int(deck), new_name)
    if name == "delete_deck":
        return col.decks.remove([int(deck)])
    if name == "delete_note":
        note = col.get_note(int(args["note_id"]))
        return col.remove_notes([note.id])
    if name == "list_decks":
        decks = []

        def visit(node):
            decks.append(dict(id=str(node.deck_id), name=col.decks.name(node.deck_id),
                              filtered=node.filtered, reviews=node.review_count,
                              new=node.new_count, learning=node.learn_count))
            for child in node.children:
                visit(child)

        for root in col.sched.deck_due_tree().children:
            visit(root)
        return decks
    if name == "list_note_types":
        return [dict(id=str(m.id), name=m.name, fields=col.models.field_names(col.models.get(m.id)))
                for m in col.models.all_names_and_ids()]
    if name == "search_cards":
        result = db.browse(col, dict(query=args["query"], state="", sort="field", desc=False,
                                     size=25, page=args.get("page", 1) - 1))
        for card in result["cards"]:
            del card["preview"]
        return dict(total=result["total"], page=result["page"] + 1, cards=result["cards"])
    if name == "get_review_history":
        history = db.history(col, deck, include_future=False)
        return [dict(date=date, reviews=n, time_ms=ms) for date, n, ms, *_ in history["rows"]]
    if name == "get_review_schedule":
        return [dict(days_from_today=d, reviews=n, estimated_ms=ms)
                for d, n, ms in scheduled_reviews(col, deck)]
    if name in ("get_card", "update_note"):
        req = db.editor(col, args["card_id"])
        model = col.models.get(int(req["model"]))
        if name == "get_card":
            del req["previews"]
            req["note_id"] = str(col.get_card(int(args["card_id"])).nid)
            req["fields"] = dict(zip(col.models.field_names(model), req["fields"]))
            return req
        req["revision"] = args["revision"]
    elif name == "add_note":
        model = col.models.get(int(args["note_type_id"]))
        if not model:
            raise ValueError("Note type not found.")
        req = dict(model=args["note_type_id"], deck=deck, tags=args.get("tags", ""),
                   fields=[""] * len(model["flds"]))
    else:
        raise ValueError("Unknown tool.")
    names = col.models.field_names(model)
    for field, value in args["fields"].items():
        if field not in names:
            raise ValueError("Unknown note field.")
        req["fields"][names.index(field)] = escape(value, quote=False).replace("\n", "<br>")
    return db.write_note(col, req)


def tool_result(value, error=False):
    text = str(value) if error else json.dumps(value, ensure_ascii=False)
    return dict(content=[dict(type="text", text=text)], isError=error)
