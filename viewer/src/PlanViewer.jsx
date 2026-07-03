import { useEffect, useRef, useState } from 'react'

export default function PlanViewer({ page, showVoiles, showCloisons, selected, onSelect }) {
  const containerRef = useRef(null)
  const drag = useRef(null)
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })

  useEffect(() => {
    setView({ x: 0, y: 0, k: 1 })
  }, [page.num])

  // wheel non-passif pour pouvoir preventDefault (zoom sans scroller la page)
  useEffect(() => {
    const el = containerRef.current
    const onWheel = e => {
      e.preventDefault()
      const rect = el.getBoundingClientRect()
      const mx = e.clientX - rect.left
      const my = e.clientY - rect.top
      setView(v => {
        const k = Math.min(20, Math.max(0.4, v.k * (e.deltaY < 0 ? 1.2 : 1 / 1.2)))
        const f = k / v.k
        return { k, x: mx - (mx - v.x) * f, y: my - (my - v.y) * f }
      })
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const walls = page.walls.filter(
    w =>
      (w.class === 'voile' && showVoiles) ||
      (w.class === 'cloison' && showCloisons)
  )

  return (
    <div
      ref={containerRef}
      className="viewer"
      onPointerDown={e => {
        drag.current = { x: e.clientX, y: e.clientY }
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={e => {
        if (!drag.current) return
        const dx = e.clientX - drag.current.x
        const dy = e.clientY - drag.current.y
        drag.current = { x: e.clientX, y: e.clientY }
        setView(v => ({ ...v, x: v.x + dx, y: v.y + dy }))
      }}
      onPointerUp={() => {
        drag.current = null
      }}
    >
      <div
        className="canvas"
        style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})` }}
      >
        <img
          src={`/data/${page.image}`}
          width={page.width_pt}
          height={page.height_pt}
          draggable={false}
          alt={`Plan ${page.label}`}
        />
        <svg
          viewBox={`0 0 ${page.width_pt} ${page.height_pt}`}
          width={page.width_pt}
          height={page.height_pt}
        >
          {walls.map(w => (
            <line
              key={w.id}
              x1={w.centerline[0][0]}
              y1={w.centerline[0][1]}
              x2={w.centerline[1][0]}
              y2={w.centerline[1][1]}
              stroke={
                selected?.id === w.id
                  ? '#f97316'
                  : w.class === 'voile'
                    ? '#1d4ed8'
                    : '#7dd3fc'
              }
              strokeWidth={(w.class === 'voile' ? 3 : 2) / view.k}
              strokeLinecap="butt"
              style={{ cursor: 'pointer' }}
              onClick={e => {
                e.stopPropagation()
                onSelect(w)
              }}
            />
          ))}
        </svg>
      </div>
    </div>
  )
}
