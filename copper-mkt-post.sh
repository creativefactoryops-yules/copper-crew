#!/usr/bin/env bash
# copper-mkt-post — the channel grower. Advertises the next site in yules's
# portfolio to the channel on a timer — one build per tick, on rotation over
# all 47, so the channel sells the whole portfolio while you sleep.
# (The poster spins up a fresh `copper_mkt.py post` each tick, so the site
# list lives in copper_mkt.py — nothing to configure here.)
#
# usage: copper-mkt-post.sh start [minutes]   (default 360 = every 6h;
#        1440 = nightly. minutes, not seconds — the loop sleeps min*60)
#        copper-mkt-post.sh once              (post right now, no loop)
#        copper-mkt-post.sh stop | status | log [lines]
#
# `post` walks PORTFOLIO in copper_mkt.py in order, one site per tick; after
# the last one it starts a new tour at the first. `--repeat` clears the tour.
# Twin Studio photos still work: `copper_mkt.py pic <folder>` (default
# POST_DIR ~/twin-posts) posts one unseen pic instead.
#
# one-time needs (see README.md):
#   - the channel defaults to @forcebuildyou — nothing to configure; override
#     with:  echo '{"channel": "@other-handle"}' > ~/.copper/mkt.json
#     (the old doc placeholder "@yourchannel" is ignored — the default wins)
#   - add ONE of your bots as channel admin (Manage Channel -> Administrators)

set -u
H="${MKT_HOME:-$HOME}"
ST="$H/.copper"
MOD="$H/copper/copper_mkt.py"
DIR="${POST_DIR:-$H/twin-posts}"
LOG="$ST/post.log"
PIDF="$ST/post.pid"
IVF="$ST/post.interval"
DEF=360

mkdir -p "$ST"

pid_alive() {
  [ -f "$PIDF" ] || return 1
  local p
  p=$(cat "$PIDF" 2>/dev/null); [ -n "$p" ] || return 1
  [ -d "/proc/$p" ] || return 1
  tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | grep -q copper-mkt-post
}

run_once() {
  local out ts
  ts=$(date '+%Y-%m-%d %H:%M:%S')
  if [ ! -f "$MOD" ]; then
    echo "$ts ERROR module missing: $MOD (run copper-mkt-setup.sh first)" >> "$LOG"
    echo "module missing: $MOD"
    return 1
  fi
  out=$(python3 "$MOD" post ${REPEAT:+--repeat} 2>&1)
  echo "$ts $out" >> "$LOG"
  echo "$out"
  case "$out" in *posted:*) return 0;; *) return 1;; esac
}

loop() {
  local n=0 iv
  termux-wake-lock 2>/dev/null
  printf '%s\n' "$$" > "$PIDF"
  trap 'rm -f "$PIDF"; termux-wake-unlock 2>/dev/null; exit 0' INT TERM EXIT
  while :; do
    n=$((n+1))
    run_once >/dev/null 2>&1 || true      # logged; the loop never dies on one bad tick
    iv=$(cat "$IVF" 2>/dev/null || echo "$DEF")
    case "$iv" in ''|*[!0-9]*) iv="$DEF";; esac
    sleep "$((iv * 60))" &    # backgrounded: TERM interrupts the wait at once
    wait $! 2>/dev/null || true
  done
}

case "${1:-status}" in
  once)
    shift 2>/dev/null || true
    REPEAT=""
    for a in "$@"; do case "$a" in --repeat) REPEAT=1;; esac; done
    run_once; exit $?
    ;;
  start)
    if pid_alive; then echo "already running (pid $(cat "$PIDF"))"; exit 0; fi
    shift 2>/dev/null || true
    REPEAT=""
    iv="$DEF"
    for a in "$@"; do                 # scan every arg, any order
      case "$a" in
        --repeat) REPEAT=1 ;;
        ''|*[!0-9]*) ;;                # not a number, not --repeat: ignore
        *) iv="$a" ;;
      esac
    done
    printf '%s\n' "$iv" > "$IVF"
    export REPEAT                       # the loop re-execs this script
    nohup bash "$0" _loop >> "$LOG" 2>&1 &
    sleep 1
    pid_alive && echo "posting portfolio sites every $(cat "$IVF") min (pid $(cat "$PIDF"))" \
                || { echo "failed to start — tail $LOG"; exit 1; }
    ;;
  _loop) loop ;;
  stop)
    if pid_alive; then kill "$(cat "$PIDF")"; sleep 1; echo "stopped"; else echo "not running"; fi
    ;;
  status)
    if pid_alive; then echo "running: pid $(cat "$PIDF") every $(cat "$IVF" 2>/dev/null || echo "$DEF") min"; else echo "not running"; fi
    echo "dir:    $DIR   ($(find "$DIR" -maxdepth 1 -type f \( -iname '*.jpg' -o -iname '*.png' -o -iname '*.webp' \) 2>/dev/null | wc -l) pics, for 'pic' mode)"
    echo "log:    $LOG"
    ;;
  log)  tail -n "${2:-40}" "$LOG" 2>/dev/null || echo "(no log yet)" ;;
  *) echo "usage: $0 start [minutes] [--repeat] | once | stop | status | log [n]"; exit 1 ;;
esac
