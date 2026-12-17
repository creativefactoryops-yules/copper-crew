#!/usr/bin/env bash
# copper-mkt-setup — install the team marketing layer onto the Copper Army.
#
# usage:  bash copper-mkt-setup.sh                 (plain install)
#         CHANNEL=@other-handle bash copper-mkt-setup.sh        (install + channel override)
#         (the channel defaults to @forcebuildyou — no CHANNEL= needed)
#         bash copper-mkt-setup.sh --revert        (undo every patch)
#
# the doc placeholder ("@yourchannel") is REFUSED as a channel value — it
# once went verbatim into mkt.json and every timed post then failed quietly.
#
# what it does, in order:
#   1. copies copper_mkt.py to ~/copper/           (the import home)
#   2. writes ~/.copper/mkt.json if CHANNEL is set (one-line channel config)
#   3. patches every python-telegram-bot v20 bot: 3 lines before .run_polling()
#      -> import copper_mkt + attach(app). backup first, py_compile check,
#      auto-revert on any syntax failure. v13-style bots (no run_polling)
#      are reported, never touched.
#   4. runs the offline selftest.
#
# after it: restart the bots (copper crew), then run
#   python3 ~/copper/copper_mkt.py polish
# to market every bot inside Telegram itself. the channel poster then
# advertises the whole portfolio on rotation (one site per tick).
#
# MKT_HOME is a test override (defaults to $HOME) — leave it alone on the
# phone; repo-side checks use it to verify the patcher on a fake home.

set -u
H="${MKT_HOME:-$HOME}"
SRC="$(cd "$(dirname "$0")" && pwd)"
MOD_DIR="$H/copper"
MODE="${1:-install}"

# exact-match placeholder check for an existing mkt.json — same
# normalization as copper_mkt.py's channel_is_placeholder (keep the sets
# in sync). A substring grep false-positives on real handles like
# @myyourchannel, so we parse and normalize instead.
is_placeholder_json() {
  [ -f "$1" ] || return 1
  python3 -c '
import json, sys
ch = ""
try:
    ch = (json.load(open(sys.argv[1])) or {}).get("channel") or ""
except Exception:
    pass
n = ch.strip().lower()
# strip prefixes repeatedly — https://t.me/x needs BOTH peeled (one pass
# left "t.me" and real configs slipped past the check)
again = True
while again:
    again = False
    for p in ("https://", "http://", "t.me/"):
        if n.startswith(p):
            n = n[len(p):]
            again = True
n = n.lstrip("@").split("/")[0].rstrip("/")
sys.exit(0 if n in {"yourchannel", "your-channel", "your_channel",
                    "your-real-channel"} else 1)
' "$1" 2>/dev/null
}

# label|dir|script — the crew's own list
BOTS='Exec|assistant-bot|bot.py
Dopey|dopey-bot|bot.py
moneybot|moneybot|bot.py
Stheno|witch-bot|bot.py
Honey|honey|honey-bot.py
BiaBlush|blushbot|blush-battle.py
Versus|versus|versus-battle.py
Whisper|whisper-bot/whisper-bot|bot.py'

echo "=== copper-mkt setup — $MODE (home: $H) ==="

revert_all() {
  local found=0
  printf '%s\n' "$BOTS" | while IFS='|' read -r label rel scr; do
    [ -n "$label" ] || continue
    local f="$H/$rel/$scr"
    if [ -f "$f.mkt-bak" ]; then
      cp "$f.mkt-bak" "$f" && rm -f "$f.mkt-bak" "$f.mkt-bak-new"
      echo "reverted  $rel/$scr"
      found=1
    fi
  done
  # the module itself stays — harmless without the hooks
  echo "=== revert done — restart the bots with: copper crew ==="
  exit 0
}

if [ "$MODE" = "--revert" ] || [ "$MODE" = "revert" ]; then
  revert_all
fi
if [ "$MODE" != "install" ]; then
  echo "unknown mode '$MODE' — try: bash copper-mkt-setup.sh [--revert]"
  exit 1
fi

# ---------------------------------------------------------------- 1. module --
mkdir -p "$MOD_DIR"
if [ ! -f "$SRC/copper_mkt.py" ]; then
  echo "copper_mkt.py not found next to this script ($SRC) — cd into the"
  echo "repo root (or wherever you saved both files) and rerun."
  exit 1
fi
cp "$SRC/copper_mkt.py" "$MOD_DIR/copper_mkt.py"
echo "installed module -> $MOD_DIR/copper_mkt.py"

# --------------------------------------------------------------- 2. channel --
# normalize the value the way copper_mkt.py does, then refuse the doc
# placeholder: it reached a real phone as a literal and broke every post.
_ch_norm="$(printf '%s' "${CHANNEL:-}" | tr '[:upper:]' '[:lower:]' \
  | sed -e 's|^[a-z][a-z0-9+.-]*://||' -e 's|^t\.me/||' -e 's|^@||' \
  | cut -d/ -f1)"
case "$_ch_norm" in
  yourchannel|your-channel|your_channel|your-real-channel)
    echo "CHANNEL='$CHANNEL' is the doc placeholder, not a real channel."
    echo "get the real handle from Telegram (t.me/<name>), then rerun:"
    echo "  CHANNEL=@<real-handle> bash copper-mkt-setup.sh"
    echo "or set it later, one line (no rerun needed):"
    echo '  echo '\''{"channel": "@<real-handle>"}'\'' > ~/.copper/mkt.json'
    exit 1
    ;;
esac
if [ -n "${CHANNEL:-}" ]; then
  mkdir -p "$H/.copper"
  printf '{"channel": "%s"}\n' "$CHANNEL" > "$H/.copper/mkt.json"
  echo "channel set     -> $H/.copper/mkt.json ($CHANNEL)"
elif is_placeholder_json "$H/.copper/mkt.json"; then
  echo "channel config  -> $H/.copper/mkt.json holds the old placeholder —"
  echo "  it is ignored; the built-in default @forcebuildyou applies. pin it:"
  echo '  echo '\''{"channel": "@forcebuildyou"}'\'' > ~/.copper/mkt.json'
elif [ -f "$H/.copper/mkt.json" ]; then
  echo "channel config  -> $H/.copper/mkt.json (already there)"
else
  echo "channel config  -> no mkt.json; the built-in default @forcebuildyou applies."
  echo "  override one line anytime (no rerun needed):"
  echo '  echo '\''{"channel": "@other-handle"}'\'' > ~/.copper/mkt.json'
fi

# ------------------------------------------------------------ 3. patch bots --
python3 - "$H" <<'PYEOF'
import os, py_compile, re, sys, shutil
H = sys.argv[1]
BOTS = [
    ("Exec", "assistant-bot", "bot.py"),
    ("Dopey", "dopey-bot", "bot.py"),
    ("moneybot", "moneybot", "bot.py"),
    ("Stheno", "witch-bot", "bot.py"),
    ("Honey", "honey", "honey-bot.py"),
    ("BiaBlush", "blushbot", "blush-battle.py"),
    ("Versus", "versus", "versus-battle.py"),
    ("Whisper", "whisper-bot/whisper-bot", "bot.py"),
]
HOOK = (
    "import sys as _sys, os as _os\n"
    "_sys.path.insert(0, _os.path.expanduser('~/copper'))\n"
    "import copper_mkt as _mkt\n"
    "_mkt.attach({var})\n"
)
run_re = re.compile(r"^(\s*)([A-Za-z_]\w*)\.run_polling\s*\(")
patched = skipped = missing = reverted = 0
for label, rel, scr in BOTS:
    path = os.path.join(H, rel, scr)
    name = "%-9s" % label
    if not os.path.isfile(path):
        print("%s MISSING  (%s)" % (name, os.path.join(rel, scr)))
        missing += 1
        continue
    src = open(path, "r", encoding="utf-8", errors="replace").read()
    if "copper_mkt" in src:
        print("%s ALREADY  patched" % name)
        continue
    hit = None
    for i, line in enumerate(src.splitlines(True)):
        m = run_re.match(line)
        if m:
            hit = (i, m.group(1), m.group(2))
            break
    if not hit:
        print("%s SKIP     no run_polling (v13-style or not a polling bot)" % name)
        skipped += 1
        continue
    i, indent, var = hit
    backup = path + ".mkt-bak"
    if not os.path.isfile(backup):            # keep the FIRST backup pristine
        shutil.copy2(path, backup)
    lines = src.splitlines(True)
    hook = "".join(indent + ln + "\n"
                    for ln in HOOK.format(var=var).split("\n") if ln)
    lines.insert(i, hook)
    open(path, "w", encoding="utf-8").write("".join(lines))
    try:
        py_compile.compile(path, doraise=True)
        print("%s PATCHED  %s (backup: %s)" % (name, var + ".run_polling", scr + ".mkt-bak"))
        patched += 1
    except Exception as e:
        shutil.copy2(backup, path)            # auto-revert on syntax failure
        print("%s REVERTED py_compile failed: %s" % (name, e))
        skipped += 1
        reverted += 1
print("--- %d patched, %d skipped, %d missing ---" % (patched, skipped, missing))
sys.exit(2 if reverted else 0)
PYEOF
rc=$?
if [ $rc -ne 0 ]; then
  echo "patcher failed — nothing was left broken (each file reverts itself)."
  exit $rc
fi

# ------------------------------------- 3b. running bots still on the old code --
# a patch changes the file on disk only; a bot that is ALREADY running keeps
# the old code until it restarts (and `copper crew` starts only bots that are
# down). that bit us once: pids identical before and after setup, logs said
# PATCHED, /crew answered nothing. best-effort warn + the exact restart line.
RUN_PIDS=""; RUN_LABELS=""
if command -v pgrep >/dev/null 2>&1; then
  while IFS='|' read -r label rel scr; do
    [ -n "$label" ] || continue
    f="$H/$rel/$scr"
    [ -f "$f" ] || continue
    grep -q copper_mkt "$f" 2>/dev/null || continue       # only patched bots
    p="$(pgrep -f "$f" 2>/dev/null | tr '\n' ' ')"; p="${p% }"
    [ -n "$p" ] || continue
    RUN_PIDS="$RUN_PIDS $p"
    RUN_LABELS="$RUN_LABELS $label"
  done <<EOF
$BOTS
EOF
fi
if [ -n "$RUN_PIDS" ]; then
  echo ""
  echo "--- WARNING:$RUN_LABELS still run the OLD code — the patch is on disk"
  echo "    only until they restart. make the layer live:"
  echo "    kill$RUN_PIDS && copper crew"
fi

# --------------------------------------------------------------- 4. selftest --
echo "--- offline selftest ---"
if python3 "$MOD_DIR/copper_mkt.py" selftest; then
  echo "=== setup done ==="
  echo "next:"
  if [ -n "$RUN_PIDS" ]; then
    echo "  1. kill$RUN_PIDS && copper crew    # the running ones had OLD code"
  else
    echo "  1. copper crew                      # start the bots with the layer"
  fi
  echo "  2. python3 ~/copper/copper_mkt.py polish     # directory marketing"
  echo "  3. bash copper-mkt-post.sh start     # timed portfolio ads (one site per tick; every 6h; 1440 = nightly)"
  echo "     (after adding one bot as channel admin — see README.md)"
else
  echo "selftest failed — do NOT restart the bots; paste the output above."
  exit 1
fi
