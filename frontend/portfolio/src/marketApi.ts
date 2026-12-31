export type Operator = "GT" | "GTE" | "LT" | "LTE";
export type AlertType = "ONE_TIME" | "REPEATING";

export interface Quote {
  asset_id: string;
  state: "fresh" | "stale" | "missing" | "invalid";
  price?: string;
  fetched_at?: string;
}
export interface PriceHistory { stored_at: string | null; points: { timestamp: string; close: string }[] }
export interface AlertInput {
  asset_id: string;
  operator: Operator;
  alert_type: AlertType;
  threshold: string;
  cooldown_seconds: string;
}
export interface AlertRule extends AlertInput {
  alert_id: string;
  status: string;
  enabled: boolean;
  version: string;
  last_triggered_at: string | null;
}
export interface AlertEvent {
  event_id: string;
  asset_id: string;
  operator: Operator;
  price: string;
  threshold: string;
  triggered_at: string;
  notification_status: string;
}

export class MarketApi {
  constructor(private baseUrl: string, private token: string) {}

  private async request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    const response = await fetch(`${this.baseUrl.replace(/\/$/, "")}${path}`, {
      method,
      headers: { Authorization: `Bearer ${this.token}`, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.error ?? error.message ?? `Request failed (${response.status})`);
    }
    return (response.status === 204 ? undefined : response.json()) as Promise<T>;
  }

  price(assetId: string) { return this.request<Quote>(`/prices/${encodeURIComponent(assetId)}`); }
  history(assetId: string) { return this.request<PriceHistory>(`/prices/${encodeURIComponent(assetId)}/history`); }
  alerts() { return this.request<AlertRule[]>("/alerts"); }
  events() { return this.request<AlertEvent[]>("/alerts/history"); }
  create(value: AlertInput & { alert_id: string }) { return this.request<AlertRule>("/alerts", "POST", value); }
  change(id: string, value: Record<string, string>) {
    return this.request<AlertRule>(`/alerts/${encodeURIComponent(id)}`, "PATCH", value);
  }
  remove(id: string, version: string) {
    return this.request<void>(`/alerts/${encodeURIComponent(id)}?version=${encodeURIComponent(version)}`, "DELETE");
  }
}
