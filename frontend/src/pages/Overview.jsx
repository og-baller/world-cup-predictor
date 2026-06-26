import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

export default function Overview() {
  const [standings, setStandings] = useState(null)
  const [teams, setTeams] = useState(null)
  const [champ, setChamp] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all([api.standings(), api.teams()])
      .then(([s, t]) => {
        setStandings(s)
        setTeams(t)
      })
      .catch((e) => setError(e.message))
    // Championship odds load separately so the page paints before the sim finishes.
    api.simulation()
      .then((sim) => {
        const map = {}
        sim.teams.forEach((r) => { map[r.team_id] = r.p_champion })
        setChamp(map)
      })
      .catch(() => setChamp({}))
  }, [])

  if (error) return <div className="error">Failed to load: {error}</div>
  if (!standings || !teams) return <div className="loading">Loading…</div>

  return (
    <div>
      <h1>Overview</h1>

      <section className="powerbox">
        <h2>Power rankings <span className="muted">· Elo & title odds</span></h2>
        <ol className="powerlist">
          <li className="powerhead">
            <span className="rank" />
            <span className="pname muted">Team</span>
            <span className="grouptag-h muted">Grp</span>
            <span className="elo muted">Elo</span>
            <span className="champ muted">Title</span>
          </li>
          {teams.slice(0, 10).map((t, i) => (
            <li key={t.id}>
              <span className="rank">{i + 1}</span>
              <Link to={`/teams/${t.id}`} className="pname">{t.name}</Link>
              <span className="grouptag">{t.group}</span>
              <span className="elo">{t.elo}</span>
              <span className="champ">
                {champ == null ? '…' : champ[t.id] != null ? `${(champ[t.id] * 100).toFixed(1)}%` : '—'}
              </span>
            </li>
          ))}
        </ol>
        <p className="hint">
          Title odds from the <Link to="/simulation">Monte Carlo simulation</Link>.
        </p>
      </section>

      <section>
        <h2>Group standings</h2>
        <div className="groups">
          {standings.map((g) => (
            <div className="groupcard" key={g.group}>
              <h3>Group {g.group}</h3>
              <table>
                <thead>
                  <tr>
                    <th className="teamcol">Team</th>
                    <th>P</th><th>W</th><th>D</th><th>L</th><th>GD</th><th>Pts</th>
                  </tr>
                </thead>
                <tbody>
                  {g.table.map((r, i) => (
                    <tr key={r.team_id} className={i < 2 ? 'qual' : ''}>
                      <td className="teamcell">
                        <Link to={`/teams/${r.team_id}`}>{r.name}</Link>
                      </td>
                      <td>{r.played}</td>
                      <td>{r.won}</td>
                      <td>{r.drawn}</td>
                      <td>{r.lost}</td>
                      <td>{r.gd > 0 ? `+${r.gd}` : r.gd}</td>
                      <td className="pts">{r.points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
        <p className="hint">Top two per group (highlighted) advance directly.</p>
      </section>
    </div>
  )
}
