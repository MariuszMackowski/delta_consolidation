# Delta Group Consolidation

Odoo 19 Community module that removes transactions between group companies and shows the group's results as if it were one company.

## Install

You need Docker with Compose. From this folder:

```bash
docker compose run --rm web odoo -d delta -i delta_group_demo --stop-after-init
docker compose up -d
```

The first command installs the module and loads the demo data. To install the module without demo data, use `-i delta_group_consolidation` instead.

Open http://localhost:8069/web?db=delta and log in as `admin` / `admin`. If port 8069 is taken, put `ODOO_PORT=8169` (or any free port) in a file named `.env`.

## Demo data

`delta_group_demo` creates Delta US, Delta Ukraine, Delta Poland and an elimination company, with bookings for January to April 2026. It includes Ukraine's USD 50,000 March invoice that Delta US books on 2 April, a partial credit note from Poland, and a payment that Poland records a day after Delta US sends it. Use it on a test database only.

Switch between the companies with the company selector at the top right.

## Run the eliminations

Open **Invoicing > Group > Run Eliminations**, pick any day of the month and press **Run Eliminations**. You need access to all companies of the group. The new entries open right away; later you find them under **Group > Elimination Entries**, with *Delta Eliminations* ticked in the company selector.

## See the group results

Open **Invoicing > Group > Group Results**, pick any day of the month, choose *Year to date* or *Selected month only* for the profit and loss, and press **Show Results**. You see the profit and loss and the balance sheet in USD, with one column per company, one for the eliminations and one for the group. **Print** saves it as a PDF.

A yellow warning at the top means the eliminations are missing or the companies' books changed since the last run: run the eliminations again for the months it names.

## Check the group results in five steps

No technical knowledge needed. The figures in brackets are what the demo data shows for March 2026.

1. **Run the month.** Open **Group > Run Eliminations**, pick a day in March 2026 and press **Run Eliminations**. You get one entry dated 31 March for each pair of companies, and its reversal on 1 April.
2. **Open the two 31 March entries.** Each line names the company that booked the amount. There must be no line called *Unexplained Difference*. *Cash in Transit* is money one company has sent and the other has not recorded yet (20,000.00, in the entry with Poland).
3. **Open Group > Group Results** for the same month, *Year to date*. There must be no yellow warning, and in every column *Total Assets* must equal *Total Liabilities and Equity* (Group: 735,038.76).
4. **Check that only outside business is left.** In the Group column, both *Loans* rows and *Investments in Subsidiaries* must show "–", and *Product Sales* must equal the sales to outside clients (480,000 + 30,000 + 75,000 = 585,000.00). Net profit is 225,460.43. That is 50,000 less than the three companies added together, because Delta US books Ukraine's March invoice only in April. Repeat steps 1 and 3 for April: the Eliminations column then shows no net profit.
5. **Compare one company with its own books.** Click **Delta US Inc.** in the company selector, open **Review > Journal Items**, filter *Date* so that it shows *Q1 2026*, and group by *Account*. For each account, debit minus credit must match the Delta US column for March, apart from the sign (*Bank*: 810,000 − 580,000 = 230,000.00). The other two companies work the same way, but in their own currency.

## Run the tests

```bash
docker compose run --rm web odoo -d delta_test -i delta_group_demo -u delta_group_consolidation --test-tags /delta_group_consolidation,/delta_group_demo --stop-after-init
```

## What is standard Odoo and what I added

| Need | Standard Odoo | Added |
|---|---|---|
| Separate books in USD, UAH and PLN | Companies, charts of accounts, company selector | – |
| Know which transactions are inside the group | Each company's own contact, used as partner on the entry | A check of which contacts belong to group companies |
| Eliminations | Journal entries, numbering, reversal, lock dates | An elimination company and a wizard that calculates and posts the entries |
| Amounts in USD | Currency rates and conversion | The choice of rate per type of account, and the translation difference (CTA) |
| Group profit and loss and balance sheet | Report engine and PDF printing | The report itself, with a warning when eliminations are out of date |
| Demo data and tests | Install hook, test framework | The data and the tests |

`delta_group_consolidation` holds the feature and needs only Odoo's Invoicing app (`account`). `delta_group_demo` holds the demo data and the tests that prove the numbers. The three companies' books are only read, never changed.

## How I used AI

I built this with Claude Code, an AI coding assistant. It wrote most of the code, tests and documents; I worked in stages and made every commit myself. The numbers were checked in these ways:

- The expected numbers were calculated before the module existed, by a [separate script](tools/expected_numbers.py) that does not use Odoo. The March profit can also be [checked by hand](docs/EXPECTED_NUMBERS.md#check-by-hand).
- The tests with those numbers were committed before the eliminations and the report.
- An AI code review looked for errors in the finished code. For example, it found that the warning missed a change of account; that is fixed and has a test.
- The steps above were run in a browser on a fresh database, and the figures match.

## Documents

- [Decision note](docs/DECISION_NOTE.md)
- [Assumptions](docs/ASSUMPTIONS.md)
- [Expected numbers](docs/EXPECTED_NUMBERS.md)
