export default function TrendChart({ points, forecast }) {
  if (!points?.length) return null;
  const width = 640, height = 220, pad = 34;
  const years = points.map((p) => p.year);
  const values = points.map((p) => p.min_pct);
  const all = forecast ? [...values, forecast.forecast_pct] : values;
  const minY = Math.min(...all) - 2, maxY = Math.max(...all) + 2;
  const x = (i) => pad + (i * (width - pad * 2)) / Math.max(points.length - 1, 1);
  const y = (v) => height - pad - ((v - minY) / (maxY - minY || 1)) * (height - pad * 2);
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i)},${y(p.min_pct)}`).join(' ');
  const lastX = x(points.length - 1), lastY = y(values[values.length - 1]);
  const fx = forecast ? lastX + 34 : null, fy = forecast ? y(forecast.forecast_pct) : null;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img"
         aria-label="اتجاه حد القبول عبر السنوات">
      <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} stroke="#22323c" />
      <line x1={pad} y1={pad} x2={pad} y2={height - pad} stroke="#22323c" />
      {[0, 0.5, 1].map((f) => {
        const v = minY + f * (maxY - minY);
        return (
          <g key={f}>
            <line x1={pad} y1={y(v)} x2={width - pad} y2={y(v)} stroke="#1a2831" strokeDasharray="3 4" />
            <text x={width - pad + 2} y={y(v) + 4} fill="#8ea6b2" fontSize="10" textAnchor="start">{v.toFixed(0)}%</text>
          </g>
        );
      })}
      <path d={path} fill="none" stroke="#17C5C5" strokeWidth="2.4" />
      {points.map((p, i) => (
        <g key={p.year}>
          <circle cx={x(i)} cy={y(p.min_pct)} r="3.4" fill="#0b1116" stroke="#17C5C5" strokeWidth="2" />
          <text x={x(i)} y={height - pad + 14} fill="#8ea6b2" fontSize="10" textAnchor="middle">{p.year}</text>
        </g>
      ))}
      {forecast && (
        <g>
          <line x1={lastX} y1={lastY} x2={fx} y2={fy} stroke="#e0b34d" strokeWidth="2" strokeDasharray="4 4" />
          <circle cx={fx} cy={fy} r="4" fill="#e0b34d" />
          <text x={fx} y={fy - 9} fill="#e0b34d" fontSize="10" textAnchor="middle">
            {forecast.forecast_year} توقع
          </text>
        </g>
      )}
    </svg>
  );
}
