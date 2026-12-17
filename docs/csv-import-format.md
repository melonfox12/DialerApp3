# GoDial CSV import — column layout guide

GoDial matches columns **by header name**, not by position. Putting columns in the order below still helps humans and matches export ↔ import, the Prospects table, and header aliases in `shared/prospect_schema.py`.

## Rules

1. **Row 1** must be headers. Data starts on row 2.
2. **Delimiter**: comma, semicolon, or tab (auto-detected).
3. **Encoding**: UTF-8 (with or without BOM) preferred.
4. **`Phone` is required** on every row. Rows without a valid phone are **skipped**.
5. **Core block (below)**: use these headers, in this **left-to-right order**, for all mapped GoDial fields you have.
6. **After the last core column**, add **any extra columns** in **any order**. Unknown headers are stored on each lead as custom fields and appear as extra columns in Prospects.

## Core columns — left to right

Use the **recommended header** (aliases in parentheses). Omit columns you do not have; do not insert blank columns between core fields.

| # | Recommended header | GoDial field | Aliases (also recognized) |
|---|---------------------|--------------|---------------------------|
| 1 | `Company` | company | Business, Business name, Organization |
| 2 | `Contact name` | contact_name | Prospect, Name, Contact |
| 3 | `Decision maker` | decision_maker | Office manager, DM name |
| 4 | `Decision maker title` | decision_maker_title | DM title |
| 5 | `Phone` | phone | Phone number, Mobile, Cell, Telephone, Business phone |
| 6 | `Direct line` | direct_line | |
| 7 | `Alt phone` | alt_phone | Alternate phone, Phone 2 |
| 8 | `Email` | email | |
| 9 | `Street` | street | Address |
| 10 | `City` | city | |
| 11 | `State` | state | |
| 12 | `Zip` | zip | Zip code, Postal |
| 13 | `Town` | town | Lead town |
| 14 | `Lead tier` | lead_tier | Tier (values A–D; default C) |
| 15 | `Buyer type` | buyer_type | Buyer, Role |
| 16 | `Lead score` | lead_score | |
| 17 | `Score reasons` | score_reasons | |
| 18 | `Signal` | signal | |
| 19 | `Signal date` | signal_date | `YYYY-MM-DD` preferred |
| 20 | `Category` | category | Business type, Industry |
| 21 | `Property type` | property_type | |
| 22 | `Hygiene focus` | hygiene_focus | |
| 23 | `Website` | website | URL |
| 24 | `Timezone` | timezone | TZ, or Eastern / Central / Pacific / … |
| 25 | `Call status` | status | **Use this** for dial CRM status (new, dialed, …). Avoid bare `Status` if you mean call status — see note below. |
| 26 | `Pipeline status` | pipeline (import only) | Pipeline status, Stage, Step — nine-column pipeline lifecycle |

### Optional core-adjacent columns (still mapped, place after row 26 if used)

| Recommended header | GoDial field | Aliases |
|--------------------|--------------|---------|
| `Project name` | project_name | |
| `Expected turnover date` | expected_turnover_date | Turnover date |
| `Scope notes` | scope_notes | |
| `County` | county | |
| `Source` | source | |
| `Source file` | source_file | |
| `Now open or moved` | now_open_or_moved | Now open |
| `Providers listed` | providers_listed | |
| `Property verdict` | property_verdict | |
| `Residential check` | residential_check | |
| `Remote or mobile` | remote_or_mobile | |
| `Shared address` | shared_address | yes/no, 1/0, true/false |
| `Suite in address` | suite_in_address | yes/no, 1/0, true/false |

### Pipeline vs call status

- **`Call status`** → CRM dial status (pool, callbacks, dispositions).
- **`Pipeline status`** / **`Stage`** / **`Step`** → pipeline board column (imported lifecycle step). If this column is missing or invalid, the prospect starts in **lead** (New pipeline column).
- A header exactly named **`Status`** is treated as **pipeline** import, not call status. Prefer **`Call status`** for dialing workflow.

### Ignored headers

These are dropped on import (legacy): `id`, `uuid`, `Lead id`, `Prospect id`, and several deprecated enrichment columns (`score` as standalone legacy key, `Days since signal`, website-evidence columns, etc.). Do not rely on them.

## Extra columns (anything after the core block)

From the first **unmapped** header onward, order does not matter.

Examples:

```text
Referral source, Lot size acres, Account rep, Internal ID
```

- Stored per lead under **`import_fields`**.
- Shown as **additional columns** in the Prospects table (after the standard columns).
- Search includes these values.
- Editable in the CRM table; saved with the lead.

## Minimal templates

**Smallest useful file:**

```csv
Company,Contact name,Phone,Timezone
Acme LLC,Jordan Lee,2025550100,Eastern
```

**Typical sales list (core block only):**

```csv
Company,Contact name,Decision maker,Phone,City,State,Lead tier,Lead score,Signal,Signal date,Category,Timezone,Call status,Pipeline status
```

**Core + extras:**

```csv
Company,Contact name,Phone,City,State,Timezone,Referral partner,Notes from list builder
```

## Defaults when a core field is missing

| Field | Default |
|-------|---------|
| `company` / `contact_name` | Filled from the other, or from phone |
| `status` | `new` |
| `timezone` | `Unknown` |
| `pipeline_status` | `lead` |
| `lead_tier` | `C` |

## Export round-trip

**Settings → export CSV** uses the same core naming as columns 1–23 above (plus call status and timezone). Re-importing that file keeps mapping aligned with Prospects.