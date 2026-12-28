# Assumptions

Where the task does not say, this is what I decided.

**Scope and platform**
1. The module targets Odoo 19 Community, so it can be installed without an Enterprise licence.
2. The scenario year is 2026, the fiscal year is the calendar year, and all companies start on 1 January 2026 with no history.
3. Closing a year (moving eliminated profit into retained earnings) is out of scope.
4. "The standard Profit and Loss" means any report built on a company's own journal items; the module never adds to or changes them.

**Group structure**

5. Delta US owns 100% of both subsidiaries, so there are no minority interests.
6. Delta US paid in the subsidiaries' share capital on 1 January (Ukraine USD 50,000, Poland USD 25,000); it is eliminated against the investment, with no goodwill.
7. There are no transactions between Ukraine and Poland, but the module does not depend on that.

**Intercompany transactions**

8. A transaction is intercompany when its partner is another group company.
9. Intercompany services are expensed by Delta US when booked, so no unrealised profit is left in inventory or assets.
10. The loan is interest-free, long-term, and not repaid during the period.
11. Intercompany invoices carry no VAT; tax and payroll contributions are left out of the demo data.
12. Seller and buyer use the same document reference, which is how an invoice or payment is matched to its counterpart.

**Cut-off differences**

13. Each company's books stay as booked; Ukraine's March invoice is not accrued in Delta US's own books.
14. In March the group removes Ukraine's USD 50,000 of revenue and receivable; in April it removes the cost Delta US books on 2 April.
15. A payment sent but not yet received is shown as "Cash in transit" in the group balance sheet.
16. A difference that is not a known timing difference is shown on its own line for Finance to resolve, never hidden.

**Currency**

17. Exchange rates are fictional round numbers, entered as standard Odoo currency rates.
18. Profit and loss is translated at the rate on each transaction's date (IAS 21.39), not at a monthly average.
19. Assets and liabilities are translated at the month-end rate, share capital at its historical rate; the remainder is shown as a translation difference in equity (CTA).
20. Each company revalues its open USD balances at month end and reverses that on the first day of the next month.
21. Exchange differences on intercompany balances stay in the group result (IAS 21.45); the loan is treated as repayable, not as part of the net investment.

**Demo data**

22. External sales and costs are settled in cash the same day, except Delta US's March client invoice and supplier bill, which are settled in April.
23. April has external sales and payroll but no new intercompany invoices, so the effect of the late March bookings is easy to see.
