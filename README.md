# Copper Crew — the crew markets yules's portfolio + channel

The **bots** (the Copper Army on your phone) sell two things and nothing
else: **yules's portfolio** — 52 sites, listed in `PORTFOLIO` in
`copper_mkt.py` (hub:
https://creativefactoryops-yules.github.io/force-folio-hub/) — and the
**channel** `@forcebuildyou` (https://t.me/forcebuildyou). No app link, no
"make your twin": the bots point at the portfolio and the channel.

`PORTFOLIO` is also the canonical seed for the hub page: the hub source lives in
[creativefactoryops-yules/force-folio-hub](https://github.com/creativefactoryops-yules/force-folio-hub)
(52-row `apps.json` + inline seed; rebuild with `python3 tools/build_seed.py` after
editing `PORTFOLIO`).

```
channel ◀──timed ads: next portfolio site── bots ──admin──▶ whole portfolio
bots ──/crew + /sites + /follow + profiles──▶ new users ──portfolio + channel
first /start ──crew relay card──▶ all six sibling bots (one tap each)
bots ──/invite + ?start= codes──▶ team recruiting across every bot
all bots ──/goal + milestones──▶ ONE shared follower goal + scoreboard
```

Everything here is **path-independent**: clone this repo to any directory
(`~/copper-crew` below is just the example) — no script assumes where the
clone lives. The runtime homes are unchanged: `~/copper/copper_mkt.py`
(where setup installs the module the bots import), `~/.copper/` (config +
the shared db).

## Phone side — get it there, then 3 pastes

The files live in this repo — they are **not on the phone** until you clone
it (running `bash copper-mkt-setup.sh` straight in `~` answers
`No such file or directory`). One paste (the repo is public — plain
`https://`, no credentials asked):

```bash
[ -d ~/copper-crew ] && git -C ~/copper-crew pull -q \
  || git clone https://github.com/creativefactoryops-yules/copper-crew.git ~/copper-crew
```

Then, from the clone (any path works — the lines below assume `~/copper-crew`):

**1. install + patch the bots** (adds `/crew /invite /team /ranks /share /sites /follow /goal` +
the referral catcher and the crew-relay `/start` payload to every
python-telegram-bot v20 bot; v13-style bots are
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
bot replies with every build, one link each, plus the hub link. Send
`/follow` (follow-the-channel button) and `/goal` (the shared scoreboard):

```bash
# the phone-side steps after a push — in this order
git -C ~/copper-crew pull
bash ~/copper-crew/copper-mkt-setup.sh       # kill the pids its warning names first if bots were running
copper crew                                  # starts the bots on the NEW code
python3 ~/copper/copper_mkt.py polish        # merges /follow + /goal into every bot's command list
bash ~/copper-crew/copper-mkt-post.sh start 360   # unchanged — timed portfolio ads
```

**3. advertise the portfolio on the channel, on a timer** — every tick posts
the NEXT site in `PORTFOLIO` (name, blurb, link, hub link), walking all 52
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
python3 ~/copper/copper_mkt.py stats    # users, invites, per-bot, + goal progress
```

`copper-mkt-post.sh` posts portfolio site ads — one site per tick, all 52 on
rotation. There is no photo poster any more: the pack markets the portfolio
and the channel only.

## The team loop — relay, follow, shared goal, milestones

Every patched bot adds these on top of the recruiting layer:

- **Crew Relay** — a new private user's FIRST `/start` on ANY crew bot gets
  one compact "the rest of the crew" card a few seconds later
  (`asyncio.get_running_loop().run_in_executor` + raw `tg()`, never
  JobQueue, never blocks the loop). Each inline URL button points at a
  sibling bot with `https://t.me/<sibling>?start=crew_<that user's own code>`
  (the current bot and empty usernames are skipped), plus one
  "follow the channel" button. Sent ONCE per user ever (`users.relay_sent`).
  The `crew_` payload is parsed by the group -1 `/start` catcher: it strips
  the prefix, decodes the code, records the user in `crew_members` and stays
  SILENT (the sibling bot's own greeting answers) — no referral, no
  "welcome back". A plain `yK7x2Q` payload keeps the old referral behaviour.
- **Follow funnel** — `/follow` replies with a one-tap follow-the-channel
  URL button (`channel_url()`); when the channel is unset or the doc
  placeholder, it says so and falls back to the portfolio link. Membership
  is verified with the Bot API `getChatMember` (the poster bot is a channel
  admin) and stored as `users.followed=1` — counted ONLY for
  `member` / `administrator` / `creator`. Any API failure degrades silently:
  the user never sees an error. (In list of `MKT_COMMANDS`, so `polish`
  merges `/follow` + `/goal` into every bot's command list.)
- **Team goal + scoreboard** — ONE shared goal, default **1000 followers**,
  overridable in `~/.copper/mkt.json` as `{"goal": 2500}` (a junk value
  silently falls back to 1000). `/goal` prints
  `crew goal: 412/1000 followers — 41%`, per-bot contribution and the top
  recruiters; `/crew` carries the same goal line once; `stats` prints it.
  Counting: confirmed channel followers (`followed=1` via `getChatMember`)
  where available, otherwise crew members = distinct users seen across
  **≥ 2 crew bots** (measurable from the db alone).
- **Milestones** — every 10% of the goal (10%, 20%, … 100%) the poster
  (`cmd_post`) or a confirming `/follow` check posts ONE short milestone
  line to the channel. Stored in the `milestones` table, so each fires
  exactly once — never twice; the poster's site rotation is unchanged.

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
The `crew_` relay payload never credits anyone (it only marks a crew member)
and a follow counts only when Telegram's `getChatMember` confirms it.

## Honest limits

- The phone half is **verified against PTB-faithful stubs, offline**:
  `selftest` (123 checks — codes, db, referrals, cards, captions, the
  portfolio list (52 rows, https urls, unique), the site-of-the-day pick
  (rotates by day and differs per bot), `/sites` message chunks (every site
  listed, each message <= Telegram's 4096 cap), token reads from real
  `.env`/`token.txt` fixtures on disk, a full drive of the /start deep-link
  handler, including the pre-initialize failure mode where a real bot's
  username/token raise before `run_polling`, the crew relay (once per user,
  sibling-button count, every URL carries `crew_<code>`, no self button,
  silent crew_ payload marks membership and creates no referral), the follow
  funnel (`/follow` text + button, placeholder fallback, `getChatMember`
  followed counting for member/admin/creator and not for left/restricted,
  silent API failure), the team goal (math 412/1000 = 41%, junk-goal
  fallback, db-only >=2-bot counting, per-bot, `/crew` line, `/goal` card,
  `stats` CLI), and milestones (set thresholds every 10%, fires once, never
  twice, `cmd_post` fires the milestone once without breaking rotation),
  chat_id addressing for every
  channel spelling, the built-in default channel + a placeholder `mkt.json`
  falling back to it while a real one overrides it, that the card/caption
  carry no twin-studio link, and a stubbed drive of the poster: `cmd_post`
  walks all 52 sites in order, wraps into a new tour, honours `--repeat`,
  and refuses cleanly with no live token) runs green anywhere — including
  with a real `~/.copper/mkt.json` present (channel set or not); the patcher was
  verified against fixture bots (patch, idempotent re-run, revert,
  auto-revert). Nothing here has talked to Telegram from the repo — that
  happens on your phone at `copper crew` / `polish` / `post`.
- moneybot and Versus have dead tokens — they stay out until @BotFather
  reissues (add them back in `CREW` / `TOKEN_DIRS` in `copper_mkt.py`).
- Recruiting counts live in the bot referral db (`~/.copper/growth.db`) —
  per-phone, no server.
- `polish` overwrites each bot's *description* text (that's the point) but
  merges command lists; if a bot had hand-written about text you love, re-set
  it in @BotFather afterwards.

## Verify (repo side)

```bash
python3 copper_mkt.py selftest
bash -n copper-mkt-setup.sh && bash -n copper-mkt-post.sh
```

No app is involved: the bots market the portfolio and the channel only.
