import { useState } from "react";
import { Doughnut, Line } from "react-chartjs-2";
import {
  ArcElement,
  LinearScale,
  Chart,
  Filler,
  LineElement,
  PointElement,
  Tooltip,
} from "chart.js";
import type { PerformanceResponse, Valuation } from "./types";
Chart.register(
  ArcElement,
  LinearScale,
  Filler,
  LineElement,
  PointElement,
  Tooltip,
);
const palette = [
  "#186c59",
  "#72afa8",
  "#dda551",
  "#647995",
  "#a57473",
  "#888366",
];
const formatTime = (x: number, short = false) =>
  new Date(x).toLocaleString("vi-VN", {
    ...(!short && { day: "2-digit", month: "2-digit" }),
    hour: "2-digit",
    minute: "2-digit",
  });
export function Charts({
  v,
  p,
  busy,
  money,
}: {
  v?: Valuation;
  p?: PerformanceResponse;
  busy: boolean;
  money: (n?: number | string) => string;
}) {
  const [days, setDays] = useState(0);
  const points = (p?.snapshots ?? [])
    .map((s) => ({ x: Date.parse(s.timestamp), y: Number(s.total_value) }))
    .sort((a, b) => a.x - b.x);
  const data = days
    ? points.filter((d) => d.x >= Date.now() - days * 86400000)
    : points;
  const assets = Object.entries(v?.asset_market_values ?? {}).sort(
    (a, b) => Number(b[1]) - Number(a[1]),
  );
  const short =
    data.length > 0 &&
    new Date(data[0].x).toDateString() ===
      new Date(data[data.length - 1].x).toDateString();
  return (
    <div className="charts">
      <section>
        <div className="heading">
          <h2>Giá trị đầu tư</h2>
          <select
            aria-label="Khoảng thời gian"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            <option value="0">Tất cả</option>
            <option value="1">24 giờ qua</option>
            <option value="7">7 ngày qua</option>
            <option value="30">30 ngày qua</option>
          </select>
        </div>
        <div className="amount">
          {money(v?.total_asset_market_value)}
          <small>Không gồm tiền mặt</small>
        </div>
        <div className="line">
          {data.length >= 2 ? (
            <Line
              aria-label="Giá trị các khoản đầu tư theo thời gian"
              data={{
                datasets: [
                  {
                    data,
                    borderColor: "#176d57",
                    backgroundColor: "rgba(32,133,104,.08)",
                    borderWidth: 2,
                    fill: true,
                    pointRadius: data.length > 40 ? 0 : 3,
                    pointHitRadius: 10,
                  },
                ],
              }}
              options={{
                maintainAspectRatio: false,
                interaction: { intersect: false, mode: "nearest", axis: "x" },
                scales: {
                  x: {
                    type: "linear",
                    min: data[0].x,
                    max: data[data.length - 1].x,
                    grid: { display: false },
                    ticks: {
                      maxTicksLimit: 4,
                      maxRotation: 0,
                      callback: (x) => formatTime(Number(x), short),
                    },
                  },
                  y: {
                    border: { display: false },
                    ticks: {
                      maxTicksLimit: 5,
                      callback: (y) => Number(y).toLocaleString("en-US"),
                    },
                    grid: { color: "#ebeeec" },
                  },
                },
                plugins: {
                  tooltip: {
                    callbacks: {
                      title: (items) => formatTime(items[0].parsed.x!),
                      label: (i) => money(i.parsed.y!),
                    },
                  },
                },
              }}
            />
          ) : (
            <div className="empty">
              {busy
                ? "Đang tải…"
                : !p
                  ? "Không tải được lịch sử."
                  : data.length
                    ? "Đã ghi nhận " +
                      money(data[0].y) +
                      " lúc " +
                      formatTime(data[0].x) +
                      ". Biểu đồ sẽ hiện từ lần ghi nhận tiếp theo."
                    : "Chưa có dữ liệu lịch sử trong khoảng này."}
            </div>
          )}
        </div>
      </section>
      <section>
        <div className="heading">
          <h2>Phân bổ đầu tư</h2>
        </div>
        {assets.length ? (
          <div className="allocation">
            <div className="ring">
              <Doughnut
                aria-label="Tỷ trọng theo tài sản"
                data={{
                  labels: assets.map(([a]) => a.split(":")[1]),
                  datasets: [
                    {
                      data: assets.map(([, val]) => Number(val)),
                      backgroundColor: palette,
                      borderWidth: 2,
                    },
                  ],
                }}
                options={{
                  cutout: "73%",
                  maintainAspectRatio: false,
                  plugins: {
                    tooltip: { callbacks: { label: (i) => money(i.parsed) } },
                  },
                }}
              />
              <b>
                {assets.length}
                <small>tài sản</small>
              </b>
            </div>
            <div className="legend">
              {assets.map(([a, val], i) => (
                <div key={a} title={money(val)}>
                  <i style={{ background: palette[i % palette.length] }} />
                  {a.split(":")[1]}
                  <b>{(100 * Number(v!.asset_weights[a])).toFixed(2)}%</b>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="empty">
            {busy
              ? "Đang tải…"
              : v
                ? "Chưa có tài sản."
                : "Chưa có dữ liệu định giá."}
          </div>
        )}
      </section>
    </div>
  );
}
