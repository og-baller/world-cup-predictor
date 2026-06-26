import { NavLink } from 'react-router-dom'

export default function Layout({ children }) {
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="ball">⚽</span> World Cup 2026 <span className="brand-sub">Predictor</span>
        </div>
        <nav>
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/predictions">Predictions</NavLink>
          <NavLink to="/simulation">Simulation</NavLink>
          <NavLink to="/players">Players</NavLink>
          <NavLink to="/models">Models</NavLink>
        </nav>
      </header>
      <main className="content">{children}</main>
      <footer className="foot">
        Elo + Dixon-Coles models · data via API-Football
      </footer>
    </div>
  )
}
