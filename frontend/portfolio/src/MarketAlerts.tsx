import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Line } from "react-chartjs-2";
import { Modal } from "./Modal";
import { MarketApi } from "./marketApi";
import type { AlertEvent, AlertInput, AlertRule, PriceHistory, Quote } from "./marketApi";

const ASSETS: Record<string, string> = {
  "stock:AAPL": "Apple · AAPL", "stock:TSLA": "Tesla · TSLA",
  "crypto:BTC": "Bitcoin · BTC", "crypto:ETH": "Ethereum · ETH",
};
const SIGN = { GT: ">", GTE: "≥", LT: "<", LTE: "≤" };
const STATE = { fresh: "Fresh", stale: "Stale", missing: "No price", invalid: "Invalid data" };
const STATUS: Record<string, string> = { ACTIVE: "Active", TRIGGERED: "Triggered", DISABLED: "Paused", ERROR: "Error" };
const SENT: Record<string, string> = { SENT: "Sent", PENDING: "Pending", FAILED: "Failed" };

const money = (value?: string) => value === undefined ? "—" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(Number(value));
const when = (value?: string | null) => value ? new Date(value).toLocaleString() : "—";

const demoQuotes: Quote[] = [["stock:AAPL", "195.00"], ["stock:TSLA", "248.50"], ["crypto:BTC", "68000"], ["crypto:ETH", "3400"]]
  .map(([asset_id, price]) => ({ asset_id, price, state: "fresh" }));
const demoHistory = (assetId: string): PriceHistory => {
  const last = Number(demoQuotes.find((quote) => quote.asset_id === assetId)?.price);
  return { stored_at: null, points: Array.from({ length: 30 }, (_, day) => ({
    timestamp: new Date(Date.UTC(2026, 11, day + 1)).toISOString(),
    close: (last * (0.9 + day / 290 + Math.sin(day / 2) / 60)).toFixed(2),
  })) };
};
const demoRules: AlertRule[] = [{ alert_id: "demo-alert", asset_id: "crypto:BTC", operator: "GTE", threshold: "70000", alert_type: "ONE_TIME", cooldown_seconds: "300", status: "ACTIVE", enabled: true, version: "1", last_triggered_at: null }];
const demoEvents: AlertEvent[] = [{ event_id: "demo-event", asset_id: "stock:AAPL", operator: "GTE", threshold: "190", price: "191.20", triggered_at: "2026-12-18T15:00:00Z", notification_status: "SENT" }];

type Editor = { rule?: AlertRule; id: string; value: AlertInput };

export function MarketAlerts({ demoMode, apiUrl, token, connectCount }: { demoMode: boolean; apiUrl: string; token: string; connectCount: number }) {
  const api = useMemo(() => new MarketApi(apiUrl, token), [apiUrl, token]);
  const connected = demoMode || Boolean(apiUrl && token);
  const [asset, setAsset] = useState("crypto:BTC");
  const [quotes, setQuotes] = useState<Quote[]>([]);
  const [history, setHistory] = useState<PriceHistory | null>(null);
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const fail = (cause: unknown) => setError(cause instanceof Error ? cause.message : "Request failed");

  const reload = useCallback(async () => {
    setError(""); setEditor(null);
    if (demoMode) { setQuotes(demoQuotes); setRules(demoRules); setEvents(demoEvents); setLoaded(true); return; }
    setLoaded(false); setQuotes([]); setRules([]); setEvents([]);
    if (!apiUrl || !token) return;
    setBusy(true);
    try {
      const [nextQuotes, nextRules, nextEvents] = await Promise.all([
        Promise.all(Object.keys(ASSETS).map((id) => api.price(id))), api.alerts(), api.events(),
      ]);
      setQuotes(nextQuotes); setRules(nextRules); setEvents(nextEvents); setLoaded(true);
    } catch (cause) { fail(cause); } finally { setBusy(false); }
  }, [api, apiUrl, token, demoMode]);

  // Chỉ tự tải khi đổi chế độ hoặc bấm Connect, không tải theo từng ký tự gõ vào ô token.
  useEffect(() => { void reload(); }, [demoMode, connectCount]);

  useEffect(() => {
    let current = true;
    setHistory(demoMode ? demoHistory(asset) : null);
    if (!demoMode && apiUrl && token && quotes.length) {
      api.history(asset).then((next) => { if (current) setHistory(next); }).catch((cause) => { if (current) fail(cause); });
    }
    return () => { current = false; };
  }, [api, apiUrl, token, demoMode, asset, quotes]);

  const open = (rule?: AlertRule) => setEditor({ rule, id: rule?.alert_id ?? crypto.randomUUID(), value: rule
    ? { asset_id: rule.asset_id, operator: rule.operator, alert_type: rule.alert_type, threshold: rule.threshold, cooldown_seconds: rule.cooldown_seconds }
    : { asset_id: asset, operator: "GTE", alert_type: "ONE_TIME", threshold: quotes.find((quote) => quote.asset_id === asset)?.price ?? "", cooldown_seconds: "300" } });
  const set = (patch: Partial<AlertInput>) => setEditor((previous) => previous && { ...previous, value: { ...previous.value, ...patch } });

  async function save(event: FormEvent) {
    event.preventDefault(); if (!editor) return;
    const { rule, id, value } = editor;
    setError(""); setBusy(true);
    try {
      if (demoMode) {
        setRules((rows) => rule
          ? rows.map((row) => row.alert_id === id ? { ...row, ...value } : row)
          : [{ ...value, alert_id: id, status: "ACTIVE", enabled: true, version: "1", last_triggered_at: null }, ...rows]);
      } else {
        if (rule) await api.change(id, { ...value, action: "edit", version: rule.version });
        else await api.create({ ...value, alert_id: id });
        setRules(await api.alerts());
      }
      setEditor(null);
    } catch (cause) { fail(cause); } finally { setBusy(false); }
  }

  async function act(rule: AlertRule, action: "pause" | "resume" | "delete") {
    if (action === "delete" && !window.confirm(`Delete the ${ASSETS[rule.asset_id]} alert?`)) return;
    setError(""); setBusy(true);
    try {
      if (demoMode) {
        setRules((rows) => action === "delete" ? rows.filter((row) => row.alert_id !== rule.alert_id)
          : rows.map((row) => row.alert_id === rule.alert_id ? { ...row, enabled: action === "resume", status: action === "resume" ? "ACTIVE" : "DISABLED" } : row));
      } else {
        if (action === "delete") await api.remove(rule.alert_id, rule.version);
        else await api.change(rule.alert_id, { action, version: rule.version });
        setRules(await api.alerts());
      }
    } catch (cause) { fail(cause); } finally { setBusy(false); }
  }

  return <>
    <div className="page-heading"><div><h1>Prices &amp; alerts</h1><p>Latest market prices and the price alerts you have set.</p></div>
      <div className="heading-actions"><button className="button button-outline" onClick={() => void reload()} disabled={!connected || busy}>Refresh</button><button className="button button-primary" onClick={() => open()} disabled={!loaded || busy}>＋ New alert</button></div></div>
    {error && !editor && <div className="alert alert-error"><b>Something needs attention</b><span>{error}</span><button onClick={() => setError("")}>×</button></div>}
    {busy && <div className="loading-line"><i /> Loading market data…</div>}
    {!loaded && !busy && <div className="empty-state"><h2>Connect to see prices</h2><p>Enter the API URL and token above, then press Refresh. Or turn on demo mode from Overview.</p></div>}
    {loaded && <>
      <div className="quote-grid">{quotes.map((quote) => <button key={quote.asset_id} className={`metric-card quote${quote.asset_id === asset ? " chosen" : ""}`} aria-pressed={quote.asset_id === asset} onClick={() => setAsset(quote.asset_id)}>
        <span>{ASSETS[quote.asset_id]}</span><strong>{money(quote.price)}</strong><span className={`tag ${quote.state}`}>{demoMode ? "Sample" : STATE[quote.state]}</span><small>{quote.fetched_at ? `Updated ${when(quote.fetched_at)}` : ""}</small></button>)}</div>

      <section className="card market-card"><div className="card-heading"><div><h2>Daily close · {ASSETS[asset]}</h2><p>{demoMode ? "Illustrative sample series" : history?.stored_at ? `Saved ${when(history.stored_at)}` : "From saved price history"}</p></div></div>
        <div className="chart-area">{history && history.points.length >= 2
          ? <Line data={{ labels: history.points.map((point) => new Date(point.timestamp).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" })), datasets: [{ data: history.points.map((point) => Number(point.close)), borderColor: "#4778eb", borderWidth: 2.5, pointRadius: 0, pointHitRadius: 8, tension: 0.25 }] }} options={{ maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (item) => money(String(item.parsed.y)) } } }, scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 6 } } } }} />
          : <div className="chart-empty">{history ? "No price history in the last 7 days." : "Price history is not loaded yet."}</div>}</div></section>

      <section className="card market-card"><div className="card-heading"><div><h2>Your alerts</h2><p>An alert fires when the price first meets its condition. Stock alerts are saved, but the current scheduled check does not fire them yet.</p></div></div>
        <div className="table-scroll"><table><thead><tr><th>ASSET</th><th>CONDITION</th><th>TYPE</th><th>STATUS</th><th>LAST TRIGGERED</th><th>ACTIONS</th></tr></thead><tbody>
          {rules.map((rule) => <tr key={rule.alert_id}><td>{ASSETS[rule.asset_id] ?? rule.asset_id}</td><td>Price {SIGN[rule.operator]} {money(rule.threshold)}</td><td>{rule.alert_type === "ONE_TIME" ? "Once" : `Repeats, ${rule.cooldown_seconds}s cooldown`}</td><td>{STATUS[rule.status] ?? rule.status}</td><td>{when(rule.last_triggered_at)}</td>
            <td className="row-actions"><button className="button button-outline small" disabled={busy} onClick={() => open(rule)}>Edit</button><button className="button button-outline small" disabled={busy} onClick={() => void act(rule, rule.enabled ? "pause" : "resume")}>{rule.enabled ? "Pause" : "Turn on"}</button><button className="button button-outline small" disabled={busy} onClick={() => void act(rule, "delete")}>Delete</button></td></tr>)}
          {rules.length === 0 && <tr><td className="table-empty" colSpan={6}>No alerts yet. Choose “New alert” to add one.</td></tr>}
        </tbody></table></div></section>

      <section className="card market-card"><div className="card-heading"><div><h2>Alert history</h2><p>Times an alert has fired</p></div></div>
        <div className="table-scroll"><table><thead><tr><th>ASSET</th><th>CONDITION</th><th>PRICE</th><th>TRIGGERED</th><th>NOTIFICATION</th></tr></thead><tbody>
          {events.map((item) => <tr key={item.event_id}><td>{ASSETS[item.asset_id] ?? item.asset_id}</td><td>Price {SIGN[item.operator]} {money(item.threshold)}</td><td>{money(item.price)}</td><td>{when(item.triggered_at)}</td><td>{SENT[item.notification_status] ?? item.notification_status}</td></tr>)}
          {events.length === 0 && <tr><td className="table-empty" colSpan={5}>No alert has fired yet.</td></tr>}
        </tbody></table></div></section>
    </>}
    {editor && <Modal title={editor.rule ? "Edit alert" : "New price alert"} close={() => { setEditor(null); setError(""); }}><form onSubmit={save}>
      <label>Asset<select disabled={Boolean(editor.rule)} value={editor.value.asset_id} onChange={(e) => set({ asset_id: e.target.value })}>{Object.entries(ASSETS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <label>Condition<select value={editor.value.operator} onChange={(e) => set({ operator: e.target.value as AlertInput["operator"] })}><option value="GTE">At or above (≥)</option><option value="GT">Above (&gt;)</option><option value="LTE">At or below (≤)</option><option value="LT">Below (&lt;)</option></select></label>
      <label>Threshold (USD)<input required type="number" min="0.00000001" step="any" value={editor.value.threshold} onChange={(e) => set({ threshold: e.target.value })} /></label>
      <label>Type<select value={editor.value.alert_type} onChange={(e) => set({ alert_type: e.target.value as AlertInput["alert_type"] })}><option value="ONE_TIME">Once</option><option value="REPEATING">Repeating</option></select></label>
      {editor.value.alert_type === "REPEATING" && <label>Cooldown (seconds)<input required type="number" min="0" max="604800" step="1" value={editor.value.cooldown_seconds} onChange={(e) => set({ cooldown_seconds: e.target.value })} /></label>}
      {error && <div className="alert alert-error">{error}</div>}
      <button className="button button-primary modal-submit" disabled={busy}>{editor.rule ? "Save changes" : "Create alert"}</button>
    </form></Modal>}
  </>;
}
