# Market and tools research (23 Dec 2026)

What the WoW: Forever auction house does, what other tools offer, and what that means for FlipForever.
"Checked" means seen in our own recorded auctions; the rest is what the named sites report.

## How the market works
| Topic | Finding | Source |
|---|---|---|
| Auction lengths | 2, 8 and 24 hours | Wowhead, Umbral Market, Forever Guides |
| Deposit | 5% / 20% / 60% of the merchant price, returned on a sale, lost on expiry or cancel | same; **checked**: the same stack cost 10c at length 1 and 40c at length 2 |
| Smallest deposit | 1 copper since about 18 Nov (1 silver before) | Wowhead, wowfah |
| Cut | 5% at faction houses, 15% at the neutral Blackwater house; not published by Blizzard | wowfah, Forever Guides |
| Shared houses | One house per ruleset, faction and region, so many buyers and price gaps that close within hours | Forever Guides, warcraftmaps |
| Outcomes | 60% sold, 21% expired, 19% cancelled over 108,901 postings | wowfah |
| Price age | Large houses: about 3% off after an hour, 8% after a day. Small houses: often over 10% after a day | Umbral Market (own measurement) |
| Crafting | Alchemy first, tailoring second on EU houses (23 Dec) | wowfah |
| Risks | Items made soulbound by hotfixes, bulk buyouts that fake a price rise | warcraftmaps, wofwforever |

No source showed a proven raid-reset or weekend price cycle.

## Other tools
| Tool | Strong points | Price data |
|---|---|---|
| TradeSkillMaster | Groups and rules for posting, cancelling and buying; sniper; crafting queue; regional sale rate | Its desktop app and account |
| Auctionator | Quick to learn, shopping lists, undercut tab, warns about odd prices | Own scans |
| Auctioneer | Batch posting, resale, disenchant and vendor searches | Own scans |
| AHledger, wowfah, Umbral Market | Prices of every house, history, sold per day, alerts, bid snipes | Shared scans or Blizzard's web API |
| Naowh Forever, Forever Profiteer | Ready price tables for every house | Blizzard auction data |

FlipForever already has undercut checks, vendor flips, disenchant values, crafting profit, sell speed, watch lists, flood
warnings, profit tracking and learning from your own sales. The clear gap was that prices stand still between your own scans (built since, see below).

## What changed because of this
- Auction lengths and deposits were wrong (12, 24 and 48 hours, doubling). 101 of 125 recorded postings were up for only 2 hours.
- Expired auctions were never recorded, so sell chances only learned from sales. They are now read from the mail.

## Built: prices between scans from Blizzard's web API (23 Dec, `app/flipforever/blizzard_prices.py`)
- It answers with our own key (EU, `tools/test_forever_api.py`).
- `https://eu.api.blizzard.com/data/wow/ruleset/{id}/auctions/` lists the houses; `/auctions/{house}` has gear (`buyout`),
  `/auctions/{house}/commodities` has stackable goods (`unit_price`), in copper, with `quantity`. Namespace `dynamic-forever-eu`.
- Every ruleset lists the same 15 houses. By another developer's check in game: Normal is 111 Alliance, 114 Horde, 117
  Blackwater; Roleplay PvP is 123, 124, 125.
- House 114: 219,046 gear listings and 141,121 stackable. House 124: 19,325 and 23,492.
- The data was 1 h 40 min old when read, so "hourly" is the goal, not a promise.
- Blizzard has not documented it. Each user needs a key; their terms are reported to allow keeping data for 30 days.
- **Houses against our own scans:** the sizes fit the realm types. Our full scans had 174,000 to 358,000 listings on Normal Horde
  (114 has 360,000) and 28,000 to 53,000 on Roleplay PvP Horde (124 has 43,000). That does not prove the faction, and our
  newest scans (22 Nov and 8 Dec) are too old to compare prices, so the app compares by itself.
- **How the app tells houses apart:** share of items within 25% of our scan. Same house: 80 to 98% within hours, 52 to 65% after a day,
  about 33% after a week. Other house: 23 to 28%. Below 40% on the same day, nothing from that house is used.
- **Sales per day depends on how often you look:** the same 14 hours gave 0.34 million units gone with 2 scans, 0.77 with 3,
  1.09 with 5 and 1.53 with 9. So only one snapshot per 6 hours is kept, plus the newest, and amounts are only compared
  within one source (browse scans also count 10 to 15% more units than full scans).
- **Not known yet:** whether gear listed as a stack has its `buyout` per stack or per piece (left out and counted in Settings),
  the houses of other regions and rule sets, and how the numbers behave over days of real use.

## Ideas, not built
- Comparing houses, with the 15% cut at Blackwater.
- Auctions ending soon with a low bid.

## Sources
- https://www.wowhead.com/forever/news/auction-house-minimum-deposit-reduced-to-1-copper-in-wow-forever-383917
- https://umbralmarket.com/forever/auction-houses and https://umbralmarket.com/forever/addons
- https://theforeverguides.com/gold-making/auction-house/
- https://wowfah.com/guides/wow-forever-auction-house-changes, https://wowfah.com/guides/how-to-make-gold-wow-forever-auction-house
  and https://wowfah.com/guides/best-auction-house-addons-wow-forever
- https://warcraftmaps.com/guides/auction-house-flipping
- https://wofwforever.com/en/guides/wow-forever-gold-making-guide/
- https://foreverbase.org/en/addons/catalog/tsm/, https://mmonster.co/wow-forever/guides/addons/auctionator, https://ahledger.com
- https://us.forums.blizzard.com/en/blizzard/t/wow-forever-api-what-works-so-far-plus-a-ts-client/60334 and
  https://github.com/jkc-be/goldbook/issues/67, https://github.com/JDolven/ah-tool/pull/17, https://blizzard.pinta.land/forever/ (web API)
