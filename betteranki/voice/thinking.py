"""Model-specific voice controller choices and their wire formats."""

import re

LEVELS = ("low", "medium", "high")
EFFORTS = ("minimal", *LEVELS, "xhigh", "max")
BUDGETS = ("1024", "2048", "4096", "8192")
LOCAL = ("bot", "q4", "q9")


def known_choices(provider, model):
    """Fallbacks for model lists that provide IDs without capabilities."""
    name = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", model.lower())
    if provider == "Local" and model in LOCAL:
        return ("none", "256", "512", *BUDGETS[:3])
    if provider == "OpenAI":
        if name in ("o1", "o3", "o3-mini", "o4-mini"):
            return LEVELS
        if name in ("gpt-5", "gpt-5-mini", "gpt-5-nano"):
            return ("minimal", *LEVELS)
        if name == "gpt-5.1":
            return ("none", *LEVELS)
        if re.fullmatch(r"gpt-5\.(?:2|4|5)(?:-mini|-nano)?", name):
            return ("none", *LEVELS, "xhigh")
    if provider == "Gemini":
        if name.startswith("gemini-2.5-flash") and "image" not in name and "tts" not in name:
            return ("none", *LEVELS)
        if name == "gemini-2.5-pro" or name.startswith("gemini-3.1-pro"):
            return LEVELS
        if name.startswith("gemini-3-pro"):
            return ("low", "high")
        if name.startswith(("gemini-3-flash", "gemini-3.1-flash-lite")):
            return ("minimal", *LEVELS)
        if name in ("gemini-4-neon", "gemini-4-hydrogen", "gemini-helium"):
            return (("minimal",) if name == "gemini-helium" else ()) + (*LEVELS, "xhigh")
        if name == "gemini-4-carbon":
            return LEVELS
    if provider == "DeepSeek" and name.startswith("deepseek-v4"):
        return ("none", "low", "high", "max")
    if provider == "Kimi" and name in ("kimi-k2.5", "kimi-k2.6"):
        return ("none", "enabled")
    if provider == "Claude":
        if name.startswith(("claude-3-7-sonnet", "claude-sonnet-4-5", "claude-haiku-4-5", "claude-opus-4-5")):
            return ("none", *BUDGETS)
        if name.startswith(("claude-sonnet-4-6", "claude-opus-4-6")):
            return ("none", *LEVELS, "max")
    return ()


def choices(provider, model, row):
    """Prefer explicit limits, even when they rule out a known model's defaults."""
    if provider == "Ollama":
        info = row.get("thinking")
        values = info.get("values") if isinstance(info, dict) else None
        if isinstance(values, list):
            return tuple("enabled" if v is True else "none" if v is False else v
                         for v in values if isinstance(v, (bool, str)) and v != "")
        if "thinking" in (row.get("capabilities") or ()):
            return LEVELS if model.startswith("gpt-oss") else ("none", "enabled")
        return ()
    if provider == "Claude":
        caps = row.get("capabilities") or {}
        if "thinking" in caps:
            thinking = caps["thinking"] or {}
            if not thinking.get("supported"):
                return ()
            types = thinking.get("types") or {}
            off = ("none",) if types.get("disabled", {}).get("supported") else ()
            if types.get("adaptive", {}).get("supported"):
                effort = caps.get("effort") or {}
                levels = tuple(v for v in EFFORTS if effort.get(v, {}).get("supported"))
                return off + (levels or ("adaptive",))
            if types.get("enabled", {}).get("supported"):
                return off + BUDGETS
            return ()
    reasoning = row.get("reasoning")
    params = row.get("supported_parameters") or ()
    if reasoning is False or reasoning == {}:
        return ()
    if isinstance(reasoning, dict):
        if reasoning.get("supported") is False:
            return ()
        levels = reasoning.get("supported_efforts", ())
        if levels is None:
            levels = EFFORTS
        if not isinstance(levels, (list, tuple)):
            return ()
        options = tuple(v for v in EFFORTS if v in levels)
        if provider == "OpenRouter" and reasoning.get("supports_max_tokens"):
            options += BUDGETS
        if not reasoning.get("mandatory") and ("none" in levels or provider == "OpenRouter"):
            if not options and provider == "OpenRouter" and "supported_efforts" not in reasoning:
                options = ("enabled",)
            if options:
                options = ("none", *options)
        return options
    if provider == "OpenRouter":
        if "reasoning" in params:
            return ("none", "low", "high", "max") if model.startswith("deepseek/deepseek-v4") else LEVELS
        return ()
    if "reasoning_effort" in params:
        return known_choices(provider, model) or LEVELS
    return known_choices(provider, model)


def apply(payload, provider, model, value):
    """Apply a validated selection. An empty value preserves the existing defaults."""
    if provider == "Local" and model in LOCAL:
        enabled = value not in ("", "none")
        payload["chat_template_kwargs"] = {"enable_thinking": enabled}
        if enabled:
            payload["reasoning_budget_tokens"] = int(value)
            payload["max_tokens"] += int(value)
    elif not value:
        return
    elif provider == "OpenRouter":
        if value.isdigit():
            payload["reasoning"] = {"max_tokens": int(value)}
        elif value == "enabled":
            payload["reasoning"] = {"enabled": True}
        else:
            payload["reasoning"] = {"effort": value}
    elif provider == "Ollama":
        payload["think"] = {"none": False, "enabled": True}.get(value, value)
    elif provider == "Claude":
        if value == "none":
            payload["thinking"] = {"type": "disabled"}
        elif value.isdigit():
            payload["thinking"] = {"type": "enabled", "budget_tokens": int(value)}
            payload["max_tokens"] += int(value)
        else:
            payload["thinking"] = {"type": "adaptive"}
            payload["max_tokens"] = 8192
            if value != "adaptive":
                payload["output_config"] = {"effort": value}
    elif provider in ("DeepSeek", "Kimi"):
        payload["thinking"] = {"type": "disabled" if value == "none" else "enabled"}
        if value not in ("none", "enabled"):
            payload["reasoning_effort"] = value
    else:
        payload["reasoning_effort"] = value
