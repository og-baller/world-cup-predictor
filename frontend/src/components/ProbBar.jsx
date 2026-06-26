// A stacked W / D / L probability bar.
export default function ProbBar({ home, draw, away }) {
  const pct = (x) => `${(x * 100).toFixed(0)}%`
  const label = (x) => (x > 0.08 ? pct(x) : '')
  return (
    <div className="probbar" role="img" aria-label={`Home ${pct(home)}, Draw ${pct(draw)}, Away ${pct(away)}`}>
      <div className="seg seg-home" style={{ width: pct(home) }} title={`Home win ${pct(home)}`}>{label(home)}</div>
      <div className="seg seg-draw" style={{ width: pct(draw) }} title={`Draw ${pct(draw)}`}>{label(draw)}</div>
      <div className="seg seg-away" style={{ width: pct(away) }} title={`Away win ${pct(away)}`}>{label(away)}</div>
    </div>
  )
}
