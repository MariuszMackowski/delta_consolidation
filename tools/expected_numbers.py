"""Expected group figures for the demo scenario, calculated without Odoo.

Run: python3 tools/expected_numbers.py

The module's tests compare Odoo's results with these figures, so this file must
never import or copy code from the module. Signs: debit +, credit -.
"""
from collections import defaultdict
from fractions import Fraction as F

# Units of local currency per 1 USD, valid from the given date (fictional).
RATES = {
    "UAH": {"01-01": F(40), "01-31": F(41), "02-28": F(42), "03-31": F(43), "04-30": F(44)},
    "PLN": {"01-01": F("4.00"), "01-31": F("4.10"), "02-28": F("4.00"), "03-31": F("3.90"), "04-30": F("4.00")},
}
CURRENCY = {"US": "USD", "UA": "UAH", "PL": "PLN"}
MONTH_END = {1: "01-31", 2: "02-28", 3: "03-31", 4: "04-30"}

PNL = ["External revenue", "IC revenue", "Payroll", "Other external costs", "IC costs", "FX result"]
ASSETS = ["Bank", "Cash in transit", "External receivables", "IC receivables", "IC loan receivable",
          "Investment in subsidiaries"]
LIABILITIES = ["External payables", "IC payables", "IC loan payable"]
EQUITY = ["Share capital"]

entries = []  # (company, date, account, amount in company currency)


def rate(company, date):
    cur = CURRENCY[company]
    return F(1) if cur == "USD" else RATES[cur][max(d for d in RATES[cur] if d <= date)]


def post(company, date, debit, credit, amount, usd=False):
    amount = F(amount) * (rate(company, date) if usd else 1)
    entries.extend([(company, date, debit, amount), (company, date, credit, -amount)])


def fx(company, date, account, gain):
    """Exchange difference on a USD balance, in company currency (gain > 0)."""
    post(company, date, account, "FX result", gain)


def build():
    # Capital and loan
    post("US", "01-01", "Bank", "Share capital", 500_000)
    for sub, amount in (("UA", 50_000), ("PL", 25_000)):
        post("US", "01-01", "Investment in subsidiaries", "Bank", amount)
        post(sub, "01-01", "Bank", "Share capital", amount, usd=True)
    post("US", "01-15", "IC loan receivable", "Bank", 200_000)
    post("UA", "01-15", "Bank", "IC loan payable", 200_000, usd=True)

    # External sales and costs, on the 15th
    us_sales = {1: 150_000, 2: 160_000, 3: 170_000, 4: 180_000}
    for m in range(1, 5):
        day = f"{m:02}-15"
        unpaid = m == 3  # the March client invoice and supplier bill are settled in April
        post("US", day, "External receivables" if unpaid else "Bank", "External revenue", us_sales[m])
        post("US", day, "Payroll", "Bank", 60_000)
        post("US", day, "Other external costs", "External payables" if unpaid else "Bank", 10_000)
    for m, sales, payroll in ((1, 400_000, 1_200_000), (2, 410_000, 1_230_000),
                              (3, 420_000, 1_260_000), (4, 430_000, 1_290_000)):
        post("UA", f"{m:02}-15", "Bank", "External revenue", sales)
        post("UA", f"{m:02}-15", "Payroll", "Bank", payroll)
    for m, sales, payroll in ((1, 100_000, 60_000), (2, 102_500, 61_500), (3, 100_000, 60_000), (4, 97_500, 58_500)):
        post("PL", f"{m:02}-15", "Bank", "External revenue", sales)
        post("PL", f"{m:02}-15", "Payroll", "Bank", payroll)
    post("US", "04-15", "Bank", "External receivables", 170_000)
    post("US", "04-15", "External payables", "Bank", 10_000)

    # Intercompany invoices: seller, amount, seller date, buyer date
    for seller, amount, sold, booked in (
        ("UA", 40_000, "01-31", "01-31"), ("UA", 45_000, "02-28", "02-28"), ("UA", 50_000, "03-31", "04-02"),
        ("PL", 20_000, "01-31", "01-31"), ("PL", 22_000, "02-28", "02-28"), ("PL", 24_000, "03-31", "03-31"),
    ):
        post(seller, sold, "IC receivables", "IC revenue", amount, usd=True)
        post("US", booked, "IC costs", "IC payables", amount)
    # Partial credit note on Poland's February invoice
    post("PL", "03-15", "IC revenue", "IC receivables", 2_000, usd=True)
    post("US", "03-15", "IC payables", "IC costs", 2_000)
    # Payments: seller, amount, date paid by US, date recorded by the seller
    for seller, amount, paid, received in (
        ("UA", 40_000, "02-28", "02-28"), ("UA", 45_000, "03-20", "03-20"), ("PL", 20_000, "03-31", "04-01"),
    ):
        post("US", paid, "IC payables", "Bank", amount)
        post(seller, received, "Bank", "IC receivables", amount, usd=True)

    # Realised differences: invoice rate -> payment rate
    fx("UA", "02-28", "IC receivables", 40_000 * (F(42) - F(41)))
    fx("PL", "04-01", "IC receivables", 20_000 * (F("3.90") - F("4.10")))

    # Month-end revaluation of open USD items, reversed on the first day of the next month
    open_items = {  # month: [(company, account, signed USD balance, original rate)]
        1: [("UA", "IC loan payable", -200_000, 40)],
        2: [("UA", "IC loan payable", -200_000, 40), ("PL", "IC receivables", 20_000, "4.10")],
        3: [("UA", "IC loan payable", -200_000, 40), ("PL", "IC receivables", 20_000, "4.10"),
            ("PL", "IC receivables", 20_000, "4.00")],
        4: [("UA", "IC loan payable", -200_000, 40), ("UA", "IC receivables", 50_000, 43),
            ("PL", "IC receivables", 24_000, "3.90")],
    }
    for m, items in open_items.items():
        for company, account, usd, original in items:
            gain = usd * (rate(company, MONTH_END[m]) - F(original))
            fx(company, MONTH_END[m], account, gain)
            fx(company, f"{m + 1:02}-01", account, -gain)


# Eliminations at each month end, year to date, written by hand from the scenario.
ELIMINATIONS = {
    3: {
        "UA-US": {"IC revenue": 135_000, "IC costs": -85_000, "IC receivables": -50_000,
                  "IC loan payable": 200_000, "IC loan receivable": -200_000,
                  "Share capital": 50_000, "Investment in subsidiaries": -50_000},
        "PL-US": {"IC revenue": 64_000, "IC costs": -64_000, "IC payables": 44_000, "Cash in transit": 20_000,
                  "IC receivables": -64_000, "Share capital": 25_000, "Investment in subsidiaries": -25_000},
    },
    4: {
        "UA-US": {"IC revenue": 135_000, "IC costs": -135_000, "IC payables": 50_000, "IC receivables": -50_000,
                  "IC loan payable": 200_000, "IC loan receivable": -200_000,
                  "Share capital": 50_000, "Investment in subsidiaries": -50_000},
        "PL-US": {"IC revenue": 64_000, "IC costs": -64_000, "IC payables": 44_000, "IC receivables": -44_000,
                  "Share capital": 25_000, "Investment in subsidiaries": -25_000},
    },
}


def balances(company, start, end, how):
    """how: local | usd_actual (rate of each entry's date) | usd_closing."""
    out = defaultdict(F)
    for comp, date, account, amount in entries:
        if comp == company and start <= date <= end:
            out[account] += amount / {"local": 1, "usd_actual": rate(comp, date), "usd_closing": rate(comp, end)}[how]
    return out


def fmt(value):
    value = round(float(value), 2)
    return "–" if value == 0 else f"{value:,.2f}"


def table(header, rows):
    print("| " + " | ".join(header) + " |\n|" + "---|" + "---:|" * (len(header) - 1))
    for label, values in rows:
        print(f"| {label} | " + " | ".join(fmt(v) for v in values) + " |")
    print()


def report(m):
    end = MONTH_END[m]
    elim = defaultdict(F)
    for pair, lines in ELIMINATIONS[m].items():
        assert sum(lines.values()) == 0, pair
        for account, amount in lines.items():
            elim[account] += amount
    head = ["USD", "US", "UA", "PL", "Eliminations", "Group"]

    def rows(accounts, per_company, sign):
        for a in accounts:
            vals = [sign * per_company[c][a] for c in CURRENCY] + [sign * elim[a]]
            yield a, vals + [sum(vals)]

    def total(label, data):
        return f"**{label}**", [sum(col) for col in zip(*(v for _, v in data))]

    ytd = {c: balances(c, "01-01", end, "usd_actual") for c in CURRENCY}
    closing = {c: balances(c, "01-01", end, "usd_closing") for c in CURRENCY}

    print(f"### Profit and loss, 1 January to {end}\n")
    pnl = list(rows(PNL, ytd, -1))
    profit = total("Net profit", pnl)
    table(head, pnl + [profit])

    print(f"### Balance sheet at {end}\n")
    assets = list(rows(ASSETS, closing, 1))
    liabilities = list(rows(LIABILITIES, closing, -1))
    capital = list(rows(EQUITY, ytd, -1))
    ta, tl = total("Total assets", assets), total("Total liabilities", liabilities)
    cta = [a - l - e - p for a, l, e, p in zip(ta[1], tl[1], capital[0][1], profit[1])]
    assert cta[0] == 0 and cta[3] == 0  # no translation in the USD parent or in the eliminations
    te = [e + p + c for e, p, c in zip(capital[0][1], profit[1], cta)]
    table(head, assets + [ta] + liabilities + [tl] + capital
          + [("Net profit for the year", profit[1]), ("Translation difference (CTA)", cta), ("**Total equity**", te)])

    group = {label: v[-1] for label, v in pnl + assets + liabilities + capital}
    assert all(abs(v) < F(1, 100) for label, v in group.items() if label.startswith(("IC ", "Investment")))
    return [v[-1] for _, v in pnl + [profit]]


def standalone(m):
    data = {c: balances(c, "01-01", MONTH_END[m], "local") for c in CURRENCY}
    print(f"### Standalone books at {MONTH_END[m]}, own currency (credit balances negative)\n")
    table(["Account", "US (USD)", "UA (UAH)", "PL (PLN)"],
          [(a, [data[c][a] for c in CURRENCY]) for a in PNL + ASSETS + LIABILITIES + EQUITY
           if any(data[c][a] for c in CURRENCY)])


if __name__ == "__main__":
    build()
    for company in CURRENCY:
        assert sum(e[3] for e in entries if e[0] == company) == 0
    standalone(3)
    standalone(4)
    march = report(3)
    april = report(4)
    print("### Group result for April alone\n")
    table(["USD", "YTD April", "YTD March", "April"],
          [(a, [y, x, y - x]) for a, y, x in zip(PNL + ["**Net profit**"], april, march)])
