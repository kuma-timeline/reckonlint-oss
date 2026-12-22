# Reproduce a real monthly revision

This is a historical replay. “Latest” here means 12 November 2026, the second release in this comparison. The numbers are real. The short article was written for this exercise. Its first line of prose still uses the old estimate.

| Release date | July 2026 | August 2026 |
|---|---:|---:|
| [15 October 2026](https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/august2026) | +0.4% | +0.1% |
| [12 November 2026](https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/september2026) | +0.4% | 0.0% |

In each UK Office for National Statistics bulletin see sections 1 and 2, monthly real GDP growth from the previous month. The November release explicitly describes the revision. “No growth” is transcribed as 0.0 at published precision. The change is −0.1 percentage points. Do not substitute the rolling three-month measure. The [11 December release](https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/october2026) also reports no monthly growth for August.

Only these two observations per release are in scope. CSV files are manual projections with local row IDs and source locators. Their hashes cover the projections, not upstream HTML. No chart, logo, third-party media or personal data is included.

## Exercise

Run `reckonlint brief` from this directory using an installed wheel. Exit 1 points to line 3. Edit just the marked August value there to `0.0%`. Keep the two marker comments, leave the historical quote on line 4 alone and run again. Expect exit 0. Run `reckonlint brief --strict` to require review of the underlying revision even after editing the article. The local ledger keeps both runs. A repeated historical job can return 2. Start a fresh tutorial for another run from scratch.

## Attribution

Source: Office for National Statistics licensed under the Open Government Licence v.3.0. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). © Crown copyright 2026. See the [ONS reuse terms](https://www.ons.gov.uk/help/terms-conditions). The transcription, labels, analysis and sample article are independent of ONS.
