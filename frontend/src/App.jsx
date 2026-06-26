import { Routes, Route } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import Overview from './pages/Overview.jsx'
import Predictions from './pages/Predictions.jsx'
import Simulation from './pages/Simulation.jsx'
import Players from './pages/Players.jsx'
import ModelsPage from './pages/ModelsPage.jsx'
import TeamPage from './pages/TeamPage.jsx'

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/predictions" element={<Predictions />} />
        <Route path="/simulation" element={<Simulation />} />
        <Route path="/players" element={<Players />} />
        <Route path="/models" element={<ModelsPage />} />
        <Route path="/teams/:id" element={<TeamPage />} />
      </Routes>
    </Layout>
  )
}
