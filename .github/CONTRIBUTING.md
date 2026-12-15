# Contributing to paperwm-llm/PaperWM

This repository is a fork of [paperwm/PaperWM](https://github.com/paperwm/PaperWM), maintained
mostly by LLM agents under human supervision. It takes **bug fixes only**, and **only tested
ones**. The upstream project's history and governance are in [../CONTRIBUTING.md](../CONTRIBUTING.md).

Coding agents: [AGENTS.md](../AGENTS.md) has the same rules in short form, plus the commands.

## What is welcome

- Fixes for crashes, wrong layout, stuck state, leaks, and regressions on a supported GNOME
  version (`shell-version` in `metadata.json`).
- Tests that pin down existing behavior or a fixed bug.
- CI, lint and packaging fixes, and docs that correct what is wrong or missing.

## What is closed without review

- New features, settings, keybindings or changed default behavior. Propose those upstream.
- Untested changes: "should work" or "compiles" is not tested.
- Refactors, reformatting or renames that don't fix a bug.
- Several unrelated fixes in one PR: send one PR per bug, so each can be reviewed, reverted
  and bisected on its own.
- A PR body that claims something the diff doesn't do.

## What a PR has to show

Issues are disabled here, so the PR is the bug report as well. The
[PR template](pull_request_template.md) asks for all of this; fill in every section.

1. **The bug.** Steps to reproduce, expected and actual behavior, and the GNOME Shell version,
   session type (Wayland or X11) and monitor setup it happens on. Link the upstream issue if
   there is one.
2. **The root cause.** `file:line` and the mechanism, and the commit that introduced it if you
   know it. A fix that only makes the symptom go away is not a fix.
3. **A regression test that failed before the fix.** A unit test if the logic can be called on
   its own, otherwise a headless GNOME Shell scenario (see [tests/README.md](../tests/README.md)).
   If a test is impossible (hardware, timing), say why and describe the manual check instead.
4. **Where it was tested.** The suites you ran, the commit you ran them on, and what you tried
   in a real session: GNOME version, Wayland or X11, monitors, scaling. Name what you did *not*
   test as well. Nobody can test every GNOME version; a reviewer with another version can
   cover the gap if it is stated.
5. **Who wrote and reviewed it.** Human or model (name and version, and the tool, such as
   Claude Code or Codex CLI). If another model or a person reviewed the patch before you
   opened the PR, name them and what they found. AI-written PRs are welcome; unrecorded ones
   are harder to trust.
6. **That a human answers for it.** The person opening the PR has read the whole diff and can
   answer questions about it.

## How PRs are reviewed

The review follows the pipeline of [open-gsd/gsd-core](https://github.com/open-gsd/gsd-core),
in two layers: gates first, then substance.

**Gates.** The review stops here if one fails:

- CI is green: ESLint, schema and EGO validation, and the test jobs.
- The template is filled in, and the tested commit is the PR's head commit. Pushing again
  makes the test record stale: update it.
- The PR is in scope (see above).

**Substance:**

- The reviewer reproduces the bug, or explains why they can't.
- The root cause is challenged: does the explanation match the code, and does the fix act on
  the cause or only on the symptom?
- The regression test is run against the base branch to check that it fails there.
- Negative cases: windows, monitors and states the change must leave alone.
- Blast radius: other code paths that call what changed, the GNOME versions it runs on, and
  `disable()` cleanup (signals, timeouts and actors added by the fix are released on disable).
- The PR body is checked against the diff: every claim has to hold.

Findings are graded blocker, major, minor or nit. Every finding is resolved, or answered with a
reason, before merge. Expect a re-review after each push.

## Local checks

```bash
# Lint, as CI runs it
npx --yes eslint@8 --ignore-pattern virtTiling.js --ignore-pattern 'config/**' --ignore-pattern 'examples/**' .

# Tests (see tests/README.md)
tests/unit/run
tests/headless/run
```

A Wayland session loads changed extension code only after you log out and back in. To check
without logging out, use the headless tests or a nested shell (`./shell.sh`).
