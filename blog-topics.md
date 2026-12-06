# Blog topic backlog

A scheduled agent publishes **one new post for every game, every day**. This
file is its instructions and its memory: the topic queue for each game and the
log of everything already published. Edit, reorder or delete queued topics
freely; the agent always takes the first one under each game.

## Games covered

The 12 game slugs from `content/apps.json`. StorySplit and AiPicDetect are
tools, not games, and get no daily post.

`VideoPoker`, `OmahaPoker`, `Blackjack21`, `BrasslightSlots`, `PokerVsDealer`,
`FivesAndThrees`, `BlackjackCoach`, `HoldemCoach`, `EightBallsPool`,
`BigBenBlocks`, `PinkSlipKings`, `ValleyRail`

When an app is added to `content/apps.json`, add it to this list and give it a
`### <Slug>` heading under Queued if it should get daily posts.

## The daily run

1. `git pull` on `main`. Note today's date (Asia/Jerusalem); every post written
   today carries it as `date` and `modified`.
   **Catch up first.** If `origin/blog-pending` exists, an earlier run wrote
   posts it could not publish. Merge it into `main` before writing anything
   new, set those posts' `date` and `modified` (and their lines in Published)
   to today, and take them through steps 4–7 together with today's posts. Their
   topics are already out of Queued; don't take them again. Once they are live,
   delete the branch (`git push origin --delete blog-pending`) and list them
   in the report as caught up.
2. **Refill any empty queue.** For each game whose `### <Slug>` list under
   Queued is empty, add 5 new topics to it (see *Choosing topics*). Never skip a
   game because its queue was empty.
3. **Write one post per game.** Take the first topic under each game. Write the
   12 posts in parallel with one subagent per game, each run on Sonnet 5.5 (`model: "sonnet"`); each subagent writes only
   its own `content/posts/<slug>.html` and must not touch any other file. Give
   each one the topic, the app's entry from `content/apps.json`, the path to
   `content/play/<Slug>.json`, two existing posts to copy markup from, and the
   rules in this file.
4. **Review every post** against *Rules for every post* before keeping it. A
   post that fails and can't be fixed in one pass is deleted, and its topic
   stays at the top of the queue for tomorrow. Shipping 11 good posts beats
   shipping 12 with one bad one.
5. **Update this file.** Remove each published topic from Queued and add a line
   to the top of Published: `- <date> — <title> — <App> — \`<slug>\``.
6. **Translate what is new.** Every new post's text must be in every language
   the site publishes, or the build drops those pages. Run
   `python3 tools/translate.py --audit` to see what each language is missing.
   For each language that has a memory file, give one **Haiku 5.5** subagent
   (`model: "haiku"`) the missing English strings and the target language; it
   writes its output to a scratch file only, never into the repo. Merge those
   files into `content/i18n/<code>.json` yourself, check every key is present
   and non-empty, and run `python3 tools/translate.py --prune` only when stale
   text needs dropping. Languages with no memory file yet are not started by
   the daily run; see *Languages* below.
7. Run `python3 build.py && python3 tools/check.py`. Fix anything it reports.
8. Commit everything in one commit (`feat: daily blog posts for <date>`), push
   to `main`, and wait for the *Deploy site to GitHub Pages* action to finish.
   Then fetch two or three of the new URLs on `https://michaelorlov.com/blog/`
   and confirm they return 200.
9. Report: each game with the title and URL of its new post, any game that got
   no post and why, and any queue that was refilled.

**If the run can't publish** (offline, push rejected twice, or a build/check
failure it can't fix), don't throw the work away and don't push to `main`.
Commit it as in step 7 and push that commit to the `blog-pending` branch
instead (`git push -u origin HEAD:blog-pending`; only `main` deploys). Report
what blocked it. The next run publishes it first, under *Catch up first*.

## How a post is built

The blog covers every Orlov Games app. A post is one file and nothing else:

1. Create `content/posts/<slug>.html`. The slug becomes the URL
   (`https://michaelorlov.com/blog/<slug>.html`), so never rename a published
   one, and never reuse an existing file name.
2. Start it with the JSON front matter block used by every existing post:
   `title`, `date`, `modified`, `app`, `description`, `summary`, `standfirst`.
   `app` is the game's slug. It files the post under `/blog/<App>/` and lists
   it on that app's page. Add `seo_title` or `seo_description` only when the
   title or description breaks the length rule below.
3. Below the front matter, write the article body. Copy an existing post for
   the markup, and end with a `post-foot` block that links to the app page
   (`/<Slug>/`).
   - **Live app:** add the Play button, copied from an existing post, with
     `href="https://play.google.com/store/apps/details?id=<package>"`.
   - **App in testing** (`"status": "testing"`: ValleyRail):
     no Play button. Its listing is not public, so link only to `/<Slug>/`
     and say it is in closed testing.
4. **Add one chart or diagram** where a number has a shape: a curve, a
   ranking, a layout. Wrap it in `<figure class="chart">` with a
   `<figcaption>` that says what it shows. For a ranked list of values use the
   `.bars` HTML markup (see `blackjack-3-to-2-payout.html`); for a curve or a
   diagram use inline SVG with `viewBox="0 0 400 …"`, `role="img"` and an
   `aria-label` (see `holdem-pot-odds.html`, `eight-ball-rules-explained.html`).
   Colours come from `--chart-accent` (the one value the post is about) and
   `--chart-base`; label every value directly so colour is never the only cue.
   Every figure must be built from numbers already checked in the post.
5. The blog index, the per-app pages, the home page, the sitemap and the
   JSON-LD all update on their own when the site builds. Don't edit any of
   them by hand.

## Languages

The site is in English plus the languages whose memory file exists in
`content/i18n/` (today: es, fr, de, pt-BR, ja, ru). Each page is published in a
language only when that language covers all of its text, so a language that
has only part of the site translated gets none of the new posts.

Starting a new language is a separate job, not a daily-run step: the whole
site (about 2,600 strings) has to be translated first. Do it only when asked,
one language at a time, by Haiku 5.5 subagents writing scratch files that are
merged into the memory, and report the cost of the run before starting.

## Choosing topics

When a game's queue runs out, the agent writes 5 new topics for it. A good
topic:

- Answers a question a player of that game would really search for: a rule,
  a scoring detail, a strategy decision, the maths behind a choice, a common
  mistake, how the real-world game or sport works.
- Can be backed by established rules, maths or physics, or by something the
  app's Play listing (`content/play/<Slug>.json`) states. Nothing that depends
  on guessing what the app does.
- Is not a near-duplicate of any title in Published, **across every app**.
  Blackjack21 and BlackjackCoach, and HoldemCoach, OmahaPoker, PokerVsDealer
  and VideoPoker, overlap heavily. Give each its own angle rather than writing
  the same post twice.
- Is one line, phrased as the post's working title.

## Rules for every post

- 700–1,100 words. Long enough to answer the question properly, short enough
  that every paragraph earns its place.
- It must teach something checkable: a number, a rule, an ordering, a
  distinction. If the post could be written without knowing anything about
  the game it covers, it is not worth publishing.
- No invented statistics. Established game maths (paytable returns, hand
  frequencies, odds, strategy orderings, scoring rules, physics) is fine from
  knowledge. Anything about the app itself (features, modes, levels, chip
  amounts, rules variants) must be stated in `content/play/<Slug>.json` or on
  the app page. If it isn't there, don't claim it.
- Never imply that chips or coins have cash value, or that any game is
  gambling. Casino-style apps are free practice games with no real money.
- British-ish plain English, in the same voice as the existing posts: direct,
  no hype, no "in today's fast-paced world", no rhetorical questions as
  openers.
- Link to other posts for the same app where they genuinely help.
- **Lengths that search results allow.** Keep `title` at 60 characters or
  fewer and `description` between 70 and 160. If the natural title or
  description is longer, keep it and add a shorter `seo_title` or
  `seo_description` beside it — that one is what the `<title>` and the meta
  description use, while the long version still appears on listing pages and
  in the JSON-LD. `python3 tools/check.py` fails the build otherwise.
- One `<h1>` per post (the build writes it from `title`, so don't add another),
  and every `<img>` in the body needs `alt`, `width` and `height`.

## Queued

Take the first topic under each game. Each post's `app` field is the heading
it came from. An empty list means the next run writes 5 new topics for it.

### VideoPoker


### OmahaPoker


### Blackjack21


### BrasslightSlots


### PokerVsDealer


### FivesAndThrees


### BlackjackCoach


### HoldemCoach


### EightBallsPool


### BigBenBlocks


### PinkSlipKings


### ValleyRail



## Published

- 2026-12-06 — Set of kings in Omaha: why a hidden set is the best flop — OmahaPoker — `omaha-set-of-kings-hidden-set`
- 2026-12-05 — Can you read this Omaha board? A wheel hidden in 3-T-2-T — OmahaPoker — `omaha-board-quiz-wheel-straight`
- 2026-11-25 — Why Jacks or Better pays nothing on a low pair — VideoPoker — `jacks-or-better-low-pair-pays-nothing`
- 2026-11-25 — Position in PLO: why acting last is worth more — OmahaPoker — `omaha-position-acting-last`
- 2026-11-25 — Vingt-et-un to blackjack: where the game came from — Blackjack21 — `blackjack-vingt-et-un-origins`
- 2026-11-25 — Why a slot counts a win up instead of showing it at once — BrasslightSlots — `slot-win-count-up`
- 2026-11-25 — How often the dealer's five cards make a pair — PokerVsDealer — `dealer-five-cards-pair-odds`
- 2026-11-25 — The going-out bonus in Fives and Threes: what finishing is worth — FivesAndThrees — `fives-and-threes-going-out-bonus`
- 2026-11-25 — What basic strategy is worth against playing by feel — BlackjackCoach — `basic-strategy-vs-playing-by-feel`
- 2026-11-25 — Ranges, not hands: counting what an opponent holds — HoldemCoach — `holdem-ranges-not-hands`
- 2026-11-25 — Overhead or aiming view: how a 3D pool game maps a stance — EightBallsPool — `pool-overhead-and-aiming-views`
- 2026-11-25 — Reading the board: counting the space you have left — BigBenBlocks — `block-puzzle-counting-space-left`
- 2026-11-25 — Test and Tune: why a practice run beats a race for learning — PinkSlipKings — `test-and-tune-practice-runs`
- 2026-11-25 — Branch lines and junctions: how a network grows — ValleyRail — `railway-branch-lines-and-junctions`
- 2026-11-24 — Strategy hints: why a suggested hold is worth checking — VideoPoker — `video-poker-strategy-hints`
- 2026-11-24 — Pot-Limit or No-Limit: what the cap changes in Omaha — OmahaPoker — `omaha-pot-limit-vs-no-limit`
- 2026-11-24 — Burn cards and the cut card: what they do to a shoe — Blackjack21 — `blackjack-burn-and-cut-cards`
- 2026-11-24 — Login streaks and daily wheels: how a free slot paces play — BrasslightSlots — `slot-daily-wheel-and-streaks`
- 2026-11-24 — Forging a card: is a fresh card worth the ante? — PokerVsDealer — `poker-vs-dealer-forging-a-card`
- 2026-11-24 — What a good Fives and Threes average score per hand is — FivesAndThrees — `fives-and-threes-average-score-per-hand`
- 2026-11-24 — Side counts: what Hi-Lo leaves out — BlackjackCoach — `blackjack-side-counts`
- 2026-11-24 — The check-raise: raising after you have already checked — HoldemCoach — `holdem-check-raise`
- 2026-11-24 — Cloth, nap and humidity: why a pool table plays differently — EightBallsPool — `pool-cloth-nap-and-humidity`
- 2026-11-24 — Daily Challenge streaks and the monthly calendar — BigBenBlocks — `block-puzzle-daily-challenge-streaks`
- 2026-11-24 — Elimination ladders: how a drag racing tournament is run — PinkSlipKings — `drag-racing-elimination-ladders`
- 2026-11-24 — Axle load: what limits how heavy a wagon can be — ValleyRail — `railway-axle-load`
- 2026-11-23 — What one wrong hold per hundred hands costs — VideoPoker — `video-poker-cost-of-one-wrong-hold`
- 2026-11-23 — A third card of one suit adds nothing in Omaha — OmahaPoker — `omaha-third-card-of-a-suit`
- 2026-11-23 — Why you never hit a hard 17 — Blackjack21 — `blackjack-never-hit-hard-17`
- 2026-11-23 — Five million coins: what a big starting balance is for — BrasslightSlots — `slot-five-million-coin-start`
- 2026-11-23 — Two contests from one hand: the dealer and the table pot — PokerVsDealer — `poker-vs-dealer-two-contests`
- 2026-11-23 — Two ends, no spinner: the shape of a Fives and Threes line — FivesAndThrees — `fives-and-threes-line-shape`
- 2026-11-23 — Counting down a deck: the drill that proves your count — BlackjackCoach — `blackjack-counting-down-a-deck`
- 2026-11-23 — Slow playing: when not betting a strong hand pays — HoldemCoach — `holdem-slow-playing`
- 2026-11-23 — Miscues and massé: when the cue tip slips — EightBallsPool — `pool-miscues-and-masse`
- 2026-11-23 — Why a fixed piece sequence makes a block puzzle solvable — BigBenBlocks — `block-puzzle-fixed-piece-sequence`
- 2026-11-23 — Drivetrain loss: why the wheels see less than the dyno — PinkSlipKings — `drag-racing-drivetrain-loss`
- 2026-11-23 — Marshalling yards: how a freight train is put together — ValleyRail — `railway-marshalling-yards`
- 2026-11-22 — The 32 ways to hold five cards, and why that is the game — VideoPoker — `video-poker-32-ways-to-hold`
- 2026-11-22 — How many four-card Omaha hands there are, and why it matters — OmahaPoker — `omaha-how-many-four-card-hands`
- 2026-11-22 — The odds of being dealt a natural blackjack — Blackjack21 — `blackjack-odds-of-a-natural`
- 2026-11-22 — Free spins and retriggers: how a bonus round extends itself — BrasslightSlots — `slot-free-spins-and-retriggers`
- 2026-11-22 — Bailing out: when recovering half your committed chips is right — PokerVsDealer — `poker-vs-dealer-bailing-out`
- 2026-11-22 — Targets of 61, 121, 181 and 241: how match length changes play — FivesAndThrees — `fives-and-threes-match-targets`
- 2026-11-22 — The order to learn the basic strategy chart in — BlackjackCoach — `blackjack-strategy-chart-learning-order`
- 2026-11-22 — Stack depth: why 20 big blinds plays differently from 100 — HoldemCoach — `holdem-stack-depth`
- 2026-11-22 — Frozen balls and cushion shots: the hardest in pool — EightBallsPool — `pool-frozen-balls-and-cushion-shots`
- 2026-11-22 — Block shapes and how often each one fits — BigBenBlocks — `block-puzzle-block-shapes`
- 2026-11-22 — Air density: why a car runs quicker on a cold night — PinkSlipKings — `drag-racing-air-density`
- 2026-11-22 — Headway: how many trains a single line can carry — ValleyRail — `railway-headway-line-capacity`
- 2026-11-21 — Expected value: how the right hold is chosen — VideoPoker — `video-poker-expected-value-holds`
- 2026-11-21 — The nuts in Omaha: why someone usually has them — OmahaPoker — `omaha-the-nuts`
- 2026-11-21 — Beat the Dealer: how basic strategy was worked out — Blackjack21 — `blackjack-beat-the-dealer-history`
- 2026-11-21 — Why five reels beat three for ways to win — BrasslightSlots — `slot-five-reels-vs-three`
- 2026-11-21 — Picking a kicker before the dealer draws — PokerVsDealer — `poker-vs-dealer-picking-a-kicker`
- 2026-11-21 — The double-blank: the hardest tile to place — FivesAndThrees — `fives-and-threes-double-blank`
- 2026-11-21 — When a 16 is not just a 16 — BlackjackCoach — `blackjack-composition-dependent-16`
- 2026-11-21 — Fold equity: why a bet can win two ways — HoldemCoach — `holdem-fold-equity`
- 2026-11-21 — Position play: thinking two shots ahead — EightBallsPool — `pool-position-play`
- 2026-11-21 — Combos and chains on a 9x9 grid — BigBenBlocks — `block-puzzle-combos-and-chains`
- 2026-11-21 — Drag slicks: soft, wide and wrinkled — PinkSlipKings — `drag-slicks-tyre-design`
- 2026-11-21 — Why a railway station is put where it is — ValleyRail — `where-a-railway-station-goes`
- 2026-10-27 — Holding a lone deuce in Deuces Wild — VideoPoker — `deuces-wild-lone-deuce`
- 2026-10-27 — Sit and Go payouts: what a 50/30/20 split means for your play — OmahaPoker — `omaha-sit-and-go-50-30-20-payouts`
- 2026-10-27 — Five-card Charlie: a house rule and what it would be worth — Blackjack21 — `blackjack-five-card-charlie`
- 2026-10-27 — Stacked symbols: why they make wins rarer but bigger — BrasslightSlots — `slot-stacked-symbols`
- 2026-10-27 — The dead man's hand: aces and eights and other named hands — PokerVsDealer — `dead-mans-hand-named-hands`
- 2026-10-27 — Fives and Threes with partners: the four-player game — FivesAndThrees — `fives-and-threes-partners-four-player`
- 2026-10-27 — Betting with the count: how a true-count bet ramp works — BlackjackCoach — `blackjack-true-count-bet-ramp`
- 2026-10-27 — Minimum defence frequency: what a bet size asks you to call — HoldemCoach — `holdem-minimum-defence-frequency`
- 2026-10-27 — Bridge, stance and a straight stroke: cueing basics — EightBallsPool — `pool-bridge-stance-straight-stroke`
- 2026-10-27 — Reduced motion: why some players switch animations off — BigBenBlocks — `block-puzzle-reduced-motion`
- 2026-10-27 — Boost pressure: what a pound of boost adds — PinkSlipKings — `boost-pressure-what-a-pound-adds`
- 2026-10-27 — Diesel or electric: how modern trains get their power — ValleyRail — `diesel-or-electric-trains`
- 2026-10-26 — Penalty cards: when a discard changes the right hold — VideoPoker — `video-poker-penalty-cards`
- 2026-10-26 — Blockers in Omaha: what holding the nut card tells you — OmahaPoker — `omaha-blockers-nut-card`
- 2026-10-26 — Where blackjack's house edge comes from, rule by rule — Blackjack21 — `blackjack-house-edge-rule-by-rule`
- 2026-10-26 — From one-armed bandit to video slot: a short history — BrasslightSlots — `slot-history-one-armed-bandit-to-video`
- 2026-10-26 — Trips, boats and wheels: poker's hand nicknames explained — PokerVsDealer — `poker-hand-nicknames`
- 2026-10-26 — Long suits: why many of one number controls the line — FivesAndThrees — `fives-and-threes-long-suits`
- 2026-10-26 — Deck penetration: why a count needs cards dealt — BlackjackCoach — `blackjack-deck-penetration`
- 2026-10-26 — Continuation bets: why the preflop raiser bets the flop — HoldemCoach — `holdem-continuation-bets`
- 2026-10-26 — Pool and snooker: how the two games differ — EightBallsPool — `pool-and-snooker-differences`
- 2026-10-26 — Tap to place: playing a block puzzle without dragging — BigBenBlocks — `block-puzzle-tap-to-place`
- 2026-10-26 — Drag racing classes: from bracket racing to Top Fuel — PinkSlipKings — `drag-racing-classes`
- 2026-10-26 — Why trains can't stop quickly: braking distance explained — ValleyRail — `why-trains-cant-stop-quickly`
- 2026-10-25 — Two pair in Double Bonus Poker: why it pays only even money — VideoPoker — `double-bonus-two-pair-even-money`
- 2026-10-25 — Rundowns: why connected four-card hands play well in PLO — OmahaPoker — `omaha-rundowns`
- 2026-10-25 — Doubling down: one card, twice the bet — Blackjack21 — `blackjack-doubling-down-one-card`
- 2026-10-25 — How a random number generator picks each spin — BrasslightSlots — `rng-picks-each-slot-spin`
- 2026-10-25 — Pat hands: how often five cards need no exchange — PokerVsDealer — `pat-hands-no-exchange-needed`
- 2026-10-25 — Heavy tiles: when to get rid of high-spot dominoes — FivesAndThrees — `heavy-tiles-high-spot-dominoes`
- 2026-10-25 — Stiff hands against a 2 to 6: why you stand on 13 to 16 — BlackjackCoach — `stiff-hands-stand-13-to-16`
- 2026-10-25 — Three-betting: when to re-raise instead of calling — HoldemCoach — `holdem-three-bet-or-call`
- 2026-10-25 — Pocket geometry: why a fast ball misses a pocket it should make — EightBallsPool — `pool-pocket-geometry`
- 2026-10-25 — Westminster to Piccadilly: the places behind the levels — BigBenBlocks — `westminster-to-piccadilly-london-places`
- 2026-10-25 — Eighth mile or quarter mile: how the two distances compare — PinkSlipKings — `eighth-mile-or-quarter-mile`
- 2026-10-25 — Light rail and trams: how they differ from main-line trains — ValleyRail — `light-rail-and-trams-vs-main-line-trains`
- 2026-10-24 — How often each hand lands in Jacks or Better — VideoPoker — `jacks-or-better-hand-frequencies`
- 2026-10-24 — Counterfeiting in Omaha Hi-Lo: when the board kills your low — OmahaPoker — `omaha-hi-lo-counterfeiting`
- 2026-10-24 — Why the player acts first, and why that is the house's edge — Blackjack21 — `blackjack-player-acts-first`
- 2026-10-24 — Turbo and auto spin: what speed changes and what it doesn't — BrasslightSlots — `slot-turbo-and-auto-spin`
- 2026-10-24 — Break-even odds: what a 3-to-1 payout needs you to win — PokerVsDealer — `poker-break-even-odds-3-to-1`
- 2026-10-24 — Fives and Threes against All Fives: two ways to score — FivesAndThrees — `fives-and-threes-vs-all-fives`
- 2026-10-24 — Small pairs: when to split twos, threes, fours and sixes — BlackjackCoach — `blackjack-small-pairs-splitting`
- 2026-10-24 — The blinds and the button: how forced bets drive the action — HoldemCoach — `holdem-blinds-and-button`
- 2026-10-24 — Safety play: when not potting is the better shot — EightBallsPool — `pool-safety-play`
- 2026-10-24 — Inside the Great Clock: how pennies keep Big Ben on time — BigBenBlocks — `big-ben-great-clock-pennies`
- 2026-10-24 — Weight transfer: why a car squats at the launch — PinkSlipKings — `drag-racing-weight-transfer`
- 2026-10-24 — Level crossings: how automatic barriers know a train is coming — ValleyRail — `level-crossings-how-barriers-work`
- 2026-10-23 — Throwing all five away: when Jacks or Better says redraw — VideoPoker — `video-poker-discard-all-five`
- 2026-10-23 — Five-Card Omaha: what a fifth hole card changes — OmahaPoker — `five-card-omaha`
- 2026-10-23 — Soft and hard hands: how an ace changes value mid-hand — Blackjack21 — `blackjack-soft-and-hard-hands`
- 2026-10-23 — Left to right: why a ways win must start on reel one — BrasslightSlots — `slot-ways-left-to-right`
- 2026-10-23 — Card removal: how the cards you can see change your odds — PokerVsDealer — `poker-card-removal`
- 2026-10-23 — Starting with 6, 7, 8 or 9 tiles: what hand size changes — FivesAndThrees — `fives-and-threes-hand-size`
- 2026-10-23 — Doubling 9, 10 and 11: the hard totals worth doubling — BlackjackCoach — `blackjack-doubling-9-10-11`
- 2026-10-23 — 1,326 starting hands, 169 types: counting Hold'em combos — HoldemCoach — `holdem-1326-starting-hands`
- 2026-10-23 — Combination shots: potting one ball off another — EightBallsPool — `pool-combination-shots`
- 2026-10-23 — Midnight UK time: GMT, BST and when the clocks change — BigBenBlocks — `uk-midnight-gmt-and-bst`
- 2026-10-23 — The 60-foot time: why the first 18 metres decide a run — PinkSlipKings — `drag-racing-60-foot-time`
- 2026-10-23 — Railway time: how trains standardised the clocks — ValleyRail — `railway-time-standard-clocks`
- 2026-10-22 — Why the fifth coin matters: the royal flush bonus at max bet — VideoPoker — `video-poker-fifth-coin-royal-bonus`
- 2026-10-22 — Danglers: why a disconnected fourth card weakens a hand — OmahaPoker — `omaha-danglers`
- 2026-10-22 — The dealer's peek: why blackjack is checked before you play — Blackjack21 — `blackjack-dealer-peek`
- 2026-10-22 — What a multiplier does to a ways-to-win payout — BrasslightSlots — `slot-multipliers-ways-to-win`
- 2026-10-22 — Five-card draw: where the oldest form of poker came from — PokerVsDealer — `five-card-draw-history`
- 2026-10-22 — Playing to 61: how pub dominoes borrowed the cribbage board — FivesAndThrees — `fives-and-threes-playing-to-61`
- 2026-10-22 — The Illustrious 18: count-based plays worth learning first — BlackjackCoach — `illustrious-18-index-plays`
- 2026-10-22 — Dirty outs: discounting cards that also help your opponent — HoldemCoach — `holdem-dirty-outs`
- 2026-10-22 — Pool table sizes: 7, 8 and 9-foot tables compared — EightBallsPool — `pool-table-sizes-compared`
- 2026-10-22 — Undo, hints, rotate and bomb: when a puzzle aid is worth it — BigBenBlocks — `block-puzzle-undo-hints-rotate-bomb`
- 2026-10-22 — Racing for pink slips: where the name came from — PinkSlipKings — `racing-for-pink-slips`
- 2026-10-22 — Tunnel or cutting: how engineers take a line through a hill — ValleyRail — `railway-tunnel-or-cutting`
- 2026-10-21 — Suited high cards: when two beat three in Jacks or Better — VideoPoker — `jacks-or-better-suited-high-cards`
- 2026-10-21 — Quartering in Omaha Hi-Lo: how half a pot can lose chips — OmahaPoker — `omaha-hi-lo-quartering`
- 2026-10-21 — Pushes in blackjack: what happens when you tie the dealer — Blackjack21 — `blackjack-pushes-tie-the-dealer`
- 2026-10-21 — Reel strips and stops: where a slot's reels land — BrasslightSlots — `slot-reel-strips-and-stops`
- 2026-10-21 — Why no suit outranks another in poker — PokerVsDealer — `why-no-suit-outranks-another`
- 2026-10-21 — Drawing from the boneyard in Fives and Threes — FivesAndThrees — `fives-and-threes-drawing-from-the-boneyard`
- 2026-10-21 — Never split tens: why a 20 beats two fresh hands — BlackjackCoach — `never-split-tens`
- 2026-10-21 — Set mining: the odds of flopping a set with a pocket pair — HoldemCoach — `holdem-set-mining`
- 2026-10-21 — The physics of the break: momentum through a rack — EightBallsPool — `pool-physics-of-the-break`
- 2026-10-21 — Edges first: where to place pieces on a 9x9 grid — BigBenBlocks — `block-puzzle-edges-first`
- 2026-10-21 — Turbo or supercharger: two ways to force air in — PinkSlipKings — `turbo-or-supercharger`
- 2026-10-21 — Coned wheels: how a train steers itself round a curve — ValleyRail — `coned-wheels-how-a-train-steers`
- 2026-10-20 — Holding two pair in Jacks or Better: what the draw is worth — VideoPoker — `jacks-or-better-holding-two-pair`
- 2026-10-20 — Paired boards in Omaha: when the nut flush loses to a full house — OmahaPoker — `omaha-paired-boards-nut-flush`
- 2026-10-20 — Dealer stands on soft 17: what the rule changes for you — Blackjack21 — `dealer-stands-on-soft-17`
- 2026-10-20 — Near misses: why a symbol just off the line counts for nothing — BrasslightSlots — `slot-near-misses`
- 2026-10-20 — Three of a kind: exchange one card or two? — PokerVsDealer — `three-of-a-kind-draw-one-or-two`
- 2026-10-20 — Blocking in Fives and Threes: playing to deny a score — FivesAndThrees — `fives-and-threes-blocking`
- 2026-10-20 — Splitting nines: why you stand on 18 against a 7 — BlackjackCoach — `splitting-nines-against-a-7`
- 2026-10-20 — Dominated hands: why ace-nine struggles against ace-king — HoldemCoach — `holdem-dominated-hands`
- 2026-10-20 — Bank shots: angle in, angle out, and where it fails — EightBallsPool — `pool-bank-shots`
- 2026-10-20 — Keeping a 3x3 box empty: room for the awkward piece — BigBenBlocks — `block-puzzle-keep-a-3x3-box-empty`
- 2026-10-20 — Why drag racers do a burnout before every run — PinkSlipKings — `why-drag-racers-do-a-burnout`
- 2026-10-20 — Single track and passing loops: running trains both ways — ValleyRail — `single-track-and-passing-loops`
- 2026-10-19 — Four to a royal: when to break a made flush or straight — VideoPoker — `four-to-a-royal-breaking-a-flush-or-straight`
- 2026-10-19 — Double-suited hands: what two suits add before the flop — OmahaPoker — `omaha-double-suited-hands`
- 2026-10-19 — Why tens make up almost a third of a blackjack deck — Blackjack21 — `blackjack-why-tens-are-a-third-of-the-deck`
- 2026-10-19 — Hit frequency: why most slot wins are smaller than the bet — BrasslightSlots — `slot-hit-frequency`
- 2026-10-19 — Two pair on the draw: how often it becomes a full house — PokerVsDealer — `two-pair-on-the-draw-full-house-odds`
- 2026-10-19 — Every scoring end total in Fives and Threes, 3 to 20 — FivesAndThrees — `fives-and-threes-every-scoring-total`
- 2026-10-19 — Doubling soft hands: ace-two to ace-seven explained — BlackjackCoach — `doubling-soft-hands-ace-two-to-ace-seven`
- 2026-10-19 — Suited or offsuit: how much a matching suit adds in Hold'em — HoldemCoach — `holdem-suited-vs-offsuit`
- 2026-10-19 — Throw: why cut shots need a touch of overcut — EightBallsPool — `pool-throw-and-overcut`
- 2026-10-19 — Playing Time Attack: block puzzle choices against a clock — BigBenBlocks — `block-puzzle-time-attack`
- 2026-10-19 — Power-to-weight ratio: why a lighter car runs quicker — PinkSlipKings — `power-to-weight-ratio`
- 2026-10-19 — How a steam locomotive turns coal into motion — ValleyRail — `how-a-steam-locomotive-works`
- 2026-10-18 — Low pair or four to a flush: the Jacks or Better call — VideoPoker — `jacks-or-better-low-pair-vs-four-flush`
- 2026-10-18 — Why pocket aces are weaker in Omaha than in Hold'em — OmahaPoker — `omaha-aces-weaker-than-holdem`
- 2026-10-18 — Other players at the table: do their cards hurt you? — Blackjack21 — `blackjack-other-players-cards`
- 2026-10-18 — Scatter symbols: the odds of three on five reels — BrasslightSlots — `slot-scatter-symbol-odds`
- 2026-10-18 — Drawing one card to a flush: nine outs from 47 cards — PokerVsDealer — `drawing-one-card-to-a-flush`
- 2026-10-18 — Inside a double-six set: 28 tiles and 168 spots — FivesAndThrees — `double-six-set-28-tiles`
- 2026-10-18 — Hard 16 against a dealer 10: why hitting is the lesser evil — BlackjackCoach — `hard-16-against-a-10`
- 2026-10-18 — Implied odds: when a call pays off on later streets — HoldemCoach — `holdem-implied-odds`
- 2026-10-18 — The 30-degree rule for a rolling cue ball — EightBallsPool — `pool-30-degree-rule`
- 2026-10-18 — Big Ben is a bell: the facts behind the name — BigBenBlocks — `big-ben-is-a-bell`
- 2026-10-18 — The Christmas tree: pro tree and sportsman tree starts — PinkSlipKings — `drag-racing-christmas-tree`
- 2026-10-18 — Standard gauge: why most railways run on 1,435 mm — ValleyRail — `why-standard-gauge-is-1435-mm`
- 2026-10-17 — The order to learn video poker variants in — VideoPoker — `video-poker-variants-learning-order`
- 2026-10-17 — Why the second-best flush is a trap in Omaha — OmahaPoker — `omaha-second-best-flush`
- 2026-10-17 — Twenty-one, pontoon and blackjack: how the games differ — Blackjack21 — `twenty-one-pontoon-and-blackjack`
- 2026-10-17 — How a pick bonus works, and why the picks are already decided — BrasslightSlots — `how-a-pick-bonus-works`
- 2026-10-17 — Is the ace high or low? The ace in five-card poker — PokerVsDealer — `ace-high-or-low-in-poker`
- 2026-10-17 — Counting tiles in Fives and Threes: what they cannot hold — FivesAndThrees — `fives-and-threes-counting-tiles`
- 2026-10-17 — Hard 12 against a 2 or 3: why basic strategy says hit — BlackjackCoach — `hard-12-against-2-or-3`
- 2026-10-17 — Pocket pair against two overcards: the coin flip that isn't — HoldemCoach — `holdem-pair-vs-overcards`
- 2026-10-17 — The 90-degree rule: where the cue ball goes after a stun shot — EightBallsPool — `pool-90-degree-rule`
- 2026-10-17 — Shapes as well as colours: block puzzles for colour-blind players — BigBenBlocks — `block-puzzles-for-colour-blind-players`
- 2026-10-17 — When to shift: why the best shift point is past peak torque — PinkSlipKings — `best-shift-point-past-peak-torque`
- 2026-10-17 — Railway towns: how a station made a village grow — ValleyRail — `railway-towns-how-a-station-made-a-village-grow`
- 2026-10-16 — Three of a kind: how each video poker variant treats it — VideoPoker — `three-of-a-kind-across-variants`
- 2026-10-16 — Wraps: how an Omaha straight draw can have 20 outs — OmahaPoker — `omaha-wrap-straight-draws`
- 2026-10-16 — What a six-deck shoe changes compared with a single deck — Blackjack21 — `six-deck-shoe-vs-single-deck`
- 2026-10-16 — Slot RTP and volatility: what each number measures — BrasslightSlots — `slot-rtp-and-volatility`
- 2026-10-16 — Breaking ties in five-card poker: high cards and split pots — PokerVsDealer — `five-card-poker-tie-breaks`
- 2026-10-16 — Doubles at an open end in Fives and Threes — FivesAndThrees — `fives-and-threes-doubles-at-open-ends`
- 2026-10-16 — Late surrender: the hands worth giving up on — BlackjackCoach — `blackjack-late-surrender`
- 2026-10-16 — Reading the board: the best five cards from seven — HoldemCoach — `holdem-best-five-from-seven`
- 2026-10-16 — Aiming with the ghost ball: cut angle and ball overlap — EightBallsPool — `ghost-ball-aiming`
- 2026-10-16 — From Tetris to Sudoku: where the 9x9 block puzzle comes from — BigBenBlocks — `block-puzzle-from-tetris-to-sudoku`
- 2026-10-16 — Horsepower and torque: how to read a dyno chart — PinkSlipKings — `reading-a-dyno-chart`
- 2026-10-16 — How railway bridges carry a load: four designs — ValleyRail — `how-railway-bridges-carry-a-load`
- 2026-10-15 — Why practising video poker offline teaches more — VideoPoker — `why-practise-video-poker-offline`
- 2026-10-15 — How a low hand is made in Omaha Hi-Lo, and what 8 or better means — OmahaPoker — `omaha-hi-lo-eight-or-better`
- 2026-10-15 — Splitting pairs: why you always split aces and eights — Blackjack21 — `blackjack-always-split-aces-and-eights`
- 2026-10-15 — Why a slot is never due: independent spins explained — BrasslightSlots — `why-a-slot-is-never-due`
- 2026-10-15 — The odds of improving a pair when you exchange cards — PokerVsDealer — `odds-of-improving-a-pair-on-the-draw`
- 2026-10-15 — Choosing your opening tile in Fives and Threes — FivesAndThrees — `fives-and-threes-opening-tile`
- 2026-10-15 — Insurance: why it loses unless you are counting — BlackjackCoach — `blackjack-insurance-explained`
- 2026-10-15 — Why position matters: one hand from an early and a late seat — HoldemCoach — `holdem-why-position-matters`
- 2026-10-15 — Cue-ball spin explained: topspin, backspin and sidespin — EightBallsPool — `cue-ball-spin-explained`
- 2026-10-15 — Holes and islands: why a fragmented board ends a block puzzle — BigBenBlocks — `block-puzzle-holes-and-islands`
- 2026-10-15 — Launch RPM: between wheelspin and bogging down — PinkSlipKings — `drag-racing-launch-rpm`
- 2026-10-15 — From coal mine to power station: how freight chains work — ValleyRail — `how-freight-chains-work`
- 2026-10-14 — What a machine's hold percentage does and does not tell you — VideoPoker — `video-poker-hold-percentage`
- 2026-10-14 — How to work out a pot-sized bet in Pot-Limit Omaha — OmahaPoker — `pot-limit-omaha-pot-sized-bet`
- 2026-10-14 — How the dealer plays, and how often each up-card busts — Blackjack21 — `blackjack-dealer-bust-rates`
- 2026-10-14 — How a wild changes the count on a ways-to-win slot — BrasslightSlots — `wilds-on-a-ways-to-win-slot`
- 2026-10-14 — Why a flush beats a straight: the rankings follow the odds — PokerVsDealer — `why-a-flush-beats-a-straight`
- 2026-10-14 — Why 15 is the best total in Fives and Threes — FivesAndThrees — `fives-and-threes-why-15-scores-best`
- 2026-10-14 — Soft 18: how to play ace-seven against every dealer card — BlackjackCoach — `soft-18-ace-seven-strategy`
- 2026-10-14 — The rule of 2 and 4 in Hold'em, and where it goes wrong — HoldemCoach — `holdem-rule-of-2-and-4`
- 2026-10-14 — 9-ball rules: lowest ball first, and what counts as a foul — EightBallsPool — `nine-ball-rules-explained`
- 2026-10-14 — Setting up double clears on a 9x9 block grid — BigBenBlocks — `block-puzzle-double-clears`
- 2026-10-14 — Gear ratios and final drive: what gearing does to a quarter mile — PinkSlipKings — `gear-ratios-and-final-drive`
- 2026-10-14 — How railway signals keep trains apart — ValleyRail — `how-railway-signals-keep-trains-apart`
- 2026-10-13 — Progressive jackpots and the point where a machine turns positive — VideoPoker — `progressive-jackpots-and-positive-machines`
- 2026-10-13 — Exactly two from your hand: the Omaha rule that fools new players — OmahaPoker — `omaha-exactly-two-hole-cards`
- 2026-10-13 — Why blackjack paying 3:2 matters more than any other rule — Blackjack21 — `blackjack-3-to-2-payout`
- 2026-10-13 — What 243 ways to win means, and how it differs from paylines — BrasslightSlots — `what-243-ways-to-win-means`
- 2026-10-13 — How rare each five-card poker hand is — PokerVsDealer — `five-card-poker-hand-frequencies`
- 2026-10-13 — How Fives and Threes scoring works, with worked examples — FivesAndThrees — `fives-and-threes-scoring-explained`
- 2026-10-13 — Hi-Lo counting: running count and true count explained — BlackjackCoach — `hi-lo-running-and-true-count`
- 2026-10-13 — Pot odds in Texas Hold'em: working out whether a call pays — HoldemCoach — `holdem-pot-odds`
- 2026-10-13 — 8-ball rules: the open table, groups and the 8 ball — EightBallsPool — `eight-ball-rules-explained`
- 2026-10-13 — Why every cell on a 9x9 block grid belongs to three lines — BigBenBlocks — `nine-by-nine-grid-three-lines`
- 2026-10-13 — Reading a drag racing time slip: reaction time, ET and trap speed — PinkSlipKings — `reading-a-drag-racing-time-slip`
- 2026-10-13 — Why railways follow rivers: gradients and the ruling grade — ValleyRail — `why-railways-follow-rivers`
- 2026-10-09 — How shuffling works in a digital card game — `how-shuffling-works`
- 2026-10-08 — Common video poker myths, and what the maths says instead — `common-video-poker-myths`
- 2026-10-07 — Reading a Deuces Wild paytable — `reading-a-deuces-wild-paytable`
- 2026-10-06 — Full-pay machines and why they became hard to find — `full-pay-machines`
- 2026-10-05 — Bankroll and session length: how far a fixed stack actually goes — `bankroll-and-session-length`
- 2026-10-04 — How video poker differs from poker at a table — `video-poker-vs-table-poker`
- 2026-10-03 — Machines that pay on kings instead of jacks — `kings-instead-of-jacks`
- 2026-10-02 — Why a kicker never helps — `why-a-kicker-never-helps`
- 2026-10-01 — Why an inside straight draw is worth exactly half an outside one — `inside-vs-outside-straight-draws`
- 2026-09-30 — Five Play: what multi-hand does to your bankroll, and what it doesn't — `five-play-multi-hand-bankroll`
- 2026-09-29 — Why the royal flush is worth two percentage points of the return — `royal-flush-share-of-the-return`
- 2026-09-28 — What variance actually means at a video poker machine — `video-poker-variance`
- 2026-09-27 — Bonus Poker and Double Bonus: what the bigger quads cost you — `bonus-poker-and-double-bonus`
- 2026-09-26 — How to read a video poker paytable — `reading-a-video-poker-paytable`
- 2026-09-26 — Jacks or Better strategy, ranked — `jacks-or-better-strategy`
- 2026-09-26 — Why Deuces Wild breaks your Jacks or Better instincts — `deuces-wild-strategy`
