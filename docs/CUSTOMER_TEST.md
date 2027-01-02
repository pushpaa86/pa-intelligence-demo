# Does the customer study hold up?

Tested on a real UK online gift shop: 541,909 order lines, 1 December 2010 to 9 December 2011 (Chen, D., *Online Retail*, UCI Machine Learning Repository, CC BY 4.0). Cancelled lines, postage and fees were left out. That left 19,774 orders and 4,334 known customers. The shop is old and many buyers are small resellers, so the exact numbers will differ elsewhere.

## Groups

Customers were put in groups as they stood on six past dates. Then we counted who ordered in the next 49 to 59 days (the shop's own rhythm at that date). Nothing from after the date was used to make the groups.

| Group | Bought again, lowest to highest of six dates |
|---|---|
| Regulars | 64 to 73% |
| Slipping away | 44 to 55% |
| Came back once | 33 to 50% |
| New | 22 to 38% |
| Probably stopped | 23 to 35% |
| Bought once | 16 to 25% |

Regulars were always first and one-time buyers always last, once level with "Probably stopped". "Slipping away" was second every time.

**What this does not show:** that writing to people works. Many of them return on their own. That is why the list is split into Write and Wait halves.

## Sold together

- Pairs found in the first half of the year were checked in the second half. All 200 of the 200 most common ones still met at least 1.5 times as often as separate buying would give.
- Product names were then shuffled between orders five times, so no real pairs were left. The test found 0 pairs each time.
- The first version of the test (Fisher's exact test) found 32 to 39 false pairs after shuffling, because it ignored that large orders hold many products. It was replaced.
