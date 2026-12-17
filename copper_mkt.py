#!/usr/bin/env python3
# copper_mkt — the Copper Army's team marketing layer.
#
# One module, every bot. It gives each bot:
#   /crew    the team card — buttons to the channel, the app, and the sibling bots
#   /invite  your personal referral link (works across the whole crew)
#   /team    how many people you recruited, and who they are
#   /ranks   the crew leaderboard
#   /share   a ready-made caption + link to paste anywhere
#   /sites   every site in yules's portfolio, one link each (47 builds)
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
#   python3 copper_mkt.py pic <folder>      post one unseen Twin Studio pic
#   python3 copper_mkt.py sites | next      print the portfolio / next ad
#   python3 copper_mkt.py stats             user + invite counts
#
# In a bot (python-telegram-bot v20+, async):
#   import copper_mkt
#   copper_mkt.attach(app)          # before app.run_polling()
#
import argparse
import asyncio
import json
import os
import random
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
APP_URL = "https://yules-twin-studio.vercel.app"
APP_NAME = "Twin Studio"
OWNER_NOTE = "built for yules"
PORTFOLIO_URL = "https://yules-force-folio.netlify.app"

# Every site in the portfolio — (name, url, blurb). The channel poster
# walks this list one site per tick; /sites lists them all.
PORTFOLIO = [
    ('StitchDesk', 'https://stitch-desk-sage.vercel.app',
     'AI receptionist for upholstery shops'),
    ('AllerGerald', 'https://allergen-freebot.netlify.app',
     'Food allergy safety AI for restaurants'),
    ('BlogForge', 'https://blog-buildyou.netlify.app',
     'Minimal blog engine — seed post: six AI models, one prompt, compared'),
    ('Content Forge v2', 'https://content-force.netlify.app',
     'Social content generator for indie builders — real save, searchable history, remix mode'),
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
]

# ---------------------------------------------------------------- config io --
def _load_overrides():
    """merge ~/.copper/mkt.json over the constants (channel, app_url).

    An empty or placeholder channel in mkt.json is IGNORED so it falls back
    to DEFAULT_CHANNEL — the old "@YOUR-REAL-CHANNEL" paste must not unset
    the built-in channel."""
    global CHANNEL, APP_URL
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        if isinstance(cfg.get("channel"), str):
            ch = cfg["channel"].strip()
            if ch and not channel_is_placeholder(ch):
                CHANNEL = ch
        if isinstance(cfg.get("app_url"), str) and cfg["app_url"].strip().startswith("http"):
            APP_URL = cfg["app_url"].strip()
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
  ts          INTEGER
);
CREATE TABLE IF NOT EXISTS invites (
  recruiter INTEGER, new_user INTEGER, bot TEXT, ts INTEGER,
  PRIMARY KEY (recruiter, new_user)
);
CREATE TABLE IF NOT EXISTS posts (
  path TEXT PRIMARY KEY, ts INTEGER
);
CREATE TABLE IF NOT EXISTS ads (
  idx INTEGER PRIMARY KEY, ts INTEGER
);
"""


def db(path=None):
    p = path or DB_PATH
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    con = sqlite3.connect(p, timeout=20)
    con.execute("PRAGMA busy_timeout=20000")
    con.executescript(_SCHEMA)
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
    lines.append("make your own AI twin in a minute — %s" % APP_URL)
    feat = site_of_day(current_bot)
    lines.append("today's build: <b>%s</b> — %s"
                 % (html_escape(feat[0]), html_escape(feat[1])))
    lines.append("/sites — every one of the %d builds, one link each: %s"
                 % (len(PORTFOLIO), PORTFOLIO_URL))
    if channel_url():
        lines.append("daily looks on the channel — %s" % channel_url())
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
    rows.append([InlineKeyboardButton("make your twin", url=APP_URL)])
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


def share_caption(con, chat_id):
    code = user_code(con, chat_id)
    link = "%s?ref=%s" % (APP_URL, code)
    c = ["my AI twin — made in twin studio", link,
         "%d more builds: %s" % (len(PORTFOLIO), PORTFOLIO_URL)]
    if channel_url():
        c.append("more looks: %s" % channel_url())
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


def tg_send_photo(token, chat_id, photo_path, caption=""):
    """sendPhoto with a local file — hand-rolled multipart, stdlib only."""
    url = "https://api.telegram.org/bot%s/sendPhoto" % token
    b = "----coppermkt%d" % random.randint(1 << 30, 1 << 31)
    with open(photo_path, "rb") as fh:
        payload = fh.read()
    mime = "image/jpeg"
    if photo_path.lower().endswith(".png"):
        mime = "image/png"
    elif photo_path.lower().endswith(".webp"):
        mime = "image/webp"
    parts = []
    for key, val in (
        ("chat_id", str(chat_id)),
        ("caption", caption),
        ("parse_mode", "HTML"),
    ):
        if val:
            parts.append(
                ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                 % (b, key, val)).encode()
            )
    parts.append(
        ("--%s\r\nContent-Disposition: form-data; name=\"photo\";"
         " filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
         % (b, os.path.basename(photo_path), mime)).encode()
    )
    parts.append(payload)
    parts.append(("\r\n--%s--\r\n" % b).encode())
    body = b"".join(parts)
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "multipart/form-data; boundary=%s" % b}
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            out = json.loads(resp.read().decode())
            return out.get("ok", False), out.get("result", out)
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
            return False, (err.get("description") or "HTTP %d" % e.code)[:200]
        except Exception:
            return False, "HTTP %d" % e.code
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

    Adds /crew /invite /team /ranks /share /sites (group 0) and a /start
    deep-link catcher (group -1, so it runs BEFORE the bot's own
    /start handler without replacing it). Returns True on success.
    Never raises: a marketing layer must not kill a bot.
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
            cid = ref_decode(code)
            if cid is None:
                return                       # plain /start: the bot's own
                                                  # handler owns that reply
            me = _uname(context)
            con = _db()
            name = _name(update)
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
        except Exception as e:                               # noqa: BLE001
            log("on_start_ref: %s" % e)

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
            ensure_user(con, chat.id, _name(update), _uname(context))
            await update.message.reply_html(
                "paste this anywhere:\n\n%s" % share_caption(con, chat.id)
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

    try:
        app.add_handler(CommandHandler("start", on_start_ref), group=-1)
        for name, cb in (
            ("crew", on_crew), ("invite", on_invite), ("team", on_team),
            ("ranks", on_ranks), ("share", on_share),
            ("sites", on_sites),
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
    import tempfile
    global DB_PATH, CHANNEL, CONFIG_PATH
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
    check("card has app link", APP_URL in card)
    cap = share_caption(con, 101)
    check("caption has ref link", ("%s?ref=%s" % (APP_URL, c1)) in cap)
    check("caption names the portfolio", PORTFOLIO_URL in cap)
    check("portfolio has 47 sites", len(PORTFOLIO) == 47)
    check("every portfolio row is (name, https url, blurb)",
          all(isinstance(r, tuple) and len(r) == 3
              and r[0].strip() and r[1].startswith("https://")
              for r in PORTFOLIO))
    check("portfolio urls unique",
          len({r[1] for r in PORTFOLIO}) == len(PORTFOLIO))
    check("card names the portfolio", PORTFOLIO_URL in card)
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
    import contextlib
    import io
    # rebind through globals(): a plain "tg_send_photo, tg, find_token = ..."
    # assignment would make them LOCAL for this whole function and blow up
    # the real find_token checks above with UnboundLocalError.
    sent = {"n": 0, "chat_id": None}

    def _fake_send(token, chat_id, photo_path, caption=""):
        sent["n"] += 1
        sent["chat_id"] = chat_id
        return True, None

    def _fake_tg(token, method, **params):
        if method == "getMe":
            return True, {"username": "Honey_dripbot"}
        return True, {}

    def _fake_find(rel_dir):
        return "123456789:AAEselftest_fake_token"

    _g = globals()
    _old = (_g["tg_send_photo"], _g["tg"], _g["find_token"])
    _g["tg_send_photo"], _g["tg"], _g["find_token"] = _fake_send, _fake_tg, _fake_find
    try:
        pdir = os.path.join(root, "pics")
        os.makedirs(pdir, exist_ok=True)
        with open(os.path.join(pdir, "a.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8\xff\xe0stub")
        con.execute("DELETE FROM posts")
        con.commit()
        keep_ch = CHANNEL
        CHANNEL = "@yules"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cmd_pic(pdir)
        check("cmd_pic sends @name as chat_id",
              rc == 0 and sent["chat_id"] == "@yules" and sent["n"] == 1,
              "rc=%r chat_id=%r n=%r" % (rc, sent["chat_id"], sent["n"]))
        check("cmd_pic reports posted", "posted:" in buf.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            rc2 = cmd_pic(pdir)
        check("posted pic is marked seen",
              rc2 == 0 and sent["n"] == 1, "rc=%r n=%r" % (rc2, sent["n"]))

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
        CHANNEL = keep_ch
    finally:
        _g["tg_send_photo"], _g["tg"], _g["find_token"] = _old

    print("api helpers:")
    ok, err = tg("000000:fake_token_for_selftest", "getMe")
    check("tg() fails cleanly on bad token", ok is False and isinstance(err, str))

    print()
    if failures:
        print("SELFTEST FAILED: %d check(s): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("SELFTEST PASSED — db, codes, referrals, card, captions, channel"
          " cfg, find_token, post send.")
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
        short = "part of the copper crew — your AI twin: %s" % APP_URL
        if len(short) > 120:
            short = short[:117] + "..."
        feat = site_of_day(uname)
        desc_lines = [
            "part of yules's copper crew — a team of bots that works together.",
            "",
            "make your own AI twin in a minute: %s" % APP_URL,
            "%d builds in the portfolio: %s" % (len(PORTFOLIO), PORTFOLIO_URL),
            "today's pick: %s — %s" % (feat[0], feat[1]),
        ]
        if channel_url():
            desc_lines.append("daily looks on the channel: %s" % channel_url())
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
        return 0
    print("post failed: %s" % err)
    _post_error_hint(err, uname)
    return 1


def cmd_pic(folder, bot_label=None, repeat=False):
    """post one unseen Twin Studio pic from `folder` to the channel."""
    bad = channel_problem()
    if bad:
        print(bad)
        return 2
    if not os.path.isdir(folder):
        print("folder not found: %s" % folder)
        return 2
    imgs = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]
    if not imgs:
        print("no images (.jpg/.png/.webp) in %s" % folder)
        return 2
    con = db()
    if repeat:
        con.execute("DELETE FROM posts")
        con.commit()
    seen = {r[0] for r in con.execute("SELECT path FROM posts")}
    fresh = [p for p in imgs if p not in seen]
    if not fresh:
        print("all %d image(s) already posted. add more to %s or use --repeat."
              % (len(imgs), folder))
        return 0
    pick = random.choice(fresh)
    tok, uname = _live_bot_token(bot_label)
    if not tok:
        print("no live bot token found — cannot post.")
        return 1
    caption = ("<b>twin studio</b> — your AI twin, for pics, try-ons, and fun.\n"
               "one photo, one minute: %s" % APP_URL)
    if uname:
        caption += "\nvia @%s — /crew meets the whole crew." % uname
    ok, err = tg_send_photo(tok, channel_chat_id(), pick, caption)
    if ok:
        con.execute("INSERT OR REPLACE INTO posts(path,ts) VALUES(?,?)",
                    (pick, int(time.time())))
        con.commit()
        print("posted: %s (to %s)" % (os.path.basename(pick), channel_chat_id()))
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
    p.add_argument("folder", nargs="?", default=None,
                   help="legacy: a folder name posts a Twin Studio pic instead")
    p.add_argument("--bot", default=None, help="poster bot label (default: any live)")
    p.add_argument("--repeat", action="store_true",
                   help="start the site tour over from the first build")
    q = sub.add_parser("pic", help="post one unseen Twin Studio pic to the channel")
    q.add_argument("folder")
    q.add_argument("--bot", default=None, help="poster bot label (default: any live)")
    q.add_argument("--repeat", action="store_true", help="forget what was posted")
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
        if args.folder:
            return cmd_pic(args.folder, args.bot, args.repeat)
        return cmd_post(args.bot, args.repeat)
    if args.cmd == "pic":
        return cmd_pic(args.folder, args.bot, args.repeat)
    if args.cmd == "sites":
        return cmd_sites()
    if args.cmd == "next":
        return cmd_next()
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
