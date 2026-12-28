# Expected numbers

The figures the module has to reproduce, for 31 March and 30 April 2026. They were calculated before the module was written, by [expected_numbers.py](../tools/expected_numbers.py), which does not use Odoo. US = Delta US, UA = Delta Ukraine, PL = Delta Poland. IC = intercompany.

## Check by hand

**Group profit to 31 March, from outside transactions only**

| | USD |
|---|---:|
| External sales: 480,000 (US) + 30,000 (UA) + 75,000 (PL) | 585,000.00 |
| Payroll: 180,000 + 90,000 + 45,000 | -315,000.00 |
| Other external costs (US) | -30,000.00 |
| Ukraine: gain on January invoice, UAH 40,000 / 42 | 952.38 |
| Ukraine: loss on loan, UAH 200,000 × (43 − 40) / 43 | -13,953.49 |
| Poland: loss on open invoices, PLN 6,000 / 3.90 | -1,538.46 |
| **Group profit** | **225,460.43** |

**Intercompany positions at 31 March**

| USD | Seller's receivable | US payable | Difference | Reason |
|---|---:|---:|---:|---|
| Ukraine | 50,000 | 0 | 50,000 | March invoice booked by US on 2 April |
| Poland | 64,000 | 44,000 | 20,000 | Payment recorded by Poland on 1 April |

Poland's receivable: 20,000 + 22,000 − 2,000 credit note + 24,000 = 64,000.

**What goes wrong without the cut-off handling:** March year-to-date profit would be 275,460.43 instead of 225,460.43, and April alone would be 48,020.85 instead of 98,020.85.

## Rates used (local currency per USD, fictional)

| | 1 Jan | 31 Jan | 28 Feb | 31 Mar | 30 Apr |
|---|---:|---:|---:|---:|---:|
| UAH | 40.00 | 41.00 | 42.00 | 43.00 | 44.00 |
| PLN | 4.00 | 4.10 | 4.00 | 3.90 | 4.00 |

Each rate applies until the next date.

## Full tables

### Standalone books at 2026-03-31, own currency (credit balances negative)

| Account | US (USD) | UA (UAH) | PL (PLN) |
|---|---:|---:|---:|
| External revenue | -480,000.00 | -1,230,000.00 | -302,500.00 |
| IC revenue | – | -5,680,000.00 | -255,600.00 |
| Payroll | 180,000.00 | 3,690,000.00 | 181,500.00 |
| Other external costs | 30,000.00 | – | – |
| IC costs | 149,000.00 | – | – |
| FX result | – | 560,000.00 | 6,000.00 |
| Bank | 230,000.00 | 11,110,000.00 | 221,000.00 |
| External receivables | 170,000.00 | – | – |
| IC receivables | – | 2,150,000.00 | 249,600.00 |
| IC loan receivable | 200,000.00 | – | – |
| Investment in subsidiaries | 75,000.00 | – | – |
| External payables | -10,000.00 | – | – |
| IC payables | -44,000.00 | – | – |
| IC loan payable | – | -8,600,000.00 | – |
| Share capital | -500,000.00 | -2,000,000.00 | -100,000.00 |

### Standalone books at 2026-04-30, own currency (credit balances negative)

| Account | US (USD) | UA (UAH) | PL (PLN) |
|---|---:|---:|---:|
| External revenue | -660,000.00 | -1,660,000.00 | -400,000.00 |
| IC revenue | – | -5,680,000.00 | -255,600.00 |
| Payroll | 240,000.00 | 4,980,000.00 | 240,000.00 |
| Other external costs | 40,000.00 | – | – |
| IC costs | 199,000.00 | – | – |
| FX result | – | 710,000.00 | 1,600.00 |
| Bank | 500,000.00 | 10,250,000.00 | 338,000.00 |
| IC receivables | – | 2,200,000.00 | 176,000.00 |
| IC loan receivable | 200,000.00 | – | – |
| Investment in subsidiaries | 75,000.00 | – | – |
| IC payables | -94,000.00 | – | – |
| IC loan payable | – | -8,800,000.00 | – |
| Share capital | -500,000.00 | -2,000,000.00 | -100,000.00 |

### Profit and loss, 1 January to 2026-03-31

| USD | US | UA | PL | Eliminations | Group |
|---|---:|---:|---:|---:|---:|
| External revenue | 480,000.00 | 30,000.00 | 75,000.00 | – | 585,000.00 |
| IC revenue | – | 135,000.00 | 64,000.00 | -199,000.00 | – |
| Payroll | -180,000.00 | -90,000.00 | -45,000.00 | – | -315,000.00 |
| Other external costs | -30,000.00 | – | – | – | -30,000.00 |
| IC costs | -149,000.00 | – | – | 149,000.00 | – |
| FX result | – | -13,001.11 | -1,538.46 | – | -14,539.57 |
| **Net profit** | 121,000.00 | 61,998.89 | 92,461.54 | -50,000.00 | 225,460.43 |

### Balance sheet at 2026-03-31

| USD | US | UA | PL | Eliminations | Group |
|---|---:|---:|---:|---:|---:|
| Bank | 230,000.00 | 258,372.09 | 56,666.67 | – | 545,038.76 |
| Cash in transit | – | – | – | 20,000.00 | 20,000.00 |
| External receivables | 170,000.00 | – | – | – | 170,000.00 |
| IC receivables | – | 50,000.00 | 64,000.00 | -114,000.00 | – |
| IC loan receivable | 200,000.00 | – | – | -200,000.00 | – |
| Investment in subsidiaries | 75,000.00 | – | – | -75,000.00 | – |
| **Total assets** | 675,000.00 | 308,372.09 | 120,666.67 | -369,000.00 | 735,038.76 |
| External payables | 10,000.00 | – | – | – | 10,000.00 |
| IC payables | 44,000.00 | – | – | -44,000.00 | – |
| IC loan payable | – | 200,000.00 | – | -200,000.00 | – |
| **Total liabilities** | 54,000.00 | 200,000.00 | – | -244,000.00 | 10,000.00 |
| Share capital | 500,000.00 | 50,000.00 | 25,000.00 | -75,000.00 | 500,000.00 |
| Net profit for the year | 121,000.00 | 61,998.89 | 92,461.54 | -50,000.00 | 225,460.43 |
| Translation difference (CTA) | – | -3,626.80 | 3,205.13 | – | -421.67 |
| **Total equity** | 621,000.00 | 108,372.09 | 120,666.67 | -125,000.00 | 725,038.76 |

### Profit and loss, 1 January to 2026-04-30

| USD | US | UA | PL | Eliminations | Group |
|---|---:|---:|---:|---:|---:|
| External revenue | 660,000.00 | 40,000.00 | 100,000.00 | – | 800,000.00 |
| IC revenue | – | 135,000.00 | 64,000.00 | -199,000.00 | – |
| Payroll | -240,000.00 | -120,000.00 | -60,000.00 | – | -420,000.00 |
| Other external costs | -40,000.00 | – | – | – | -40,000.00 |
| IC costs | -199,000.00 | – | – | 199,000.00 | – |
| FX result | – | -16,093.07 | -425.64 | – | -16,518.71 |
| **Net profit** | 181,000.00 | 38,906.93 | 103,574.36 | – | 323,481.29 |

### Balance sheet at 2026-04-30

| USD | US | UA | PL | Eliminations | Group |
|---|---:|---:|---:|---:|---:|
| Bank | 500,000.00 | 232,954.55 | 84,500.00 | – | 817,454.55 |
| Cash in transit | – | – | – | – | – |
| External receivables | – | – | – | – | – |
| IC receivables | – | 50,000.00 | 44,000.00 | -94,000.00 | – |
| IC loan receivable | 200,000.00 | – | – | -200,000.00 | – |
| Investment in subsidiaries | 75,000.00 | – | – | -75,000.00 | – |
| **Total assets** | 775,000.00 | 282,954.55 | 128,500.00 | -369,000.00 | 817,454.55 |
| External payables | – | – | – | – | – |
| IC payables | 94,000.00 | – | – | -94,000.00 | – |
| IC loan payable | – | 200,000.00 | – | -200,000.00 | – |
| **Total liabilities** | 94,000.00 | 200,000.00 | – | -294,000.00 | – |
| Share capital | 500,000.00 | 50,000.00 | 25,000.00 | -75,000.00 | 500,000.00 |
| Net profit for the year | 181,000.00 | 38,906.93 | 103,574.36 | – | 323,481.29 |
| Translation difference (CTA) | – | -5,952.38 | -74.36 | – | -6,026.74 |
| **Total equity** | 681,000.00 | 82,954.55 | 128,500.00 | -75,000.00 | 817,454.55 |

### Group result for April alone

| USD | YTD April | YTD March | April |
|---|---:|---:|---:|
| External revenue | 800,000.00 | 585,000.00 | 215,000.00 |
| IC revenue | – | – | – |
| Payroll | -420,000.00 | -315,000.00 | -105,000.00 |
| Other external costs | -40,000.00 | -30,000.00 | -10,000.00 |
| IC costs | – | – | – |
| FX result | -16,518.71 | -14,539.57 | -1,979.15 |
| **Net profit** | 323,481.29 | 225,460.43 | 98,020.85 |
