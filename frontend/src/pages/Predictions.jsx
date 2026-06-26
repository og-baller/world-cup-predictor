import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import ProbBar from '../components/ProbBar.jsx'

function fmtDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export default function Predictions() {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.upcoming().then(setRows).catch((e) => setError(e.message))
  }, [])

  if (error) return <div className="error">Failed to load: {error}</div>
  if (!rows) return <div className="loading">Loading…</div>

  return (
    <div>
      <h1>Match predictions</h1>
      <p className="hint">
        Upcoming fixtures — W/D/L from the Dixon-Coles model, with the most likely score.
      </p>

      {rows.length === 0 ? (
        <p>No upcoming fixtures with known teams right now.</p>
      ) : (
        <div className="predlist">
          {rows.map((m) => {
            const p = m.prediction
            const pr = p.probabilities
            return (
              <div className="predcard" key={m.match_id}>
                <div className="predhead">
                  <span className="round">{m.round}</span>
                  <span className="when">{fmtDate(m.date)}</span>
                </div>
                <div className="matchup">
                  <Link className="team home" to={`/teams/${m.home.id}`}>{m.home.name}</Link>
                  <span className="score">{p.most_likely_score.home}–{p.most_likely_score.away}</span>
                  <Link className="team away" to={`/teams/${m.away.id}`}>{m.away.name}</Link>
                </div>
                <ProbBar home={pr.home} draw={pr.draw} away={pr.away} />
                <div className="xg">
                  xG {p.expected_goals.home} – {p.expected_goals.away}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
