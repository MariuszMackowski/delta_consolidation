# Delta Group Consolidation

Odoo 19 Community module that removes transactions between group companies and shows the group's results as if it were one company.

Work in progress: the module currently defines the group structure only.

## Install

You need Docker with Compose. From this folder:

```bash
docker compose run --rm web odoo -d delta -i delta_group_consolidation --stop-after-init
docker compose up -d
```

Open http://localhost:8069/web?db=delta and log in as `admin` / `admin`. If port 8069 is taken, put `ODOO_PORT=8169` (or any free port) in a file named `.env`.

## Run the tests

```bash
docker compose run --rm web odoo -d delta_test -i delta_group_consolidation -u delta_group_consolidation --test-tags /delta_group_consolidation --stop-after-init
```

## Documents

- [Decision note](docs/DECISION_NOTE.md)
- [Assumptions](docs/ASSUMPTIONS.md)
- [Expected numbers](docs/EXPECTED_NUMBERS.md)
