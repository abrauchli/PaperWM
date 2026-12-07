# PaperWM: agent notes

GNOME Shell extension (GJS, ES modules). Users read `README.md`; contributors
read `CONTRIBUTING.md`. Most layout logic lives in `tiling.js`.

- Remotes: `origin` is upstream PaperWM, `fork` is the personal fork. `release`
  tracks upstream; `own` holds local fixes and features on top of it.
- The installed extension is symlinked to this repo. On Wayland, changes load
  only after a re-login, so test them in a headless shell:
  [dev/headless-testing.md](dev/headless-testing.md).
- ESLint 10 won't read the repo's legacy `.eslintrc.yml`. For a quick syntax
  check, copy a file to `*.mjs` and run `node --check` on it.
