import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Modal } from "./Modal";
import { MarketAlerts } from "./MarketAlerts";
import { Doughnut, Line } from "react-chartjs-2";
import {
  ArcElement, CategoryScale, Chart as ChartJS, Filler, Legend, LinearScale,
  LineElement, PointElement, Tooltip,
} from "chart.js";
import { PortfolioApi } from "./api";
import type { PerformanceResponse, Portfolio, Snapshot, Transaction, Valuation } from "./types";

ChartJS.register(ArcElement, CategoryScale, Filler, Legend, LinearScale, LineElement, PointElement, Tooltip);

const demoPortfolio: Portfolio = {
  portfolio_id: "demo-retirement", name: "Long term", currency: "USD", cash_balance: "4200.00", version: 4,
  holdings: {
    "stock:AAPL": { asset_id: "stock:AAPL", quantity: "24", remaining_cost_basis: "4080", average_cost: "170", currency: "USD" },
    "stock:MSFT": { asset_id: "stock:MSFT", quantity: "9", remaining_cost_basis: "3150", average_cost: "350", currency: "USD" },
    "crypto:BTC": { asset_id: "crypto:BTC", quantity: "0.025", remaining_cost_basis: "1425", average_cost: "57000", currency: "USD" },
  },
};
const demoValues: Valuation = {
  currency: "USD", asset_market_values: { "stock:AAPL": "4680", "stock:MSFT": "4050", "crypto:BTC": "1700" },
  total_asset_market_value: "10430", remaining_cost_basis: "8655", unrealized_pnl: "1775",
  realized_pnl: "320", total_pnl: "2095", asset_weights: { "stock:AAPL": "0.4487", "stock:MSFT": "0.3883", "crypto:BTC": "0.1630" },
};
const demoSnapshots: Snapshot[] = [
  { timestamp: "2026-10-01T00:00:00Z", total_value: "9100", currency: "USD" },
  { timestamp: "2026-10-15T00:00:00Z", total_value: "9380", currency: "USD" },
  { timestamp: "2026-11-01T00:00:00Z", total_value: "9620", currency: "USD" },
  { timestamp: "2026-11-15T00:00:00Z", total_value: "10010", currency: "USD" },
  { timestamp: "2026-12-01T00:00:00Z", total_value: "10430", currency: "USD" },
];
const demoTransactions: Transaction[] = [
  { transaction_id: "demo-tx-3", asset_id: "crypto:BTC", transaction_type: "BUY", quantity: "0.025", unit_price: "57000", fee: "0", currency: "USD", executed_at: "2026-11-18T10:30:00Z" },
  { transaction_id: "demo-tx-2", asset_id: "stock:MSFT", transaction_type: "BUY", quantity: "9", unit_price: "350", fee: "0", currency: "USD", executed_at: "2026-11-10T09:45:00Z" },
  { transaction_id: "demo-tx-1", asset_id: "stock:AAPL", transaction_type: "BUY", quantity: "24", unit_price: "170", fee: "0", currency: "USD", executed_at: "2026-10-20T14:12:00Z" },
];

const money = (value: string | number, currency = "USD") => new Intl.NumberFormat("en-US", {
  style: "currency", currency, maximumFractionDigits: 2,
}).format(Number(value) || 0);
const symbol = (assetId: string) => assetId.split(":")[1] ?? assetId;

export default function App() {
  const [demoMode, setDemoMode] = useState(import.meta.env.VITE_DEMO_MODE === "true");
  const [apiUrl, setApiUrl] = useState(import.meta.env.VITE_API_BASE_URL ?? "");
  const [token, setToken] = useState("");
  const [portfolios, setPortfolios] = useState<Portfolio[]>(demoMode ? [demoPortfolio] : []);
  const [selectedId, setSelectedId] = useState(demoMode ? demoPortfolio.portfolio_id : "");
  const [valuation, setValuation] = useState<Valuation | null>(demoMode ? demoValues : null);
  const [performance, setPerformance] = useState<PerformanceResponse | null>(demoMode ? { snapshots: demoSnapshots, performance: { observations: 5, metrics: { total_return: 0.146 } } } : null);
  const [transactions, setTransactions] = useState<Transaction[]>(demoMode ? demoTransactions : []);
  const [view, setView] = useState<"overview" | "alerts">(window.location.hash === "#alerts" ? "alerts" : "overview");
  const [connectCount, setConnectCount] = useState(0);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [tradeOpen, setTradeOpen] = useState(false);
  const [createName, setCreateName] = useState("");
  const [tradeSide, setTradeSide] = useState<"BUY" | "SELL">("BUY");
  const [assetId, setAssetId] = useState("stock:AAPL");
  const [quantity, setQuantity] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [fee, setFee] = useState("0");

  const showView = (next: "overview" | "alerts") => { setView(next); window.location.hash = next; };
  useEffect(() => {
    const sync = () => setView(window.location.hash === "#alerts" ? "alerts" : "overview");
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  const api = useMemo(() => new PortfolioApi(apiUrl, token), [apiUrl, token]);
  const selected = portfolios.find((portfolio) => portfolio.portfolio_id === selectedId);
  const nowLabel = new Date().toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric", year: "numeric",
  }).toUpperCase();
  const roi = Number(valuation?.remaining_cost_basis ?? 0) > 0
    ? (Number(valuation?.unrealized_pnl ?? 0) / Number(valuation?.remaining_cost_basis ?? 1)) * 100
    : 0;

  function toggleDemoMode() {
    if (demoMode) {
      setDemoMode(false); setPortfolios([]); setSelectedId(""); setValuation(null);
      setPerformance(null); setTransactions([]); return;
    }
    setDemoMode(true); setPortfolios([demoPortfolio]); setSelectedId(demoPortfolio.portfolio_id);
    setValuation(demoValues);
    setPerformance({ snapshots: demoSnapshots, performance: { observations: 5, metrics: { total_return: 0.146 } } });
    setTransactions(demoTransactions); setError("");
  }

  const refresh = useCallback(async () => {
    if (demoMode) {
      setPortfolios([demoPortfolio]); setSelectedId(demoPortfolio.portfolio_id);
      setValuation(demoValues); setPerformance({ snapshots: demoSnapshots, performance: { observations: 5, metrics: { total_return: 0.146 } } });
      setTransactions(demoTransactions); setError(""); return;
    }
    if (!apiUrl || !token) return;
    setBusy(true); setError("");
    try {
      const rows = await api.portfolios();
      setPortfolios(rows);
      const nextId = rows.some((row) => row.portfolio_id === selectedId) ? selectedId : rows[0]?.portfolio_id ?? "";
      setSelectedId(nextId);
      if (!nextId) { setValuation(null); setPerformance(null); setTransactions([]); return; }
      const [v, p, t] = await Promise.all([api.valuation(nextId), api.performance(nextId), api.transactions(nextId)]);
      setValuation(v); setPerformance(p); setTransactions(t);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to load portfolio data");
    } finally { setBusy(false); }
  }, [api, apiUrl, demoMode, selectedId, token]);

  useEffect(() => { if (!demoMode) void refresh(); }, [refresh, demoMode]);

  const filteredHoldings = Object.values(selected?.holdings ?? {}).filter((holding) =>
    holding.asset_id.toLowerCase().includes(query.toLowerCase()));
  const snapshotRows = performance?.snapshots ?? [];
  const recentTransactions = [...transactions].sort(
    (left, right) => Date.parse(right.executed_at) - Date.parse(left.executed_at),
  );
  const valuesByAsset = valuation?.asset_market_values ?? {};
  const lineData = {
    labels: snapshotRows.map((row) => new Date(row.timestamp).toLocaleDateString("en-US", { month: "short", day: "numeric" })),
    datasets: [{ data: snapshotRows.map((row) => Number(row.total_value)), fill: true, tension: 0.36,
      borderColor: "#4778eb", borderWidth: 2.5, pointRadius: 2.5, pointBackgroundColor: "#fff",
      backgroundColor: (context: { chart: { ctx: CanvasRenderingContext2D; chartArea?: { top: number; bottom: number } } }) => {
        const { ctx, chartArea } = context.chart; if (!chartArea) return "rgba(71,120,235,.08)";
        const gradient = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
        gradient.addColorStop(0, "rgba(71,120,235,.22)"); gradient.addColorStop(1, "rgba(71,120,235,0)"); return gradient;
      },
    }],
  };
  const doughnutData = {
    labels: Object.keys(valuesByAsset).map(symbol),
    datasets: [{ data: Object.values(valuesByAsset).map(Number), backgroundColor: ["#4778eb", "#23a78b", "#f0ad58", "#aa83ed"], borderWidth: 0, hoverOffset: 5 }],
  };
  const chartOptions = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (item: { parsed: { y: number | null } }) => money(item.parsed.y ?? 0, selected?.currency) } } }, scales: { x: { grid: { display: false }, border: { display: false }, ticks: { color: "#8b94a7", maxTicksLimit: 6 } }, y: { grid: { color: "#edf0f5" }, border: { display: false }, ticks: { color: "#8b94a7", callback: (value: string | number) => `$${Number(value).toLocaleString()}` } } } } as const;

  async function createPortfolio(event: FormEvent) {
    event.preventDefault(); setNotice(""); setError("");
    const id = `portfolio-${crypto.randomUUID()}`;
    try {
      if (demoMode) {
        const next: Portfolio = { ...demoPortfolio, portfolio_id: id, name: createName.trim(), holdings: {}, cash_balance: "0", version: 0 };
        setPortfolios((previous) => [...previous, next]); setSelectedId(id); setValuation(null); setPerformance(null); setTransactions([]);
      } else {
        const created = await api.createPortfolio({ portfolio_id: id, name: createName.trim(), currency: "USD" });
        setPortfolios((previous) => [...previous, created]); setSelectedId(id);
        setValuation(null); setPerformance(null); setTransactions([]);
      }
      setCreateOpen(false); setCreateName(""); setNotice("Portfolio created.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Create failed"); }
  }

  async function renamePortfolio() {
    if (!selected) return;
    const nextName = window.prompt("Portfolio name", selected.name)?.trim();
    if (!nextName) return;
    try {
      if (!demoMode) await api.renamePortfolio(selected.portfolio_id, nextName);
      setPortfolios((rows) => rows.map((row) => row.portfolio_id === selected.portfolio_id ? { ...row, name: nextName } : row));
      setNotice("Portfolio name updated.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Rename failed"); }
  }

  async function deletePortfolio() {
    if (!selected || !window.confirm(`Delete “${selected.name}”? Only an empty portfolio can be deleted.`)) return;
    try {
      if (!demoMode) await api.deletePortfolio(selected.portfolio_id);
      const remaining = portfolios.filter((row) => row.portfolio_id !== selected.portfolio_id);
      setPortfolios(remaining); setSelectedId(remaining[0]?.portfolio_id ?? ""); setValuation(null); setPerformance(null); setTransactions([]);
      setNotice("Portfolio deleted.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Delete failed"); }
  }

  async function submitTrade(event: FormEvent) {
    event.preventDefault(); if (!selected) return;
    const id = crypto.randomUUID();
    const trade: Transaction = { transaction_id: id, asset_id: assetId.trim(), transaction_type: tradeSide,
      quantity, unit_price: unitPrice, fee, currency: selected.currency, executed_at: new Date().toISOString() };
    try {
      if (!demoMode) await api.trade({ ...trade, portfolio_id: selected.portfolio_id });
      else setTransactions((rows) => [trade, ...rows]);
      setTradeOpen(false); setNotice(demoMode ? "Demo transaction added for this session; sample valuation remains illustrative." : "Simulated trade recorded.");
      if (!demoMode) await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Trade failed"); }
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark">N</div><span>northstar<span className="brand-dot">.</span></span></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav><button className={`nav-item${view === "overview" ? " active" : ""}`} onClick={() => showView("overview")} aria-label="Overview"><span className="nav-icon">◫</span> Overview</button><button className={`nav-item${view === "alerts" ? " active" : ""}`} onClick={() => showView("alerts")} aria-label="Prices and alerts"><span className="nav-icon">◉</span> Prices &amp; alerts</button><a className="nav-item"><span className="nav-icon">▤</span> Portfolios</a><a className="nav-item"><span className="nav-icon">⌁</span> Analytics</a></nav>
      <div className="sidebar-bottom"><div className="help-card"><div className="help-icon">?</div><div><strong>Need a hand?</strong><span>Visit the help center</span></div><span className="arrow">↗</span></div><div className="profile"><div className="avatar">HB</div><div className="profile-copy"><strong>Hương Biểu</strong><span>Personal workspace</span></div><button className="dots" aria-label="Profile menu">···</button></div></div>
    </aside>
    <main className="main-content">
      <header className="topbar"><div className="breadcrumbs">Workspace <span>/</span> <b>{view === "alerts" ? "Prices & alerts" : "Portfolio overview"}</b></div><div className="top-actions"><span className="market-status"><i className={valuation ? "ready" : "waiting"} /> Market data <b>{demoMode ? "Sample" : valuation ? "Eligible" : "Not connected"}</b></span><button className="icon-button" aria-label="Notifications">♧<i className="notification-dot" /></button><div className="top-avatar">HB</div></div></header>
      <div className="page-wrap">
        {view === "overview" && <div className="page-heading"><div><div className="eyebrow">{nowLabel}</div><h1>Good morning, Hương <span>✦</span></h1><p>Here’s what’s happening with your investments today.</p></div><div className="heading-actions"><button className="button button-quiet" onClick={toggleDemoMode}>{demoMode ? "Demo mode · On" : "Demo mode · Off"}</button><button className="button button-primary" onClick={() => setTradeOpen(true)} disabled={!selected}>＋ New transaction</button></div></div>}
        {demoMode && <div className="demo-banner"><span>◈</span><div><b>Demo workspace</b><span>Illustrative sample values only. They are not live prices or investment results.</span></div><button onClick={() => setDemoMode(false)}>Switch to API</button></div>}
        {!demoMode && <div className="connection-panel"><div><b>Connect your portfolio API</b><span>Use your deployed API URL and a short-lived Cognito access token. The token stays in this tab only.</span></div><input value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} placeholder="https://api-id.execute-api.us-east-1.amazonaws.com/dev" aria-label="API base URL"/><input type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="Cognito bearer token" aria-label="Cognito bearer token"/><button className="button button-primary" onClick={() => { setConnectCount((count) => count + 1); void refresh(); }}>Connect</button></div>}
        <div hidden={view !== "alerts"}><MarketAlerts demoMode={demoMode} apiUrl={import.meta.env.VITE_ALERTS_API_URL || apiUrl} token={token} connectCount={connectCount} /></div>
        {view === "overview" && <>
        {error && <div className="alert alert-error"><b>Something needs attention</b><span>{error}</span><button onClick={() => setError("")}>×</button></div>}
        {notice && <div className="alert alert-success"><span>✓</span>{notice}<button onClick={() => setNotice("")}>×</button></div>}
        <section className="portfolio-toolbar"><div className="portfolio-picker"><div className="portfolio-avatar">{selected?.name.slice(0, 1) ?? "—"}</div><div className="select-copy"><span>ACTIVE PORTFOLIO</span><select value={selectedId} onChange={(e) => { setSelectedId(e.target.value); if (demoMode) { const isSample = e.target.value === demoPortfolio.portfolio_id; setValuation(isSample ? demoValues : null); setPerformance(isSample ? { snapshots: demoSnapshots, performance: { observations: 5, metrics: { total_return: 0.146 } } } : null); setTransactions(isSample ? demoTransactions : []); } }} aria-label="Active portfolio">{portfolios.length === 0 && <option value="">No portfolios yet</option>}{portfolios.map((item) => <option key={item.portfolio_id} value={item.portfolio_id}>{item.name}</option>)}</select></div><button className="dots toolbar-dots" aria-label="Portfolio actions" onClick={() => void renamePortfolio()}>···</button></div><div className="toolbar-right"><span className="last-updated">{valuation ? "Prices eligible · quote time unavailable" : "No eligible valuation"}</span><button className="button button-outline" onClick={() => setCreateOpen(true)}>＋ Add portfolio</button><button className="button button-outline" onClick={() => void deletePortfolio()} disabled={!selected}>Delete</button></div></section>
        {busy && <div className="loading-line"><i /> Refreshing portfolio data…</div>}
        {!selected && !busy ? <div className="empty-state"><div className="empty-icon">◫</div><h2>Your portfolio starts here</h2><p>Create a portfolio to track holdings, simulated trades, and snapshots.</p><button className="button button-primary" onClick={() => setCreateOpen(true)}>＋ Create portfolio</button></div> : <>
          <section className="metric-grid">
            <Metric title="Total portfolio value" value={money(Number(valuation?.total_asset_market_value ?? 0) + Number(selected?.cash_balance ?? 0), selected?.currency)} change="Across invested assets & cash" icon="◈" tone="blue" />
            <Metric title="Total cost basis" value={money(valuation?.remaining_cost_basis ?? "0", selected?.currency)} change="Current open positions" icon="◷" tone="violet" />
            <Metric title="Unrealized P&L" value={money(valuation?.unrealized_pnl ?? "0", selected?.currency)} change="On open positions" icon="↗" tone="green" positive={Number(valuation?.unrealized_pnl ?? 0) >= 0} />
            <Metric title="Realized P&L" value={money(valuation?.realized_pnl ?? "0", selected?.currency)} change="From completed sells" icon="⌁" tone="orange" positive={Number(valuation?.realized_pnl ?? 0) >= 0} />
            <Metric title="Unrealized ROI" value={`${roi.toFixed(2)}%`} change="Unrealized P&L / open cost basis" icon="％" tone="blue" positive={roi >= 0} />
          </section>
          <div className="content-grid">
            <section className="card performance-card"><div className="card-heading"><div><h2>Portfolio performance</h2><p>Value captured in saved snapshots</p></div><span className="pill">Snapshot history</span></div><div className="performance-total">{money(Number(valuation?.total_asset_market_value ?? 0) + Number(selected?.cash_balance ?? 0), selected?.currency)}<span className="range-chip">All time⌄</span></div><div className="chart-area">{snapshotRows.length >= 2 ? <Line data={lineData} options={chartOptions} /> : <div className="chart-empty">Add at least two snapshots to see portfolio history.</div>}</div><div className="chart-footer"><span><i className="legend-dot blue" />Portfolio value</span><span>{snapshotRows.length} saved snapshots</span></div></section>
            <section className="card allocation-card"><div className="card-heading"><div><h2>Asset allocation</h2><p>Current invested value</p></div><button className="dots" aria-label="Allocation options">···</button></div><div className="donut-wrap">{Object.keys(valuesByAsset).length ? <><Doughnut data={doughnutData} options={{ cutout: "76%", plugins: { legend: { display: false } }, maintainAspectRatio: false }} /><div className="donut-center"><span>Invested</span><b>{money(valuation?.total_asset_market_value ?? "0", selected?.currency)}</b></div></> : <div className="chart-empty">Allocation appears after eligible market prices are available.</div>}</div><div className="allocation-legend">{Object.entries(valuesByAsset).map(([asset, value], index) => <div className="legend-row" key={asset}><span className={`legend-dot c${index % 4}`} /><span>{symbol(asset)}</span><b>{money(value, selected?.currency)}</b><small>{((Number(value) / Number(valuation?.total_asset_market_value || 1)) * 100).toFixed(1)}%</small></div>)}</div></section>
          </div>
          <section className="card holdings-card"><div className="card-heading holdings-heading"><div><h2>Holdings</h2><p>Your currently open positions <span className="count-pill">{filteredHoldings.length}</span></p></div><div className="table-actions"><label className="search"><span>⌕</span><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search assets" /></label><button className="button button-outline small" onClick={() => setTradeOpen(true)}>＋ Trade</button></div></div><div className="table-scroll"><table><thead><tr><th>ASSET</th><th>QUANTITY</th><th>AVG. COST</th><th>PRICE</th><th>MARKET VALUE</th><th>UNREALIZED P&L</th><th>ROI</th><th>LAST UPDATED</th></tr></thead><tbody>{filteredHoldings.map((holding) => { const market = valuesByAsset[holding.asset_id]; const current = market ? Number(market) / Number(holding.quantity) : null; const pnl = market ? Number(market) - Number(holding.remaining_cost_basis) : null; const holdingRoi = Number(holding.remaining_cost_basis) > 0 && pnl !== null ? pnl / Number(holding.remaining_cost_basis) * 100 : null; return <tr key={holding.asset_id}><td><div className="asset-cell"><div className={`asset-icon ${holding.asset_id.startsWith("crypto") ? "crypto" : "stock"}`}>{symbol(holding.asset_id).slice(0, 1)}</div><div><b>{symbol(holding.asset_id)}</b><span>{holding.asset_id.startsWith("crypto") ? "Cryptocurrency" : "US equity"}</span></div></div></td><td>{holding.quantity}</td><td>{money(holding.average_cost, holding.currency)}</td><td>{current === null ? <span className="muted">Unavailable</span> : money(current, holding.currency)}</td><td>{market ? money(market, holding.currency) : <span className="muted">—</span>}</td><td>{pnl === null ? <span className="muted">—</span> : <span className={pnl >= 0 ? "positive" : "negative"}>{pnl >= 0 ? "+" : ""}{money(pnl, holding.currency)}</span>}</td><td>{holdingRoi === null ? <span className="muted">—</span> : <span className={holdingRoi >= 0 ? "positive" : "negative"}>{holdingRoi.toFixed(2)}%</span>}</td><td><span className="freshness"><i />Price time unavailable</span></td></tr>; })}{filteredHoldings.length === 0 && <tr><td className="table-empty" colSpan={8}>No holdings match this search.</td></tr>}</tbody></table></div><div className="table-footer"><span>Showing {filteredHoldings.length} of {Object.keys(selected?.holdings ?? {}).length} holdings · Cash {money(selected?.cash_balance ?? "0", selected?.currency)}</span><span>Latest price timestamp is not currently returned by the API</span></div></section>
          <section className="card activity-card"><div className="card-heading"><div><h2>Recent transactions</h2><p>{demoMode ? "Sample activity · not sent to API" : "Portfolio transaction ledger"}</p></div><button className="button button-quiet small" onClick={() => setTradeOpen(true)}>New transaction ＋</button></div><div className="activity-list">{recentTransactions.slice(0, 4).map((tx) => <div className="activity-row" key={tx.transaction_id}><div className={`activity-icon ${tx.transaction_type.toLowerCase()}`}>{tx.transaction_type === "BUY" ? "↘" : "↗"}</div><div className="activity-main"><b>{tx.transaction_type} {symbol(tx.asset_id)}</b><span>{new Date(tx.executed_at).toLocaleString()}</span></div><span className="activity-qty">{tx.quantity} units</span><b className="activity-value">{money(Number(tx.quantity) * Number(tx.unit_price), tx.currency)}</b></div>)}{transactions.length === 0 && <div className="table-empty">No transactions recorded yet.</div>}</div></section>
        </>}
        </>}
        <footer className="page-footer"><span>Northstar Portfolio · Financial tracking only, no real trading</span><span>Prices and analytics are informational</span></footer>
      </div>
    </main>
    {createOpen && <Modal title="Create portfolio" close={() => setCreateOpen(false)}><form onSubmit={createPortfolio}><label>Portfolio name<input required value={createName} onChange={(e) => setCreateName(e.target.value)} placeholder="e.g. Long term" /></label><div className="modal-note">New portfolios use USD for the current MVP.</div><button className="button button-primary modal-submit">Create portfolio</button></form></Modal>}
    {tradeOpen && <Modal title="New simulated transaction" close={() => setTradeOpen(false)}><form onSubmit={submitTrade}><div className="segmented"><button type="button" className={tradeSide === "BUY" ? "chosen" : ""} onClick={() => setTradeSide("BUY")}>Buy</button><button type="button" className={tradeSide === "SELL" ? "chosen" : ""} onClick={() => setTradeSide("SELL")}>Sell</button></div><label>Canonical asset ID<input required pattern="(stock|crypto):[A-Z0-9._-]+" value={assetId} onChange={(e) => setAssetId(e.target.value)} /></label><div className="form-row"><label>Quantity<input required type="number" min="0.00000001" step="any" value={quantity} onChange={(e) => setQuantity(e.target.value)} /></label><label>Unit price<input required type="number" min="0.00000001" step="any" value={unitPrice} onChange={(e) => setUnitPrice(e.target.value)} /></label></div><label>Fee<input type="number" min="0" step="any" value={fee} onChange={(e) => setFee(e.target.value)} /></label><div className="modal-note">This records a simulated trade in the portfolio ledger. It does not place a market order.</div><button className="button button-primary modal-submit">Record {tradeSide.toLowerCase()}</button></form></Modal>}
  </div>;
}

function Metric({ title, value, change, icon, tone, positive }: { title: string; value: string; change: string; icon: string; tone: string; positive?: boolean }) {
  return <article className="metric-card"><div className="metric-top"><span>{title}</span><span className={`metric-icon ${tone}`}>{icon}</span></div><strong>{value}</strong><div className="metric-bottom">{positive !== undefined && <span className={positive ? "positive" : "negative"}>{positive ? "↗" : "↘"} </span>}{change}</div></article>;
}
