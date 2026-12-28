# Decision note: eliminations

## What I chose

**Where.** Eliminations are normal journal entries in a separate technical company, *Delta Eliminations* (USD). Group = Delta US + Delta Ukraine + Delta Poland + Delta Eliminations. No elimination is ever posted in the three real companies, so their own reports always show their real books. The auditor can open each entry like any other.

**When.** Finance runs them at month end, after the three companies have closed the month. Running again replaces that month's entries, so a late correction does not create duplicates; the replaced entries stay visible as cancelled.

**How.** There is one entry per pair of companies (Ukraine–US, Poland–US):

- It covers the year to date and is dated the last day of the month. It is reversed on the first day of the next month, when the next entry takes over.
- It removes what *each side actually booked*, not only what matches. Timing differences are therefore handled without touching anyone's books, and they clear themselves the next month.
- It never touches bank accounts, exchange differences or external partners.

**The two cut-off cases at 31 March**

| Case | Elimination |
|---|---|
| Ukraine's USD 50,000 invoice, not yet booked by Delta US | Debit intercompany revenue, credit intercompany receivable. Without it, group profit is overstated by 50,000. |
| USD 20,000 paid to Poland, not yet recorded there | Debit cash in transit, credit intercompany receivable. Without it, the group's cash is understated by 20,000. |

Any other mismatch goes to a visible "unexplained difference" line.

## What I rejected

1. **Posting eliminations in Delta US's books, marked with a flag.** Fewer companies, but the parent's standard Profit and Loss would no longer show its real books unless every report filtered the flag out.
2. **Calculating eliminations only inside the report.** Always up to date, but there is no entry for the auditor to open, and past results could change without a trace.
3. **Creating an elimination as each invoice is posted.** One side often does not exist yet (Ukraine's March invoice), and credit notes, payments and month-end rates would all need corrections later.
4. **Eliminating only matched pairs.** Simple, but it leaves the 50,000 in March revenue, which is exactly the error to avoid.

## The cost of this choice

Group results are only as current as the last run, and each run depends on the companies having revalued their USD balances.
