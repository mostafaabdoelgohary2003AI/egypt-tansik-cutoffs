# ETL run report

- run id: 1
- started: 2026-12-25T18:19:16+02:00  finished: 2026-12-25T18:19:17+02:00
- pages: 78 (fetched 0, reused 78, failed 0)
- records in: 39817
- rows loaded: 39813 inserted, 0 updated (idempotent upsert)
- rows rejected: 4

## Rows per certificate

| certificate | rows |
| --- | --- |
| general | 35132 |
| tech_agricultural_3y | 320 |
| tech_agricultural_5y | 14 |
| tech_commercial_3y | 1079 |
| tech_commercial_5y | 819 |
| tech_industrial_3y | 1180 |
| tech_industrial_5y | 863 |
| tech_institutes | 273 |
| tech_tourism | 133 |

## Rows per stream

| stream | rows |
| --- | --- |
| arts | 8454 |
| biology | 13924 |
| math | 12754 |
| technical | 4681 |

## Rows per university type

| type | rows |
| --- | --- |
| أهلي | 162 |
| تكنولوجي | 3636 |
| حكومي | 24399 |
| خاص | 27 |
| معهد | 11589 |

## Stream evidence

| evidence | rows |
| --- | --- |
| arts_page | 8391 |
| complement_of_math_row | 1078 |
| explicit_label | 1897 |
| published_for_all_streams | 189 |
| published_single_minimum | 21670 |
| rule_single_stream | 1907 |
| technical_certificate | 4681 |

## Rows per year and system

| year | system | rows |
| --- | --- | --- |
| 2014 | new | 2175 |
| 2015 | new | 2144 |
| 2016 | new | 2253 |
| 2017 | new | 1895 |
| 2018 | new | 2142 |
| 2019 | new | 2354 |
| 2020 | new | 2428 |
| 2021 | new | 3253 |
| 2022 | new | 3279 |
| 2023 | new | 3200 |
| 2024 | new | 3204 |
| 2025 | new | 3242 |
| 2025 | old | 2446 |
| 2026 | new | 3373 |
| 2026 | old | 2425 |

## Rejected rows

| reason | rows |
| --- | --- |
| percentage_out_of_range | 4 |

## Quality flags on loaded rows

| flag | rows |
| --- | --- |
| group_level_source | 189 |
