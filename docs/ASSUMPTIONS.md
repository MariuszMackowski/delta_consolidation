# Assumptions

Where the task does not say, this is what I decided.

**Scope and platform**
1. The module targets Odoo 19 Community, so it can be installed without an Enterprise licence.
2. The scenario year is 2026, the fiscal year is the calendar year, and all companies start on 1 January 2026 with no history.
3. As in Odoo itself, there is no year-end closing entry: when a new year starts, last year's eliminated profit is counted as equity.
4. "The standard Profit and Loss" means any report built on a company's own journal items; the module never adds to or changes them.

**Group structure**

5. Delta US owns 100% of both subsidiaries, so there are no minority interests.
6. Delta US paid in the subsidiaries' share capital on 1 January (Ukraine USD 50,000, Poland USD 25,000); it is eliminated against the investment, with no goodwill.
7. There are no transactions between Ukraine and Poland, but the module does not depend on that.
8. Group companies have no branches (Odoo sub-companies); the module refuses to run if one does.
9. Group companies use the same code, or else the same name, for the same account; the group results add them up on one row.

**Intercompany transactions**

10. A transaction is intercompany when its partner is another group company.
11. Intercompany services are expensed by Delta US when booked, so no unrealised profit is left in inventory or assets.
12. The loan is interest-free, long-term, and not repaid during the period.
13. Intercompany invoices carry no VAT, and tax lines are never eliminated because that tax is owed to the state; tax and payroll contributions are left out of the demo data.
14. Both companies use the same reference for a payment; if they do not, payments are matched by amount when received within 31 days, also when one side booked several payments as one. A payment that came back to its sender, or arrived with at most 5% missing, is not in transit.
15. Bank fees are booked without a group company as partner; otherwise they appear as an unexplained difference.

**Cut-off differences**

16. Each company's books stay as booked; Ukraine's March invoice is not accrued in Delta US's own books.
17. In March the group removes Ukraine's USD 50,000 of revenue and receivable; in April it removes the cost Delta US books on 2 April.
18. A payment sent but not received by the end of the same month is shown as "Cash in Transit"; if it is still missing a month later, it becomes an unexplained difference.
19. A difference that is not a known timing difference is shown on its own line for Finance to resolve, never hidden.

**Currency**

20. Exchange rates are fictional round numbers, entered as standard Odoo currency rates; the module refuses to run when a rate is missing for the date of a booking.
21. Profit and loss is translated at the rate on each transaction's date (IAS 21.39), not at a monthly average.
22. Assets and liabilities are translated at the month-end rate, share capital at its historical rate; the remainder is shown as a translation difference in equity (CTA).
23. Each company revalues its open USD balances at month end and reverses that on the first day of the next month.
24. Exchange differences on intercompany balances stay in the group result (IAS 21.45); the loan is treated as repayable, not as part of the net investment.

**Demo data**

25. External sales and costs are settled in cash the same day, except Delta US's March client invoice and supplier bill, which are settled in April.
26. April has external sales and payroll but no new intercompany invoices, so the effect of the late March bookings is easy to see.
27. Payroll is the only external cost of Ukraine and Poland; Delta US also has other external costs.
