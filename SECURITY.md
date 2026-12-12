# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue.

1. Open the repository's **Security** tab.
2. Choose **Report a vulnerability** and describe the problem, the affected skill or file, and how to reproduce it.

Only the maintainer can see the report. You'll get a reply in the report thread, and fixes are coordinated there before anything is disclosed publicly.

## Scope

dev-team is a set of instructions for Codex and Claude Code agents. Relevant reports include instructions that could lead an agent to:

- bypass the developer's plan approval, a host permission denial, or a safety stop
- send project data to another host or service without the developer opting in
- write secrets or credentials into the project record or handoff
- edit, publish or push outside the approved scope

Problems in Codex, Claude Code or a model itself belong with those vendors.
