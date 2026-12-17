# Copper Crew — the crew markets itself

Two halves, one team: the **app** (Twin Studio — repo
`creativefactoryops-yules/twin-studio`, live on Vercel) and the **bots**
(the Copper Army on your phone). Each one sells the other — **and the crew
sells the whole portfolio**: 47 sites built by yules, listed in
`PORTFOLIO` in `copper_mkt.py` (hub: https://yules-force-folio.netlify.app).
**This repo is the phone half** — split out of twin-studio's `growth/` on
2026-12-09. The app half (share sheet with invite link, crew chips, and the
channel button that appears once `CHANNEL_URL` is set in twin-studio's
`index.html`) lives in the twin-studio repo.

```
app ──share/caption──▶ new users  ──crew chips──▶ the bots
bots ──/crew + /sites + profiles──▶ new users ──"make your twin"──▶ the app
channel ◀──timed ads: next portfolio site── bots ──admin──▶ whole portfolio
```

Everything here is **path-independent**: clone this repo to any directory
(`~/copper-crew` below is just the example) — no script assumes where the
clone lives. The runtime homes are unchanged: `~/copper/copper_mkt.py`
(where setup installs the module the bots import), `~/.copper/` (config +
the shared db), `~/twin-posts` (pics to post).

## Phone side — get it there, then 3 pastes

The files live in this repo — they are **not on the phone** until you clone
it (running `bash copper-mkt-setup.sh` straight in `~` answers
`No such file or directory`). One paste (the repo is private — git will ask
for your GitHub username + a personal access token with repo access):

```bash
[ -d ~/copper-crew ] && git -C ~/copper-crew pull -q \
  || git clone https://github.com/creativefactoryops-yules/copper-crew.git ~/copper-crew
```

Then, from the clone (any path works — the lines below assume `~/copper-crew`):

**1. install + patch the bots** (adds `/crew /invite /team /ranks /share /sites` +
the referral catcher to every python-telegram-bot v20 bot; v13-style bots are
reported, never touched; each patch is backed up and self-reverts on any
syntax failure). The channel defaults to yules's build log
**https://t.me/forcebuildyou** (`@forcebuildyou`, `--force ./buildyou`) —
no `CHANNEL=` needed:

```bash
bash ~/copper-crew/copper-mkt-setup.sh
```

Override it with `CHANNEL=@other-handle bash ~/copper-crew/copper-mkt-setup.sh`
or later, one line, no rerun:

```bash
echo '{"channel": "@other-handle"}' > ~/.copper/mkt.json
```

The doc-style placeholder (`@yourchannel`) is refused by setup and ignored
everywhere: an old placeholder in `mkt.json` falls back to the built-in
default (it once shipped verbatim and every timed post failed quietly).

**2. restart + market the bots inside Telegram itself** (profile text and
command lists — what people see in search and before they press Start;
existing commands are merged, never clobbered). **A patch changes the file
on disk only** — a bot that is already running keeps the old code, and
`copper crew` starts only bots that are down. If setup printed a
`still run the OLD code` warning, kill those pids first:

```bash
kill <pids from the warning> && copper crew   # only if bots were running
python3 ~/copper/copper_mkt.py polish
```

Then test IN TELEGRAM (not the Termux shell — `/crew` there is just a missing
file): open any crew bot's chat and send `/crew` — the team card with buttons
comes back (it names today's featured portfolio build). Send `/sites` and the
bot replies with every build, one link each, plus the hub link.

**3. advertise the portfolio on the channel, on a timer** — every tick posts
the NEXT site in `PORTFOLIO` (name, blurb, link, hub link), walking all 47
in order and starting a fresh tour after the last one. The rotation state
lives in the shared db (`~/.copper/growth.db`, table `ads`), so restarts
keep their place. Default every 6h — `1440` makes it nightly. Add ONE bot as
channel admin first — channel → ManageChannel → Administrators → Add Bot.
The channel value is a public `@name` / `t.me/name` (or a private channel's
numeric `-100…` id pasted as CHANNEL) — the poster addresses Telegram with
the `@` restored, refuses invite links (`t.me/+…`, they can be joined, never
posted to), and prints the fix instead of failing quietly:

```bash
bash ~/copper-crew/copper-mkt-post.sh start 360   # 1440 = nightly
```

`copper-mkt-post.sh once [--repeat] | stop | status | log` do what they say
(stop is instant). `--repeat` starts the site tour over at build #1.
`bash ~/copper-crew/copper-mkt-setup.sh --revert` undoes every bot patch.

Other CLI modes (on the phone, after setup):

```bash
python3 ~/copper/copper_mkt.py sites    # the whole portfolio, name + link
python3 ~/copper/copper_mkt.py next     # which site the next tick advertises
python3 ~/copper/copper_mkt.py pic ~/twin-posts   # post one unseen Twin Studio pic
```

`pic` is the old Twin-Studio-photo poster, kept as a separate mode —
`copper-mkt-post.sh` itself now posts portfolio site ads.

## How the team-recruiting works

One shared sqlite db, `~/.copper/growth.db`, used by every patched bot:

- `/invite` → `https://t.me/<that-bot>?start=<code>`
- a friend landing on **any** crew bot through the link still credits you —
  that's the "as a team" part
- the recruiter gets a thank-you ping **from a bot they already started**,
  whichever crew bot the friend landed on
- `/team` shows your recruits, `/ranks` the leaderboard,
  `python3 ~/copper/copper_mkt.py stats` the totals

Anti-gaming: a code only counts for a **brand-new** user, and never for
yourself. The db is per-phone (no server), so counts are the phone's truth.

## Honest limits

- The phone half is **verified against PTB-faithful stubs, offline**:
  `selftest` (78 checks — codes, db, referrals, cards, captions, the
  portfolio list (47 rows, https urls, unique), the site-of-the-day pick
  (rotates by day and differs per bot), `/sites` message chunks (every site
  listed, each message <= Telegram's 4096 cap), token reads from real
  `.env`/`token.txt` fixtures on disk, a full drive of the /start deep-link
  handler, including the pre-initialize failure mode where a real bot's
  username/token raise before `run_polling`, chat_id addressing for every
  channel spelling, the built-in default channel + a placeholder `mkt.json`
  falling back to it while a real one overrides it, and a stubbed drive of
  the poster: `cmd_pic` records
  the exact chat_id that would reach Telegram, and `cmd_post` walks all 47
  sites in order, wraps into a new tour, honours `--repeat`, and refuses
  cleanly with no live token) runs green anywhere — including with a real
  `~/.copper/mkt.json` present (channel set or not); the patcher was
  verified against fixture bots (patch, idempotent re-run, revert,
  auto-revert). Nothing here has talked to Telegram from the repo — that
  happens on your phone at `copper crew` / `polish` / `post`.
- moneybot and Versus have dead tokens — they stay out until @BotFather
  reissues (add them back in `CREW` / `TOKEN_DIRS` in `copper_mkt.py`).
- Web referral codes live in the visitor's browser only (no backend on the
  app by design — the photo never leaves the browser). The bot referral db
  is where the real counting happens.
- `polish` overwrites each bot's *description* text (that's the point) but
  merges command lists; if a bot had hand-written about text you love, re-set
  it in @BotFather afterwards.

## Verify (repo side)

```bash
python3 copper_mkt.py selftest
bash -n copper-mkt-setup.sh && bash -n copper-mkt-post.sh
```

The app-side gate (`node growth/check_app.mjs` — inline JS parse + id
cross-check) stayed in twin-studio, next to the `index.html` it checks.
