# India Digital Payments: a Power BI report on PhonePe Pulse (2018-2026)

I wanted a Power BI project built on real Indian data instead of another Superstore clone, so I picked **PhonePe Pulse**, the open data PhonePe publishes about transactions on its app. It covers every state and district from Q1 2018 to Q3 2026 (the dump was refreshed on 30 Nov 2026), which makes it a good fit for a proper star schema and a lot of time intelligence.

The report answers a few simple questions:

- How fast are digital payments still growing, and is the growth slowing down?
- Are people paying for bigger or smaller things than before?
- What are people actually paying for: sending money to friends, paying shops, or paying bills?
- Which states and districts drive the numbers, and where are users the most (and least) active?

## Report pages

| Page | What it shows |
|---|---|
| **Overview** | Latest-quarter KPIs with change vs the same quarter last year, a trend chart with a metric picker (value, transactions, ticket size, transactions per user), average ticket size trend, top 10 states, payment mix by year |
| **States** | Scorecard for all 36 states and UTs: value, share of India, growth, average ticket, transactions per user, merchants per 1,000 users |
| **Payment Mix** | P2P vs Retail (merchant) vs Utility share over time, by region and by state |
| **Districts** | Top 15 districts, how concentrated the value is, and a searchable table of all 790 districts |
| **About** | Data source, definitions and caveats, so nobody has to guess what a number means |

## What I found

All numbers are PhonePe's alone, not the whole of UPI. "Latest quarter" means Jul-Sep 2026.

1. **The scale is huge and still growing fast.** In Q3 2026 PhonePe handled **4,037 crore transactions worth ₹45.13 lakh crore**. Back in Q1 2018 it was 14 crore transactions. Value is up **18.3%** on Q3 2025 and the transaction count is up **22.3%**.
2. **Payments are getting smaller.** Because the count is growing faster than the value, the average ticket size keeps falling: **₹1,118** now, down 3.3% in a year and well below the peak of **₹1,907** in Q3 2020. That fits with UPI being used more and more for small everyday spends.
3. **Paying shops is now the main use.** Retail (merchant) payments are **64.2%** of all transactions, up 1.7 points in a year. Retail has been ahead of P2P every quarter since Q3 2021. Utility payments peaked at 18.6% in Q2 2021 and are down to 5.2%.
4. **The South carries the most weight.** The Southern region is **36.9%** of the value in 2026 (Q1-Q3). Maharashtra, Karnataka, Telangana and Andhra Pradesh together make up **45%**.
5. **Users are not equally active.** In 2026 a registered user in Telangana made about **105 transactions a quarter**, against about **39** in Uttar Pradesh. UP has the most registered users of any state (9.25 crore) but is only 5th by value.
6. **A few districts dominate.** Bengaluru Urban alone is **5.0%** of India's value in 2026. The top 10 districts make up **18%**, and just **89 of 790 districts** cover half of the value.
7. **Growth is not even.** The fastest growing states in 2026 are small ones from a low base (Sikkim +25.2%, Mizoram +24.5%). Meghalaya is the slowest at +3.6%, and it is the only state whose value fell in Q3 2026 compared with Q3 2025 (-5.7%).
8. **The user base keeps growing, but slower than usage.** Registered users reached **72.9 crore** (+10.9%) and merchants **5.16 crore** (+9.3%), both growing slower than transactions. Existing users are paying more often, which matters more than new sign-ups now.

## Data model

A small star schema. `Payments` is at district x quarter grain and `Category Payments` at state x quarter x category grain (Pulse only gives the category split at state level). District rolls up to State, and both facts share the same Date and State dimensions.

```mermaid
erDiagram
    Date ||--o{ Payments : "Quarter Start"
    Date ||--o{ "Category Payments" : "Quarter Start"
    District ||--o{ Payments : "District Key"
    State ||--o{ District : "State Code"
    State ||--o{ "Category Payments" : "State Code"

    Payments {
        string District_Key
        date Quarter_Start
        int Txn_Count
        double Txn_Value_INR
        int Users_Cumulative
        int Merchants_Cumulative
    }
    "Category Payments" {
        string State_Code
        date Quarter_Start
        string Category
        int Txn_Count
    }
    District {
        string District_Key
        string District
        string State_Code
    }
    State {
        string State_Code
        string State
        string Region
        string State_Type
    }
    Date {
        date Date
        int Year
        string Year_Quarter
        string Fiscal_Year
    }
```

The Date table is built in Power Query, runs from Jan 2018 to Dec 2026 and is marked as the date table. It also has an Indian fiscal year column (Apr-Mar, so Apr 2025 to Mar 2026 is FY26).

## DAX

There are 66 measures, grouped into display folders (Core, Latest Quarter, Time Intelligence, Share & Rank, Payment Mix, Dynamic, Labels, Display Units). The full list is in [`dax/measures.dax`](dax/measures.dax). A few that took some thought:

**Registered users are running totals**, so summing them across quarters would be wrong. The measure reads the value at the last quarter in the current filter instead (a semi-additive measure):

```dax
Registered Users =
VAR q = [Latest Quarter Date]
RETURN
    CALCULATE ( SUM ( Payments[Users Cumulative] ), Payments[Quarter Start] = q )
```

**Year-over-year with a part year.** 2026 only has three quarters so far. A plain `SAMEPERIODLASTYEAR` over the full year would compare Q1-Q3 2026 with all of 2025 and make growth look negative. So the dates are trimmed to the quarters that actually have data before shifting them back a year:

```dax
Value PY =
VAR LastDataDay = EOMONTH ( CALCULATE ( MAX ( Payments[Quarter Start] ), REMOVEFILTERS () ), 2 )
VAR DatesWithData = FILTER ( VALUES ( 'Date'[Date] ), 'Date'[Date] <= LastDataDay )
RETURN
    IF ( NOT ISBLANK ( [Transaction Value] ), CALCULATE ( [Transaction Value], SAMEPERIODLASTYEAR ( DatesWithData ) ) )
```

**How concentrated is the value?** This counts how many of the biggest districts it takes to reach half of the value in view, and it reacts to the state and year slicers:

```dax
Districts for Half the Value =
VAR Half = [Transaction Value] / 2
VAR ByDistrict =
    FILTER ( ADDCOLUMNS ( VALUES ( 'District'[District] ), "@Value", [Transaction Value] ), [@Value] > 0 )
VAR Running =
    ADDCOLUMNS (
        ByDistrict,
        "@Cumulative",
            VAR ThisValue = [@Value]
            RETURN SUMX ( FILTER ( ByDistrict, [@Value] >= ThisValue ), [@Value] )
    )
RETURN
    IF ( NOT ISBLANK ( Half ), COUNTROWS ( FILTER ( Running, [@Cumulative] < Half ) ) + 1 )
```

The Overview trend chart is driven by a small disconnected `Metric` table and a `SWITCH` measure, so one dropdown swaps what the chart shows, and chart titles are measures too, so they say which years are in view.

Other measures cover QoQ growth, Indian fiscal year to date (`TOTALYTD` with a 31 March year end), a rolling four-quarter total, share of India, state rank and the payment mix shares.

## Running it yourself

You need [Power BI Desktop](https://apps.microsoft.com/detail/9ntxr16hnw1t) (free, Windows only).

1. Clone the repo.
2. Open `powerbi/IndiaDigitalPayments.pbip`. It's a Power BI project, so the model (TMDL) and the report pages are plain text files you can read and diff on GitHub.
3. The report loads the CSVs in `data/processed`. If your copy isn't at `D:\New folder\india-digital-payments-powerbi`, go to **Transform data > Edit parameters**, point `DataFolder` at your `data\processed\` folder (keep the trailing backslash) and hit **Refresh**.

### Rebuilding the CSVs from the raw dump

The processed CSVs are already in the repo. To rebuild them, for example when PhonePe adds a new quarter:

```bash
git clone --depth 1 https://github.com/PhonePe/pulse.git
pip install -r etl/requirements.txt
python etl/build_dataset.py --pulse ./pulse/data --out ./data/processed
```

The script also checks that the district numbers add up to the state numbers and that the category split adds up to the state totals. Both match exactly in the current dump.

## Repo layout

```
data/processed/          cleaned CSVs the report loads (4 files)
data/LICENSE-DATA.md     licence of the PhonePe Pulse data
etl/build_dataset.py     JSON dump -> CSVs, with sanity checks
powerbi/                 the .pbip project (TMDL model + report) and the theme
dax/measures.dax         every measure in one readable file
```

## Things to keep in mind

- This is **one app's data**, not all of UPI. PhonePe is the largest UPI app by volume, but the shares and trends here are PhonePe's, not the whole market's.
- **Registered users and merchants are cumulative sign-ups**, not active users. "Transactions per user" is therefore a rough engagement number, not an exact one.
- Pulse gives **counts only** for the P2P / Retail / Utility split, so the payment mix is based on number of transactions, not value.
- **District boundaries change.** Delhi went from 11 to 13 districts in Q3 2026, and new districts show up in Andhra Pradesh, Goa and Haryana the same quarter. Those have no history yet.
- Merchant counts are missing for some small districts in early quarters. I left them blank instead of filling them with zero.
- Regions follow the zonal council grouping. Andaman & Nicobar and Lakshadweep are counted under Southern.

## Data and licence

Data: [PhonePe Pulse](https://github.com/PhonePe/pulse) by PhonePe, licensed under [CDLA-Permissive-2.0](data/LICENSE-DATA.md). The processed CSVs in this repo are derived from it and shared under the same terms.

Code, model and report: MIT, see [LICENSE](LICENSE).
