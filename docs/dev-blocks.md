# Development blocks

Rules for each block:
1. Note the start time. Check usage: stop above 95% of the 5-hour window and schedule the next block just after the
   reset. Weekly: spread evenly to the Saturday reset (about 13% a day, shared); when ahead, schedule later.
2. One block = one small finished increment: change, tests, commit, push `main`, one line below.
3. Order: bugs in 2.8.0, open UI pass steps, leveling route next steps, shared combat learning, small roadmap items.
   Check that an open item is not already built. The auction house autopilot stays off.
4. Every new feature gets a switch in Settings, Features. New texts stay English until the next stable. Our own code only.
   Commits and shipped texts in plain wording, author Alix.
5. Tests: `python tests/test_addon.py` prints ALL ADDON TESTS PASSED (needs `lupa` on PYTHONPATH). After app changes
   also open `gui.App()` and select every tab.
6. Betas `2.8.1-beta.N`, bundled, one a day at most. No stable without the owner. Never touch game files while WoW runs.
7. End: schedule the next block 25 minutes after this block's start. Around 300k context, hand over to a fresh session.

Open bugs found (take these first):
- Skill-up planner: finds no profession on non-English clients (names are compared in English); the crafts for "the next
  10 points" ignore a rank cap that is closer. ProfCap.lua may have the same language problem.
- Talent reset cost: opening the reset dialog restarts the 30-day countdown, although the price drops from the last reset.

## Log
| Start | Done | Tests | Next |
|---|---|---|---|
| 22 Dec 21:59 | Income breakdown: repair and junk mix-up, wrong last week, clock change, old weeks in the app | Addon tests, app opens with every tab; not tried in game | Talent reset countdown |
