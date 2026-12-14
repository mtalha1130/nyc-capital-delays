# Status report: NYC capital project schedule performance

**Date:** November 23, 2026 (oversight figures restated in plain units on December 13, 2026)
**Scope:** 3,668 City capital projects with a schedule in the NYC Capital Projects Dashboard, 10 releases from May 2023 to May 2026. Schools are not in the dashboard.

**Overall schedule status: RED.** Slip is widespread and systemic, and the City's data understates it.

| Measure | Value | What it means |
|---|---|---|
| Projects finishing later than first reported | **65.5%** of 2,177 measured | A lower bound: tracking began in May 2023 |
| Median slip so far, open projects | **16.5%** of planned length (364 days) | 1,492 projects, still slipping |
| Open projects that slip at each release | **29.2%** on average (17.8% to 37.5%) | Stable over time: a system pattern, not one-off events |
| Schedule pushes with no stated reason | **41.1%** | Root causes are invisible for 4 in 10 delays |

## Findings
- **Project type is associated with the biggest gaps.** These figures hold other factors fixed, against a similar parks project:
  - Public safety & justice projects slip 40 percentage points more.
  - Libraries & culture slip 31 more, and social services & housing 27 more.
  - Projects managed by the Department of Design and Construction (DDC) slip 15 points less.
- **Outside conditions are not associated with slip.** Weather, nearby street and building work, and material-price or supply-chain pressure show no significant link. The levers look internal.
- **Stated reasons:** scope or design changes 29.9%, waiting for permits 19.9%, budget 17.5%, unforeseen site conditions 16.6%.
- **Late forecasts are stale.** 15.4% of final forecasts were already in the past when published, so finished projects look closer to on time than they were.

## Risks
| Risk | Impact | Mitigation |
|---|---|---|
| The dashboard holds about 47% of capital budget IDs ([NYC Comptroller](https://comptroller.nyc.gov/reports/flying-blind-on-billions-how-weak-capital-data-undermines-new-york-citys-infrastructure-investments)) and no schools | Findings may not hold for untracked work | State the coverage; push to add the missing agencies |
| Stale or padded forecasts | Delays surface late; finished projects look better | Require a forecast refresh every release |
| Missing reason codes (41% of pushes) | Root causes can't be targeted | Make a reason mandatory for every push |
| Optimizer assumptions are unmeasured (15% effectiveness, review hours) | Estimates of delay avoided are uncertain | Pilot first, measure, then scale |

## Recommendations
1. **Pilot targeted oversight.**
   - Fund about 2,000 staff hours, roughly 1.25 analysts for a year (an assumption), for the 17 projects the optimization model selects.
   - These projects are predicted to run 446 project-months late, and hold 21.1% of the at-risk projects' budget-weighted predicted delay. If oversight trims 15% of it (an assumption), about 67 project-months of delay are avoided.
   - The selection beats a simple rule of thumb by 8.5%. 100 more staff hours would cover about 0.7 points more, so expand only if the pilot confirms the effect.
2. **Fix the data that hides delay.** Require a reason code on every schedule push, and an updated finish forecast every release.
3. **Review the high-slip project types.** Study scope, design and permitting in public safety & justice, libraries & culture, and social services & housing projects. Learn what DDC-managed projects do differently.
4. **Track the control chart each release.** Only a sustained drop below the current 29% average, or a point below the Laney lower limit (about 13%), would show the process has changed.

## Decisions needed
- Approve the oversight pilot: staff hours, the hosting team, and how effectiveness will be measured.
- Mandate reason codes and forecast refreshes in the dashboard reporting rules.

*All figures are computed in this repository. Results are associations, not causes. Method and limitations: [README](../README.md).*
