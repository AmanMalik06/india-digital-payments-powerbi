# India Digital Payments: a Power BI report on PhonePe Pulse (2018-2026)

Most Power BI tutorials use the Superstore sample, and I wanted to build something on real Indian data instead. PhonePe puts out its transaction data for free as **PhonePe Pulse**, broken down by state, district and quarter from Q1 2018 to Q3 2026 (the latest dump was refreshed on 30 Nov 2026). That was enough to build a proper star schema and play with a lot of time intelligence.

I mostly wanted to answer a few things I was curious about:

- Is UPI still growing as fast as it was, or is it slowing down?
- Are people paying for bigger things or smaller things than before?
- What are people actually using it for: sending money to friends, paying at shops, or paying bills?
- Which states and districts drive the numbers, and where do people use it the most (and least)?

## Report pages

| Page | What's on it |
|---|---|
| **Overview** | Latest-quarter KPIs with the change from the same quarter last year, a trend chart where you can pick the metric (value, transactions, ticket size, transactions per user), average ticket size over time, top 10 states, and the payment mix by year |
| **States** | A scorecard for all 36 states and UTs: value, share of India, growth, average ticket, transactions per user, merchants per 1,000 users |
| **Payment Mix** | P2P vs Retail (merchant) vs Utility over time, by region and by state |
| **Districts** | Top 15 districts, how concentrated the value is, and a searchable table of all 790 districts |
| **About** | Where the data comes from, definitions and caveats, so nobody has to guess what a number means |

## What I found

All of this is PhonePe's data only, not the whole of UPI. When I say "latest quarter" I mean Jul-Sep 2026.

1. **It's huge, and it's still growing fast.** In Q3 2026 PhonePe handled **4,037 crore transactions worth ₹45.13 lakh crore**. In Q1 2018 it was 14 crore transactions. Value is up **18.3%** on Q3 2025 and the number of transactions is up **22.3%**.
2. **Payments are getting smaller.** The count is growing faster than the value, so the average ticket size keeps dropping. It's **₹1,118** now, down 3.3% in a year and a long way below the peak of **₹1,907** in Q3 2020. My guess is this is people using UPI for chai, groceries and autos, not just big transfers.
3. **Paying at shops is now the main use.** Retail (merchant) payments are **64.2%** of all transactions, up 1.7 points in a year. Retail has been ahead of P2P in every quarter since Q3 2021. Utility payments peaked at 18.6% in Q2 2021 and have fallen to 5.2%.
4. **The South carries the most weight.** The Southern region is **36.9%** of the value in 2026 (Q1-Q3). Maharashtra, Karnataka, Telangana and Andhra Pradesh together make up **45%**.
5. **Some states use it a lot more than others.** In 2026 a registered user in Telangana made about **105 transactions a quarter**, compared with about **39** in Uttar Pradesh. UP has more registered users than any other state (9.25 crore) but is only 5th by value. This one surprised me the most.
6. **A few districts dominate.** Bengaluru Urban on its own is **5.0%** of India's value in 2026. The top 10 districts make up **18%**, and only **89 of 790 districts** cover half the value.
7. **Growth isn't even.** The fastest growing states in 2026 are small ones growing from a low base (Sikkim +25.2%, Mizoram +24.5%). Meghalaya is the slowest at +3.6%, and it's the only state where value fell in Q3 2026 compared with Q3 2025 (-5.7%).
8. **Usage is growing faster than sign-ups.** Registered users reached **72.9 crore** (+10.9%) and merchants **5.16 crore** (+9.3%), both slower than transactions. So most of the growth now comes from existing users paying more often, not from new people joining.

## Data model

It's a small star schema. `Payments` is at district x quarter grain and `Category Payments` at state x quarter x category grain (Pulse only gives the category split at state level). District rolls up to State, and both facts share the same Date and State dimensions.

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

There are 66 measures, grouped into display folders (Core, Latest Quarter, Time Intelligence, Share & Rank, Payment Mix, Dynamic, Labels, Display Units). The full list is in [`dax/measures.dax`](dax/measures.dax). A few of them took me a while to get right:

**Registered users are running totals.** My first version just summed them, which gave a number several times bigger than India's population. The measure now reads the value at the last quarter in the current filter instead (a semi-additive measure):

```dax
Registered Users =
VAR q = [Latest Quarter Date]
RETURN
    CALCULATE ( SUM ( Payments[Users Cumulative] ), Payments[Quarter Start] = q )
```

**Year-over-year with a part year.** 2026 only has three quarters so far. With a plain `SAMEPERIODLASTYEAR` over the full year, Q1-Q3 2026 got compared with all four quarters of 2025 and growth came out negative, which had me confused for a bit. The fix is to trim the dates to the quarters that actually have data before shifting them back a year:

```dax
Value PY =
VAR LastDataDay = EOMONTH ( CALCULATE ( MAX ( Payments[Quarter Start] ), REMOVEFILTERS () ), 2 )
VAR DatesWithData = FILTER ( VALUES ( 'Date'[Date] ), 'Date'[Date] <= LastDataDay )
RETURN
    IF ( NOT ISBLANK ( [Transaction Value] ), CALCULATE ( [Transaction Value], SAMEPERIODLASTYEAR ( DatesWithData ) ) )
```

**How concentrated is the value?** This one counts how many of the biggest districts it takes to reach half of the value in view. It reacts to the state and year slicers too:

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

The trend chart on the Overview page runs off a small disconnected `Metric` table and a `SWITCH` measure, so one dropdown changes what the chart shows. The chart titles are measures as well, so they always say which years you're looking at.

The rest cover QoQ growth, Indian fiscal year to date (`TOTALYTD` with a 31 March year end), a rolling four-quarter total, share of India, state rank and the payment mix shares.

## Running it yourself

You need [Power BI Desktop](https://apps.microsoft.com/detail/9ntxr16hnw1t) (free, Windows only).

1. Clone the repo.
2. Open `powerbi/IndiaDigitalPayments.pbip`. It's a Power BI project, so the model (TMDL) and the report pages are plain text files you can read and diff on GitHub.
3. The report reads the CSVs in `data/processed`. If your copy isn't at `D:\New folder\india-digital-payments-powerbi`, go to **Transform data > Edit parameters**, point `DataFolder` at your `data\processed\` folder (keep the trailing backslash) and hit **Refresh**.

### Rebuilding the CSVs from the raw dump

You don't need to do this, the processed CSVs are already in the repo. But if PhonePe adds a new quarter:

```bash
git clone --depth 1 https://github.com/PhonePe/pulse.git
pip install -r etl/requirements.txt
python etl/build_dataset.py --pulse ./pulse/data --out ./data/processed
```

The script also checks that the district numbers add up to the state numbers and that the category split adds up to the state totals. Both match exactly in the current dump, which was a relief.

## Repo layout

```
data/processed/          cleaned CSVs the report loads (4 files)
data/LICENSE-DATA.md     licence of the PhonePe Pulse data
etl/build_dataset.py     JSON dump -> CSVs, with sanity checks
powerbi/                 the .pbip project (TMDL model + report) and the theme
dax/measures.dax         every measure in one readable file
```

## Caveats

- This is **one app's data**, not all of UPI. PhonePe is the biggest UPI app by volume, but the shares and trends here are PhonePe's, not the whole market's.
- **Registered users and merchants are cumulative sign-ups**, not active users. "Transactions per user" is therefore a rough engagement number, not an exact one.
- Pulse gives **counts only** for the P2P / Retail / Utility split, so the payment mix is based on number of transactions, not value.
- **District boundaries change.** Delhi went from 11 to 13 districts in Q3 2026, and new districts show up in Andhra Pradesh, Goa and Haryana the same quarter. Those have no history yet.
- Merchant counts are missing for some small districts in early quarters. I left them blank rather than filling in zeros.
- Regions follow the zonal council grouping. Andaman & Nicobar and Lakshadweep are counted under Southern.

## What I'd add next

- A filled map of India by state. I left it out for now because the built-in map visuals need an online service and I wanted the file to work offline.
- Value by category. Older Pulse dumps had it, but the current one only has counts.
- PhonePe vs the NPCI totals, to get a rough market share by quarter.

## Data and licence

Data: [PhonePe Pulse](https://github.com/PhonePe/pulse) by PhonePe, licensed under [CDLA-Permissive-2.0](data/LICENSE-DATA.md). The processed CSVs in this repo are derived from it and shared under the same terms.

Code, model and report: MIT, see [LICENSE](LICENSE).
