import { useEffect, useRef, useState } from 'react'
import { Stage, Layer, Line } from 'react-konva'

const WIDTH = () => window.innerWidth
const HEIGHT = () => window.innerHeight - 40

export default function TeachApp() {
  const [project, setProject] = useState(null)
  const [zoneId, setZoneId] = useState(null)
  const [entities, setEntities] = useState([])
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })
  const [drawing, setDrawing] = useState(false)
  const [rect, setRect] = useState(null)  // {x0,y0,x1,y1} en coordonnées écran
  const [overview, setOverview] = useState(null)
  const [activeClass, setActiveClass] = useState(null)
  const [classified, setClassified] = useState(null)  // {walls, markers, metre, unresolved}
  const [calibrating, setCalibrating] = useState(false)
  const [calibP1, setCalibP1] = useState(null)
  const [payloadTruncated, setPayloadTruncated] = useState(false)
  const stageRef = useRef(null)

  const CLASS_COLORS = { voile: '#dc2626', cloison: '#f59e0b', porte: '#2563eb',
                         fenetre: '#0891b2', poteau: '#7c3aed' }

  // charge le projet au démarrage
  useEffect(() => {
    fetch('/api/project').then(r => r.json()).then(p => {
      setProject(p)
      if (p.zones.length) setZoneId(p.zones[0].id)
    })
    fetch('/api/overview').then(r => r.json()).then(setOverview)
  }, [])

  // charge les entités de la zone active et cadre la vue dessus
  useEffect(() => {
    if (!zoneId) return
    fetch(`/api/zones/${zoneId}/entities`).then(r => r.json()).then(d => {
      setEntities(d.entities)
      setPayloadTruncated(!!d.truncated)
      fitToEntities(d.entities)
    })
    fetch(`/api/zones/${zoneId}/classified`).then(r => r.json()).then(setClassified)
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

  function fitToBounds([x0, y0, x1, y1]) {
    const k = Math.min(WIDTH() / (x1 - x0 || 1), HEIGHT() / (y1 - y0 || 1)) * 0.9
    setView({ k, x: -x0 * k + 20, y: HEIGHT() + y0 * k - 20 })
  }

  // cadre sur les limites robustes du dessin quand la vue d'ensemble arrive et qu'aucune zone n'est active
  useEffect(() => {
    if (overview && !zoneId) fitToBounds(overview.robust_bounds)
  }, [overview, zoneId])

  // transforme un point modèle -> écran (Y inversé)
  const toScreen = ([x, y]) => [x * view.k + view.x, -y * view.k + view.y]

  // transforme un point écran -> modèle (inverse de toScreen)
  const toModel = (sx, sy) => [(sx - view.x) / view.k, -(sy - view.y) / view.k]

  useEffect(() => {
    const onKey = e => {
      const idx = parseInt(e.key, 10) - 1
      if (project && idx >= 0 && idx < project.taxonomy.length)
        setActiveClass(project.taxonomy[idx])
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [project])

  async function onCanvasClick(e) {
    if (calibrating) {
      const cp = stageRef.current.getPointerPosition()
      const [mx, my] = toModel(cp.x, cp.y)
      if (!calibP1) { setCalibP1([mx, my]); return }
      const real = parseFloat(window.prompt('Distance réelle entre les 2 points (m) :'))
      if (real > 0) {
        await fetch('/api/calibration', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ p1: calibP1, p2: [mx, my], real_m: real }),
        }).then(r => r.json())
        const proj = await fetch('/api/project').then(r => r.json())
        setProject(proj)
        if (zoneId) fetch(`/api/zones/${zoneId}/classified`).then(r => r.json()).then(setClassified)
      }
      setCalibrating(false); setCalibP1(null)
      return
    }
    if (drawing || !activeClass || !zoneId) return
    const p = stageRef.current.getPointerPosition()
    const [mx, my] = toModel(p.x, p.y)
    const evt = e.evt
    const kind = evt.button === 2 ? 'counter' : 'example'
    const hit = await fetch('/api/hit', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ x: mx, y: my, tol: 20 / view.k }),
    }).then(r => r.json())
    if (!hit.entity) return
    const res = await fetch('/api/teach', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ zone_id: zoneId, class: activeClass, kind,
                             ref: { file: hit.entity.source_file,
                                    handle: hit.entity.handle } }),
    }).then(r => r.json())
    setClassified(res)
  }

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
        <button onClick={() => setDrawing(d => !d)}>
          {drawing ? 'Annuler' : '+ Nouvelle zone'}
        </button>
        <span style={{ color: '#888' }}>{entities.length} entités</span>
        {project.taxonomy.map((cls, i) => (
          <button key={cls} onClick={() => setActiveClass(cls)}
                  style={{ fontWeight: activeClass === cls ? 'bold' : 'normal',
                           borderLeft: `6px solid ${CLASS_COLORS[cls] || '#888'}` }}>
            {i + 1}. {cls}
            {classified && classified.metre.counts[cls] != null
              ? ` (${classified.metre.counts[cls]})` : ''}
          </button>
        ))}
        <button onClick={() => { setCalibrating(c => !c); setCalibP1(null) }}>
          {calibrating ? 'Annuler calibrage' : 'Calibrer'}
        </button>
      </header>
      {project.missing_xrefs && project.missing_xrefs.length > 0 && (
        <div style={{ background: '#fef3c7', padding: '4px 12px' }}>
          Xrefs manquantes : {project.missing_xrefs.join(', ')}
        </div>
      )}
      {project.unit_scale == null && (
        <div style={{ background: '#fee2e2', padding: '4px 12px' }}>
          Échelle non calibrée — le métré est indisponible. Clique « Calibrer ».
        </div>
      )}
      {payloadTruncated && (
        <div style={{ background: '#fee2e2', padding: '4px 12px' }}>
          Zone trop dense (affichage tronqué) — rétrécis-la.
        </div>
      )}
      <Stage
        ref={stageRef}
        width={WIDTH()}
        height={HEIGHT()}
        onWheel={onWheel}
        onClick={onCanvasClick}
        onContextMenu={e => { e.evt.preventDefault(); onCanvasClick(e) }}
        draggable={!drawing}
        onDragEnd={e => setView(v => ({ ...v, x: e.target.x() + v.x, y: e.target.y() + v.y }))}
        onMouseDown={e => {
          if (!drawing) return
          const p = e.target.getStage().getPointerPosition()
          setRect({ x0: p.x, y0: p.y, x1: p.x, y1: p.y })
        }}
        onMouseMove={e => {
          if (!drawing || !rect) return
          const p = e.target.getStage().getPointerPosition()
          setRect(r => ({ ...r, x1: p.x, y1: p.y }))
        }}
        onMouseUp={async () => {
          if (!drawing || !rect) return
          const [mx0, my0] = toModel(rect.x0, rect.y0)
          const [mx1, my1] = toModel(rect.x1, rect.y1)
          const bbox = [Math.min(mx0, mx1), Math.min(my0, my1),
                        Math.max(mx0, mx1), Math.max(my0, my1)]
          const name = window.prompt('Nom de la zone (ex. R+1) :')
          setDrawing(false); setRect(null)
          if (!name) return
          const res = await fetch('/api/zones', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, bbox }),
          }).then(r => r.json())
          const proj = await fetch('/api/project').then(r => r.json())
          setProject(proj); setZoneId(res.id)
        }}
      >
        <Layer>
          {!zoneId && overview && overview.clusters.map((c, i) => {
            const [x0, y0, x1, y1] = c.bbox
            const corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            return (
              <Line key={`cl${i}`} points={corners.flatMap(toScreen)} closed
                    stroke="#0891b2" strokeWidth={2} dash={[8, 4]}
                    onDblClick={() => fitToBounds(c.bbox)} listening />
            )
          })}
          {entities.map(e => (
            <Line
              key={e.id}
              points={e.points.flatMap(toScreen)}
              stroke="#334155"
              strokeWidth={1}
              closed={e.kind === 'hatch'}
              listening={false}
            />
          ))}
          {classified && classified.walls.map((w, i) => (
            <Line key={`w${i}`} points={w.polygon.flatMap(toScreen)} closed
                  fill={CLASS_COLORS[w.class] + '55'} stroke={CLASS_COLORS[w.class]}
                  strokeWidth={1} listening={false} />
          ))}
          {classified && classified.markers.map((m, i) => {
            const [sx, sy] = toScreen([m.x, m.y])
            return <Line key={`m${i}`} points={[sx - 4, sy, sx + 4, sy, sx, sy - 4, sx, sy + 4]}
                         stroke={CLASS_COLORS[m.class]} strokeWidth={2} listening={false} />
          })}
          {rect && (
            <Line
              points={[rect.x0, rect.y0, rect.x1, rect.y0, rect.x1, rect.y1, rect.x0, rect.y1]}
              closed
              stroke="#1d4ed8"
              strokeWidth={2}
              dash={[6, 4]}
            />
          )}
          {calibP1 && (() => { const [sx, sy] = toScreen(calibP1)
            return <Line points={[sx - 6, sy, sx + 6, sy, sx, sy - 6, sx, sy + 6]}
                         stroke="#16a34a" strokeWidth={2} listening={false} /> })()}
        </Layer>
      </Stage>
      {classified && (
        <footer style={{ position: 'fixed', bottom: 0, left: 0, right: 0,
                         background: '#f8fafc', borderTop: '1px solid #ccc',
                         padding: '4px 12px', display: 'flex', gap: 16 }}>
          <span>voiles {classified.metre.voile_ml} ml</span>
          <span>cloisons {classified.metre.cloison_ml} ml</span>
          {Object.entries(classified.metre.counts).map(([k, v]) =>
            <span key={k}>{k} {v}</span>)}
          {classified.calibration_required &&
            <span style={{ color: '#dc2626' }}>calibration requise</span>}
          {classified.unresolved && classified.unresolved.length > 0 &&
            <span style={{ color: '#f59e0b' }}>
              à enseigner : {classified.unresolved.join(', ')}
            </span>}
        </footer>
      )}
    </div>
  )
}
