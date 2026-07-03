import { useEffect, useState } from 'react'
import PlanViewer from './PlanViewer'

export default function App() {
  const [data, setData] = useState(null)
  const [pageIdx, setPageIdx] = useState(0)
  const [showVoiles, setShowVoiles] = useState(true)
  const [showCloisons, setShowCloisons] = useState(false)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    fetch('/data/walls.json')
      .then(r => r.json())
      .then(setData)
  }, [])

  if (!data) return <p className="loading">Chargement…</p>

  const page = data.pages[pageIdx]
  const totals = { voile: 0, cloison: 0 }
  for (const w of page.walls) totals[w.class] += w.length_m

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
            onChange={e => setShowVoiles(e.target.checked)}
          />
          Voiles
        </label>
        <label>
          <input
            type="checkbox"
            checked={showCloisons}
            onChange={e => setShowCloisons(e.target.checked)}
          />
          Cloisons
        </label>
        {selected && (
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
        selected={selected}
        onSelect={setSelected}
      />
      <footer>
        Voiles : {totals.voile.toFixed(1)} ml — Cloisons :{' '}
        {totals.cloison.toFixed(1)} ml (échelle 1:{data.scale})
      </footer>
    </div>
  )
}
