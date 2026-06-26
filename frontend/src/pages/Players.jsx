import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

// Sort options for the full table. "score" is the composite WC Index.
const SORTS = [
  { key: 'score', label: 'WC Index' },
  { key: 'ga', label: 'G+A' },
  { key: 'goals', label: 'Goals' },
  { key: 'assists', label: 'Assists' },
  { key: 'rating', label: 'Rating' },
  { key: 'minutes', label: 'Minutes' },
]

const POSITIONS = ['Attacker', 'Midfielder', 'Defender', 'Goalkeeper']

function fmt(v, suffix = '') {
  return v == null ? '—' : `${v}${suffix}`
}

export default function Players() {
  const [top, setTop] = useState(null)        // headline Top 10 (always by index)
  const [table, setTable] = useState(null)     // full sortable/filterable list
  const [meta, setMeta] = useState(null)       // scoring weights + floor
  const [sort, setSort] = useState('score')
  const [position, setPosition] = useState('')
  const [error, setError] = useState(null)

  // Top 10 is fixed (by index), loaded once.
  useEffect(() => {
    api.leaderboard({ limit: 10, sort: 'score' })
      .then((d) => { setTop(d.players); setMeta(d.scoring) })
      .catch((e) => setError(e.message))
  }, [])

  // The full table reacts to the sort/position controls.
  useEffect(() => {
    setTable(null)
    api.leaderboard({ sort, position: position || undefined })
      .then((d) => setTable(d.players))
      .catch((e) => setError(e.message))
  }, [sort, position])

  if (error) return <div className="error">Failed to load: {error}</div>
  if (!top) return <div className="loading">Loading…</div>

  return (
    <div>
      <h1>Top Players</h1>
      <p className="hint">
        Ranked by a composite <strong>WC Index</strong> blending match rating, goals,
        assists, and attacking involvement{meta && `, among players with ≥ ${meta.min_minutes} minutes`}.
      </p>

      <section>
        <div className="playergrid">
          {top.map((p) => (
            <div className="playercard" key={p.id}>
              <span className={`prank prank-${p.rank <= 3 ? p.rank : 'n'}`}>{p.rank}</span>
              {p.photo
                ? <img className="pphoto" src={p.photo} alt="" loading="lazy" />
                : <span className="pphoto pphoto-ph" />}
              <div className="pinfo">
                <div className="pname">{p.name}</div>
                <div className="pteam">
                  {p.team ? <Link to={`/teams/${p.team_id}`}>{p.team}</Link> : '—'}
                  <span className="ppos">{p.position}</span>
                </div>
              </div>
              <div className="pindex">
                <span className="pindexval">{p.score}</span>
                <span className="pindexlbl">index</span>
              </div>
              <div className="pstats">
                <span><b>{p.goals}</b> G</span>
                <span><b>{p.assists}</b> A</span>
                <span><b>{fmt(p.rating)}</b> rt</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      <h2>Full ranking</h2>
      <div className="plcontrols">
        <div className="sortbtns">
          {SORTS.map((s) => (
            <button
              key={s.key}
              className={sort === s.key ? 'active' : ''}
              onClick={() => setSort(s.key)}
            >
              {s.label}
            </button>
          ))}
        </div>
        <select value={position} onChange={(e) => setPosition(e.target.value)}>
          <option value="">All positions</option>
          {POSITIONS.map((pos) => <option key={pos} value={pos}>{pos}</option>)}
        </select>
      </div>

      {!table ? (
        <div className="loading">Loading…</div>
      ) : (
        <div className="simtablewrap">
          <table className="simtable">
            <thead>
              <tr>
                <th className="rankcol">#</th>
                <th className="teamcol">Player</th>
                <th className="teamcol">Team</th>
                <th>Pos</th>
                <th>Idx</th>
                <th>G</th>
                <th>A</th>
                <th>Rt</th>
                <th>Min</th>
                <th>Sh</th>
                <th>KP</th>
              </tr>
            </thead>
            <tbody>
              {table.map((p) => (
                <tr key={p.id}>
                  <td className="rankcol">{p.rank}</td>
                  <td className="teamcol">{p.name}</td>
                  <td className="teamcol">
                    {p.team ? <Link to={`/teams/${p.team_id}`}>{p.team}</Link> : '—'}
                  </td>
                  <td>{p.position ? p.position.slice(0, 3) : '—'}</td>
                  <td className="elo">{fmt(p.score)}</td>
                  <td>{p.goals}</td>
                  <td>{p.assists}</td>
                  <td>{fmt(p.rating)}</td>
                  <td>{p.minutes}</td>
                  <td>{p.shots}</td>
                  <td>{p.key_passes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="hint">
        Players below the minutes floor show an em dash for the index but still appear
        in single-stat sorts (e.g. most goals).
      </p>
    </div>
  )
}
