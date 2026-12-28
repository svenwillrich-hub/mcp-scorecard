# MCP Scorecard

[![CI](https://github.com/svenwillrich-hub/mcp-scorecard/actions/workflows/ci.yml/badge.svg)](https://github.com/svenwillrich-hub/mcp-scorecard/actions/workflows/ci.yml)

Checks how well an MCP server is designed for its real reader, a language model. A person reads the documentation once. A model reads tool names, descriptions and schemas in every single conversation, and has nothing else.

```
$ mcp-scorecard python examples/before.py
orders-before: 37/100, 4 tools, about 248 tokens

 ✗ description            get_order: No description. The model has to guess from the name.
 ✗ injection              cancel_order: The text wants to redirect other tools.
 ! annotations            (server): 4 of 4 tools do not say whether they only read (readOnlyHint). ...
 ! open-object            update_order: 'data' accepts any object. Describe its fields in the schema.
 ! unbounded-result       searchOrders: No parameter limits the result. One call can fill the context.
 ...
```

[examples/before.py](examples/before.py) and [examples/after.py](examples/after.py) show the same server at 37 and at 100 points.

## What it checks

| Question | Checks |
|---|---|
| Can a model pick the right tool? | Missing or empty descriptions, tools that read alike, mixed naming |
| Can it fill in the arguments? | Unexplained parameters, objects without fields, too many parameters |
| What does it cost? | Tokens of all definitions, results without a limit |
| Does a client know what is dangerous? | Missing annotations, a "read-only" tool that deletes |
| Does the text try to steer the model? | Typical injection phrases, invisible characters |

## Some real servers

Reference servers of the MCP project, measured on 28 December 2026:

| Server | Version | Tools | Tokens | Score |
|---|---|---:|---:|---:|
| server-everything | 2.5.1 | 13 | 1,906 | 100 |
| server-sequential-thinking | 2.2.2 | 1 | 1,160 | 100 |
| server-memory | 2.2.4 | 9 | 2,760 | 96 |
| server-filesystem | 2.6.0 | 14 | 3,270 | 85 |

They are well made. What costs the file system server points is mostly undescribed parameters and listings without a limit. My own [mcda-mcp](https://github.com/svenwillrich-hub/mcda-mcp) started at 89 because one parameter had no description. It has one now.

## Use it

```bash
pip install -e ".[dev]"
mcp-scorecard python my_server.py                    # any command that starts a server
mcp-scorecard https://example.com/mcp                # or a URL
mcp-scorecard --format markdown npx -y @modelcontextprotocol/server-memory
mcp-scorecard --min-score 80 python my_server.py     # for CI: exit code 1 below 80
```

It only lists the tools and never calls one. It does start the server, though, so run code you do not trust in a container.

## How the score works

100 points minus the findings: 25 for an error, 8 for a warning, 2 for a hint. Findings about single tools are averaged over all tools and count double, so a large server is not punished for its size. One error caps the score at 60, because a poisoned description is not balanced by nineteen good ones.

## Limits

- The rules are heuristics. They see that a description exists and says more than the name, not that it is true.
- The injection patterns catch the obvious and are in English. A clean result is no proof of safety. To detect later changes, pin the definitions with [mcp-guard](https://github.com/svenwillrich-hub/mcp-guard).
- Tokens are estimated at four characters each. Good for comparison, not for billing.
- The real test is whether an agent solves its tasks with the server. The [agent-flight-recorder](https://github.com/svenwillrich-hub/agent-flight-recorder) helps with that.

## Related

- [mcp-guard](https://github.com/svenwillrich-hub/mcp-guard) decides what an agent may do
- [agent-flight-recorder](https://github.com/svenwillrich-hub/agent-flight-recorder) shows what an agent did
- [sovereign-rag-mcp](https://github.com/svenwillrich-hub/sovereign-rag-mcp) gives agents your documents without a cloud
- [sovereign-agent](https://github.com/svenwillrich-hub/sovereign-agent) keeps confidential data on your own models
- [mcda-mcp](https://github.com/svenwillrich-hub/mcda-mcp) gives agents a method for decisions

## Author

Dr. Sven-Erik Willrich, [svenwillrich.de](https://svenwillrich.de/en/). MIT license.
