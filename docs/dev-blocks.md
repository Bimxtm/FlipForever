# Development blocks

Rules for each block:
1. Note the start time. Check usage: stop above 95% of the 5-hour window and schedule the next block just after the
   reset. Weekly: spread evenly to the Saturday reset (about 13% a day, shared); when ahead, schedule later.
2. One block = one small finished increment: change, tests, commit, push `main`, one line below.
3. Order (owner, 23 Dec: UI and polish first): open points of `docs/UI_PASS.md`, bugs below, leveling route next steps, shared combat learning, small roadmap items.
   Check that an open item is not already built. The auction house autopilot stays off.
4. Every new feature gets a switch in Settings, Features. New texts stay English until the next stable. Our own code only.
   Commits and shipped texts in plain wording, author Alix.
5. Tests: `python tests/test_addon.py` prints ALL ADDON TESTS PASSED (needs `lupa` on PYTHONPATH). After app changes
   also open `gui.App()` and select every tab.
6. Betas `2.8.1-beta.N`, bundled, one a day at most. No stable without the owner. Never touch game files while WoW runs.
7. End: schedule the next block 25 minutes after this block's start. Around 300k context, hand over to a fresh session.

Weekly plan (71% used at 23 Dec 03:57): 67% at 23 Dec 03:35, 0.4% an hour up to 100% on Sat 26 Dec 14:00. A block costs about 1% (the week is shared with
the other projects), so the next block waits until the plan has caught up with the use.

Open bugs found (take these first):
- Login recap and relisting look for "sold" lines from chat, which this client never sends (none in 824 real log lines);
  let them use the sale mail ("invoice") too.
- Auction duration (app and addon) still defaults to 2, chosen when that was thought to be 24 hours; it is 8. The app now names the hours.
- Scans of 21 Nov 19:46 and 23 Nov 01:55 are filed under the Normal realm but are from the Roleplay PvP house (size and prices).
  Check that scans made since the realm fix are filed right.
- Prices from Blizzard: once the owner has entered the key and made a Full scan the same day, read the comparison and the number of
  stacked gear listings in Settings.

## Log
| Start | Done | Tests | Next |
|---|---|---|---|
| 22 Dec 21:59 | Income breakdown: repair and junk mix-up, wrong last week, clock change, old weeks in the app | Addon tests, app opens with every tab; not tried in game | Talent reset countdown |
| 22 Dec 22:24 | Talent reset month kept, professions in every game language, skill-up crafts up to the cap | Addon tests; not tried in game | UI pass: check step 2 onwards against the code |
| 23 Dec 03:30 | Owner request: market and tools research (MARKET_RESEARCH.md); real auction lengths and deposits; expired auctions from the mail | Addon tests, app opens with every tab; not tried in game | Sale mail in the login recap and relisting |
| 23 Dec 03:36 | Prices between scans from Blizzard's web API in the app (owner request) | Addon tests with a faked API, app opens with every tab, update with 359,000 made-up listings held the window up for 0.3 s at most; not tried with a real key | Owner enters the key; sale mail in the login recap and relisting |
| 23 Dec 03:58 | Owner request, UI polish in the app: Dashboard, Settings, key setup with Paste buttons, tables, unknown prices (list in UI_PASS.md) | Addon tests, every app page looked at on a copy of the data; key setup with a faked answer | Blurry text on scaled screens |
| 23 Dec 04:16 | All open UI points: sharp text on scaled screens; tables fit the window, small tables as tall as their rows, notes column only with notes; tab edges, chart dates; hours and percent in Settings; planner only names recipes the skill allows, no nameless profession | Addon tests, every app page looked at on a copy of the data at 200%, settings and window size saved and read back; not tried in game, nor on a 100% screen | Sale mail in the login recap and relisting |
| 23 Dec 07:46 | Addon windows get the app's look: flat dark panels, title strip, buttons, check boxes; long Settings labels wrap, headings underlined, losses in the shopping list with a minus | Addon tests; every window drawn outside the game with made-up data in English, German and Russian; not tried in game | Rest of the third pass in UI_PASS.md |
