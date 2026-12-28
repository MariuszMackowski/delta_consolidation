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

## Run the tests

```bash
docker compose run --rm web odoo -d delta_test -i delta_group_demo -u delta_group_consolidation --test-tags /delta_group_consolidation,/delta_group_demo --stop-after-init
```

## Documents

- [Decision note](docs/DECISION_NOTE.md)
- [Assumptions](docs/ASSUMPTIONS.md)
- [Expected numbers](docs/EXPECTED_NUMBERS.md)
