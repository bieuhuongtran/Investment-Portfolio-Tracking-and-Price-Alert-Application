import { useState, useEffect, useRef } from "react";
import type { FormEvent } from "react";
import { PortfolioApi } from "./api";
import type {
  Portfolio,
  PerformanceResponse,
  Valuation,
  Transaction,
} from "./types";
import {
  demoPortfolio,
  demoSnapshots,
  demoTransactions,
  demoValues,
} from "./demo";
import { Charts } from "./Charts";

const base = import.meta.env.VITE_API_BASE_URL?.trim();
const client = import.meta.env.VITE_COGNITO_CLIENT_ID?.trim();
const fmt = (n: number | string | undefined, currency = "USD") =>
  n == null || !Number.isFinite(Number(n))
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency,
        maximumFractionDigits: 2,
      }).format(Number(n));
const displayName = (p: Portfolio) =>
  p.name
    .replace(/^TV[12](?:\s+TV[12])?\s+/i, "")
    .replace(/^Integration Test$/i, "Danh mục thử nghiệm") || "Danh mục";
const ticker = (id: string) => id.split(":").pop();
const date = (time?: string) =>
  time
    ? new Date(time).toLocaleString("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })
    : "—";
const errorText = (e: unknown) =>
  e instanceof TypeError
    ? "Không kết nối được máy chủ. Kiểm tra mạng và địa chỉ API."
    : e instanceof Error
      ? e.message
      : "Không tải được dữ liệu.";
const tone = (n?: number | string) =>
  Number(n) > 0 ? "gain" : Number(n) < 0 ? "loss" : "";
type Details = { v?: Valuation; p?: PerformanceResponse; t?: Transaction[] };
type Action = "Tạo danh mục" | "Đổi tên" | "Xóa danh mục" | "Ghi giao dịch";
function Logo() {
  return (
    <strong className="logo">
      <svg
        width="29"
        height="29"
        viewBox="0 0 30 30"
        fill="currentColor"
        aria-hidden="true"
      >
        <path d="M2 15l7-4v16H2zm10-5 7-4v21h-7zm10-5 7-4v26h-7z" />
      </svg>
      Danh mục đầu tư
    </strong>
  );
}
function Login({
  open,
  preview,
}: {
  open: (session: { api: PortfolioApi; rows: Portfolio[] }) => void;
  preview: () => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const url = new URL(base || String(form.get("url")));
      if (
        url.protocol !== "https:" ||
        url.username ||
        url.password ||
        url.search ||
        url.hash
      )
        throw Error("Hãy nhập địa chỉ HTTPS của API.");
      let token = String(form.get("token") || "")
        .trim()
        .replace(/^Bearer\s+/i, "");
      if (client && base) {
        const res = await fetch(
          "https://cognito-idp.us-east-1.amazonaws.com/",
          {
            method: "POST",
            headers: {
              "Content-Type": "application/x-amz-json-1.1",
              "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth",
            },
            body: JSON.stringify({
              AuthFlow: "USER_PASSWORD_AUTH",
              ClientId: client,
              AuthParameters: {
                USERNAME: String(form.get("user")).trim(),
                PASSWORD: form.get("password"),
              },
            }),
          },
        );
        const data = await res.json();
        if (data.ChallengeName)
          throw Error("Tài khoản cần xác minh thêm trong Cognito.");
        if (!res.ok || !data.AuthenticationResult?.IdToken)
          throw Error(
            "Không đăng nhập được. Kiểm tra tài khoản và cấu hình Cognito.",
          );
        token = data.AuthenticationResult.IdToken;
      }
      if (!token) throw Error("Vui lòng nhập ID token.");
      const api = new PortfolioApi(
        import.meta.env.DEV && base ? "/portfolio-api" : url.href,
        token,
      );
      const rows = await api.portfolios();
      if (!Array.isArray(rows)) throw Error("API trả về dữ liệu không hợp lệ.");
      open({ api, rows });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <Logo />
      <form onSubmit={submit}>
        <h1>{client && base ? "Đăng nhập" : "Kết nối danh mục"}</h1>
        {!base && (
          <label>
            Địa chỉ API
            <input name="url" type="url" placeholder="https://…/dev" required />
          </label>
        )}
        {client && base ? (
          <>
            <label>
              Tên đăng nhập
              <input name="user" required autoComplete="username" />
            </label>
            <label>
              Mật khẩu
              <input
                name="password"
                type="password"
                required
                autoComplete="current-password"
              />
            </label>
          </>
        ) : (
          <label>
            ID token Cognito
            <input type="password" name="token" required autoComplete="off" />
          </label>
        )}
        {error && <div role="alert">{error}</div>}
        <button className="primary" disabled={busy}>
          {busy ? "Đang kết nối…" : "Tiếp tục"}
        </button>
        <button type="button" disabled={busy} onClick={preview}>
          Xem danh mục mẫu
        </button>
      </form>
    </main>
  );
}
export default function App() {
  const [session, setSession] = useState<
    { api: PortfolioApi; rows: Portfolio[] } | "sample" | null
  >(import.meta.env.VITE_DEMO_MODE === "true" ? "sample" : null);
  if (!session)
    return <Login open={setSession} preview={() => setSession("sample")} />;
  return (
    <Dashboard
      api={session === "sample" ? null : session.api}
      initial={session === "sample" ? undefined : session.rows}
      exit={() => setSession(null)}
    />
  );
}
function Dashboard({
  api,
  initial,
  exit,
}: {
  api: PortfolioApi | null;
  initial?: Portfolio[];
  exit: () => void;
}) {
  const [rows, setRows] = useState<Portfolio[]>(api ? [] : [demoPortfolio]);
  const [id, setId] = useState(api ? "" : demoPortfolio.portfolio_id);
  const [details, setDetails] = useState<Details>(
    api
      ? {}
      : {
          v: demoValues,
          t: demoTransactions,
          p: {
            snapshots: demoSnapshots,
            performance: { observations: 5, metrics: null },
          },
        },
  );
  const [busy, setBusy] = useState(!!api);
  const [error, setError] = useState("");
  const [action, setAction] = useState<Action>();
  const [query, setQuery] = useState("");
  const [ledger, setLedger] = useState(false);
  const [loaded, setLoaded] = useState(!api);
  const [notice, setNotice] = useState("");
  const seq = useRef(0);
  const selected = rows.find((r) => r.portfolio_id === id);
  async function load(preferred: string, existing?: Portfolio[]) {
    if (!api) return;
    const n = ++seq.current;
    setBusy(true);
    setError("");
    setDetails({});
    setLoaded(false);
    try {
      const list = existing ?? (await api.portfolios());
      if (n !== seq.current) return;
      const next =
        list.find((r) => r.portfolio_id === preferred) ??
        list.find((r) => Object.keys(r.holdings).length) ??
        list[0];
      setRows(list);
      setId(next?.portfolio_id ?? "");
      setLoaded(true);
      if (!next) return;
      const key = next.portfolio_id;
      const [v, p, t] = await Promise.allSettled([
        api.valuation(key),
        api.performance(key),
        api.transactions(key),
      ]);
      if (n !== seq.current) return;
      setDetails({
        v: v.status === "fulfilled" ? v.value : undefined,
        p: p.status === "fulfilled" ? p.value : undefined,
        t: t.status === "fulfilled" ? t.value : undefined,
      });
      const errors = [v, p, t].flatMap((r, i) =>
        r.status === "rejected"
          ? [
              ["Định giá", "Hiệu suất", "Giao dịch"][i] +
                ": " +
                errorText(r.reason),
            ]
          : [],
      );
      setError(errors.join(" · "));
    } catch (e) {
      if (n === seq.current) {
        setRows([]);
        setId("");
        setError(errorText(e));
      }
    } finally {
      if (n === seq.current) setBusy(false);
    }
  }
  useEffect(() => {
    void load("", initial);
    return () => {
      seq.current++;
    };
  }, [api]);
  const { v, p, t } = details;
  const cash = selected?.cash_balance;
  const money = (n?: number | string) => fmt(n, selected?.currency);
  const holdings = Object.values(selected?.holdings ?? {}).filter((h) =>
    h.asset_id.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const roi =
    v?.unrealized_roi_percent ??
    (v && Number(v.remaining_cost_basis) > 0
      ? (Number(v.unrealized_pnl) * 100) / Number(v.remaining_cost_basis)
      : undefined);
  const times = Object.values(v?.asset_price_fetched_at ?? {}).sort();
  function open(a: Action) {
    setAction(a);
    setNotice("");
  }
  return (
    <>
      <header>
        <div className="wrap">
          <Logo />
          <nav>
            {["Tổng quan", "Giao dịch"].map((title, i) => (
              <button
                key={title}
                aria-pressed={ledger === !!i}
                onClick={() => setLedger(!!i)}
              >
                {title}
              </button>
            ))}
          </nav>
          <button className="exit" onClick={exit}>
            {api ? "Đăng xuất" : "Thoát bản mẫu"}
          </button>
        </div>
      </header>
      <main className="wrap">
        <div className="toolbar">
          <div className="picker">
            {selected && (
              <select
                aria-label="Danh mục"
                disabled={busy}
                value={id}
                onChange={(e) => {
                  setQuery("");
                  setNotice("");
                  void load(e.target.value);
                }}
              >
                {rows.map((r) => (
                  <option key={r.portfolio_id} value={r.portfolio_id}>
                    {displayName(r)}
                  </option>
                ))}
              </select>
            )}
            {api && loaded && (
              <details>
                <summary aria-label="Quản lý danh mục">•••</summary>
                <div>
                  {(
                    ["Tạo danh mục", "Đổi tên", "Xóa danh mục"] as Action[]
                  ).map((a) => (
                    <button
                      disabled={busy || (!selected && a !== "Tạo danh mục")}
                      key={a}
                      onClick={(e) => {
                        e.currentTarget.closest("details")!.open = false;
                        open(a);
                      }}
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </details>
            )}
          </div>
          {api ? (
            <div className="tools">
              <button disabled={busy} onClick={() => void load(id)}>
                {busy ? "Đang tải…" : "Làm mới"}
              </button>
              <button
                className="primary"
                disabled={busy || !loaded}
                onClick={() =>
                  open(selected ? "Ghi giao dịch" : "Tạo danh mục")
                }
              >
                {selected ? "+ Ghi giao dịch" : "+ Tạo danh mục"}
              </button>
            </div>
          ) : (
            <small>Dữ liệu mẫu · Chỉ xem</small>
          )}
        </div>
        {error && <div role="alert">{error}</div>}
        {notice && <p role="status">{notice}</p>}
        {!selected && !busy && !error && (
          <section className="empty">
            Bạn chưa có danh mục. Chọn “Tạo danh mục” để bắt đầu.
          </section>
        )}
        {selected && !ledger && (
          <>
            <section className="summary">
              <Metric
                label="Tổng tài sản"
                value={money(
                  v && cash != null
                    ? Number(v.total_asset_market_value) + Number(cash)
                    : undefined,
                )}
              />
              <Metric label="Tiền mặt" value={money(cash)} />
              <Metric
                label="Vốn đang đầu tư"
                value={money(v?.remaining_cost_basis)}
              />
              <Metric
                label="Lãi/lỗ chưa chốt"
                value={money(v?.unrealized_pnl)}
                color={tone(v?.unrealized_pnl)}
                extra={roi != null ? Number(roi).toFixed(2) + "%" : ""}
              />
              <Metric
                label="Lãi/lỗ đã chốt"
                value={money(v?.realized_pnl)}
                color={tone(v?.realized_pnl)}
              />
            </section>
            <Charts key={id} p={p} v={v} busy={busy} money={money} />
            <section>
              <div className="heading">
                <h2>Tài sản đang nắm giữ</h2>
                <input
                  type="search"
                  aria-label="Tìm mã"
                  placeholder="Tìm mã tài sản"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "Mã",
                        "Số lượng",
                        "Giá vốn TB",
                        "Thị giá",
                        "Giá trị",
                        "Lãi/lỗ",
                        "Tỷ suất",
                        "Giá cập nhật",
                      ].map((x) => (
                        <th key={x}>{x}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {holdings.map((h) => {
                      const a = h.asset_id,
                        val = v?.asset_market_values[a],
                        profit =
                          val == null
                            ? undefined
                            : Number(val) - Number(h.remaining_cost_basis);
                      return (
                        <tr key={a}>
                          <td>
                            <b>{ticker(a)}</b>
                            <small>
                              {a.startsWith("crypto:")
                                ? "Tiền mã hóa"
                                : "Cổ phiếu"}
                            </small>
                          </td>
                          <td>{h.quantity}</td>
                          <td>{money(h.average_cost)}</td>
                          <td>
                            {money(
                              val != null && Number(h.quantity) > 0
                                ? Number(val) / Number(h.quantity)
                                : undefined,
                            )}
                          </td>
                          <td>{money(val)}</td>
                          <td className={tone(profit)}>{money(profit)}</td>
                          <td className={tone(profit)}>
                            {profit != null &&
                            Number(h.remaining_cost_basis) > 0
                              ? (
                                  (profit * 100) /
                                  Number(h.remaining_cost_basis)
                                ).toFixed(2) + "%"
                              : "—"}
                          </td>
                          <td>{date(v?.asset_price_fetched_at?.[a])}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {!holdings.length && (
                <p className="empty">
                  {query ? "Không tìm thấy mã phù hợp." : "Chưa có tài sản."}
                </p>
              )}
            </section>
            {times.length > 0 && (
              <small>
                Giờ địa phương · Lần lấy giá gần nhất {date(times.at(-1))}
              </small>
            )}
          </>
        )}
        {ledger && selected && (
          <section>
            <div className="heading">
              <h2>Lịch sử giao dịch</h2>
              <small>{t?.length ?? "—"} giao dịch</small>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Thời gian",
                      "Mã",
                      "Loại",
                      "Số lượng",
                      "Đơn giá",
                      "Phí",
                      "Giá trị trước phí",
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {[...(t ?? [])]
                    .sort(
                      (a, b) =>
                        Date.parse(b.executed_at) - Date.parse(a.executed_at),
                    )
                    .map((x) => (
                      <tr key={x.transaction_id}>
                        <td>{date(x.executed_at)}</td>
                        <td>
                          <b>{ticker(x.asset_id)}</b>
                        </td>
                        <td>{x.transaction_type === "BUY" ? "Mua" : "Bán"}</td>
                        <td>{x.quantity}</td>
                        <td>{money(x.unit_price)}</td>
                        <td>{money(x.fee)}</td>
                        <td>
                          {money(Number(x.unit_price) * Number(x.quantity))}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
            {!t?.length && (
              <p className="empty">
                {busy
                  ? "Đang tải…"
                  : t
                    ? "Chưa có giao dịch."
                    : "Không tải được giao dịch."}
              </p>
            )}
          </section>
        )}
      </main>
      {api && action && (
        <Edit
          api={api}
          action={action}
          selected={selected}
          close={() => setAction(undefined)}
          done={(key) => {
            setAction(undefined);
            setNotice("Đã lưu thay đổi.");
            setQuery("");
            void load(key);
          }}
        />
      )}
    </>
  );
}
function Metric({
  label,
  value,
  color,
  extra,
}: {
  label: string;
  value: string;
  color?: string;
  extra?: string;
}) {
  return (
    <div>
      <small>{label}</small>
      <strong className={color}>{value}</strong>
      {extra && <span className={color}>{extra}</span>}
    </div>
  );
}
function Edit({
  api,
  action,
  selected,
  close,
  done,
}: {
  api: PortfolioApi;
  action: Action;
  selected?: Portfolio;
  close: () => void;
  done: (id: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [key] = useState(() => crypto.randomUUID());
  useEffect(() => {
    const d = dialog.current!;
    d.showModal();
    return () => d.close();
  }, []);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (saving) return;
    const data = new FormData(e.currentTarget);
    const get = (k: string) => String(data.get(k) ?? "").trim();
    setSaving(true);
    setError("");
    try {
      let id = selected?.portfolio_id ?? "";
      if (action === "Tạo danh mục") {
        id = "portfolio-" + key;
        await api.createPortfolio({
          portfolio_id: id,
          name: get("name"),
          initial_cash: get("cash"),
          currency: "USD",
        });
      } else if (action === "Đổi tên")
        await api.renamePortfolio(id, get("name"));
      else if (action === "Xóa danh mục") {
        await api.deletePortfolio(id);
        id = "";
      } else
        await api.trade({
          portfolio_id: id,
          transaction_id: key,
          transaction_type: get("side") as "BUY" | "SELL",
          asset_id: get("asset"),
          quantity: get("qty"),
          unit_price: get("price"),
          fee: get("fee"),
          currency: selected!.currency,
        });
      done(id);
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      aria-label={action}
      onCancel={(e) => {
        e.preventDefault();
        if (!saving) close();
      }}
    >
      <form onSubmit={submit}>
        <h2>{action}</h2>
        {action === "Xóa danh mục" ? (
          <p>
            Xóa “{selected && displayName(selected)}”? Bạn chỉ có thể xóa danh
            mục trống.
          </p>
        ) : action === "Ghi giao dịch" ? (
          <>
            <small>
              Giao dịch mô phỏng trong “{selected && displayName(selected)}” (
              {selected?.currency})
            </small>
            <label>
              Loại giao dịch
              <select name="side">
                <option value="BUY">Mua</option>
                <option value="SELL">Bán</option>
              </select>
            </label>
            <label>
              Mã tài sản
              <input
                name="asset"
                required
                list="assets"
                placeholder="stock:AAPL"
                pattern="(stock|crypto):[A-Z0-9._\-]+"
              />
            </label>
            <datalist id="assets">
              {["stock:AAPL", "stock:TSLA", "crypto:BTC", "crypto:ETH"].map(
                (a) => (
                  <option key={a} value={a} />
                ),
              )}
            </datalist>
            <label>
              Số lượng
              <input
                required
                name="qty"
                type="number"
                step="any"
                min="0.00000001"
              />
            </label>
            <label>
              Đơn giá
              <input
                required
                name="price"
                type="number"
                step="any"
                min="0.00000001"
              />
            </label>
            <label>
              Phí
              <input
                required
                name="fee"
                type="number"
                step="any"
                min="0"
                defaultValue="0"
              />
            </label>
          </>
        ) : (
          <>
            <label>
              Tên danh mục
              <input
                name="name"
                required
                pattern=".*\S.*"
                defaultValue={action === "Đổi tên" ? selected?.name : ""}
              />
            </label>
            {action === "Tạo danh mục" && (
              <label>
                Tiền mặt ban đầu (USD)
                <input
                  name="cash"
                  type="number"
                  step="any"
                  min="0"
                  required
                  defaultValue="0"
                />
              </label>
            )}
          </>
        )}
        {error && <div role="alert">{error}</div>}
        <div className="tools">
          <button type="button" disabled={saving} onClick={close}>
            Hủy
          </button>
          <button
            disabled={saving}
            className={action === "Xóa danh mục" ? "danger" : "primary"}
          >
            {saving ? "Đang lưu…" : action}
          </button>
        </div>
      </form>
    </dialog>
  );
}
