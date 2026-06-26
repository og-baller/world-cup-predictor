import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

const pct = (x) => `${(x * 100).toFixed(1)}%`

// Heat shade for a probability cell (0..1).
function cellStyle(x) {
  if (!x) return {}
  return { background: `rgba(54, 201, 142, ${Math.min(0.08 + x * 0.7, 0.85)})` }
}

export default function Simulation() {
  const [sim, setSim] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.simulation().then(setSim).catch((e) => setError(e.message))
  }, [])

  if (error) return <div className="error">Failed to load: {error}</div>
  if (!sim) return <div className="loading">Running Monte Carlo simulation…</div>

  const top = sim.teams.filter((t) => t.p_qualify > 0.005)

  return (
    <div>
      <h1>Bracket simulation</h1>
      <p className="hint">
        {sim.simulations.toLocaleString()} Monte Carlo runs of the remaining tournament,
        using the Dixon-Coles model per match. Each cell is the probability of reaching
        that round.
      </p>

      <div className="simtablewrap">
        <table className="simtable">
          <thead>
            <tr>
              <th className="rankcol">#</th>
              <th className="teamcol">Team</th>
              <th>Grp</th>
              <th>Elo</th>
              <th>Qualify</th>
              <th>R16</th>
              <th>QF</th>
              <th>SF</th>
              <th>Final</th>
              <th className="champcol">Champion</th>
            </tr>
          </thead>
          <tbody>
            {top.map((t, i) => (
              <tr key={t.team_id}>
                <td className="rankcol muted">{i + 1}</td>
                <td className="teamcol">
                  <Link to={`/teams/${t.team_id}`}>{t.name}</Link>
                </td>
                <td className="muted">{t.group}</td>
                <td className="elo">{t.elo}</td>
                <td style={cellStyle(t.p_qualify)}>{pct(t.p_qualify)}</td>
                <td style={cellStyle(t.p_r16)}>{pct(t.p_r16)}</td>
                <td style={cellStyle(t.p_qf)}>{pct(t.p_qf)}</td>
                <td style={cellStyle(t.p_sf)}>{pct(t.p_sf)}</td>
                <td style={cellStyle(t.p_final)}>{pct(t.p_final)}</td>
                <td className="champcol" style={cellStyle(t.p_champion)}>
                  <strong>{pct(t.p_champion)}</strong>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
