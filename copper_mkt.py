#!/usr/bin/env python3
# copper_mkt — the Copper Army's team marketing layer.
#
# One module, every bot. It gives each bot:
#   /crew    the team card — buttons to the channel, the portfolio, and the sibling bots
#   /invite  your personal referral link (works across the whole crew)
#   /team    how many people you recruited, and who they are
#   /ranks   the crew leaderboard
#   /share   a ready-made caption + link to paste anywhere
#   /sites   every site in yules's portfolio, one link each (52 builds)
#   /follow  one-tap follow button for the channel (counts toward the goal)
#   /goal    the crew's shared follower goal + scoreboard
#
# The crew relay: a new user's first /start on ANY crew bot sends one
# compact "the rest of the crew" card whose buttons are ?start=crew_<code>
# links to the sibling bots — so joining one bot puts them one tap from all
# of them. Channel follows are verified with getChatMember, counted toward
# one shared goal (default 1000, ~/.copper/mkt.json {"goal": N}), and a
# short milestone line goes to the channel at every 10% of the goal.
#
# The channel poster (`post`) walks the PORTFOLIO list one site at a time —
# one ad per tick, wrapping into a fresh tour after the last build.
# plus a /start deep-link catcher (?start=<code>) that credits whoever
# brought the new person in — no matter which team bot they landed on.
#
# Everything shares ONE sqlite db (~/.copper/growth.db), so the bots
# recruit as a team: an invite link born in Honey counts even when the
# friend shows up in Whisper.
#
# Stdlib only (sqlite3 + urllib). python-telegram-bot is imported lazily
# inside attach(), so CLI modes (selftest / polish / card / post) work
# with zero third-party packages.
#
# CLI:
#   python3 copper_mkt.py selftest          run the offline test suite
#   python3 copper_mkt.py card              print the team card
#   python3 copper_mkt.py polish            market every bot in the Telegram
#                                          directory (descriptions + commands)
#   python3 copper_mkt.py post              advertise the next portfolio site
#   python3 copper_mkt.py sites | next      print the portfolio / next ad
#   python3 copper_mkt.py stats             user + invite counts + goal progress
#
# In a bot (python-telegram-bot v20+, async):
#   import copper_mkt
#   copper_mkt.attach(app)          # before app.run_polling()
#
import argparse
import asyncio
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from html import escape as html_escape

# ---------------------------------------------------------------- config ----
# The channel: yules's build log @forcebuildyou is built in as the DEFAULT,
# so a fresh clone posts with no config at all. Override it here or in
# ~/.copper/mkt.json  {"channel": "@other-handle"}  (written by
# copper-mkt-setup.sh when you run it as:  CHANNEL=@other-handle bash ...).
# The doc-style placeholder ("@yourchannel" etc.) is ignored everywhere: it
# once shipped verbatim to a real mkt.json and every timed post then aimed
# at a channel that does not exist, so a placeholder in mkt.json now falls
# back to the built-in default.
DEFAULT_CHANNEL = "@forcebuildyou"
CHANNEL = DEFAULT_CHANNEL
PORTFOLIO_URL = "https://creativefactoryops-yules.github.io/force-folio-hub/"

# The shared team goal (followers). Overridable in ~/.copper/mkt.json as
# {"goal": 2500}; a junk value silently falls back to this default.
DEFAULT_GOAL = 1000
GOAL = DEFAULT_GOAL

# The relay card goes out a few seconds after a new user's first /start
# (off the event loop, never via JobQueue).
RELAY_DELAY = 3
CREW_PAYLOAD_PREFIX = "crew_"
MILESTONE_STEPS = 10       # a channel milestone every 10% of the goal

# Every site in the portfolio — (name, url, blurb). The channel poster
# walks this list one site per tick; /sites lists them all.
PORTFOLIO = [
    ('BlogForge', 'https://blog-buildyou.netlify.app',
     'Minimal blog engine — seed post: six AI models, one prompt, compared'),
    ('Content Forge v2', 'https://content-force.netlify.app',
     'Social content generator for indie builders — real save, searchable history, remix mode'),
    ('StitchDesk', 'https://stitch-desk-sage.vercel.app',
     'AI receptionist for upholstery shops'),
    ('AllerGerald', 'https://allergen-freebot.netlify.app',
     'Food allergy safety AI for restaurants'),
    ('Soul MD', 'https://soul-md.netlify.app',
     'Generates SOUL.md files'),
    ('Neural Codex Forge', 'https://neural-codex-forge.netlify.app',
     'AI code forge'),
    ('Yellow Brain', 'https://yellow-brain.netlify.app',
     'Phone launcher PWA'),
    ("Wick's Lantern", 'https://wicks-lantern.netlify.app',
     "Muse's lantern"),
    ('ExecYul', 'https://execyul.netlify.app',
     'ExecYul PWA'),
    ('StitchBot', 'https://stitch-bot.netlify.app',
     'StitchDesk bot'),
    ('Gritty Force', 'https://gritty-force.netlify.app',
     'Gritty force game'),
    ('Give Grow Grid', 'https://give-grow-grid.netlify.app',
     'Give grow grid'),
    ('Scotch n Stash', 'https://scotchnstash.netlify.app',
     'Scotch and stash'),
    ('Della Tarot', 'https://della-tarot.netlify.app',
     'Tarot reading app'),
    ('v1 Della', 'https://v1della.netlify.app',
     'Della v1'),
    ('Camo Lizard', 'https://camo-lizard.netlify.app',
     'Camo lizard'),
    ('Sprite Frank', 'https://sprite-frank.netlify.app',
     'Sprite frank'),
    ('Mochi and Pixel', 'https://mochiandpixel.netlify.app',
     'Mochi and pixel'),
    ('Thought AI D', 'https://thought-ai-d.netlify.app',
     'Thought AI'),
    ('Della Says', 'https://dellasays.netlify.app',
     'Della says'),
    ('Marketing-ish', 'https://marketing-ish.netlify.app',
     'Marketing tool'),
    ('Shine on Stardust', 'https://shineonstardust.netlify.app',
     'SHINE stardust'),
    ('Shine Cyber Doll', 'https://shine-cyber-doll.netlify.app',
     'Original SHINE doll'),
    ('Caption That', 'https://caption-that.netlify.app',
     'Caption generator'),
    ('AI Upholstery Receptionist', 'https://ai-stitchdesk-upholstery-receptionist.netlify.app',
     'Upholstery receptionist'),
    ('Factory Force Drab', 'https://factory-force-drab.vercel.app',
     'Factory force'),
    ('Eyes Mind', 'https://eyesmind.vercel.app',
     'Eyes mind'),
    ('EyeCode Exe', 'https://eyecode-exe.vercel.app',
     'EyeCode'),
    ('Force Forge', 'https://force-forge.vercel.app',
     'Force forge'),
    ('BuildYou Site', 'https://buildyou-site.vercel.app',
     '--force ./buildyou'),
    ('Upholstery Payments', 'https://upholstery-payments.vercel.app',
     'Upholstery payments'),
    ('AI Review Responder', 'https://ai-review-responder-three.vercel.app',
     'Review responder'),
    ('Art of Upholstery', 'https://art-of-upholstery.vercel.app',
     'Art of upholstery'),
    ('Deploy Exec', 'https://deployexec.vercel.app',
     'Deploy exec'),
    ('Focus Fairy Buddy', 'https://focus-fairy-buddy.vercel.app',
     'ADHD focus buddy'),
    ('Jungle Budgie', 'https://jungle-budgie.vercel.app',
     'Jungle budgie'),
    ('Nexus Audit', 'https://nexus-audit-inky.vercel.app',
     'Nexus audit'),
    ('VoxCraft', 'https://voxcraft-five.vercel.app',
     'VoxCraft'),
    ('ShipIt Web', 'https://shipit-web.vercel.app',
     'ShipIt'),
    ('SafeSpace Pro', 'https://safespace-pro.vercel.app',
     'Hidden camera detector'),
    ('Cat Mood', 'https://cat-mood.vercel.app',
     'Cat mood'),
    ('Business Card', 'https://business-card-cfs.vercel.app',
     'CFS business card'),
    ('VERITEX', 'https://veritex-pied.vercel.app',
     'Voice stress analysis'),
    ('Problem Solver', 'https://problem-solver-ten-blue.vercel.app',
     '--force ./buildyou problem solver'),
    ('OPERATE RAG Studio', 'https://operate-rag.vercel.app',
     'Scaffold enhancer'),
    ('OSINT Workstation', 'https://osint-workstation.vercel.app',
     'Digital footprint audit'),
    ('NOVA v2', 'https://nova-v2-phi.vercel.app',
     'AI website admin — needs server host'),
    ('AviCheck', 'https://avivet.netlify.app',
     'Pet bird health scan — real photo upload, guided 7-point checklist, verified avian vets'),
    ('Stitch Voice Chat', 'https://stitch-voice-chat.vercel.app',
     'Stitch Voice Chat with live Gemini brain, estimator and 14-day trial paywall'),
    ('Della Effect', 'https://della-effect.vercel.app',
     '6-week protocol — 6 canon sisters, add-a-doll, AI router'),
    ('ExecYul Body Double', 'https://creativefactoryops-yules.github.io/mochi.adhd/',
     'ADHD body-doubling focus companion — pomodoro timer, pixel-art room, cat Mochi'),
    ('Frequency ./buildyou', 'https://frequency-buildyou.netlify.app',
     'A whimsical beat lab — make whole tracks in your browser'),
]

# Bots that get a button on the team card. usernames verified alive
# 2026-12-04; moneybot and Versus have dead tokens — add them back after
# @BotFather reissues, and add Kleo / Shine once their @usernames are known.
CREW = [
    ("Exec", "Execyulesbot"),
    ("Dopey", "Callmedopey_bot"),
    ("Stheno", "Stheno_witchbot"),
    ("Honey", "Honey_dripbot"),
    ("BiaBlush", "Bia_blush_bot"),
    ("Whisper", "Whisper_dollbot"),
    # ("moneybot", "todo_after_botfather"),
    # ("Versus", "todo_after_botfather"),
]

# Where each bot's token lives on the phone (mirrors the copper-crew list).
# (label, directory under ~)
TOKEN_DIRS = [
    ("Exec", "assistant-bot"),
    ("Dopey", "dopey-bot"),
    ("moneybot", "moneybot"),
    ("Stheno", "witch-bot"),
    ("Honey", "honey"),
    ("BiaBlush", "blushbot"),
    ("Versus", "versus"),
    ("Whisper", "whisper-bot/whisper-bot"),
]

STATE_DIR = os.path.expanduser("~/.copper")
DB_PATH = os.environ.get("COPPER_GROWTH_DB", os.path.join(STATE_DIR, "growth.db"))
LOG_PATH = os.environ.get("COPPER_GROWTH_LOG", os.path.join(STATE_DIR, "growth.log"))
CONFIG_PATH = os.path.join(STATE_DIR, "mkt.json")

TOKEN_RE = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,40}")
CODE_PREFIX = "y"          # referral codes look like  yK7x2Q
MKT_COMMANDS = [           # (command, description) merged into every bot
    ("crew", "meet the whole crew — one card, every bot"),
    ("invite", "your invite link — friends land anywhere in the crew"),
    ("team", "who you recruited"),
    ("ranks", "crew leaderboard"),
    ("share", "a caption + link to paste anywhere"),
    ("sites", "every site yules built — one link each"),
    ("follow", "follow the channel — one tap, counts toward the crew goal"),
    ("goal", "the crew's shared follower goal + scoreboard"),
]

# ---------------------------------------------------------------- config io --
def _parse_goal(v):
    """a positive whole number or None (junk falls back to the default)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if v > 0 else None
    if isinstance(v, float):
        return int(v) if v.is_integer() and v > 0 else None
    if isinstance(v, str):
        s = v.strip()
        if s.isdigit() and int(s) > 0:
            return int(s)
    return None


def _load_overrides():
    """merge ~/.copper/mkt.json over the constants (channel + goal).

    An empty or placeholder channel in mkt.json is IGNORED so it falls back
    to DEFAULT_CHANNEL — the old "@YOUR-REAL-CHANNEL" paste must not unset
    the built-in channel. A junk goal silently falls back to DEFAULT_GOAL."""
    global CHANNEL, GOAL
    GOAL = DEFAULT_GOAL
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        if not isinstance(cfg, dict):
            return
        if isinstance(cfg.get("channel"), str):
            ch = cfg["channel"].strip()
            if ch and not channel_is_placeholder(ch):
                CHANNEL = ch
        g = _parse_goal(cfg.get("goal"))
        if g:
            GOAL = g
    except (OSError, ValueError):
        pass


_PLACEHOLDER_CHANNELS = {"yourchannel", "your-channel", "your_channel",
                         "your-real-channel"}


def _channel_name_of(c):
    """@x / t.me/x[/\u2026] / https://t.me/x[/\u2026] -> 'x' (case kept), else ''.

    Invite-link forms (t.me/joinchat/\u2026, t.me/+\u2026) have no username half:
    they return '' so callers can treat them as un-addressable by name.
    """
    n = (c or "").strip()
    low = n.lower()
    for p in ("https://", "http://"):
        if low.startswith(p):
            n = n[len(p):]
            low = n.lower()
            break
    if low.startswith("t.me/"):
        n = n[len("t.me/"):]
        low = n.lower()
        if low.startswith("+") or low.startswith("joinchat/"):
            return ""
    if not n:
        return ""
    return n.lstrip("@").split("/")[0]


def _is_invite_link(c):
    """t.me/joinchat/\u2026 or t.me/+\u2026 in any form — joins, never posts."""
    n = (c or "").strip().lower()
    for p in ("https://", "http://"):
        if n.startswith(p):
            n = n[len(p):]
            break
    return n.startswith(("t.me/joinchat/", "t.me/+", "joinchat/", "+"))


def channel_is_placeholder(c):
    """True for the doc-style placeholder the old examples taught verbatim.

    It reached a real phone: setup wrote CHANNEL=@yourchannel into mkt.json,
    and every poster tick then aimed at a channel that does not exist.
    Callers treat it exactly like unset.
    """
    return _channel_name_of(c).lower() in _PLACEHOLDER_CHANNELS


_load_overrides()          # after channel_is_placeholder — the loader calls it


def channel_url():
    """the link people open: https://t.me/name for username forms, a set
    link (invite links included) verbatim, '' when unset or placeholder."""
    c = (CHANNEL or "").strip()
    if not c or channel_is_placeholder(c):
        return ""
    if c.lower().startswith(("http://", "https://")):
        return c                      # a link is a link — buttons open it
    n = _channel_name_of(c)           # t.me/x, @x, bare x
    if not n or n.lstrip("-").isdigit():
        return ""                     # numeric ids have no public link
    return "https://t.me/" + n


def channel_chat_id():
    """the chat_id the Bot API wants for the channel: @username, a numeric
    id, or '' when nothing is addressable (unset / placeholder / invite-only
    link / foreign URL).

    A bare username is NOT a valid chat_id — Telegram answers "chat not
    found" — so @name goes out with its @ restored. Private channels are
    addressable only by their numeric -100\u2026 id (paste it as CHANNEL);
    invite links can be joined, never posted to.
    """
    c = (CHANNEL or "").strip()
    if not c or channel_is_placeholder(c) or _is_invite_link(c):
        return ""
    low = c.lower()
    if low.startswith(("http://", "https://")):
        rest = c.split("://", 1)[1]
        if not rest.lower().startswith("t.me/"):
            return ""                 # foreign URL: no Telegram chat behind it
        n = rest[len("t.me/"):].lstrip("@").split("/")[0]
    else:
        n = _channel_name_of(c)
    if not n:
        return ""
    if n.lstrip("-").isdigit():
        return n                      # numeric id (private channel/group)
    return "@" + n

# ------------------------------------------------------------------ logging --
def log(msg):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass

# ------------------------------------------------------------------- codes ---
# ref code = "y" + base36(chat_id XOR 0x5A17). short, reversible, no PII
# beyond an opaque string; decode re-encodes to validate.
_MASK = 0x5A17


def _b36(n):
    alpha = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if n == 0:
        return "0"
    out = ""
    while n:
        out = alpha[n % 36] + out
        n //= 36
    return out


def _unb36(s):
    return int(s, 36)


def ref_encode(chat_id):
    return CODE_PREFIX + _b36((int(chat_id) ^ _MASK) & 0xFFFFFFFFFF)


def ref_decode(code):
    """-> chat_id or None."""
    try:
        if not code or not code.startswith(CODE_PREFIX) or len(code) > 12:
            return None
        n = _unb36(code[1:].upper())
        cid = (n ^ _MASK) & 0xFFFFFFFFFF
        if ref_encode(cid).upper() != code.upper():
            return None
        return cid
    except ValueError:
        return None

# ----------------------------------------------------------------- database --
_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  chat_id     INTEGER PRIMARY KEY,
  name        TEXT DEFAULT '',
  code        TEXT UNIQUE,
  first_bot   TEXT DEFAULT '',
  started     TEXT DEFAULT '',
  recruited_by INTEGER,
  ts          INTEGER,
  followed    INTEGER DEFAULT 0,
  followed_ts INTEGER DEFAULT 0,
  relay_sent  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS invites (
  recruiter INTEGER, new_user INTEGER, bot TEXT, ts INTEGER,
  PRIMARY KEY (recruiter, new_user)
);
CREATE TABLE IF NOT EXISTS ads (
  idx INTEGER PRIMARY KEY, ts INTEGER
);
CREATE TABLE IF NOT EXISTS crew_members (
  chat_id INTEGER PRIMARY KEY, via TEXT DEFAULT '', by INTEGER, ts INTEGER
);
CREATE TABLE IF NOT EXISTS milestones (
  key TEXT PRIMARY KEY, goal INTEGER, n INTEGER, ts INTEGER
);
"""


def _ensure_columns(con):
    """add the relay/follow columns to a db created by an older version."""
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        for col, ddl in (("followed", "INTEGER DEFAULT 0"),
                         ("followed_ts", "INTEGER DEFAULT 0"),
                         ("relay_sent", "INTEGER DEFAULT 0")):
            if col not in cols:
                try:
                    con.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
                except sqlite3.OperationalError:
                    pass
        con.commit()
    except sqlite3.Error:
        pass


def db(path=None):
    p = path or DB_PATH
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    con = sqlite3.connect(p, timeout=20)
    con.execute("PRAGMA busy_timeout=20000")
    con.executescript(_SCHEMA)
    _ensure_columns(con)
    return con


def ensure_user(con, chat_id, name="", bot=""):
    """-> code, creating the row on first sight. marks the bot as started."""
    cur = con.execute("SELECT code, name, started FROM users WHERE chat_id=?", (int(chat_id),))
    row = cur.fetchone()
    if row:
        code, old_name, started = row[0], row[1] or "", row[2] or ""
        bots = [b for b in started.split(",") if b]
        changed = False
        if bot and bot not in bots:
            bots.append(bot)
            changed = True
        new_name = (name or "").strip()[:64]
        if new_name and new_name != old_name:
            old_name = new_name
            changed = True
        if changed:
            con.execute(
                "UPDATE users SET name=?, started=? WHERE chat_id=?",
                (old_name, ",".join(bots), int(chat_id)),
            )
            con.commit()
        return code
    code = ref_encode(chat_id)
    # a freak collision: retry with a salted id until unique
    for salt in range(1, 8):
        try:
            con.execute(
                "INSERT INTO users(chat_id,name,code,first_bot,started,ts)"
                " VALUES(?,?,?,?,?,?)",
                (int(chat_id), (name or "")[:64], code, bot, bot, int(time.time())),
            )
            con.commit()
            return code
        except sqlite3.IntegrityError:
            if _code_owner(con, code) == int(chat_id):
                return code          # already ours — fine
            code = ref_encode((int(chat_id) + salt * 7919) & 0xFFFFFFFFFF)
    return code


def _code_owner(con, code):
    row = con.execute("SELECT chat_id FROM users WHERE code=?", (code,)).fetchone()
    return row[0] if row else None


def user_code(con, chat_id):
    return ensure_user(con, chat_id, bot="")


def record_invite(con, new_chat_id, new_name, code, bot=""):
    """Credit the recruiter behind `code` for bringing new_chat_id in.

    -> (recruiter_id, recruiter_name, counted?)  counted=False on
    self-invite, unknown code or duplicate. The new user row is created
    either way, so /team and /ranks stay honest.
    """
    new_id = int(new_chat_id)
    was_new = con.execute(
        "SELECT 1 FROM users WHERE chat_id=?", (new_id,)
    ).fetchone() is None
    ensure_user(con, new_id, new_name, bot)
    recruiter = _code_owner(con, code) if code else None
    if not was_new or recruiter is None or recruiter == new_id:
        return (recruiter, "", False)
    rname = con.execute(
        "SELECT name FROM users WHERE chat_id=?", (recruiter,)
    ).fetchone()
    rname = (rname[0] if rname else "") or "a friend"
    try:
        con.execute(
            "INSERT INTO invites(recruiter,new_user,bot,ts) VALUES(?,?,?,?)",
            (recruiter, new_id, bot, int(time.time())),
        )
        con.execute(
            "UPDATE users SET recruited_by=? WHERE chat_id=?", (recruiter, new_id)
        )
        con.commit()
    except sqlite3.IntegrityError:
        return (recruiter, rname, False)     # already counted
    return (recruiter, rname, True)


def team_stats(con, chat_id):
    """-> (count, [(name, bot)]) for one recruiter."""
    rows = con.execute(
        "SELECT u.name, u.first_bot FROM invites i JOIN users u"
        " ON u.chat_id = i.new_user WHERE i.recruiter=? ORDER BY i.ts",
        (int(chat_id),),
    ).fetchall()
    return len(rows), [(r[0] or "someone", r[1] or "?") for r in rows]


def leaderboard(con, n=10):
    """-> [(chat_id, name, recruits)]"""
    return con.execute(
        "SELECT u.chat_id, u.name, COUNT(i.new_user) c FROM users u"
        " JOIN invites i ON i.recruiter = u.chat_id"
        " GROUP BY u.chat_id ORDER BY c DESC, u.ts LIMIT ?",
        (n,),
    ).fetchall()

# ------------------------------------------------------- crew / goal / follow --
def mark_crew_member(con, chat_id, via="", by=None):
    """a user who arrived through a crew_ link (or any crew bot). Idempotent."""
    try:
        con.execute(
            "INSERT OR IGNORE INTO crew_members(chat_id, via, by, ts)"
            " VALUES(?,?,?,?)",
            (int(chat_id), via or "", by if by is not None else int(chat_id),
             int(time.time())),
        )
        con.commit()
        return True
    except sqlite3.Error:
        return False


def is_crew_member(con, chat_id):
    return con.execute(
        "SELECT 1 FROM crew_members WHERE chat_id=?", (int(chat_id),)
    ).fetchone() is not None


def mark_followed(con, chat_id, followed=True):
    """store followed=1/0. -> True if this call was the one that flipped
    it 0 -> 1 (so the caller can count/ping milestones once)."""
    cid = int(chat_id)
    was = con.execute(
        "SELECT followed FROM users WHERE chat_id=?", (cid,)
    ).fetchone()
    was = int(was[0] or 0) if was else 0
    val = 1 if followed else 0
    if was == val:
        return False
    con.execute(
        "UPDATE users SET followed=?, followed_ts=? WHERE chat_id=?",
        (val, int(time.time()) if val else 0, cid),
    )
    con.commit()
    return val == 1


def goal_of(con=None):
    """the shared team goal (GOAL global, from mkt.json or the default)."""
    return GOAL if GOAL and GOAL > 0 else DEFAULT_GOAL


def goal_counts(con):
    """-> (progress, followed, crew_members, per_bot, top_recruiters).

    progress = confirmed channel followers (followed=1 via getChatMember)
    where available, otherwise crew members = distinct users seen across
    >= 2 crew bots (measurable from the db alone)."""
    followed = con.execute(
        "SELECT COUNT(*) FROM users WHERE followed=1"
    ).fetchone()[0]
    rows = con.execute(
        "SELECT chat_id, started FROM users"
    ).fetchall()
    per_bot = {}
    multi = 0
    for _cid, started in rows:
        bots = [b for b in (started or "").split(",") if b]
        if len(set(bots)) >= 2:
            multi += 1
        for b in set(bots):
            per_bot[b] = per_bot.get(b, 0) + 1
    progress = followed if followed > 0 else multi
    return progress, followed, multi, per_bot, leaderboard(con, 5)


def goal_line(con=None):
    """one compact line for /crew + stats: crew goal: 412/1000 followers — 41%"""
    if con is None:
        con = db()
    g = goal_of(con)
    progress, followed, _multi, _per, _top = goal_counts(con)
    pct = min(100, int(progress * 100 / g)) if g else 0
    return ("crew goal: %d/%d followers — %d%%" % (progress, g, pct))


def goal_card(con, current_bot=""):
    """the /goal message: goal line + per-bot contribution + top recruiters."""
    g = goal_of(con)
    progress, followed, _multi, per_bot, top = goal_counts(con)
    pct = min(100, int(progress * 100 / g)) if g else 0
    lines = ["<b>%s</b>" % ("crew goal: %d/%d followers — %d%%"
                            % (progress, g, pct))]
    lines.append("")
    lines.append("<b>per bot</b>")
    seen = set()
    for label, uname in CREW:
        if not uname:
            continue
        n = per_bot.get(uname, 0)
        lines.append("• @%s — <b>%d</b>%s" % (uname, n,
                                               " (this one)" if uname == current_bot else ""))
        seen.add(uname)
    if per_bot:
        for b, n in sorted(per_bot.items(), key=lambda kv: -kv[1]):
            if b and b not in seen:
                lines.append("• @%s — <b>%d</b>" % (b, n))
    lines.append("")
    if top:
        lines.append("<b>top recruiters</b>")
        for i, (_cid, nm, c) in enumerate(top):
            lines.append("%d. %s — <b>%d</b>" % (i + 1, html_escape(nm or "someone"), c))
    else:
        lines.append("top recruiters: nobody yet — /invite gives your link.")
    lines.append("")
    if followed:
        lines.append("counted: %d confirmed channel follower(s)" % followed)
    else:
        lines.append("counted: crew members — users seen in 2+ crew bots"
                     " (channel follows confirm with /follow).")
    lines.append("/follow — follow the channel, one tap.")
    return "\n".join(lines)


def relay_message():
    """the compact 'rest of the crew' card text (HTML)."""
    return ("<b>the rest of the copper crew</b> — one tap to meet each bot.\n"
            "the same portfolio and channel live in every one of them.")


def relay_buttons(current_bot, code):
    """inline keyboard rows for the relay card: one URL button per sibling
    bot, each https://t.me/<sibling>?start=crew_<code>, plus a follow button
    for the channel. skips the current bot and any empty username."""
    rows = []
    sibs = [(label, u) for label, u in CREW
            if u and u != current_bot and u.strip()]
    for label, uname in sibs:
        rows.append([{"text": "%s · @%s" % (label, uname),
                      "url": "https://t.me/%s?start=%s%s"
                      % (uname, CREW_PAYLOAD_PREFIX, code)}])
    url = channel_url()
    if url:
        rows.append([{"text": "follow the channel", "url": url}])
    return rows


def relay_keyboard_json(current_bot, code):
    return json.dumps({"inline_keyboard": relay_buttons(current_bot, code)})


def follow_url():
    """the channel link for /follow, or the portfolio link when the
    channel is unset / placeholder."""
    return channel_url() or PORTFOLIO_URL


def follow_message():
    """the /follow text + the URL it points at (HTML)."""
    url = channel_url()
    if url:
        return ("follow the channel — one tap: %s\n"
                "once you are in, /follow again confirms it toward the crew"
                " goal." % html_escape(url, quote=False), url)
    return ("the channel is not set yet — here is the portfolio instead: %s"
            "\nnew builds land on the channel as soon as it is set."
            % html_escape(PORTFOLIO_URL, quote=False), PORTFOLIO_URL)


def check_follow(con, chat_id, token, channel=None):
    """verify channel membership with getChatMember. counts ONLY when the
    API reports member/administrator/creator; any failure degrades silently
    (never an error shown to the user). -> 'counted' | 'already' | 'no'."""
    try:
        chat = channel or channel_chat_id()
        if not token or not chat:
            return "no"
        ok, res = tg(token, "getChatMember", chat_id=chat,
                     user_id=int(chat_id))
        if not ok or not isinstance(res, dict):
            return "no"
        status = (res.get("status") or "").lower()
        if status not in ("member", "administrator", "creator"):
            return "no"
        newly = mark_followed(con, chat_id, True)
        return "counted" if newly else "already"
    except Exception as e:                                   # noqa: BLE001
        log("check_follow: %s" % e)
        return "no"


def milestone_thresholds(goal):
    """every 10% of the goal: [(n, threshold)] for n = 1..10."""
    return [(n, int(goal) * n // MILESTONE_STEPS)
            for n in range(1, MILESTONE_STEPS + 1)]


def milestone_key(goal, n):
    return "%d:%d" % (int(goal), int(n))


def pending_milestones(con, progress=None):
    """[(key, n, threshold)] reached but not yet posted."""
    g = goal_of(con)
    if progress is None:
        progress = goal_counts(con)[0]
    done = {r[0] for r in con.execute("SELECT key FROM milestones")}
    out = []
    for n, thr in milestone_thresholds(g):
        if thr <= 0 or int(progress) < thr:
            continue
        key = milestone_key(g, n)
        if key not in done:
            out.append((key, n, thr))
    return out


def milestone_text(goal, n, progress=None):
    pct = int(n * 100 / MILESTONE_STEPS)
    tail = (" — %d/%d followers" % (int(progress), int(goal))
            if progress is not None else "")
    return ("crew goal: %d%% there%s. every tap on /follow counts."
            % (pct, tail))


def check_milestones(con, token, progress=None):
    """post one short line to the channel per newly reached 10% milestone.
    stores each in the db so it never fires twice. -> [n, ...] posted."""
    posted = []
    try:
        if not token or not channel_chat_id():
            return posted
        g = goal_of(con)
        if progress is None:
            progress = goal_counts(con)[0]
        for key, n, _thr in pending_milestones(con, progress):
            ok, _ = tg(token, "sendMessage", chat_id=channel_chat_id(),
                       text=milestone_text(g, n, progress), parse_mode="HTML")
            if not ok:
                break
            con.execute(
                "INSERT OR IGNORE INTO milestones(key, goal, n, ts)"
                " VALUES(?,?,?,?)",
                (key, g, n, int(time.time())),
            )
            con.commit()
            posted.append(n)
    except Exception as e:                                   # noqa: BLE001
        log("milestones: %s" % e)
    return posted


def relay_already_sent(con, chat_id):
    try:
        row = con.execute(
            "SELECT relay_sent FROM users WHERE chat_id=?", (int(chat_id),)
        ).fetchone()
        return bool(row and row[0])
    except sqlite3.Error:
        return False


def claim_relay(con, chat_id):
    """atomically mark the one-time relay as sent. -> True only for the
    caller that flipped it (so two /start handlers cannot both send)."""
    try:
        cur = con.execute(
            "UPDATE users SET relay_sent=1 WHERE chat_id=? AND"
            " COALESCE(relay_sent,0)=0", (int(chat_id),)
        )
        con.commit()
        return cur.rowcount == 1
    except sqlite3.Error:
        return False


# -------------------------------------------------------------------- text ---
def crew_line():
    alive = ", ".join("@" + u for _, u in CREW)
    return alive


def _h33(s):
    """tiny stable hash (djb2) — picks the featured build deterministically."""
    h = 5381
    for ch in s.lower():
        h = ((h * 33) + ord(ch)) & 0xFFFFFFFF
    return h


def site_of_day(bot="", day=None):
    """the featured portfolio build for this bot today: rotates every day,
    and each bot shows a different one the same day."""
    if day is None:
        day = time.strftime("%Y-%m-%d", time.gmtime())
    return PORTFOLIO[_h33("%s|%s" % (day, (bot or "").lower())) % len(PORTFOLIO)]


def site_line(site):
    """one HTML line for /sites."""
    name, url, desc = site
    line = "\u2022 <b>%s</b> \u2014 %s" % (html_escape(name), html_escape(url))
    if desc:
        line += " \u2014 <i>%s</i>" % html_escape(desc)
    return line


def sites_messages(current_bot=""):
    """the whole portfolio as Telegram-sized HTML messages (<= 4096 each)."""
    header = ("<b>every site yules built</b> \u2014 %d builds, one link each:\n\n"
              % len(PORTFOLIO))
    feat = site_of_day(current_bot)
    footer = ("\n\nhub: %s\nfeatured today: <b>%s</b> \u2014 %s\n"
              "/crew meets the bots that show you these."
              % (PORTFOLIO_URL, html_escape(feat[0]), html_escape(feat[1])))
    chunks = []
    cur = header
    for site in PORTFOLIO:
        line = site_line(site) + "\n"
        if len(cur) + len(line) > 3900 and cur:
            chunks.append(cur.rstrip("\n"))
            cur = ""
        cur += line
    cur += footer
    chunks.append(cur)
    return chunks


def site_ad_text(site, uname=""):
    """the channel ad for one portfolio build (HTML)."""
    name, url, desc = site
    lines = ["<b>%s</b>" % html_escape(name)]
    if desc:
        lines.append(html_escape(desc))
    lines.append("")
    lines.append(url)
    lines.append("")
    lines.append("%d builds in the portfolio: %s"
                 % (len(PORTFOLIO), PORTFOLIO_URL))
    if channel_url():
        lines.append("new ones on the channel: %s" % channel_url())
    if uname:
        lines.append("via @%s \u2014 /sites in any crew bot lists them all."
                     % uname)
    return "\n".join(lines)


def team_card(current_bot=""):
    """markdown text for /crew — the whole team on one card."""
    here = [u for _, u in CREW if u and u != current_bot]
    me = [u for _, u in CREW if u == current_bot]
    lines = ["<b>the copper crew</b> — one team, every bot:"]
    lines.append("")
    for label, uname in CREW:
        tag = " (this one)" if uname == current_bot else ""
        if uname:
            lines.append("• <b>%s</b> — @%s%s" % (label, uname, tag))
    lines.append("")
    lines.append("yules's portfolio — %d builds, one link each: %s"
                 % (len(PORTFOLIO), PORTFOLIO_URL))
    feat = site_of_day(current_bot)
    lines.append("today's build: <b>%s</b> — %s"
                 % (html_escape(feat[0]), html_escape(feat[1])))
    lines.append("/sites — the whole list in chat, one link each")
    try:
        lines.append("<b>%s</b>" % html_escape(goal_line(None), quote=False))
    except Exception:                                         # noqa: BLE001
        pass
    if channel_url():
        lines.append("daily build on the channel — %s" % channel_url())
    lines.append("")
    lines.append("<b>recruit as a team:</b> /invite gives your link — a friend"
                 " who lands on <i>any</i> bot through it still counts for you.")
    return "\n".join(lines)


def crew_buttons(current_bot=""):
    """inline keyboard rows for /crew (python-telegram-bot objects)."""
    try:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # noqa
    except Exception:
        return None
    rows = []
    if channel_url():
        rows.append([InlineKeyboardButton("join the channel", url=channel_url())])
    rows.append([InlineKeyboardButton("all %d builds" % len(PORTFOLIO),
                                      url=PORTFOLIO_URL)])
    others = [u for _, u in CREW if u and u != current_bot]
    pairs = [others[i:i + 2] for i in range(0, len(others), 2)]
    for pair in pairs:
        rows.append([InlineKeyboardButton("@" + u, url="https://t.me/" + u)
                     for u in pair])
    return InlineKeyboardMarkup(rows)


def invite_link(con, chat_id, bot_username):
    code = user_code(con, chat_id)
    return "https://t.me/%s?start=%s" % (bot_username, code)


def share_caption(con, chat_id, bot_username=""):
    code = user_code(con, chat_id)
    c = ["yules's portfolio — %d builds, one link each: %s"
         % (len(PORTFOLIO), PORTFOLIO_URL)]
    if channel_url():
        c.append("daily build on the channel: %s" % channel_url())
    if bot_username:
        c.append("more in @%s: https://t.me/%s?start=%s"
                 % (bot_username, bot_username, code))
    return "\n".join(c)


# ---------------------------------------------------------------- rotation ---
def next_site(con, repeat=False):
    """-> (idx, site, wrapped): the next portfolio build to advertise.
    Walks the list in order; once every build was posted it starts a new
    tour at the first one (wrapped=True). repeat=True clears the tour."""
    if repeat:
        con.execute("DELETE FROM ads")
        con.commit()
    seen = {r[0] for r in con.execute("SELECT idx FROM ads")}
    for i in range(len(PORTFOLIO)):
        if i not in seen:
            return i, PORTFOLIO[i], False
    return 0, PORTFOLIO[0], True


def mark_site(con, idx, wrapped=False):
    """record a posted ad; a wrapped tour starts the seen-list over."""
    if wrapped:
        con.execute("DELETE FROM ads")
    con.execute("INSERT OR REPLACE INTO ads(idx, ts) VALUES(?,?)",
                (int(idx), int(time.time())))
    con.commit()

# ------------------------------------------------------------ telegram api ---
def tg(token, method, **params):
    """one raw Bot-API call. -> (ok, result_or_error)."""
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    data = json.dumps(params).encode()
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode())
            return body.get("ok", False), body.get("result", body)
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
            desc = (err.get("description") or "")[:200]
        except Exception:
            desc = "HTTP %d" % e.code
        return False, desc
    except Exception as e:                                   # noqa: BLE001
        return False, "%s: %s" % (type(e).__name__, e)


def find_token(rel_dir):
    """read a bot token out of .env / token.txt in a bot dir (never echo)."""
    d = os.path.normpath(os.path.join(os.path.expanduser("~"), rel_dir))
    for fn in (".env", "token.txt"):
        p = os.path.join(d, fn)
        if os.path.isfile(p):
            try:
                with open(p, "rb") as fh:
                    # binary read + lenient decode: token files can carry a
                    # BOM, junk bytes or be utf-16 — the ASCII token survives
                    # errors="ignore" plus NUL stripping. (A str pattern
                    # searched over raw bytes raises TypeError — that is
                    # exactly what killed `polish` on the phone.)
                    data = fh.read().decode("utf-8", "ignore").replace("\x00", "")
                m = TOKEN_RE.search(data)
                if m:
                    return m.group()
            except OSError:
                pass
    return None

# ------------------------------------------------------------- bot attach ----
def attach(app):
    """wire the marketing handlers onto a python-telegram-bot v20 app.

    Adds /crew /invite /team /ranks /share /sites /follow /goal (group 0)
    and a /start deep-link catcher (group -1, so it runs BEFORE the bot's own
    /start handler without replacing it; it also handles the silent crew_
    relay payload and sends the one-time relay card off-loop). Returns True
    on success. Never raises: a marketing layer must not kill a bot.
    """
    try:
        from telegram.ext import CommandHandler  # noqa
    except Exception as e:                                   # noqa: BLE001
        log("attach: python-telegram-bot not importable (%s)" % e)
        return False
    if app is None:
        log("attach: no app object")
        return False

    # identity is resolved at UPDATE time (context.bot is initialized by
    # then). touching app.bot HERE raises RuntimeError on a real
    # python-telegram-bot app — username/token only exist after
    # initialize(), which run_polling() has not called yet at hook time.
    # a marketing layer must never kill a bot, so we never read it early.

    def _db():
        return db()

    def _uname(context):
        try:
            return getattr(getattr(context, "bot", None), "username", "") or ""
        except Exception:                                     # noqa: BLE001
            return ""

    def _token(context):
        try:
            return getattr(getattr(context, "bot", None), "token", "") or ""
        except Exception:                                     # noqa: BLE001
            return ""

    def _name(update):
        try:
            u = getattr(getattr(update, "message", None), "from_user", None)
            return (getattr(u, "first_name", "") or "") if u else ""
        except Exception:                                     # noqa: BLE001
            return ""

    def esc(s):
        return html_escape(s or "", quote=False)

    async def on_start_ref(update, context):
        try:
            if not update or not update.message:
                return
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            args = list(context.args or [])
            code = args[0] if args else ""
            me = _uname(context)
            con = _db()
            name = _name(update)
            # ---- crew relay payload: crew_<code> — silent (the sibling
            # bot's own greeting covers it), marks the user as a crew member,
            # creates no referral and no "welcome back" reply.
            if code.startswith(CREW_PAYLOAD_PREFIX):
                raw = code[len(CREW_PAYLOAD_PREFIX):]
                owner = ref_decode(raw)
                if owner is None:
                    return               # junk crew_ payload: stay silent
                ensure_user(con, chat.id, name, me)
                mark_crew_member(con, chat.id, via=me, by=owner)
                return
            cid = ref_decode(code)
            if cid is None:
                # a plain /start on a crew bot: record the sight (the relay
                # card needs a user row + the once-only flag) and stay
                # silent — the bot's own handler owns the reply.
                ensure_user(con, chat.id, name, me)
                _maybe_relay(con, chat.id, me, _token(context))
                return
            rid, rname, counted = record_invite(con, chat.id, name, code, me)
            if counted and rid:
                await context.bot.send_message(
                    chat.id,
                    "you joined the crew through <b>%s</b>'s link.\n"
                    "/crew meets the whole team." % esc(rname),
                    parse_mode="HTML",
                )
                _thank_later(rid, name, me, _token(context))
            else:
                await context.bot.send_message(
                    chat.id, "welcome back — /crew meets the whole team.",
                    parse_mode="HTML",
                )
            if not relay_already_sent(con, chat.id):
                _maybe_relay(con, chat.id, me, _token(context))
        except Exception as e:                               # noqa: BLE001
            log("on_start_ref: %s" % e)

    def _maybe_relay(con, chat_id, current_bot, token):
        """send the one-time 'rest of the crew' card a few seconds after a
        new user's first /start — off the event loop, no JobQueue."""
        try:
            if not token:
                return
            if relay_already_sent(con, chat_id):
                return
            if not claim_relay(con, chat_id):
                return
            code = user_code(con, chat_id)
            text = relay_message()
            markup = relay_keyboard_json(current_bot, code)
            asyncio.get_running_loop().run_in_executor(
                None, _relay_send, chat_id, text, markup, token
            )
        except Exception as e:                               # noqa: BLE001
            log("relay dispatch: %s" % e)

    def _relay_send(chat_id, text, markup, token):
        """worker thread: sleep RELAY_DELAY, then the raw Bot-API send."""
        try:
            if RELAY_DELAY > 0:
                time.sleep(RELAY_DELAY)
            ok, err = tg(token, "sendMessage", chat_id=int(chat_id),
                         text=text, parse_mode="HTML",
                         reply_markup=markup)
            if not ok:
                log("relay send: %s" % err)
        except Exception as e:                               # noqa: BLE001
            log("relay send: %s" % e)

    def _follow_later(chat_id, token):
        """verify membership off the event loop after /follow."""
        try:
            if not token:
                return
            asyncio.get_running_loop().run_in_executor(
                None, _confirm_follow, chat_id, token
            )
        except Exception as e:                               # noqa: BLE001
            log("follow dispatch: %s" % e)

    def _confirm_follow(chat_id, token):
        try:
            con = _db()
            res = check_follow(con, chat_id, token)
            if res == "counted":
                check_milestones(con, token)
        except Exception as e:                               # noqa: BLE001
            log("follow check: %s" % e)

    def _thank_later(rid, new_name, via_bot, via_token):
        """dispatch the thank-you off the event loop — urllib blocks."""
        try:
            asyncio.get_running_loop().run_in_executor(
                None, _thank_recruiter, rid, new_name, via_bot, via_token
            )
        except Exception as e:                               # noqa: BLE001
            log("thank dispatch: %s" % e)

    def _thank_recruiter(rid, new_name, via_bot, via_token):
        """tell the recruiter — via their own bot if possible (team play).
        runs in a worker thread, so blocking urllib never freezes the bot."""
        try:
            if not via_token:
                return
            text = ("<b>%s</b> just joined the crew through your link."
                    " /team shows your recruits." % esc(new_name or "someone"))
            con = _db()
            started = con.execute(
                "SELECT started FROM users WHERE chat_id=?", (rid,)
            ).fetchone()
            started = (started[0] if started else "") or ""
            bots = [b for b in started.split(",") if b]
            # first try: a bot the recruiter already started (incl. this one)
            for label, rel in TOKEN_DIRS:
                tok = find_token(rel)
                if not tok:
                    continue
                ok, res = tg(tok, "getMe")
                if not ok:
                    continue
                uname = (res or {}).get("username", "")
                if uname and uname in bots:
                    ok2, _ = tg(tok, "sendMessage", chat_id=rid,
                                text=text, parse_mode="HTML")
                    if ok2:
                        return
            # fallback: the bot where the invite happened
            if via_bot and via_bot in bots:
                tg(via_token, "sendMessage", chat_id=rid,
                   text=text, parse_mode="HTML")
        except Exception as e:                               # noqa: BLE001
            log("thank: %s" % e)

    async def on_crew(update, context):
        try:
            me = _uname(context)
            kb = crew_buttons(me)
            if kb is not None:
                await update.message.reply_html(team_card(me), reply_markup=kb)
            else:
                await update.message.reply_html(team_card(me))
        except Exception as e:                               # noqa: BLE001
            log("crew: %s" % e)

    async def on_invite(update, context):
        try:
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            me = _uname(context)
            con = _db()
            ensure_user(con, chat.id, _name(update), me)   # remember the name
            link = invite_link(con, chat.id, me)
            await update.message.reply_html(
                "your crew link:\n<b>%s</b>\n\nfriends who land on <i>any</i>"
                " bot in the crew through it still count for you."
                " /team shows your recruits." % link
            )
        except Exception as e:                               # noqa: BLE001
            log("invite: %s" % e)

    async def on_team(update, context):
        try:
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            con = _db()
            ensure_user(con, chat.id, _name(update), _uname(context))
            n, people = team_stats(con, chat.id)
            if not n:
                await update.message.reply_html(
                    "no recruits yet — /invite gives your link. share it"
                    " anywhere; any crew bot it lands on counts."
                )
                return
            who = "\n".join("• %s (via %s)" % (esc(nm), esc(bt))
                            for nm, bt in people[:20])
            await update.message.reply_html(
                "<b>%d recruit%s</b>\n%s" % (n, "" if n == 1 else "s", who)
            )
        except Exception as e:                               # noqa: BLE001
            log("team: %s" % e)

    async def on_ranks(update, context):
        try:
            con = _db()
            top = leaderboard(con, 5)
            if not top:
                await update.message.reply_html("no recruits counted yet.")
                return
            rows = "\n".join(
                "%d. %s — <b>%d</b>" % (i + 1, esc(nm or "someone"), c)
                for i, (_cid, nm, c) in enumerate(top)
            )
            await update.message.reply_html("<b>crew leaderboard</b>\n" + rows)
        except Exception as e:                               # noqa: BLE001
            log("ranks: %s" % e)

    async def on_share(update, context):
        try:
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            con = _db()
            me = _uname(context)
            ensure_user(con, chat.id, _name(update), me)
            await update.message.reply_html(
                "paste this anywhere:\n\n%s" % share_caption(con, chat.id, me)
            )
        except Exception as e:                               # noqa: BLE001
            log("share: %s" % e)

    async def on_sites(update, context):
        try:
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            me = _uname(context)
            for chunk in sites_messages(me):
                await update.message.reply_html(chunk)
        except Exception as e:                               # noqa: BLE001
            log("sites: %s" % e)

    async def on_follow(update, context):
        try:
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            con = _db()
            me = _uname(context)
            ensure_user(con, chat.id, _name(update), me)
            text, url = follow_message()
            btn = "follow the channel" if channel_url() else "open the portfolio"
            kb = _follow_kb(btn, url)
            sent = False
            if kb is not None:
                try:
                    await update.message.reply_html(text, reply_markup=kb)
                    sent = True
                except TypeError:
                    sent = False
            if not sent:
                # PTB objects unavailable (or a bare stub): raw Bot-API send
                # with the inline_keyboard JSON markup, same as the relay.
                token = _token(context)
                markup = json.dumps({"inline_keyboard": [
                    [{"text": btn, "url": url}]]})
                ok = False
                if token:
                    ok, _ = tg(token, "sendMessage", chat_id=chat.id,
                               text=text, parse_mode="HTML",
                               reply_markup=markup)
                if not ok:
                    await update.message.reply_html(text)
            _follow_later(chat.id, _token(context))
        except Exception as e:                               # noqa: BLE001
            log("follow: %s" % e)

    def _follow_kb(btn, url):
        try:
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup  # noqa
            return InlineKeyboardMarkup([[InlineKeyboardButton(btn, url=url)]])
        except Exception:                                     # noqa: BLE001
            return None

    async def on_goal(update, context):
        try:
            chat = update.effective_chat
            if not chat or chat.type != "private":
                return
            con = _db()
            ensure_user(con, chat.id, _name(update), _uname(context))
            await update.message.reply_html(goal_card(con, _uname(context)))
        except Exception as e:                               # noqa: BLE001
            log("goal: %s" % e)

    try:
        app.add_handler(CommandHandler("start", on_start_ref), group=-1)
        for name, cb in (
            ("crew", on_crew), ("invite", on_invite), ("team", on_team),
            ("ranks", on_ranks), ("share", on_share),
            ("sites", on_sites), ("follow", on_follow), ("goal", on_goal),
        ):
            app.add_handler(CommandHandler(name, cb))
        log("attach: ok — handlers registered (identity resolves per update)")
        return True
    except Exception as e:                                   # noqa: BLE001
        log("attach: failed to add handlers (%s)" % e)
        return False

# ------------------------------------------------------------------- CLI ----
def cmd_selftest():
    """offline test suite. exit 0 iff every check passes."""
    import contextlib
    import io
    import tempfile
    global DB_PATH, CHANNEL, CONFIG_PATH, GOAL, RELAY_DELAY
    failures = []

    def check(name, cond, detail=""):
        print("  %-42s %s%s" % (name, "PASS" if cond else "FAIL",
                                ("  " + detail) if (detail and not cond) else ""))
        if not cond:
            failures.append(name)

    tmp = tempfile.mkdtemp(prefix="mkt-")
    p = os.path.join(tmp, "t.db")
    DB_PATH = p          # the handler drive below uses the same db

    print("codes:")
    for cid in (1, 7498186985, 4294967295):
        c = ref_encode(cid)
        check("encode/decode roundtrip %d" % cid, ref_decode(c) == cid)
    # any base36 tail is well-formed by construction (the code is a
    # bijection); rejection only kicks in for non-base36 input / bad shape.
    check("malformed code rejected", ref_decode("yz!z") is None)
    check("empty code rejected", ref_decode("") is None)
    check("prefix check", ref_decode("z" + _b36(1)) is None)
    check("overlong rejected", ref_decode("y" + "9" * 20) is None)

    print("db + referrals:")
    con = db(p)
    check("schema idempotent", db(p) is not None)
    c1 = ensure_user(con, 101, "ana", "Execyulesbot")   # recruiter 1
    c2 = ensure_user(con, 202, "bo", "Honey_dripbot")   # recruiter 2
    check("codes unique", c1 != c2)
    check("second sight keeps code", ensure_user(con, 101, "ana") == c1)
    started = con.execute("SELECT started FROM users WHERE chat_id=101").fetchone()[0]
    check("started bots tracked", "Execyulesbot" in started)
    ensure_user(con, 101, "Ana-Marie", "")
    check("name updated on later sight",
          con.execute("SELECT name FROM users WHERE chat_id=101").fetchone()[0]
          == "Ana-Marie")

    # invited users must be FRESH: the /start deep-link handler is the first
    # thing that ever sees them (guard against crediting existing users).
    r, nm, counted = record_invite(con, 505, "eli", c1, "Honey_dripbot")
    check("invite credited", counted and r == 101 and nm == "Ana-Marie")
    _, _, again = record_invite(con, 505, "eli", c1, "Whisper_dollbot")
    check("duplicate invite not double-counted", again is False)
    _, _, selfv = record_invite(con, 101, "ana", c1, "Execyulesbot")
    check("self-invite ignored", selfv is False)
    _, _, late = record_invite(con, 202, "bo", c1, "Honey_dripbot")
    check("existing user not credited", late is False)
    n, people = team_stats(con, 101)
    check("team_stats count", n == 1 and people == [("eli", "Honey_dripbot")],
          "n=%d %r" % (n, people))
    record_invite(con, 606, "dee", c2, "Execyulesbot")
    record_invite(con, 707, "fin", c1, "Execyulesbot")
    board = leaderboard(con)
    check("leaderboard ordered",
          board and board[0][0] == 101 and board[0][2] == 2
          and board[1][2] == 1, "%r" % (board,))
    unknown = record_invite(con, 808, "gil", "yZZZZZZ", "Honey_dripbot")
    check("unknown code safe", unknown == (None, "", False))

    print("text:")
    card = team_card("Honey_dripbot")
    check("card lists crew", "@Execyulesbot" in card and "@Whisper_dollbot" in card)
    check("card marks self", "(this one)" in card)
    check("card carries no twin-studio link", "twin-studio" not in card
          and "twin studio" not in card.lower())
    cap = share_caption(con, 101, "Honey_dripbot")
    check("caption names the portfolio", PORTFOLIO_URL in cap)
    check("caption carries the bot start link",
          ("https://t.me/Honey_dripbot?start=%s" % c1) in cap)
    check("caption carries no twin-studio link",
          "twin-studio" not in cap and "twin studio" not in cap.lower())
    check("caption with no bot has no start link",
          "?start=" not in share_caption(con, 101))
    check("portfolio has 52 sites", len(PORTFOLIO) == 52)
    check("every portfolio row is (name, https url, blurb)",
          all(isinstance(r, tuple) and len(r) == 3
              and r[0].strip() and r[1].startswith("https://")
              for r in PORTFOLIO))
    check("portfolio urls unique",
          len({r[1] for r in PORTFOLIO}) == len(PORTFOLIO))
    check("card names the portfolio", PORTFOLIO_URL in card)
    check("hub url is the live github pages hub",
          PORTFOLIO_URL == "https://creativefactoryops-yules.github.io/force-folio-hub/")
    check("card shows today's pick", site_of_day("Honey_dripbot")[0] in card)
    sd1 = site_of_day("Honey_dripbot", day="2026-12-17")
    sd2 = site_of_day("Honey_dripbot", day="2026-12-18")
    check("site_of_day rotates by day", sd1 != sd2 or len(PORTFOLIO) == 1)
    check("site_of_day differs per bot",
          site_of_day("Honey_dripbot", day="2026-12-17")
          != site_of_day("Whisper_dollbot", day="2026-12-17")
          or len({site_of_day(u, day="2026-12-17")[1]
                  for _, u in CREW}) > 1)
    msgs = sites_messages("Honey_dripbot")
    check("sites_messages fit Telegram's 4096 cap",
          all(len(m) <= 4096 for m in msgs) and len(msgs) >= 1)
    joined = "\n".join(msgs)
    check("sites_messages list every site",
          all(r[1] in joined for r in PORTFOLIO))
    check("sites_messages carry the hub",
          PORTFOLIO_URL in msgs[-1])
    ad = site_ad_text(PORTFOLIO[0], "Honey_dripbot")
    check("site_ad_text has name, url, hub, bot",
          PORTFOLIO[0][0] in ad and PORTFOLIO[0][1] in ad
          and PORTFOLIO_URL in ad and "@Honey_dripbot" in ad)
    check("bot copy never names the dead netlify hub",
          all("force-folio.netlify.app" not in t
              for t in (card, cap, ad, "\n".join(msgs))))
    # "when unset" must hold whatever the REAL ~/.copper/mkt.json carries —
    # it bleeds into CHANNEL at import time, so force the unset state around
    # these builds instead of trusting the ambient config (a set channel on
    # the phone used to fail this check and block setup).
    keep_ch = CHANNEL
    CHANNEL = ""
    card_nc = team_card("Honey_dripbot")
    cap_nc = share_caption(con, 101)
    check("card omits channel when unset", "channel" not in card_nc)
    check("caption omits channel when unset", "t.me" not in cap_nc)
    CHANNEL = keep_ch

    print("channel cfg:")
    old = CHANNEL
    CHANNEL = "@yules"
    check("channel_url @name", channel_url() == "https://t.me/yules")
    check("chat_id @name", channel_chat_id() == "@yules")
    CHANNEL = "https://t.me/yules"
    check("channel_url http passthrough", channel_url() == "https://t.me/yules")
    check("chat_id from full url", channel_chat_id() == "@yules")
    CHANNEL = "t.me/yules"
    check("channel_url bare link", channel_url() == "https://t.me/yules")
    check("chat_id from t.me link", channel_chat_id() == "@yules")
    CHANNEL = "-1001234567890"
    check("chat_id numeric passthrough", channel_chat_id() == "-1001234567890")
    check("numeric id has no public url", channel_url() == "")
    CHANNEL = "https://t.me/+AbCdEf"
    check("invite link kept as url", channel_url() == "https://t.me/+AbCdEf")
    check("chat_id invite link -> ''", channel_chat_id() == "")
    CHANNEL = ""
    check("channel_url empty", channel_url() == "")
    check("chat_id empty", channel_chat_id() == "")
    CHANNEL = "@yourchannel"
    check("channel_url placeholder -> unset", channel_url() == "")
    check("chat_id placeholder -> ''", channel_chat_id() == "")
    card_pl = team_card("Honey_dripbot")
    check("card omits channel on placeholder", "channel" not in card_pl)
    CHANNEL = "https://t.me/yourchannel"
    check("channel_url placeholder (t.me form)", channel_url() == "")
    check("chat_id placeholder (t.me form)", channel_chat_id() == "")
    CHANNEL = DEFAULT_CHANNEL
    check("default channel is the real one",
          channel_url() == "https://t.me/forcebuildyou"
          and channel_chat_id() == "@forcebuildyou")
    # drive the REAL loader against a temp mkt.json: a placeholder is
    # ignored (falls back to the default), a real handle overrides it
    keep_cfg = CONFIG_PATH
    cfgp = os.path.join(tmp, "mkt.json")
    try:
        with open(cfgp, "w", encoding="utf-8") as fh:
            json.dump({"channel": "@YOUR-REAL-CHANNEL"}, fh)
        CONFIG_PATH = cfgp
        CHANNEL = DEFAULT_CHANNEL
        _load_overrides()
        check("placeholder mkt.json falls back to default",
              CHANNEL == DEFAULT_CHANNEL
              and channel_chat_id() == "@forcebuildyou")
        with open(cfgp, "w", encoding="utf-8") as fh:
            json.dump({"channel": "@someotherchannel"}, fh)
        CHANNEL = DEFAULT_CHANNEL
        _load_overrides()
        check("real mkt.json channel overrides the default",
              CHANNEL == "@someotherchannel"
              and channel_chat_id() == "@someotherchannel")
    finally:
        CONFIG_PATH = keep_cfg
        CHANNEL = old

    print("attach:")
    check("attach(None) is safe", attach(None) is False)

    print("attach (PTB-faithful stubs, incl. the pre-initialize failure mode):")
    import types
    fake_ext = types.ModuleType("telegram.ext")

    class _CH(object):
        def __init__(self, command, callback, block=None):
            self.command, self.callback = command, callback

    fake_ext.CommandHandler = _CH
    fake_tg = types.ModuleType("telegram")
    fake_tg.ext = fake_ext
    keep = {k: sys.modules.get(k) for k in ("telegram", "telegram.ext")}
    sys.modules["telegram"] = fake_tg
    sys.modules["telegram.ext"] = fake_ext

    class PreInitBot(object):
        # exactly upstream behaviour: username/token raise until
        # initialize() runs inside run_polling() — i.e. AFTER our hook
        @property
        def username(self):
            raise RuntimeError("Bot is not properly initialized.")

        @property
        def token(self):
            raise RuntimeError("Bot is not properly initialized.")

    class StubApp(object):
        def __init__(self):
            self.bot = PreInitBot()
            self.handlers = []

        def add_handler(self, h, group=0):
            self.handlers.append((group, h))

    stub = StubApp()
    ok = attach(stub)
    check("attach() on an UNINITIALIZED bot never raises",
          ok is True and len(stub.handlers) >= 6)
    start_cb = None
    for grp, h in stub.handlers:
        if grp == -1 and h.command == "start":
            start_cb = h.callback
    check("group -1 /start catcher registered", start_cb is not None)

    class FakeBot(object):
        def __init__(self, username):
            self.username = username
            self.token = "111:fake"
            self.sent = []

        async def send_message(self, chat_id, text, parse_mode=None):
            self.sent.append((chat_id, text))

    class NS(object):
        pass

    fb = FakeBot("Whisper_dollbot")

    # keep the whole stub drive strictly offline: no real tg() call, no
    # RELAY_DELAY sleep in the background thread.
    _g = globals()
    _old_tg_offline = _g["tg"]
    _old_delay_offline = RELAY_DELAY
    _offline_sends = []

    def _tg_offline(token, method, **params):
        if method == "sendMessage":
            _offline_sends.append(params)
            return True, {"message_id": len(_offline_sends)}
        return True, {}

    _g["tg"] = _tg_offline
    RELAY_DELAY = 0

    def mk_update(chat_id, first_name, chat_type="private", args=None):
        u = NS()
        u.message = NS()
        u.message.from_user = NS()
        u.message.from_user.first_name = first_name
        u.effective_chat = NS()
        u.effective_chat.type = chat_type
        u.effective_chat.id = chat_id
        c = NS()
        c.args = args or []
        c.bot = fb
        return u, c

    # invite born in Honey, friend lands in Whisper; recruiter's name is
    # full of HTML metacharacters — the send must escape it or Telegram
    # would reject the message
    c901 = ensure_user(con, 9001, "<Annie> & Co", "Honey_dripbot")
    upd, ctx = mk_update(9002, "Zo", args=[c901])
    asyncio.run(start_cb(upd, ctx))
    time.sleep(0.3)          # let the off-loop thank-you thread land
    check("cross-bot invite credited (Honey link, Whisper arrival)",
          con.execute("SELECT recruiter FROM invites WHERE new_user=9002"
                      ).fetchone()[0] == 9001)
    check("reply escapes the recruiter's name",
          bool(fb.sent) and "&lt;Annie&gt; &amp; Co" in fb.sent[0][1]
          and "<Annie>" not in fb.sent[0][1])
    fb.sent = []
    upd, ctx = mk_update(9003, "Plain", args=[])
    asyncio.run(start_cb(upd, ctx))
    check("plain /start stays silent", not fb.sent)
    upd, ctx = mk_update(9004, "Group", chat_type="group", args=[c901])
    asyncio.run(start_cb(upd, ctx))
    check("group-chat /start stays silent", not fb.sent)

    # ------------------------------------------------------------------
    print("crew relay + follow funnel (PTB-faithful stubs):")
    handlers_map = {h.command: h.callback for _grp, h in stub.handlers}
    follow_cb = handlers_map.get("follow")
    goal_cb = handlers_map.get("goal")
    check("follow + goal handlers registered",
          follow_cb is not None and goal_cb is not None)
    cmd_names = [c for c, _d in MKT_COMMANDS]
    check("MKT_COMMANDS carry follow + goal",
          "follow" in cmd_names and "goal" in cmd_names)

    keep_ch2 = CHANNEL
    CHANNEL = "@yules"
    sibs = [u for _, u in CREW if u and u.strip() and u != "Whisper_dollbot"]
    rb = relay_buttons("Whisper_dollbot", c1)
    check("relay card: one button per sibling (+ follow)",
          len(rb) == len(sibs) + 1, "%d vs %d" % (len(rb), len(sibs) + 1))
    rurls = [b["url"] for row in rb for b in row]
    check("relay card: every sibling URL carries crew_<code>",
          all(("https://t.me/%s?start=crew_%s" % (s, c1)) in rurls
              for s in sibs))
    check("relay card: no self button",
          all("Whisper_dollbot" not in u for u in rurls))
    check("relay card: follow-the-channel button",
          "https://t.me/yules" in rurls
          and any(b["text"] == "follow the channel"
                  for row in rb for b in row))
    check("relay card: skips empty usernames",
          (lambda: (CREW.append(("Ghost", "")),
                    all("Ghost" not in json.dumps(r) for r in
                        relay_buttons("Whisper_dollbot", c1)),
                    CREW.pop())[1])())
    rjson = json.loads(relay_keyboard_json("Whisper_dollbot", c1))
    check("relay keyboard JSON: inline_keyboard shape",
          "inline_keyboard" in rjson
          and len(rjson["inline_keyboard"]) == len(rb))

    # --- stub tg for the handlers (raw Bot-API sends + getChatMember) ---
    relay_sends = []
    follow_calls = []
    member_status = {9101: "member", 9102: "administrator",
                     9103: "creator", 9104: "left", 9105: "restricted"}

    def _tg_relay(token, method, **params):
        if method == "sendMessage":
            relay_sends.append(params)
            return True, {"message_id": len(relay_sends)}
        if method == "getChatMember":
            follow_calls.append(params)
            st = member_status.get(int(params.get("user_id") or 0))
            if st is None:
                return False, "Bad Request: chat not found"
            return True, {"status": st, "user": {"id": params.get("user_id")}}
        if method == "getMe":
            return True, {"username": "Whisper_dollbot"}
        return True, {}

    _g = globals()
    _g["tg"] = _tg_relay
    old_delay = RELAY_DELAY
    RELAY_DELAY = 0
    reply_log = []

    def mk_upd2(chat_id, first_name, args=None, chat_type="private"):
        u, c = mk_update(chat_id, first_name, chat_type=chat_type, args=args)

        async def _rh(text, reply_markup=None, **kw):
            reply_log.append((chat_id, text, reply_markup))
        u.message.reply_html = _rh
        return u, c

    try:
        # a new private user's FIRST /start on Whisper: silent from the bot's
        # own handler, then the relay card goes out via raw tg() off-loop
        fb.sent = []
        relay_sends.clear()
        u1, k1 = mk_upd2(9100, "Newbie", args=[])
        asyncio.run(start_cb(u1, k1))
        time.sleep(0.4)
        check("first plain /start stays silent (relay is separate)",
              not fb.sent)
        rel = [p for p in relay_sends if p.get("reply_markup")]
        check("relay card sent after first /start",
              len(rel) == 1 and int(rel[0].get("chat_id")) == 9100
              and rel[0].get("parse_mode") == "HTML")
        code9100 = con.execute(
            "SELECT code FROM users WHERE chat_id=9100").fetchone()[0]
        rm = json.loads(rel[0]["reply_markup"]) if rel else {"inline_keyboard": []}
        rms = [b["url"] for row in rm["inline_keyboard"] for b in row]
        check("relay markup: every sibling URL uses that user's own code",
              sum(1 for x in rms if "?start=crew_%s" % code9100 in x)
              == len(sibs))
        check("relay markup: no self button, no raw t.me self link",
              all("Whisper_dollbot" not in x for x in rms))
        relay_sends.clear()
        u1b, k1b = mk_upd2(9100, "Newbie", args=[])
        asyncio.run(start_cb(u1b, k1b))
        time.sleep(0.4)
        check("relay sent only once per user ever",
              not relay_sends
              and con.execute("SELECT relay_sent FROM users WHERE chat_id=9100"
                              ).fetchone()[0] == 1)

        # crew_<code> payload from a sibling bot: silent, marks crew member,
        # creates NO referral
        fb.sent = []
        reply_log.clear()
        relay_sends.clear()
        u2, k2 = mk_upd2(9200, "Crewly", args=["crew_%s" % c1])
        asyncio.run(start_cb(u2, k2))
        time.sleep(0.4)
        check("crew_ payload: silent (no welcome-back reply)",
              not fb.sent and not reply_log and not relay_sends)
        check("crew_ payload: marks crew member", is_crew_member(con, 9200))
        row9200 = con.execute(
            "SELECT via, by FROM crew_members WHERE chat_id=9200").fetchone()
        check("crew_ payload: records via bot + code owner",
              row9200 == ("Whisper_dollbot", 101), "%r" % (row9200,))
        check("crew_ payload: creates no referral",
              con.execute("SELECT COUNT(*) FROM invites WHERE new_user=9200"
                          ).fetchone()[0] == 0
              and team_stats(con, 101)[0] == 2)
        u2b, k2b = mk_upd2(9201, "Junk", args=["crew_notacode"])
        asyncio.run(start_cb(u2b, k2b))
        check("junk crew_ payload: silent, no crew row",
              not fb.sent and not is_crew_member(con, 9201))
        # a plain referral payload still credits exactly as before
        fb.sent = []
        u2c, k2c = mk_upd2(9202, "Referred", args=[c1])
        asyncio.run(start_cb(u2c, k2c))
        time.sleep(0.4)
        check("plain code payload still credits the referrer",
              bool(fb.sent) and "joined the crew" in fb.sent[0][1]
              and con.execute("SELECT COUNT(*) FROM invites WHERE new_user=9202"
                              ).fetchone()[0] == 1)

        # ---- /follow ----
        relay_sends.clear()
        reply_log.clear()
        u3, k3 = mk_upd2(9101, "Fan", args=[])
        asyncio.run(follow_cb(u3, k3))
        time.sleep(0.5)
        fmsg = [p for p in relay_sends if p.get("reply_markup")]
        fbtn = (json.loads(fmsg[0]["reply_markup"])["inline_keyboard"][0][0]
                if fmsg else {})
        check("/follow replies with a one-tap channel button",
              len(fmsg) == 1 and fbtn.get("url") == "https://t.me/yules"
              and fbtn.get("text") == "follow the channel")
        check("/follow text names the channel",
              "https://t.me/yules" in fmsg[0]["text"] if fmsg else False)
        check("getChatMember member -> followed=1",
              con.execute("SELECT followed FROM users WHERE chat_id=9101"
                          ).fetchone()[0] == 1 and follow_calls)
        for uid, st in ((9102, "administrator"), (9103, "creator"),
                        (9104, "left"), (9105, "restricted")):
            uu, kk = mk_upd2(uid, "Fan", args=[])
            asyncio.run(follow_cb(uu, kk))
        time.sleep(0.6)
        check("administrator + creator count as followed",
              all(con.execute("SELECT followed FROM users WHERE chat_id=?",
                              (x,)).fetchone()[0] == 1 for x in (9102, 9103)))
        check("left / restricted are not counted",
              all(con.execute("SELECT followed FROM users WHERE chat_id=?",
                              (x,)).fetchone()[0] == 0 for x in (9104, 9105)))
        check("failed getChatMember degrades silently (no error reply)",
              not reply_log
              and all("error" not in (p.get("text") or "").lower()
                      for p in relay_sends))

        # /follow with the channel unset / placeholder -> portfolio fallback
        CHANNEL = "@yourchannel"
        ftext, furl = follow_message()
        check("/follow placeholder -> portfolio fallback",
              furl == PORTFOLIO_URL and PORTFOLIO_URL in ftext)
        relay_sends.clear()
        u6, k6 = mk_upd2(9106, "NoChan", args=[])
        asyncio.run(follow_cb(u6, k6))
        time.sleep(0.4)
        fm2 = [p for p in relay_sends if p.get("reply_markup")]
        b6 = (json.loads(fm2[0]["reply_markup"])["inline_keyboard"][0][0]
              if fm2 else {})
        check("/follow unset sends the portfolio button",
              b6.get("url") == PORTFOLIO_URL)
        CHANNEL = "@yules"

        # direct check_follow failure path
        def _tg_down(token, method, **params):
            return False, "Bad Request: chat not found"
        _g["tg"] = _tg_down
        res_down = check_follow(con, 9101, "tok")
        check("check_follow API failure -> no error, no count",
              res_down in ("no", "already"))
        _g["tg"] = _tg_relay

        # ---------------- team goal + scoreboard ----------------
        print("team goal + scoreboard:")
        old_goal = GOAL
        GOAL = DEFAULT_GOAL
        keep_cfg2 = CONFIG_PATH
        keep_ch3 = CHANNEL
        gcfg = os.path.join(tmp, "goal.json")
        try:
            CONFIG_PATH = gcfg
            ok_junk = True
            for junk in ('"abc"', "-5", "0", "null", "true", '"1000x"',
                         "[1]", "{}"):
                with open(gcfg, "w", encoding="utf-8") as fh:
                    fh.write('{"goal": %s}' % junk)
                GOAL = 12345
                _load_overrides()
                if GOAL != DEFAULT_GOAL:
                    ok_junk = False
                    break
            check("junk goal in mkt.json -> default 1000", ok_junk,
                  "GOAL=%r" % GOAL)
            with open(gcfg, "w", encoding="utf-8") as fh:
                json.dump({"goal": 2500, "channel": "@yules"}, fh)
            GOAL = DEFAULT_GOAL
            _load_overrides()
            check("real mkt.json goal overrides default", GOAL == 2500)
            with open(gcfg, "w", encoding="utf-8") as fh:
                json.dump({"goal": "3000"}, fh)
            GOAL = DEFAULT_GOAL
            _load_overrides()
            check("numeric-string goal accepted", GOAL == 3000)
        finally:
            CONFIG_PATH = keep_cfg2
            CHANNEL = keep_ch3
            GOAL = old_goal

        p2 = os.path.join(tmp, "g2.db")
        con2 = db(p2)
        GOAL = 1000
        ensure_user(con2, 8101, "m1", "Execyulesbot")
        ensure_user(con2, 8101, "", "Honey_dripbot")
        ensure_user(con2, 8102, "m2", "Execyulesbot")
        ensure_user(con2, 8102, "", "Whisper_dollbot")
        ensure_user(con2, 8103, "m3", "Honey_dripbot")
        ensure_user(con2, 8103, "", "Stheno_witchbot")
        ensure_user(con2, 8104, "solo", "Honey_dripbot")
        prog, fol, multi, per, _top = goal_counts(con2)
        check("db-only progress = users seen across >=2 bots",
              multi == 3 and prog == 3 and fol == 0, "%r" % ((prog, multi),))
        check("per-bot contribution counted",
              per.get("Execyulesbot") == 2 and per.get("Honey_dripbot") == 3,
              "%r" % (per,))
        check("goal line uses default goal",
              goal_line(con2) == "crew goal: 3/1000 followers — 0%",
              goal_line(con2))

        # 412 followers -> 41% of 1000
        p3 = os.path.join(tmp, "g3.db")
        con3 = db(p3)
        for i in range(412):
            con3.execute(
                "INSERT INTO users(chat_id,name,code,first_bot,started,followed,ts)"
                " VALUES(?,?,?,?,?,?,?)",
                (20000 + i, "f%d" % i, ref_encode(20000 + i),
                 "Honey_dripbot", "Honey_dripbot", 1, 1))
        con3.commit()
        check("goal math: 412/1000 = 41%",
              goal_line(con3) == "crew goal: 412/1000 followers — 41%",
              goal_line(con3))
        keep_db = DB_PATH
        DB_PATH = p3
        try:
            card_g = team_card("Honey_dripbot")
            check("/crew card carries exactly one goal line",
                  card_g.count("crew goal:") == 1
                  and "412/1000 followers — 41%" in card_g)
            gc = goal_card(con3, "Honey_dripbot")
            check("/goal card: goal line + per-bot + top recruiters",
                  "crew goal: 412/1000" in gc
                  and "@Honey_dripbot" in gc and "top recruiters" in gc)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cmd_stats()
            check("stats CLI prints goal progress",
                  "crew goal: 412/1000 followers — 41%" in buf.getvalue())
            # milestone thresholds every 10%
            check("milestone thresholds every 10% of goal",
                  milestone_thresholds(1000)
                  == [(n, n * 100) for n in range(1, 11)])
        finally:
            DB_PATH = keep_db

        # ---------------- milestones ----------------
        print("milestones:")
        GOAL = 1000
        ms_msgs = []

        def _tg_ms(token, method, **params):
            if method == "sendMessage":
                ms_msgs.append(params)
                return True, {"message_id": len(ms_msgs)}
            if method == "getMe":
                return True, {"username": "Honey_dripbot"}
            return True, {}

        _g["tg"] = _tg_ms
        CHANNEL = "@yules"
        got1 = check_milestones(con3, "123456:AAEselftest_fake")
        check("milestones 10-40% fire in one call",
              got1 == [1, 2, 3, 4] and len(ms_msgs) == 4, "%r" % (got1,))
        check("milestone text short, names the percent + channel",
              bool(ms_msgs) and "10%" in ms_msgs[0]["text"]
              and len(ms_msgs[0]["text"]) <= 120
              and all(p["chat_id"] == "@yules" for p in ms_msgs))
        got2 = check_milestones(con3, "123456:AAEselftest_fake")
        check("milestones never fire twice",
              got2 == [] and len(ms_msgs) == 4, "%r" % (got2,))
        for i in range(88):     # 412 -> 500
            con3.execute(
                "INSERT INTO users(chat_id,name,code,first_bot,started,followed,ts)"
                " VALUES(?,?,?,?,?,?,?)",
                (30000 + i, "g%d" % i, ref_encode(30000 + i),
                 "Honey_dripbot", "Honey_dripbot", 1, 1))
        con3.commit()
        got3 = check_milestones(con3, "123456:AAEselftest_fake")
        check("only the newly reached milestone fires (50%)",
              got3 == [5] and len(ms_msgs) == 5, "%r" % (got3,))

        # cmd_post also fires a milestone once, without breaking site rotation
        p4 = os.path.join(tmp, "post_ms.db")
        con4 = db(p4)
        for i in range(100):
            con4.execute(
                "INSERT INTO users(chat_id,name,code,first_bot,started,followed,ts)"
                " VALUES(?,?,?,?,?,?,?)",
                (40000 + i, "p%d" % i, ref_encode(40000 + i),
                 "Honey_dripbot", "Honey_dripbot", 1, 1))
        con4.commit()
        ms_msgs.clear()
        old_find2 = _g["find_token"]
        _g["find_token"] = lambda rel: "123456789:AAEselftest_fake_token"
        keep_db = DB_PATH
        DB_PATH = p4
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc_m1 = cmd_post()
                rc_m2 = cmd_post()
            ms_rows = con4.execute(
                "SELECT COUNT(*) FROM milestones").fetchone()[0]
            ms_lines = [p["text"] for p in ms_msgs if "crew goal" in p["text"]]
            check("cmd_post posts the milestone exactly once",
                  rc_m1 == 0 and rc_m2 == 0 and ms_rows == 1
                  and len(ms_lines) == 1, "rows=%d lines=%d" % (ms_rows, len(ms_lines)))
            site_lines = [p["text"] for p in ms_msgs if "crew goal" not in p["text"]]
            check("cmd_post site rotation unchanged alongside milestone",
                  len(site_lines) == 2
                  and PORTFOLIO[0][1] in site_lines[0]
                  and PORTFOLIO[1][1] in site_lines[1])
        finally:
            DB_PATH = keep_db
            _g["find_token"] = old_find2
    finally:
        _g["tg"] = _old_tg_offline
        RELAY_DELAY = _old_delay_offline
        CHANNEL = keep_ch2

    for k, mod in keep.items():
        if mod is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = mod

    print("find_token (real files on disk):")
    import shutil
    home = os.path.expanduser("~")
    env_tok = "123456789:AAEhBOweik6ad9r_QXMENQjcrGbqCr4K-4c"
    txt_tok = "987654321:AAEhBOweik6ad9r_QXMENQjcrGbqCr4K-4d"
    root = tempfile.mkdtemp(prefix=".mkt-selftest-", dir=home)
    try:
        d1 = os.path.join(root, "plain")    # .env, the usual case
        d2 = os.path.join(root, "weird")    # BOM + junk + utf-16 .env
        d3 = os.path.join(root, "txt")      # token.txt fallback
        d4 = os.path.join(root, "empty")    # nothing -> None
        for d in (d1, d2, d3, d4):
            os.makedirs(d)
        with open(os.path.join(d1, ".env"), "wb") as fh:
            fh.write(b"# keep secret\nTELEGRAM_TOKEN=" + env_tok.encode() + b"\n")
        with open(os.path.join(d2, ".env"), "wb") as fh:
            fh.write(b"\xff\xfesome junk \x80\x81\nT=" + env_tok.encode("utf-16"))
        with open(os.path.join(d3, "token.txt"), "wb") as fh:
            fh.write(txt_tok.encode("utf-16"))
        got = find_token(os.path.relpath(d1, home))
        check("find_token reads .env", got == env_tok)
        got = find_token(os.path.relpath(d2, home))
        check("find_token survives junk/utf-16 .env", got == env_tok)
        got = find_token(os.path.relpath(d3, home))
        check("find_token token.txt fallback", got == txt_tok)
        got = find_token(os.path.relpath(d4, home))
        check("find_token empty dir -> None", got is None)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("post send path (stubs — no network):")
    # rebind through globals(): a plain "tg, find_token = ..."
    # assignment would make them LOCAL for this whole function and blow up
    # the real find_token checks above with UnboundLocalError.
    def _fake_tg(token, method, **params):
        if method == "getMe":
            return True, {"username": "Honey_dripbot"}
        return True, {}

    def _fake_find(rel_dir):
        return "123456789:AAEselftest_fake_token"

    _g = globals()
    _old = (_g["tg"], _g["find_token"])
    _g["tg"], _g["find_token"] = _fake_tg, _fake_find
    try:
        keep_ch = CHANNEL
        CHANNEL = "@yules"
        # --- site rotation on the channel: one portfolio build per tick ---
        texts = []

        def _fake_msg(token, method, **params):
            if method == "getMe":
                return True, {"username": "Honey_dripbot"}
            if method == "sendMessage":
                texts.append((params.get("chat_id"), params.get("text", ""),
                              params.get("parse_mode")))
                return True, {}
            return True, {}

        _g["tg"] = _fake_msg
        con.execute("DELETE FROM ads")
        con.commit()
        order = []
        for _i in range(len(PORTFOLIO)):
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cmd_post()
            order.append(rc)
        check("cmd_post walks every site once",
              all(r == 0 for r in order) and len(texts) == len(PORTFOLIO),
              "rc=%r n=%r" % (order[:3], len(texts)))
        check("site ads are distinct and in list order",
              all(PORTFOLIO[i][1] in texts[i][1]
                  for i in range(len(PORTFOLIO)))
              and all(texts[i][0] == "@yules" and texts[i][2] == "HTML"
                      for i in range(len(PORTFOLIO))))
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cmd_post()
        check("poster wraps into a new tour after the last site",
              rc == 0 and len(texts) == len(PORTFOLIO) + 1
              and PORTFOLIO[0][1] in texts[-1][1],
              "rc=%r n=%r" % (rc, len(texts)))
        row = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]
        check("wrapped tour keeps one seen row", row == 1, "rows=%r" % row)
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cmd_post(repeat=True)
        check("--repeat restarts the tour at site 1",
              rc == 0 and PORTFOLIO[0][1] in texts[-1][1])
        # no live token -> refuses cleanly
        _g["find_token"] = lambda rel: None
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cmd_post()
        check("cmd_post no token -> rc 1", rc == 1)
        _g["find_token"] = _fake_find
        # a Twin-Studio-style ad must not come back: the ad text names the
        # portfolio hub and the channel, and never an app link
        check("site ad names the portfolio hub",
              PORTFOLIO_URL in texts[0][1] and "twin-studio" not in texts[0][1])
        CHANNEL = keep_ch
    finally:
        _g["tg"], _g["find_token"] = _old

    print("api helpers:")
    ok, err = tg("000000:fake_token_for_selftest", "getMe")
    check("tg() fails cleanly on bad token", ok is False and isinstance(err, str))

    print()
    if failures:
        print("SELFTEST FAILED: %d check(s): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("SELFTEST PASSED — db, codes, referrals, card, captions, channel"
          " cfg, find_token, post send, crew relay, follow funnel, team goal,"
          " milestones.")
    return 0


def cmd_card():
    print(team_card())
    print()
    kb = crew_buttons("Execyulesbot")
    if kb is None:
        print("(python-telegram-bot is not installed here — the buttons render"
              " on the phone, where it is.)")
    else:
        print("buttons: %d row(s)" % len(kb.inline_keyboard))
    return 0


def cmd_stats():
    con = db()
    users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    inv = con.execute("SELECT COUNT(*) FROM invites").fetchone()[0]
    print("users seen: %d   invites counted: %d" % (users, inv))
    print(goal_line(con))
    top = leaderboard(con, 5)
    for cid, nm, c in top:
        print("  %s — %d recruit(s)" % (nm or cid, c))
    return 0


def cmd_polish(merge=True):
    """market every bot inside Telegram itself: profile text + command list."""
    print("=== copper-mkt polish — directory self-marketing ===")
    if channel_is_placeholder(CHANNEL or ""):
        print("note: CHANNEL is the doc placeholder (@yourchannel) — no"
              " channel line went into any profile. the built-in default is"
              " @forcebuildyou; write it back with:\n"
              '  echo \'{"channel": "@forcebuildyou"}\' > ~/.copper/mkt.json\n'
              "then rerun polish.")
    elif not channel_url():
        print("note: CHANNEL is not set — profile text goes out without a"
              " channel line. set it in ~/.copper/mkt.json or the CHANNEL"
              " constant, then rerun.")
    hits = 0
    for label, rel in TOKEN_DIRS:
        tok = find_token(rel)
        n = "%-10s" % label
        if not tok:
            print("%s NO TOKEN (%s)" % (n, rel))
            continue
        ok, res = tg(tok, "getMe")
        if not ok:
            print("%s DEAD (%s)" % (n, res))
            continue
        uname = (res or {}).get("username", "?")
        short = ("part of yules's copper crew — %d builds, one link each: %s"
                 % (len(PORTFOLIO), PORTFOLIO_URL))
        if len(short) > 120:
            short = short[:117] + "..."
        feat = site_of_day(uname)
        desc_lines = [
            "part of yules's copper crew — a team of bots that works together.",
            "",
            "%d builds in the portfolio: %s" % (len(PORTFOLIO), PORTFOLIO_URL),
            "today's pick: %s — %s" % (feat[0], feat[1]),
        ]
        if channel_url():
            desc_lines.append("daily build on the channel: %s" % channel_url())
        desc_lines += ["", "type /crew to meet the team · /sites lists every build."]
        desc = "\n".join(desc_lines)

        ok1, r1 = tg(tok, "setMyShortDescription", short_description=short)
        ok2, r2 = tg(tok, "setMyDescription", description=desc)
        # command list: merge, never clobber what the bot already offers
        okc, cur = tg(tok, "getMyCommands")
        have = {}
        if okc and isinstance(cur, list):
            for c in cur:
                have[c.get("command")] = c.get("description", "")
        for cmd, d in MKT_COMMANDS:
            if cmd not in have:
                have[cmd] = d
        payload = [{"command": k, "description": v[:256]}
                   for k, v in sorted(have.items())]
        ok3, r3 = tg(tok, "setMyCommands", commands=payload)
        state = "ok" if (ok1 and ok2 and ok3) else "partial"
        print("%s ALIVE @%s — profile %s" % (n, uname, state))
        if state != "ok":
            print("           short:%s desc:%s cmds:%s" % (r1, r2, r3))
        hits += 1
    print("=== done — %d bot(s) touched ===" % hits)
    if hits == 0:
        print("no live tokens found — the bots' directories moved? edit TOKEN_DIRS.")
        return 1
    return 0


def channel_problem():
    """'' when the channel is postable, else the fix text to print."""
    if channel_is_placeholder(CHANNEL or ""):
        return ("CHANNEL is the doc placeholder (@yourchannel) — that is"
                " not a real channel; nothing was posted. the built-in"
                " default is @forcebuildyou; write it back with:\n"
                '  echo \'{"channel": "@forcebuildyou"}\' > ~/.copper/mkt.json\n'
                "then add ONE of your bots as admin in the channel settings"
                " (Manage Channel -> Administrators -> Add Bot).")
    if not channel_chat_id():
        if channel_url():
            return ("CHANNEL ('%s') is an invite link or non-Telegram URL —"
                    " bots cannot post to those. either make the channel public"
                    " (t.me/name) or paste its numeric id as CHANNEL in"
                    " ~/.copper/mkt.json (channel -> Manage Channel ->"
                    " Information)." % (CHANNEL or ""))
        return ("CHANNEL is not set. one line fixes it:\n"
                '  echo \'{"channel": "@forcebuildyou"}\' > ~/.copper/mkt.json\n'
                "then add ONE of your bots as admin in the channel settings"
                " (Manage Channel -> Administrators -> Add Bot).")
    return ""


def _live_bot_token(bot_label=None):
    """pick a live poster token: --bot label first, else the first live one.
    -> (token, username) or (None, '')."""
    order = TOKEN_DIRS
    if bot_label:
        order = [t for t in TOKEN_DIRS if t[0].lower() == bot_label.lower()] + order
    for _label, rel in order:
        tok = find_token(rel)
        if not tok:
            continue
        ok, res = tg(tok, "getMe")
        if ok:
            return tok, (res or {}).get("username", "")
    return None, ""


def _post_error_hint(err, uname):
    if ("not a member" in str(err) or "chat not found" in str(err)
            or "admin" in str(err).lower()):
        print("fix: open the channel -> Manage Channel -> Administrators ->"
              " Add Bot -> @%s, then rerun." % uname)


def cmd_post(bot_label=None, repeat=False):
    """advertise the next portfolio site on the channel (one site per tick)."""
    bad = channel_problem()
    if bad:
        print(bad)
        return 2
    con = db()
    idx, site, wrapped = next_site(con, repeat=repeat)
    name, url, _desc = site
    tok, uname = _live_bot_token(bot_label)
    if not tok:
        print("no live bot token found — cannot post.")
        return 1
    ok, err = tg(tok, "sendMessage", chat_id=channel_chat_id(),
                 text=site_ad_text(site, uname), parse_mode="HTML")
    if ok:
        mark_site(con, idx, wrapped)
        print("posted: %d/%d %s — %s%s (to %s)" % (
            idx + 1, len(PORTFOLIO), name, url,
            " [new tour]" if wrapped else "", channel_chat_id()))
        # a follow check that pushed us over a 10% milestone gets one short
        # line on the channel, once per milestone — never twice.
        for n in check_milestones(con, tok):
            print("milestone posted: %d%% of the crew goal"
                  % int(n * 100 / MILESTONE_STEPS))
        return 0
    print("post failed: %s" % err)
    _post_error_hint(err, uname)
    return 1


def cmd_sites():
    for name, url, desc in PORTFOLIO:
        print("%s — %s%s" % (name, url, ("  (%s)" % desc) if desc else ""))
    print("\n%d builds — hub: %s" % (len(PORTFOLIO), PORTFOLIO_URL))
    return 0


def cmd_next():
    con = db()
    idx, site, wrapped = next_site(con)
    print("next ad: %d/%d %s — %s%s" % (
        idx + 1, len(PORTFOLIO), site[0], site[1],
        " (new tour)" if wrapped else ""))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="copper_mkt — team marketing layer")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("selftest", help="offline test suite")
    sub.add_parser("card", help="print the team card")
    sub.add_parser("stats", help="user + invite counts")
    sub.add_parser("polish", help="market every bot in the Telegram directory")
    p = sub.add_parser("post", help="advertise the next portfolio site on the channel")
    p.add_argument("--bot", default=None, help="poster bot label (default: any live)")
    p.add_argument("--repeat", action="store_true",
                   help="start the site tour over from the first build")
    sub.add_parser("sites", help="print the whole portfolio (name + link)")
    sub.add_parser("next", help="show which site the next post will advertise")
    args = ap.parse_args(argv)

    if args.cmd == "selftest":
        return cmd_selftest()
    if args.cmd == "card":
        return cmd_card()
    if args.cmd == "stats":
        return cmd_stats()
    if args.cmd == "polish":
        return cmd_polish()
    if args.cmd == "post":
        return cmd_post(args.bot, args.repeat)
    if args.cmd == "sites":
        return cmd_sites()
    if args.cmd == "next":
        return cmd_next()
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
