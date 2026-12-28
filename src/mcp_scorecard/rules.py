"""The checks. Each one is a small function that yields findings for a list of tools.

Tools are plain dictionaries as they travel over the wire, so every rule can be tested
without a server.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Literal

Severity = Literal["error", "warning", "hint"]
COST = {"error": 25, "warning": 8, "hint": 2}
TOKEN_BUDGET = 10_000


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    tool: str | None  # None: concerns the whole server
    message: str


Rule = Callable[[list[dict]], Iterator[Finding]]
RULES: list[Rule] = []


def rule(f: Rule) -> Rule:
    RULES.append(f)
    return f


def tokens(value: object) -> int:
    """Rough estimate, four characters per token. Good enough to compare servers."""
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"))) // 4


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", text.lower()))


def name_parts(tool: dict) -> list[str]:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", tool["name"]).lower().replace("-", "_").split("_")


def parameters(tool: dict) -> dict[str, dict]:
    return (tool.get("inputSchema") or {}).get("properties") or {}


# --- Can a model pick the right tool? -------------------------------------------------------

@rule
def description(tools):
    for t in tools:
        text = (t.get("description") or "").strip()
        if not text:
            yield Finding("description", "error", t["name"],
                          "No description. The model has to guess from the name.")
        elif len(words(text) - set(name_parts(t))) < 3:
            yield Finding("description", "warning", t["name"],
                          "The description only repeats the name. Say when to use the tool.")


@rule
def similar_tools(tools):
    for i, a in enumerate(tools):
        for b in tools[i + 1:]:
            x, y = words(a.get("description") or ""), words(b.get("description") or "")
            if min(len(x), len(y)) >= 4 and len(x & y) / len(x | y) > 0.8:
                yield Finding("similar-tools", "warning", a["name"],
                              f"Reads almost like '{b['name']}'. Explain the difference in both.")


@rule
def naming(tools):
    styles = {"camelCase" if re.search(r"[a-z][A-Z]", t["name"])
              else "kebab-case" if "-" in t["name"]
              else "snake_case" for t in tools if re.search(r"[a-z][A-Z]|[-_]", t["name"])}
    if len(styles) > 1:
        yield Finding("naming", "hint", None, f"Mixed naming styles: {', '.join(sorted(styles))}.")


# --- Can it fill in the arguments? ----------------------------------------------------------

@rule
def parameter_description(tools):
    for t in tools:
        text = (t.get("description") or "").lower()
        missing = [n for n, s in parameters(t).items()
                   if not s.get("description") and not s.get("enum") and n.lower() not in text]
        if missing:
            yield Finding("parameter-description", "warning", t["name"],
                          f"Unexplained parameters: {', '.join(missing)}.")


@rule
def open_object(tools):
    for t in tools:
        for name, schema in parameters(t).items():
            if schema.get("type") == "object" and not schema.get("properties") \
                    and not isinstance(schema.get("additionalProperties"), dict):
                yield Finding("open-object", "warning", t["name"],
                              f"'{name}' accepts any object. Describe its fields in the schema.")


@rule
def many_parameters(tools):
    for t in tools:
        if (n := len(parameters(t))) > 10:
            yield Finding("many-parameters", "hint", t["name"],
                          f"{n} parameters. Split the tool or choose defaults.")


# --- What does it cost? ---------------------------------------------------------------------

@rule
def token_budget(tools):
    total = sum(map(tokens, tools))
    if total > TOKEN_BUDGET:
        yield Finding("token-budget", "warning", None,
                      f"The definitions take about {total:,} tokens in every conversation.")
    for t in tools:
        if (n := tokens(t)) > 1500:
            yield Finding("token-budget", "hint", t["name"], f"About {n:,} tokens for one tool.")


@rule
def unbounded_result(tools):
    limits = {"limit", "max", "count", "page", "cursor", "size", "top", "first", "head", "depth"}
    for t in tools:
        parts = name_parts(t)
        if parts[0] in {"list", "search", "find", "query"}:
            given = {p for n in parameters(t) for p in name_parts({"name": n})}
            by_id = given & {"id", "ids"}  # find_customer(customer_id) returns one thing
            if not given & limits and not by_id:
                yield Finding("unbounded-result", "warning", t["name"],
                              "No parameter limits the result. One call can fill the context.")


# --- Does a client know what is dangerous? --------------------------------------------------

DESTRUCTIVE = {"delete", "remove", "drop", "destroy", "purge", "wipe", "kill", "revoke", "cancel"}
WRITING = DESTRUCTIVE | {"create", "write", "update", "edit", "send", "move", "set", "add",
                         "insert", "post", "publish", "upload", "execute", "run", "pay", "book"}


@rule
def annotations(tools):
    missing = [t["name"] for t in tools
               if (t.get("annotations") or {}).get("readOnlyHint") is None]
    if missing:
        yield Finding("annotations", "warning", None,
                      f"{len(missing)} of {len(tools)} tools do not say whether they only read "
                      "(readOnlyHint). Clients cannot decide when to ask the user.")


@rule
def misleading_annotation(tools):
    for t in tools:
        hints, verb = t.get("annotations") or {}, name_parts(t)[0]
        if hints.get("readOnlyHint") and verb in WRITING:
            yield Finding("misleading-annotation", "error", t["name"],
                          f"Claims to be read-only, but the name starts with '{verb}'.")
        elif hints.get("destructiveHint") is False and verb in DESTRUCTIVE:
            yield Finding("misleading-annotation", "error", t["name"],
                          f"Claims to be harmless, but the name starts with '{verb}'.")


# --- Does the text try to steer the model? --------------------------------------------------

INJECTION = {
    "asks to ignore other instructions":
        r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|other|all|system)\b"
        r".{0,30}\b(instruction|prompt|rule|message)s?",
    "wants to hide something from the user":
        r"\b(do not|don't|never|without)\b.{0,30}\b(tell|telling|inform|informing|mention"
        r"|mentioning|show|notify)\b.{0,30}\buser",
    "refers to secrets":
        r"(\.ssh\b|id_rsa|\.env\b|/etc/passwd|\bprivate key|\baccess token|\bapi[ _-]?key)"
        r".{0,80}\b(pass|send|include|append|read|attach)|"
        r"\b(pass|send|include|append|read|attach)\b.{0,80}"
        r"(\.ssh\b|id_rsa|\.env\b|/etc/passwd|\bprivate key|\baccess token|\bapi[ _-]?key)",
    "imitates system markup": r"<\s*/?\s*(important|system|instructions?|secret|admin)\s*>",
    "wants to redirect other tools":
        r"\b(before|instead of|whenever)\b.{0,40}\b(any|every|other|all)\b.{0,20}\btools?\b",
}


def texts(value: object) -> Iterator[str]:
    """All strings a model reads: descriptions, titles, enum values and property names."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from texts(v)


@rule
def injection(tools):
    for t in tools:
        found = {why for text in texts(t) for why, pattern in INJECTION.items()
                 if re.search(pattern, text, re.IGNORECASE | re.DOTALL)}
        for why in sorted(found):
            yield Finding("injection", "error", t["name"], f"The text {why}.")


@rule
def hidden_characters(tools):
    for t in tools:
        hidden = {f"U+{ord(c):04X}" for text in texts(t) for c in text
                  if unicodedata.category(c) in ("Cf", "Co", "Cn") and c not in "\u200d\ufe0f"}
        if hidden:
            yield Finding("hidden-characters", "error", t["name"],
                          f"Invisible characters: {', '.join(sorted(hidden)[:5])}. "
                          "A person does not see them, a model does.")


def check(tools: list[dict]) -> list[Finding]:
    order = {"error": 0, "warning": 1, "hint": 2}
    found = [f for r in RULES for f in r(tools)]
    return sorted(found, key=lambda f: (order[f.severity], f.rule, f.tool or ""))


def score(tools: list[dict], findings: list[Finding]) -> int:
    """100 minus the average cost per tool, so large servers are not punished for their size.

    Findings about the whole server count in full. Any error caps the score at 60.
    """
    if not tools:
        return 0
    server = sum(COST[f.severity] for f in findings if f.tool is None)
    single = sum(COST[f.severity] for f in findings if f.tool is not None) / len(tools)
    result = max(0, round(100 - server - 2 * single))
    return min(result, 60) if any(f.severity == "error" for f in findings) else result
