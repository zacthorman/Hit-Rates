# Fatigue and form: do they predict the next game?

Generated 16 Dec 2026 23:21 by `form_fatigue.py`. 2,608 matches, 4,401 team games, 16 Jan 2026 to 14 Dec 2026. Each figure is the gap between games with the condition and games without it, in each case measured against the team's own average of its previous 10 games. Split at 06 Sep 2026. 90% ranges from a game-level bootstrap.

| Condition | Measure | Earlier half | Later half |
|---|---|---|---|
| Short rest (3 days or fewer) | Goals | -0.07 [-0.19, +0.05] (n=295) | -0.06 [-0.16, +0.06] (n=482) |
| Short rest (3 days or fewer) | xG | -0.07 [-0.16, +0.01] (n=295) | +0.02 [-0.05, +0.10] (n=482) |
| Short rest (3 days or fewer) | Points | +0.10 [-0.01, +0.20] (n=295) | +0.02 [-0.08, +0.12] (n=482) |
| Short rest against a rested side (6+ days) | Goals | -0.20 [-0.55, +0.17] (n=30) | -0.16 [-0.37, +0.09] (n=61) |
| Short rest against a rested side (6+ days) | xG | -0.19 [-0.42, +0.07] (n=30) | +0.10 [-0.06, +0.27] (n=61) |
| Short rest against a rested side (6+ days) | Points | +0.17 [-0.24, +0.66] (n=30) | +0.01 [-0.33, +0.33] (n=61) |
| 3+ games in the previous 10 days | Goals | -0.14 [-0.57, +0.20] (n=22) | -0.27 [-0.46, -0.05] (n=119) |
| 3+ games in the previous 10 days | xG | -0.24 [-0.50, -0.02] (n=22) | -0.10 [-0.26, +0.04] (n=119) |
| 3+ games in the previous 10 days | Points | -0.44 [-0.82, +0.03] (n=22) | -0.06 [-0.25, +0.12] (n=119) |
| Hot form: last-5 goal difference 0.8+ above the 10-game level | Goals | -0.11 [-0.29, +0.07] (n=143) | -0.02 [-0.18, +0.13] (n=197) |
| Hot form: last-5 goal difference 0.8+ above the 10-game level | xG | +0.01 [-0.11, +0.13] (n=143) | +0.03 [-0.09, +0.15] (n=197) |
| Hot form: last-5 goal difference 0.8+ above the 10-game level | Points | -0.07 [-0.26, +0.14] (n=143) | +0.12 [-0.02, +0.27] (n=197) |
| Cold form: last-5 goal difference 0.8+ below the 10-game level | Goals | -0.07 [-0.27, +0.14] (n=140) | -0.24 [-0.39, -0.05] (n=183) |
| Cold form: last-5 goal difference 0.8+ below the 10-game level | xG | -0.20 [-0.32, -0.09] (n=140) | -0.02 [-0.11, +0.09] (n=183) |
| Cold form: last-5 goal difference 0.8+ below the 10-game level | Points | -0.12 [-0.30, +0.08] (n=140) | -0.09 [-0.25, +0.11] (n=183) |
| Lucky: last-5 goals beat xG by 0.5+ a game | Goals | -0.48 [-0.60, -0.35] (n=305) | -0.38 [-0.50, -0.24] (n=347) |
| Lucky: last-5 goals beat xG by 0.5+ a game | xG | +0.05 [-0.04, +0.14] (n=305) | +0.04 [-0.05, +0.13] (n=347) |
| Lucky: last-5 goals beat xG by 0.5+ a game | Points | -0.34 [-0.48, -0.20] (n=305) | -0.24 [-0.35, -0.11] (n=347) |
| Unlucky: last-5 goals under xG by 0.5+ a game | Goals | +0.37 [+0.23, +0.51] (n=238) | +0.36 [+0.23, +0.49] (n=283) |
| Unlucky: last-5 goals under xG by 0.5+ a game | xG | -0.21 [-0.29, -0.11] (n=238) | -0.06 [-0.16, +0.04] (n=283) |
| Unlucky: last-5 goals under xG by 0.5+ a game | Points | +0.38 [+0.21, +0.51] (n=238) | +0.19 [+0.05, +0.33] (n=283) |

## Reading

- Finishing luck is the one result that holds in both halves: a side that scored well above its xG over five games scores about 0.4 to 0.5 fewer goals than its 10-game average next time, and a side well below scores about 0.35 more. That is a goal average running ahead of or behind the chances. A projection built on xG removes most of it.
- Short rest and hot or cold form add nothing stable once the team's own level is known.
- Three or more games in the previous 10 days may cost 0.1 to 0.3 goals, but the earlier sample is small. Re-run as the data grows.
