#!/usr/bin/env bash
# Evaluate JavaScript in the running gnome-shell (org.gnome.Shell.Eval).
#
#   ev.sh FILE.js        evaluate a file
#   ev.sh -e 'JS'        evaluate a string
#
# Needs Looking Glass unsafe mode: Alt+F2, `lg`, `global.context.unsafe_mode = true`.
# The code is sent base64-encoded, so newlines, quotes and backslashes survive
# (gdbus would otherwise reinterpret escapes such as \n). The value of the last
# expression is printed; it is JSON-decoded when it is a JSON string.
set -euo pipefail

if [[ ${1:-} == -e ]]; then
    js=$2
else
    js=$(cat "${1:?usage: ev.sh FILE.js | ev.sh -e JS}")
fi

b64=$(printf '%s' "$js" | base64 -w0)
wrapper="(()=>{const G=imports.gi.GLib;const src=new TextDecoder().decode(G.base64_decode('$b64'));return eval(src);})()"

out=$(gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell \
    --method org.gnome.Shell.Eval "$wrapper")

python3 - "$out" <<'EOF'
import ast, json, re, sys
# gdbus prints a GVariant tuple: (true, 'value') with lowercase booleans
m = re.fullmatch(r"\((true|false), (.*)\)\s*", sys.argv[1], re.S)
ok, value = m.group(1) == "true", ast.literal_eval(m.group(2))
if not ok:
    print(f"EVAL FAILED: {value}", file=sys.stderr)
    if "unsafe" in value.lower() or not value:
        print("Is Looking Glass unsafe mode on?", file=sys.stderr)
    sys.exit(1)
try:
    decoded = json.loads(value)
    print(decoded if isinstance(decoded, str) else json.dumps(decoded, indent=1))
except (json.JSONDecodeError, TypeError):
    print(value)
EOF
