# M1-01 Financial Validation

## Objective

Implement and validate the Phase 1 portfolio domain using a weighted average
cost basis and independent BUY/SELL holdings calculations.

## Implemented Formulas

- Purchase cost = quantity * purchase price + buy fee
- Average cost = total remaining cost basis / remaining quantity
- Disposed cost = sell quantity * average cost
- Net sale proceeds = sell quantity * sell price - sell fee
- Realized PnL = net sale proceeds - disposed cost
- Market value = holding quantity * latest price
- Unrealized PnL = market value - remaining cost basis

## Decimal and Rounding Policy

Financial fields use `Decimal`. Decimal values must not be constructed from
float values. Intermediate calculations use the active Decimal context (the
verified environment uses precision 28); display rounding is not applied in
the Phase 1 implementation.

## Synthetic Smoke Fixture

This fixture is synthetic and is not market-test evidence.

| Transaction | Quantity | Price | Fee |
|---|---:|---:|---:|
| BUY | 2 | 100 USD | 2 USD |
| BUY | 1 | 130 USD | 1 USD |
| SELL | 1 | 150 USD | 1 USD |

Expected:

- Initial purchase cost: 333 USD
- Average cost: 111 USD
- Remaining quantity: 2
- Remaining cost basis: 222 USD
- Net sale proceeds: 149 USD
- Realized PnL: 38 USD
- Latest price: 160 USD
- Market value: 320 USD
- Unrealized PnL: 98 USD
- Total PnL: 136 USD

## Final Test Status

Executed on Windows using Python 3.12.10 and pytest 9.2.0 in `.venv`:

- Full suite: 36 passed, 0 failed, 0 skipped
- Phase 1 suite: 29 passed, 0 failed, 0 skipped
- Data Contract suite: 7 passed
- Synthetic end-to-end service smoke fixture: passed

Actual smoke results:

- Remaining quantity: 2
- Remaining cost basis: 222 USD
- Average cost: 111 USD
- Realized PnL: 38 USD
- Market value: 320 USD
- Unrealized PnL: 98 USD
- Unrealized PnL percentage: 44.14414414414414414414414414 percent
- Total PnL: 136 USD

The repeating-cost regression also verified an average cost of
`1.666666666666666666666666667` for a 5/3 weighted average at Decimal
precision 28. No cent-level rounding policy is asserted or applied.
