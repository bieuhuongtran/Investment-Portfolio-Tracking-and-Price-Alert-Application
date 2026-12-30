import type {
  PerformanceResponse,
  Portfolio,
  Transaction,
  Valuation,
} from "./types";

export class PortfolioApi {
  constructor(
    private baseUrl: string,
    private token: string,
  ) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await fetch(`${this.baseUrl.replace(/\/$/, "")}${path}`, {
      ...init,
      redirect: "error",
      headers: {
        Authorization: `Bearer ${this.token}`,
        "Content-Type": "application/json",
        ...(init.headers ?? {}),
      },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(
        response.status === 401
          ? "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
          : (body.error ?? `Yêu cầu thất bại (${response.status})`),
      );
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  portfolios() {
    return this.request<Portfolio[]>("/portfolios");
  }
  createPortfolio(value: {
    portfolio_id: string;
    name: string;
    initial_cash: string;
    currency: string;
  }) {
    return this.request<Portfolio>("/portfolios", {
      method: "POST",
      body: JSON.stringify(value),
    });
  }
  renamePortfolio(id: string, name: string) {
    return this.request<Portfolio>(`/portfolios/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    });
  }
  deletePortfolio(id: string) {
    return this.request<void>(`/portfolios/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  }
  transactions(id: string) {
    return this.request<Transaction[]>(
      `/portfolios/${encodeURIComponent(id)}/transactions`,
    );
  }
  valuation(id: string) {
    return this.request<Valuation>(`/portfolios/${encodeURIComponent(id)}/pnl`);
  }
  performance(id: string) {
    return this.request<PerformanceResponse>(
      `/portfolios/${encodeURIComponent(id)}/performance`,
    );
  }
  trade(value: Omit<Transaction, "executed_at"> & { portfolio_id: string }) {
    return this.request<Transaction>("/transactions", {
      method: "POST",
      body: JSON.stringify(value),
    });
  }
}
