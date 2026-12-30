export interface Holding {
  asset_id: string;
  quantity: string;
  remaining_cost_basis: string;
  average_cost: string;
  currency: string;
}

export interface Portfolio {
  portfolio_id: string;
  name: string;
  currency: string;
  cash_balance: string;
  holdings: Record<string, Holding>;
  version: number;
}

export interface Valuation {
  asset_price_fetched_at?: Record<string, string>;
  unrealized_roi_percent?: string;
  currency: string;
  asset_market_values: Record<string, string>;
  total_asset_market_value: string;
  remaining_cost_basis: string;
  unrealized_pnl: string;
  realized_pnl: string;
  total_pnl: string;
  asset_weights: Record<string, string>;
}

export interface Snapshot {
  timestamp: string;
  total_value: string;
  currency: string;
}

export interface Transaction {
  transaction_id: string;
  asset_id: string;
  transaction_type: "BUY" | "SELL";
  quantity: string;
  unit_price: string;
  fee: string;
  currency: string;
  executed_at: string;
}

export interface PerformanceResponse {
  snapshots: Snapshot[];
  performance: { observations: number; metrics: Record<string, number> | null };
}
