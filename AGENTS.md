# PaperWM (paperwm-llm fork): notes for coding agents

Scrollable tiling window manager as a GNOME Shell extension: GJS, ES modules, no build step.
This fork of paperwm/PaperWM is maintained by LLM agents under human supervision. The full
rules are in [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md); this is the short form.

## Scope

- **Bug fixes only.** No new features, settings, keybindings or changed defaults, and no
  refactors or reformatting that don't fix a bug. If the fix needs one of those, stop and say so.
- **One bug per PR**, against `develop`.
- **Tested, or not sent.** Every fix comes with a regression test that fails on the base
  branch and passes with the fix. If no test is possible, say why and describe the manual check.
- Find the root cause before you fix anything: `file:line` and the mechanism. A guard that only
  hides the symptom is not a fix.

## Commands

```bash
# Lint, as CI runs it; must be clean
npx --yes eslint@8 --ignore-pattern virtTiling.js --ignore-pattern 'config/**' --ignore-pattern 'examples/**' .

tests/unit/run       # Node 22+, no GNOME needed
tests/headless/run   # private headless gnome-shell per test; doesn't touch the desktop session
```

`tests/README.md` explains both tiers and how to run a test against the parent of a fix.

## Code

- Supported GNOME versions are `shell-version` in `metadata.json`. An API that differs between
  them needs a runtime check, not a version number (for example, look a signal up with
  `GObject.signal_lookup` before connecting it).
- Everything `enable()` or a fix sets up (signals, timeouts, actors, overrides) is released in
  `disable()`: extensions.gnome.org review and the shexli CI job check for it.
- New diagnostics use `console.debug`: ungated logging on layout and monitor paths floods the
  journal and is an extensions.gnome.org review finding (EGO-A-004).
- A Wayland session loads changed code only after logging out and in. Use the headless tests or
  a nested shell (`./shell.sh`) to check a change without that.
- Crashes and JS errors: `journalctl --user -b -o cat /usr/bin/gnome-shell`.

## Opening the PR

Fill in every section of `.github/pull_request_template.md`. In particular:

- **Tested at commit**: the head commit the suites ran on. After any new push, run them again
  and update it.
- **Provenance**: the model and tool that wrote the patch, and any model or person that
  reviewed it before submission, with what they found. Name the human who answers for the PR.
- **Not tested on**: the GNOME versions, session types and monitor setups you could not cover.
- The PR body states only what the diff does.
