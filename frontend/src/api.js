// Thin API client. In dev, BASE is "/api" and Vite proxies to the backend.
const BASE = import.meta.env.VITE_API_BASE || '/api'

async function get(path) {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`)
  }
  return res.json()
}

export const api = {
  teams: () => get('/teams'),
  team: (id) => get(`/teams/${id}`),
  standings: () => get('/standings'),
  upcoming: () => get('/predictions/upcoming'),
  match: (home, away) => get(`/predictions/match/${home}/${away}`),
  simulation: () => get('/simulation/tournament'),
  comparison: () => get('/models/comparison'),
}
