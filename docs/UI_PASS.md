# UI and content pass: plan

## Second pass (owner request, 23 Dec): what the screenshots of every app page showed, worst first
Done on 23 Dec:
- [x] Dashboard: Next steps and Best deals were squeezed into an unreadable strip, and reports below the window's edge
  could not be reached. Both now sit on top, side by side, and the page scrolls.
- [x] Settings: explanations were cut off on the right, and Save was at the end of a long page. Now they wrap and Save stays in view.
- [x] Key for Blizzard's prices: two Paste buttons; pasting the secret tests the key, saves it and starts.
- [x] Deals, Advisor, Gathering, What it learned: paragraphs ran off the page.
- [x] White frames and bright scroll bars on every table, tiny check marks, headings not above their numbers.
- [x] An unknown price showed as 0c, so stock looked like a total loss. An empty Deals page now says why.
- [x] About: field for a GitHub token nobody needs any more; the mouse wheel changed lists while scrolling past them.

Open in the app:
- [x] Blurry text on screens scaled above 100% (the owner's is 4K at 200%): the app now scales itself, every pixel
  size along with it. On a second screen with another scale Windows still stretches the window.
- [x] Inventory and Deals: the last columns (Expired, Note, Confidence) are outside the window at its normal size.
- [x] Inner tabs (Community, About) still have white edges.
- [x] Tables with two rows keep room for four; the last date of the profit chart is cut off.
- [x] Settings: 1, 2, 3 for the auction length; 0.20 for 20%.

Open in the addon (seen on the app's Advisor page):
- [x] A step without a profession name ("0/0: learn Lionheart Helm").
- [x] Recipes far above the character's skill as the next thing to learn (Lionheart Helm at Blacksmithing 122).
  Now by the trainer's list (read when a profession trainer is open), else by item level; recipes it can't judge are left out.
- [x] An auction house upgrade priced 0c: it is gear from your own bags, the app now says so.

To look at in game: the Professions planner after visiting a profession trainer.

## Third pass: the addon's windows (owner request, 23 Dec: "also the addon"), next up, before the open bugs
The same polish as in the app. One window per commit, most used first; layout and wording only, every switch keeps its key.
- [x] Shared window frame (`FF:Window` in Core.lua): the app's dark colours, green title, calm buttons and scroll bars in one place.
- [x] Main panel at the auction house (UI.lua): green Start button, gold rim instead of a gold flood while a deal waits, no gap where the autopilot button is off.
- [ ] (look done, long labels wrap; number columns and the empty space on Overview still open) Hub: Overview and tabs, Settings with 100+ switches (headings, spacing, explanations that fit) (Hub.lua).
- [ ] (look done; steps cut off at the end still open) Advisor (Advisor/Advisor.lua), Professions planner (Professions.lua), talents (Advisor/TalentOverlay.lua).
- [x] Talk window (Dialect.lua), Gathering window and the strip at the merchant. Buttons on the game's own windows (mail, quest log) keep the game's look.
- [ ] Text boxes and scroll bars still have the game's look.
- [ ] German: "Report a bug", list summary and newer Settings texts are still English (translations wait for the owner).
Check in each: text running out of its box (also German and Russian), unknown prices shown as 0c, numbers lined up,
useful empty windows. The game can't be opened from here: ask the owner for a screenshot of each window.

# First pass (22 Nov)
Steps 1 to 4 shipped in 2.7.1-beta.3; step 5 is continued by the list above.

Owner suggestion, 21 Nov: rework the windows a little and refresh all content so the parts work better together.
Plan written 22 Nov. Each step is one work session, committed on main and shipped in the next bundled beta.
This pass changes layout and wording only, so there are no new switches. Every switch keeps its key, and
the Hub keeps the same order (the test's switch list).

## 1. One window style
Today each window builds its own backdrop, title, close button and dragging:
- FlipForeverHub (Hub.lua)
- FlipForeverPanel (UI.lua)
- FlipForeverAdvisor (Advisor.lua, 470x470)
- FlipForeverProfPlanner (Professions.lua, 380x430)
- FlipForeverTalentPanel (TalentOverlay.lua)

Plan: one helper `FF:Window(name, width, height, title)` in UI.lua that handles the backdrop, title bar, close
button, dragging, saved position, ESC to close (UISpecialFrames) and clamping to the screen. Each of these
windows switches to it, so they look and behave the same. Test: every window opens, closes with ESC and
keeps its position.

## 2. Settings grouped
The Features list on the Settings tab has 23 switches in one 1256 px column. Plan: headings that split the same
order into groups:
- **Auction house:** undercuts, mail
- **Merchant:** junk, repair, merchant strip
- **Gathering:** node timers, bag value
- **Advisor and quests:** trainer, level info, talents, quest helper, map pins
- **Combat helper:** buffs, threat, learning, tips, guide, written guides, sharing
- **Gear:** tooltip, stat gains

Plus a short line under each switch that is not self-explanatory. Test: the switch list stays the same.

## 3. Windows that work together
- From the Hub Overview, buttons for Advisor, Professions and Talents, so every window can be reached from
  one place.
- Advisor: a marker on pinned steps, a "Pinned on map" count, and "Clear pins".
- Quest pins and Advisor pins share one minimap legend tooltip.

## 4. Content refresh
- `/ff help`: list every command, including bug, suggest, quest, talents and emergencykey.
- Advisor hint texts and guide source dates: drop outdated wording, name the 2.7 sources.
- Hub footer and first-run text: say what FlipForever does in one or two lines.
- In-game texts added since 2.7.0: give them a translation key list, so the next stable release translates them.

## 5. App pages (desktop)
- Same header and spacing on every page in gui.py.
- Community page links to "Report a bug" and "Suggest" from Overview.
- Settings page grouped like the in-game Settings.

Order: 1, 2, 4, 3, 5. Ship in 2.7.1-beta.3 when 1 to 4 are done.
