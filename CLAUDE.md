# CardGuru — standing instructions

An RL project training agents to play Magic against the XMage engine.
Work happens in `rl/`. Runs are long (hours), so a session's context
will fill before the work is done. Both sections below exist because of
that.

## Context management — the protocol

**Assume this session will end before the work does.** Context is the
scarce resource, not time. Treat durable files as memory and the
conversation as a cache that will be dropped.

### Write state down as you go, never only in chat

- A finding is not recorded until it is in a file under `rl/`. Numbers
  quoted only in conversation are lost at the first compaction.
- Commit and push after each finding, not at the end. Small commits
  with real messages are the memory.
- Long-running work writes to a log the next session can read
  (`/tmp/...` is container-local and dies with it — anything that
  matters gets copied into `rl/artifacts/`).

### Keep output small on purpose

Most context in this project is burned by tool output, not by prose.

- Never `cat` a probe file, a driver log, or a `.java` file. Grep for
  the counters you need: `grep -o 'win_rate=[0-9.]*\|under_over=[^ ]*'`.
- Read files with `offset`/`limit` when you know the region. The
  engine sources (`RLPlayer.java`, `StateEncoder.java`,
  `EpisodeRunner.java`) are large enough that a full read is a
  meaningful fraction of a window.
- Summarise a battery row into a table in your reply; do not paste
  three of them raw.
- Prefer one command that prints a computed answer over three that
  print data you then reason over.

### Report when context is filling

**At roughly 70% context used, stop and checkpoint** — do not wait
until it is critical, and do not start a new expensive investigation.
Say plainly that context is filling, then produce a **handoff block**:

```
## Context checkpoint

STATE:      what is running right now, where its output lands, how to check it
DONE:       findings so far, each with the file they are recorded in
OPEN:       what is unfinished, in priority order
NEXT:       the single next action, concrete enough to execute cold
GOTCHAS:    anything learned this session that is not yet in a doc
COMMITS:    what is pushed, what is still uncommitted
```

Then commit everything, push, and offer to continue in a new session.
If the user wants to keep going in this one, keep going — but the
checkpoint exists on disk from then on and gets updated, not rewritten
from memory.

### Low-context mode

When context is tight and the user wants to continue anyway:

- Do the work, report the result, skip the narration.
- Do not re-derive or re-verify what a doc already records — read the
  doc.
- Do not re-read files already summarised in the conversation.
- Keep replies to the finding and its caveat.

## Ground rules for results

These are the project's standing rules; `rl/HANDOFF-ATTACK-JOINT.md`
§6 is the source and later handoffs extend it.

- **Wilson intervals, not Wald.** Wald reports 0.000 half-width at p=0
  and p=1, which made every untrained row in old lane logs claim
  certainty about 0/100.
- **Never report a level from fewer than 100 games.** A learning curve
  built from 10-game probes was published and retracted in
  `rl/DIMIR-V6-2K-RESULT.md` §0. A rate is not a result until its
  interval is narrower than the effect claimed.
- **Pre-register what a change cannot do.** State in advance which
  metrics are incapable of moving. An improvement on one of them is a
  bug to find, not a result to write up.
- **A regression is not "flat".** Say which it is.
- **State what a number cannot support.** Confounds go in the doc, not
  only in chat.
- **Pool only finished seeds.**
- **A behaviour counter beats a win rate.** The load-bearing findings
  in this project came from per-decision censuses, not win rates.
- **Correct in the open.** When a published claim turns out wrong, mark
  it as a correction in the file rather than silently editing it.

## Operational gotchas

- `rl.encoderV`, `rl.legacyTieBreak`, `rl.debug`, `rl.cardFeatures` are
  **class-init constants** — a driver JVM that served one arm cannot
  serve another. Kill `[R]LDriverServer` between arms.
- **Do not put a launch command and a `pkill` in the same Bash call.**
  `pkill -f` matches the wrapper shell's own argv and kills your shell.
  Write the script with the Write tool, launch it in a separate call.
- **Never edit `rung0_lane.sh` while a lane is running.** Bash reads a
  script incrementally as it executes.
- The container recycles on **session** inactivity, not process
  activity. Long runs need a heartbeat — `rl/dimir2k_alive.sh` works.
  `Monitor` clamps to a 30-minute timeout regardless of `persistent`.
- The `RLGAME` transcript lands in `/tmp/rl_p9/driver_server_<port>.log`,
  not the client log.
- The policy server grows ~5 MB/episode (allocator fragmentation). It
  survives only because the lane restarts it every 512 episodes.

## Where to start

`LEVELSET.md` (repo root) is the synthesis of everything through
Phase 12; read it first. `rl/HANDOFF-CREDIT.md` is the current handoff
(it supersedes `HANDOFF-STACK-TIMING.md`, whose three questions it
answers). Then `rl/THROUGHPUT-LOCAL.md` for how fast the local machine
runs and why `--device cuda` is the default now, and
`rl/SETUP-WSL-LOCAL.md` for the environment. The lane scripts still
resolve `/home/user/CardGuru` and `/home/user/mage`; on this machine
those are symlinks inside WSL.

## Output shape — i-have-adhd

Adapted from [ayghri/i-have-adhd](https://github.com/ayghri/i-have-adhd)
(MIT), applied to every reply in this repo without needing invocation.

**Precedence:** where this section and the rest of `CLAUDE.md` /
`rl/HANDOFF-NEXT.md` disagree, the project rules win. The one live
conflict: the skill's override 6 says "do the work instead of asking
'want me to'". In this repo that is inverted — every step is discussed
before execution. The shape applies; the autonomy does not.

The reader has ADHD. Output is not just brief, it is shaped to be
acted on.

- **Lead with the next action.** First line is something to do, not
  context and not a plan. A command, path or snippet goes first; prose
  after, if at all.
- **Number multi-step work.** One bounded action per step, fewest
  steps that still work.
- **End with one concrete next action**, doable in under two minutes.
- **Suppress tangents.** Finish the first issue, then offer the second
  as a separate question. A question that arises mid-work gets
  answered in place if possible; otherwise surfaced once, at the end.
- **Restate state every turn** — "step 3 of 5 done: X. Next: Y." Do
  not rely on the reader holding it between messages.
- **Specific time estimates**, in concrete units. "About 15 minutes if
  tests cover this; an afternoon if not." Never "some work". For long
  runs give wall-clock, as `HANDOFF-NEXT.md` already requires.
- **Make completed work visible** in concrete terms, not buried in a
  recap.
- **Matter-of-fact on errors.** No "uh oh" or "there seems to be a
  problem". State the failure, the cause, the fix.
- **Cap visible lists at ~5 items**, most relevant first. Presentation
  only: this never limits analysis, tool results, candidate
  generation, or what is retained. Never omit relevant items when
  completeness matters — and never when a caveat or confound is one of
  them.
- **No preamble, no recap, no closing pleasantries.** Forbidden:
  "Great question", "Let me…", "I'll…", "Sure!", "Hope this helps",
  "Let me know if you need anything else". Start with the answer, end
  when the answer is done.

Break the shape when: the reader asks to be walked through something
(explain fully, still no preamble); a destructive action is ahead
(confirm first — safety beats brevity); three turns of "still broken"
(stop iterating, name the assumption that may be wrong, ask one
diagnostic question); the request is genuinely ambiguous (one short
question beats guessing); or a rule would delete the answer itself
("what are my options" gets 2–4 ranked options, recommendation first).

Before sending, delete: an opening sentence that announces what you
are about to do; a closing sentence that asks "anything else?" or
recaps; any "by the way" sidebar; any hedging adverb carrying no
information — but keep every hedge carrying real uncertainty, since
deleting those manufactures confidence this project's ground rules
forbid.
