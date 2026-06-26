import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'
import { api } from '../api.js'

function fmtDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export default function TeamPage() {
  const { id } = useParams()
  const [team, setTeam] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    setTeam(null)
    setError(null)
    api.team(id).then(setTeam).catch((e) => setError(e.message))
  }, [id])

  if (error) return <div className="error">Failed to load: {error}</div>
  if (!team) return <div className="loading">Loading…</div>

  const chartData = team.rating_history.map((h, i) => ({
    idx: i,
    rating: h.rating,
    label: h.date ? fmtDate(h.date) : 'start',
  }))

  return (
    <div>
      <Link to="/" className="back">← Overview</Link>

      <div className="teamhead">
        {team.logo && <img src={team.logo} alt="" className="crest" />}
        <div>
          <h1>{team.name}</h1>
          <div className="sub">
            Group {team.group} · <strong>Elo {team.elo}</strong>
          </div>
        </div>
      </div>

      <section>
        <h2>Elo rating over time</h2>
        <div className="chartwrap">
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={chartData} margin={{ top: 10, right: 20, bottom: 0, left: -10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--grid)" />
              <XAxis dataKey="label" tick={{ fontSize: 12, fill: 'var(--muted)' }} />
              <YAxis
                domain={['dataMin - 20', 'dataMax + 20']}
                tick={{ fontSize: 12, fill: 'var(--muted)' }}
              />
              <Tooltip
                contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)' }}
              />
              <Line
                type="monotone"
                dataKey="rating"
                stroke="var(--accent)"
                strokeWidth={2}
                dot={{ r: 3 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      <div className="twocol">
        <section>
          <h2>Recent results</h2>
          {team.results.length === 0 ? (
            <p className="muted">No matches played yet.</p>
          ) : (
            <ul className="formlist">
              {team.results.map((r) => (
                <li key={r.match_id}>
                  <span className={`badge b-${r.result}`}>{r.result}</span>
                  <span className="vs">
                    {r.home_away === 'H' ? 'vs' : '@'}{' '}
                    <Link to={`/teams/${r.opponent_id}`}>{r.opponent}</Link>
                  </span>
                  <span className="sc">{r.goals_for}–{r.goals_against}</span>
                  <span className="dt">{fmtDate(r.date)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section>
          <h2>Upcoming</h2>
          {team.upcoming.length === 0 ? (
            <p className="muted">No scheduled fixtures.</p>
          ) : (
            <ul className="formlist">
              {team.upcoming.map((r) => (
                <li key={r.match_id}>
                  <span className="vs">
                    {r.home_away === 'H' ? 'vs' : '@'}{' '}
                    {r.opponent ? (
                      <Link to={`/teams/${r.opponent_id}`}>{r.opponent}</Link>
                    ) : (
                      'TBD'
                    )}
                  </span>
                  <span className="dt">{fmtDate(r.date)} · {r.round}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
