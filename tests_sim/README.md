# Simulated lives

The real integration in a real Home Assistant, an alert service that keeps its
own truth, and a clock that jumps. A day takes about a second, so hundreds of
days of alerts, outages, restarts and damaged data run on every push. After each
step Home Assistant must show a map that was true, no older than the limits in
`rules.py`, and the events, notifications, journal and cards must follow from it.

```bash
python -m tests_sim gate                    # what every push must pass
python -m tests_sim run --lives 500         # random lives
python -m tests_sim run --start 5000 --shrink   # other lives, failures shortened
python -m tests_sim run --plan life.json    # one life, step by step
python -m tests_sim run --revision v0.19.0  # the same lives on a release
python -m tests_sim compare                 # what changed since the last release
python -m tests_sim card --output pictures  # the dashboard card in a browser
python -m tests_sim run --remix --lives 200 # two past bugs in one life, varied
python -m tests_sim score                   # known bugs the random lives find (--revision: of one release)
```

`gate`, `compare`, `verify` and `score` need the release tags. `card` needs
`requirements_sim.txt` and Chromium (`playwright install chromium`).

## What the lives are made of

Most bugs users met had one shape: something happened (`events`) while something
was wrong (`troubles`) and the regions stood in a certain way (`states`). The
scenes go through every pair of trouble and event in turn; the state and the
timing are drawn. A new line in one of the three tables of `plans.py` meets all
the others by itself, so when a whole kind of situation is missing, add the line
there. One life in ten is calm: nothing is ever wrong, and every number must be
exact.

## When a life fails

`--shrink` cuts it to the few steps that matter. Then decide which of the two is
wrong: the integration, or a belief of the simulator. The trace shows every
request and every map that arrived. After a change of a rule run `verify`: an
exception that is too wide lets an old bug through again.

The limits in `rules.py` are what the integration promises. Do not raise one to
make a life pass; say first why nothing better is possible.

## How good it is

`known_bugs.json` lists the bugs of `CHANGELOG.md` since 0.7. One with a `life`
is noticed by the rules, and `verify` replays it on the release that had it. One
without is a known gap. `score` counts how many the random lives find with no
hint. Raise these two numbers, not coverage.

## When a user reports a bug

1. Run the lives on the release that has it. If they find it, the shortened life
   is the failing test.
2. If they do not, something is missing: an event or a trouble in `plans.py`, a
   habit of the service in `feed.py`, or a check in `rules.py`. Add that, never a
   test of this one bug, until the old release fails.
3. Fix the integration and add the bug with its life to `known_bugs.json`.

Only a pure calculation gets a unit test of its own.

## When the gate reports a difference

The same life gives another result than on the last release. If that is wanted,
add the entities and the reason to `intended.json` under that release; the entry
expires with the next release. Otherwise it is a regression.

## Files

| File | Holds |
|---|---|
| `feed.py` | The truth, and the three services that tell it: the stream, the HTTP map, the proxy |
| `regions.json` | Oblasts and districts, with all hromadas of one oblast |
| `life.py` | The steps of a life |
| `rules.py` | What must hold at every moment |
| `plans.py` | The author of random lives |
| `known_bugs.json` | Bugs of past releases, each with a short life that shows it |
| `intended.json` | Wanted differences from the last release |
| `card.py`, `card_page.js` | The card in a browser on the states of the lives |
| `test_simulator.py` | Holds the service to recorded answers, and every trouble to a real effect |
| `world.py`, `fleet.py`, `worker.py` | Virtual time, and many lives at once |
