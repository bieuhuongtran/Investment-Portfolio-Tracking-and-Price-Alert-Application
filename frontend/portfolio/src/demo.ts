import type { Portfolio, Snapshot, Transaction, Valuation } from "./types";
export const demoPortfolio: Portfolio = {
  portfolio_id: "demo-retirement",
  name: "Dài hạn",
  currency: "USD",
  cash_balance: "4200.00",
  version: 4,
  holdings: {
    "stock:AAPL": {
      asset_id: "stock:AAPL",
      quantity: "24",
      remaining_cost_basis: "4080",
      average_cost: "170",
      currency: "USD",
    },
    "stock:MSFT": {
      asset_id: "stock:MSFT",
      quantity: "9",
      remaining_cost_basis: "3150",
      average_cost: "350",
      currency: "USD",
    },
    "crypto:BTC": {
      asset_id: "crypto:BTC",
      quantity: "0.025",
      remaining_cost_basis: "1425",
      average_cost: "57000",
      currency: "USD",
    },
  },
};
export const demoValues: Valuation = {
  currency: "USD",
  asset_market_values: {
    "stock:AAPL": "4680",
    "stock:MSFT": "4050",
    "crypto:BTC": "1700",
  },
  total_asset_market_value: "10430",
  remaining_cost_basis: "8655",
  unrealized_pnl: "1775",
  realized_pnl: "0",
  total_pnl: "1775",
  asset_weights: {
    "stock:AAPL": "0.4487",
    "stock:MSFT": "0.3883",
    "crypto:BTC": "0.1630",
  },
};
export const demoSnapshots: Snapshot[] = [
  { timestamp: "2026-10-01T00:00:00Z", total_value: "9100", currency: "USD" },
  { timestamp: "2026-10-15T00:00:00Z", total_value: "9380", currency: "USD" },
  { timestamp: "2026-11-01T00:00:00Z", total_value: "9620", currency: "USD" },
  { timestamp: "2026-11-15T00:00:00Z", total_value: "10010", currency: "USD" },
  { timestamp: "2026-12-01T00:00:00Z", total_value: "10430", currency: "USD" },
];
export const demoTransactions: Transaction[] = [
  {
    transaction_id: "demo-tx-3",
    asset_id: "crypto:BTC",
    transaction_type: "BUY",
    quantity: "0.025",
    unit_price: "57000",
    fee: "0",
    currency: "USD",
    executed_at: "2026-09-18T10:30:00Z",
  },
  {
    transaction_id: "demo-tx-2",
    asset_id: "stock:MSFT",
    transaction_type: "BUY",
    quantity: "9",
    unit_price: "350",
    fee: "0",
    currency: "USD",
    executed_at: "2026-09-10T09:45:00Z",
  },
  {
    transaction_id: "demo-tx-1",
    asset_id: "stock:AAPL",
    transaction_type: "BUY",
    quantity: "24",
    unit_price: "170",
    fee: "0",
    currency: "USD",
    executed_at: "2026-09-01T14:12:00Z",
  },
];
