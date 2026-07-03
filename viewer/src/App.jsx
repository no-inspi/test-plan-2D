import { useEffect, useState } from 'react'
import PlanViewer from './PlanViewer'

export default function App() {
  const [data, setData] = useState(null)
  const [pageIdx, setPageIdx] = useState(0)
  const [showVoiles, setShowVoiles] = useState(true)
  const [showCloisons, setShowCloisons] = useState(false)
  const [showDoors, setShowDoors] = useState(true)
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch('/data/walls.json')
      .then(r => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then(setData)
      .catch(() => setError(true))
  }, [])

  if (error)
    return (
      <p className="loading">
        Données introuvables. Générez-les avec : .venv/bin/python -m detector
        LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf -o viewer/public/data
      </p>
    )
  if (!data) return <p className="loading">Chargement…</p>

  const page = data.pages[pageIdx]
  const totals = { voile: 0, cloison: 0 }
  for (const w of page.walls) totals[w.class] += w.length_m
  const doorCount = page.doors ? page.doors.length : 0

  return (
    <div className="app">
      <header>
        <h1>{data.source}</h1>
        <select
          value={pageIdx}
          onChange={e => {
            setPageIdx(Number(e.target.value))
            setSelected(null)
          }}
        >
          {data.pages.map((p, i) => (
            <option key={p.num} value={i}>{p.label}</option>
          ))}
        </select>
        <label>
          <input
            type="checkbox"
            checked={showVoiles}
            onChange={e => {
              setShowVoiles(e.target.checked)
              if (!e.target.checked && selected?.class === 'voile') setSelected(null)
            }}
          />
          Voiles
        </label>
        <label>
          <input
            type="checkbox"
            checked={showCloisons}
            onChange={e => {
              setShowCloisons(e.target.checked)
              if (!e.target.checked && selected?.class === 'cloison') setSelected(null)
            }}
          />
          Cloisons
        </label>
        <label>
          <input
            type="checkbox"
            checked={showDoors}
            onChange={e => {
              setShowDoors(e.target.checked)
              if (!e.target.checked && selected?.kind === 'door') setSelected(null)
            }}
          />
          Portes
        </label>
        {selected && selected.kind === 'door' && (
          <span className="wall-info">
            porte — largeur {(selected.width_m * 100).toFixed(0)} cm
          </span>
        )}
        {selected && selected.kind !== 'door' && (
          <span className="wall-info">
            {selected.class} — L {selected.length_m.toFixed(2)} m, ép.{' '}
            {(selected.thickness_m * 100).toFixed(0)} cm
          </span>
        )}
      </header>
      <PlanViewer
        page={page}
        showVoiles={showVoiles}
        showCloisons={showCloisons}
        showDoors={showDoors}
        selected={selected}
        onSelect={setSelected}
      />
      <footer>
        Voiles : {totals.voile.toFixed(1)} ml — Cloisons :{' '}
        {totals.cloison.toFixed(1)} ml (échelle 1:{data.scale})
        {' — '}Portes : {doorCount}
      </footer>
    </div>
  )
}
