<!--
Bug fixes only, and only tested ones: see .github/CONTRIBUTING.md.
Fill in every section; write "n/a" with a reason rather than deleting one.
-->

## Type

- [ ] Bug fix
- [ ] Tests only
- [ ] CI, lint or packaging
- [ ] Docs

## The bug

<!-- Steps to reproduce, expected vs actual. Upstream issue link if any. -->

**Happens on:** GNOME Shell ___ · Wayland / X11 · monitors: ___

## Root cause

<!-- file:line and the mechanism. Commit that introduced it, if known. -->

## What this PR changes

<!-- Only what the diff does. Every claim here is checked against the diff. -->

## Testing

**Tested at commit:** `<sha>` <!-- git rev-parse HEAD; update after every push -->

Regression test:
- [ ] Unit test: `<name>`
- [ ] Headless scenario: `<name>`
- [ ] Seen failing on the base branch, passing with this PR
- [ ] No automated test possible, because: ___ (describe the manual check below)

Suites (all must pass):
- [ ] ESLint (the CI command, see CONTRIBUTING)
- [ ] `tests/unit/run`
- [ ] `tests/headless/run`

Live session:
- [ ] Tested in a real session on: GNOME Shell ___, distro ___
- [ ] Wayland
- [ ] X11
- [ ] Multiple monitors
- [ ] Fractional scaling

Steps tried by hand:

**Not tested on:** <!-- e.g. "GNOME 47-49, X11". Helps reviewers fill the gap. -->

## Provenance

- **Written by:** human / model: ___ (model, version, tool)
- **Reviewed before submission by:** ___ (person or model, version, tool) — none / findings: ___
- [ ] The human opening this PR has read the whole diff and can answer for it

## Scope

- [ ] Fixes only the bug described above, one bug per PR
- [ ] No new features, settings, keybindings or changed defaults
- [ ] No unrelated refactors or formatting
- [ ] Anything the fix adds (signals, timeouts, actors) is cleaned up in `disable()`

## Out of scope

<!-- Related problems noticed but not fixed here. -->
