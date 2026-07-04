import { useEffect, useRef, useState } from 'react'
import { Stage, Layer, Line } from 'react-konva'

const WIDTH = () => window.innerWidth
const HEIGHT = () => window.innerHeight - 40

export default function TeachApp() {
  const [project, setProject] = useState(null)
  const [zoneId, setZoneId] = useState(null)
  const [entities, setEntities] = useState([])
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })
  const stageRef = useRef(null)

  // charge le projet au démarrage
  useEffect(() => {
    fetch('/api/project').then(r => r.json()).then(p => {
      setProject(p)
      if (p.zones.length) setZoneId(p.zones[0].id)
    })
  }, [])

  // charge les entités de la zone active et cadre la vue dessus
  useEffect(() => {
    if (!zoneId) return
    fetch(`/api/zones/${zoneId}/entities`).then(r => r.json()).then(d => {
      setEntities(d.entities)
      fitToEntities(d.entities)
    })
  }, [zoneId])

  function fitToEntities(ents) {
    const xs = [], ys = []
    for (const e of ents) for (const [x, y] of e.points) { xs.push(x); ys.push(y) }
    if (!xs.length) return
    const [x0, x1] = [Math.min(...xs), Math.max(...xs)]
    const [y0, y1] = [Math.min(...ys), Math.max(...ys)]
    const k = Math.min(WIDTH() / (x1 - x0 || 1), HEIGHT() / (y1 - y0 || 1)) * 0.9
    // Y inversé (modèle vers le haut, écran vers le bas)
    setView({ k, x: -x0 * k + 20, y: HEIGHT() + y0 * k - 20 })
  }

  // transforme un point modèle -> écran (Y inversé)
  const toScreen = ([x, y]) => [x * view.k + view.x, -y * view.k + view.y]

  function onWheel(e) {
    e.evt.preventDefault()
    const scaleBy = e.evt.deltaY < 0 ? 1.15 : 1 / 1.15
    const stage = stageRef.current
    const p = stage.getPointerPosition()
    setView(v => {
      const k = v.k * scaleBy
      return { k, x: p.x - (p.x - v.x) * scaleBy, y: p.y - (p.y - v.y) * scaleBy }
    })
  }

  if (!project) return <p style={{ padding: 20 }}>Chargement…</p>

  return (
    <div>
      <header style={{ height: 40, display: 'flex', alignItems: 'center', gap: 12, padding: '0 12px', borderBottom: '1px solid #ccc' }}>
        <b>dwgpipe — Teach</b>
        <select value={zoneId || ''} onChange={e => setZoneId(e.target.value)}>
          {project.zones.length === 0 && <option value="">(aucune zone)</option>}
          {project.zones.map(z => <option key={z.id} value={z.id}>{z.name}</option>)}
        </select>
        <span style={{ color: '#888' }}>{entities.length} entités</span>
      </header>
      <Stage
        ref={stageRef}
        width={WIDTH()}
        height={HEIGHT()}
        onWheel={onWheel}
        draggable
        onDragEnd={e => setView(v => ({ ...v, x: e.target.x() + v.x, y: e.target.y() + v.y }))}
      >
        <Layer listening={false}>
          {entities.map(e => (
            <Line
              key={e.id}
              points={e.points.flatMap(toScreen)}
              stroke="#334155"
              strokeWidth={1}
              closed={e.kind === 'hatch'}
            />
          ))}
        </Layer>
      </Stage>
    </div>
  )
}
