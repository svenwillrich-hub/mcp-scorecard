import json

from .rules import Finding, tokens

MARK = {"error": "✗", "warning": "!", "hint": "·"}


def as_text(name: str, tools: list[dict], findings: list[Finding], points: int) -> str:
    lines = [f"{name}: {points}/100, {len(tools)} tools, "
             f"about {sum(map(tokens, tools)):,} tokens", ""]
    lines += [f" {MARK[f.severity]} {f.rule:22} {f.tool or '(server)'}: {f.message}"
              for f in findings]
    return "\n".join(lines if findings else [*lines, " Nothing to complain about."])


def as_markdown(name: str, tools: list[dict], findings: list[Finding], points: int) -> str:
    def cell(text: str) -> str:
        return text.replace("|", "\\|").replace("\n", " ")

    lines = [f"### {name}: {points}/100", "",
             f"{len(tools)} tools, about {sum(map(tokens, tools)):,} tokens.", ""]
    if findings:
        lines += ["| | Check | Tool | Finding |", "|---|---|---|---|"]
        lines += [f"| {f.severity} | {f.rule} | {cell(f.tool or '–')} | {cell(f.message)} |"
                  for f in findings]
    return "\n".join(lines)


def as_json(name: str, tools: list[dict], findings: list[Finding], points: int) -> str:
    return json.dumps({"server": name, "score": points, "tools": len(tools),
                       "tokens": sum(map(tokens, tools)),
                       "findings": [vars(f) for f in findings]}, indent=2, ensure_ascii=False)
