import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function ModelsPage() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.comparison().then(setData).catch((e) => setError(e.message))
  }, [])

  if (error) return <div className="error">Failed to load: {error}</div>
  if (!data) return <div className="loading">Evaluating models…</div>

  const best = Math.max(...data.models.map((m) => m.accuracy))

  return (
    <div>
      <h1>Model comparison</h1>
      <p className="hint">
        Accuracy at predicting W/D/L on {data.n_matches} played matches. The logistic
        regression is scored with {data.cv_folds}-fold cross-validation; every model
        reads the same Elo features.
      </p>

      <div className="modelbars">
        {data.models.map((m) => (
          <div className="modelrow" key={m.name}>
            <div className="modelname">{m.name}</div>
            <div className="modeltrack">
              <div
                className={`modelfill ${m.accuracy === best ? 'best' : ''}`}
                style={{ width: `${m.accuracy * 100}%` }}
              />
            </div>
            <div className="modelpct">{(m.accuracy * 100).toFixed(1)}%</div>
          </div>
        ))}
      </div>

      <p className="hint">
        Outcome split: {data.class_distribution.home} home wins ·{' '}
        {data.class_distribution.draw} draws · {data.class_distribution.away} away wins.
        Ratings are the current post-tournament Elo, so these figures are illustrative
        (in-sample), not a true backtest.
      </p>
    </div>
  )
}
