import { useState } from 'react'

// Brand colours
const BRAND = {
  primary: '#ad0000',
  accent: '#ffabab',
  dark: '#262626',
  lightBg: '#ffe8e8',
}

const PLAN_NAMES = ['Fastest Completion', 'Balanced', 'Summer-Optimized']

// Sample course IDs for quick-add (matches backend recommender course set)
const SUGGESTED_COURSES = [
  'CS200', 'CS220', 'CS252', 'CS300', 'CS352', 'CS354', 'CS400', 'CS412', 'MATH222', 'MATH341',
  'STAT324', 'ECON101', 'PHYSICS201',
]

export default function App() {
  const [darsFile, setDarsFile] = useState(null)
  const [darsText, setDarsText] = useState('')
  const [parsed, setParsed] = useState(null)
  const [plans, setPlans] = useState([])
  const [warnings, setWarnings] = useState([])
  const [loading, setLoading] = useState(false)
  const [prefs, setPrefs] = useState({
    numSemesters: 4,
    maxCredits: 18,
    enableSummer: false,
    maxSummerCredits: 9,
  })
  // Interest ratings: { course_id: 1-5 }
  const [ratings, setRatings] = useState({})
  const [newCourseId, setNewCourseId] = useState('')
  const [recommendations, setRecommendations] = useState([])
  const [recommendMessage, setRecommendMessage] = useState('')
  const [loadingRecommend, setLoadingRecommend] = useState(false)
  const [useAiPlan, setUseAiPlan] = useState(false)

  const handleParse = async () => {
    setPlans([])
    setWarnings([])
    setLoading(true)
    try {
      let data
      if (darsFile) {
        const form = new FormData()
        form.append('pdf', darsFile)
        const r = await fetch('/api/parse_dars', { method: 'POST', body: form })
        if (!r.ok) throw new Error(await r.text())
        data = await r.json()
      } else if (darsText.trim()) {
        const form = new FormData()
        form.append('text', darsText.trim())
        const r = await fetch('/api/parse_dars', { method: 'POST', body: form })
        if (!r.ok) throw new Error(await r.text())
        data = await r.json()
      } else {
        setWarnings(['Upload a DARS PDF or paste DARS text first.'])
        return
      }
      setParsed(data)
      setWarnings(data.warnings || [])
      // Debug: confirm courses_needed in parse result (check console after Parse DARS)
      const summary = data.remaining_blocks_summary || data.remaining_blocks || []
      const withCourses = summary.filter((b) => (b.courses_needed ?? b.block_courses_needed) != null)
      console.log('[DARS parse] remaining_blocks_summary:', summary)
      if (withCourses.length > 0) console.log('[DARS parse] blocks with courses_needed:', withCourses)
      else console.log('[DARS parse] no blocks have courses_needed; restart backend and re-parse if you added NEEDS: X COURSES')
    } catch (e) {
      setWarnings([`Parse failed: ${e.message}`])
    } finally {
      setLoading(false)
    }
  }

  const handleGenerate = async () => {
    if (!parsed) {
      setWarnings(['Parse DARS first (Step 2).'])
      return
    }
    setWarnings([])
    setLoading(true)
    try {
      const body = {
        ...parsed,
        preferences: prefs,
        ratings: ratings,
        recommended_courses: recommendations.map((r) => r.course_id),
        use_ai: useAiPlan,
      }
      const r = await fetch('/api/generate_plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!r.ok) throw new Error(await r.text())
      const out = await r.json()
      setPlans(out.plans || [])
      setWarnings(out.warnings || [])
    } catch (e) {
      setWarnings([`Generate failed: ${e.message}`])
      setPlans([])
    } finally {
      setLoading(false)
    }
  }

  const handleGetRecommendations = async () => {
    const entries = Object.entries(ratings).filter(([, v]) => v >= 1 && v <= 5)
    if (entries.length === 0) {
      setRecommendMessage('Rate at least one course (1–5) to get recommendations.')
      setRecommendations([])
      return
    }
    setRecommendMessage('')
    setLoadingRecommend(true)
    try {
      const body = {
        ratings: Object.fromEntries(entries),
        top_k: 10,
      }
      const r = await fetch('/api/recommend', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!r.ok) throw new Error(await r.text())
      const out = await r.json()
      setRecommendations(out.recommendations || [])
      if (out.message) setRecommendMessage(out.message)
    } catch (e) {
      setRecommendMessage(`Failed: ${e.message}`)
      setRecommendations([])
    } finally {
      setLoadingRecommend(false)
    }
  }

  // Normalize DARS course name to recommender ID (COMP SCI 300 -> CS300, MATH 222 -> MATH222)
  const toRecommenderId = (name) => {
    const s = (name || '').trim()
    const m = s.match(/^(?:COMP\s*SCI|COMP\s*SCIENCE)\s*(\d+)$/i)
    if (m) return `CS${m[1]}`
    const m2 = s.match(/^([A-Z][A-Z\s&]+)\s*(\d+)$/i)
    if (m2) return (m2[1].replace(/\s+/g, '').replace(/&/g, '&')) + m2[2]
    return s.replace(/\s+/g, '')
  }

  const addRating = (courseId, value) => {
    const raw = (courseId ?? newCourseId ?? '').trim() || ''
    const id = toRecommenderId(raw) || raw.toUpperCase().replace(/\s+/g, '')
    if (!id) return
    setRatings((prev) => ({ ...prev, [id]: value }))
    setNewCourseId('')
  }

  const fillFromDars = () => {
    if (!parsed) return
    const courses = [
      ...(parsed.completed_courses || []),
      ...(parsed.in_progress_courses || []),
    ].filter(Boolean)
    const next = { ...ratings }
    courses.forEach((c) => {
      const id = toRecommenderId(c)
      if (id && next[id] == null) next[id] = 3
    })
    setRatings(next)
  }

  const sectionStyle = { marginTop: 20, padding: 20, background: BRAND.lightBg, borderRadius: 12, border: `1px solid ${BRAND.accent}` }
  const heading2Style = { color: BRAND.primary, marginTop: 0, marginBottom: 10, paddingBottom: 8, borderBottom: `2px solid ${BRAND.accent}`, fontSize: '1.25rem' }
  const buttonPrimaryStyle = { background: BRAND.primary, color: '#fff', border: 'none', padding: '10px 18px', borderRadius: 8, cursor: 'pointer', fontWeight: 600 }
  const buttonSecondaryStyle = { background: BRAND.accent, color: BRAND.dark, border: 'none', padding: '8px 14px', borderRadius: 8, cursor: 'pointer' }

  return (
    <div style={{ padding: '20px 32px', maxWidth: 1600, margin: '0 auto', fontFamily: 'system-ui, sans-serif', color: BRAND.dark, background: '#fff', minHeight: '100vh', width: '100%', boxSizing: 'border-box' }}>
      <header style={{ paddingBottom: 20, borderBottom: `3px solid ${BRAND.primary}`, marginBottom: 4 }}>
        <h1 style={{ color: BRAND.primary, margin: 0, fontSize: '1.75rem' }}>GradFlow</h1>
        <p style={{ color: BRAND.dark, marginTop: 8, opacity: 0.9 }}>Generate a personalized graduation plan for UW–Madison majors.</p>
      </header>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, alignItems: 'start' }}>
        <div style={{ minWidth: 0, display: 'flex', flexDirection: 'column', gap: 20 }}>
          {/* 1. Course interests & recommendations */}
          <section style={{ ...sectionStyle, minWidth: 0, minHeight: 380 }}>
          <h2 style={heading2Style}>1. Course interests & recommendations</h2>
        <p style={{ color: BRAND.dark, marginTop: 0, marginBottom: 14, opacity: 0.85, fontSize: '1em', lineHeight: 1.45 }}>
          Rate courses 1–5 (5 = most interested). We’ll recommend courses that similar users ranked highly. These will be used to build your plan below.
        </p>
        {parsed && (
          <button
            type="button"
            onClick={fillFromDars}
            style={{ ...buttonSecondaryStyle, marginBottom: 14 }}
          >
            Fill from my DARS (completed / in progress)
          </button>
        )}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginBottom: 14 }}>
          <input
            type="text"
            placeholder="e.g. CS252"
            value={newCourseId}
            onChange={(e) => setNewCourseId(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && addRating(null, 3)}
            style={{ width: 100, padding: 8, borderRadius: 6, border: `1px solid ${BRAND.accent}` }}
          />
          {[1, 2, 3, 4, 5].map((n) => (
            <button key={n} type="button" onClick={() => addRating(newCourseId || undefined, n)} style={buttonSecondaryStyle}>
              {n} ★
            </button>
          ))}
          <span style={{ fontSize: '0.9em', color: BRAND.dark, opacity: 0.8 }}>Add course with rating 1–5</span>
        </div>
        <div style={{ marginBottom: 12 }}>
          <strong>Quick add:</strong>{' '}
          {SUGGESTED_COURSES.map((cid) => (
            <button
              key={cid}
              type="button"
              onClick={() => addRating(cid, ratings[cid] ?? 3)}
              style={{
                margin: '2px 4px 2px 0',
                padding: '4px 10px',
                fontSize: '0.95em',
                borderRadius: 6,
                border: `1px solid ${BRAND.accent}`,
                background: ratings[cid] != null ? BRAND.lightBg : '#fff',
                color: BRAND.dark,
                cursor: 'pointer',
              }}
            >
              {cid} {ratings[cid] != null ? `(${ratings[cid]}★)` : '+ add'}
            </button>
          ))}
        </div>
        {Object.keys(ratings).length > 0 && (
          <div style={{ marginBottom: 14 }}>
            <strong>Your ratings:</strong>
            <ul style={{ display: 'flex', flexWrap: 'wrap', gap: 10, listStyle: 'none', padding: 0, margin: '6px 0 0 0' }}>
              {Object.entries(ratings).map(([cid, val]) => (
                <li key={cid} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                  <span>{cid}</span>
                  <select
                    value={val}
                    onChange={(e) => setRatings((p) => ({ ...p, [cid]: Number(e.target.value) }))}
                    style={{ minWidth: 56, width: 56, padding: 4, borderRadius: 4, border: `1px solid ${BRAND.accent}` }}
                  >
                    {[1, 2, 3, 4, 5].map((n) => (
                      <option key={n} value={n}>{n} ★</option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => setRatings((p) => { const q = { ...p }; delete q[cid]; return q })}
                    style={{ padding: '0 6px', fontSize: '0.85em', background: 'transparent', border: `1px solid ${BRAND.accent}`, borderRadius: 4, color: BRAND.dark, cursor: 'pointer' }}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <button onClick={handleGetRecommendations} disabled={loadingRecommend} style={buttonPrimaryStyle}>
          {loadingRecommend ? 'Loading…' : 'Get recommendations'}
        </button>
        {recommendMessage && <p style={{ color: BRAND.dark, opacity: 0.85, marginTop: 10, fontSize: '1em' }}>{recommendMessage}</p>}
        {recommendations.length > 0 && (
          <div style={{ border: `1px solid ${BRAND.accent}`, borderRadius: 8, padding: 16, marginTop: 14, background: '#fff' }}>
            <strong>Recommended for you:</strong>
            {recommendations.some((r) => r.madgrades?.average_gpa != null) && (
              <p style={{ margin: '4px 0 0 0', fontSize: '0.85em', color: BRAND.dark, opacity: 0.8 }}>
                Avg GPA from <a href="https://api.madgrades.com/" target="_blank" rel="noopener noreferrer" style={{ color: BRAND.primary }}>Madgrades</a>
              </p>
            )}
            <ol style={{ margin: '8px 0 0 0', paddingLeft: 20, columnCount: 2, columnGap: 24, fontSize: '1em' }}>
              {recommendations.map((r, i) => (
                <li key={r.course_id}>
                  {r.course_id}
                  <span style={{ color: BRAND.dark, opacity: 0.7 }}> (score {r.score})</span>
                  {r.madgrades?.average_gpa != null && (
                    <span style={{ color: BRAND.primary, fontWeight: 600, marginLeft: 6 }}>
                      · Avg GPA: {r.madgrades.average_gpa}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          </div>
        )}
        </section>

          {/* 3. Preferences */}
          <section style={{ ...sectionStyle, minWidth: 0, minHeight: 280 }}>
        <h2 style={heading2Style}>3. Preferences</h2>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, alignItems: 'center' }}>
          <label style={{ color: BRAND.dark, fontSize: '1em' }}>
            Semesters remaining:
            <input
              type="number"
              min={1}
              max={12}
              value={prefs.numSemesters}
              onChange={(e) => setPrefs((p) => ({ ...p, numSemesters: Number(e.target.value) }))}
              style={{ marginLeft: 8, width: 60, padding: 8, borderRadius: 6, border: `1px solid ${BRAND.accent}` }}
            />
          </label>
          <label style={{ color: BRAND.dark, fontSize: '1em' }}>
            Max credits (Fall/Spring):
            <input
              type="number"
              min={1}
              max={18}
              value={prefs.maxCredits}
              onChange={(e) => setPrefs((p) => ({ ...p, maxCredits: Number(e.target.value) }))}
              style={{ marginLeft: 8, width: 60, padding: 8, borderRadius: 6, border: `1px solid ${BRAND.accent}` }}
            />
          </label>
          <label style={{ display: 'flex', alignItems: 'center', color: BRAND.dark, fontSize: '1em' }}>
            <input
              type="checkbox"
              checked={prefs.enableSummer}
              onChange={(e) => setPrefs((p) => ({ ...p, enableSummer: e.target.checked }))}
            />
            <span style={{ marginLeft: 8 }}>Enable summer</span>
          </label>
          {prefs.enableSummer && (
            <label style={{ color: BRAND.dark, fontSize: '1em' }}>
              Max summer credits:
              <input
                type="number"
                min={1}
                max={12}
                value={prefs.maxSummerCredits}
                onChange={(e) => setPrefs((p) => ({ ...p, maxSummerCredits: Number(e.target.value) }))}
                style={{ marginLeft: 8, width: 60, padding: 8, borderRadius: 6, border: `1px solid ${BRAND.accent}` }}
              />
            </label>
          )}
          <label style={{ display: 'flex', alignItems: 'center', color: BRAND.dark, fontSize: '1em' }}>
            <input
              type="checkbox"
              checked={useAiPlan}
              onChange={(e) => setUseAiPlan(e.target.checked)}
            />
            <span style={{ marginLeft: 8 }}>Use AI to build plan (recommendations + prerequisites + gen eds)</span>
          </label>
        </div>
        <p style={{ color: BRAND.dark, opacity: 0.85, fontSize: '0.95em', marginTop: 12, marginBottom: 0, lineHeight: 1.4 }}>
          Plans use the same recommendation AI as above: your course ratings are run through the recommender to fill semesters (higher-scored recommendations preferred).
        </p>
        <button onClick={handleGenerate} disabled={!parsed || loading} style={{ ...buttonPrimaryStyle, marginTop: 14 }}>
          {useAiPlan ? 'Generate plan (AI)' : 'Generate plans'}
        </button>
      </section>
        </div>

        {/* 2. DARS upload or paste */}
        <section style={{ ...sectionStyle, minWidth: 0, minHeight: 0, overflow: 'auto' }}>
          <h2 style={heading2Style}>2. DARS upload or paste</h2>
        <p style={{ color: BRAND.dark, marginTop: 0, marginBottom: 12, opacity: 0.85 }}>
          <strong>Completed courses</strong> = any course row that starts with <strong>FA25</strong> (Fall 2025). <strong>In progress</strong> = courses under the <strong>In Progress</strong> section only.
        </p>
        <div>
          <input
            type="file"
            accept="application/pdf"
            onChange={(e) => setDarsFile(e.target.files?.[0] || null)}
            style={{ fontSize: '0.95em' }}
          />
        </div>
        <div style={{ marginTop: 8 }}>
          <label>Or paste DARS text:</label>
          <textarea
            value={darsText}
            onChange={(e) => setDarsText(e.target.value)}
            rows={6}
            style={{ width: '100%', marginTop: 4, boxSizing: 'border-box', padding: 10, borderRadius: 8, border: `1px solid ${BRAND.accent}` }}
            placeholder="Paste your DARS report text here..."
          />
        </div>
        <button onClick={handleParse} disabled={loading} style={{ ...buttonPrimaryStyle, marginTop: 8 }}>
          Parse DARS
        </button>
        {parsed && (
          <div style={{ border: `1px solid ${BRAND.accent}`, borderRadius: 8, padding: 16, marginTop: 12, background: BRAND.lightBg }}>
            <div><strong>Completed courses:</strong> {(parsed.completed_courses || []).join(', ') || '—'}</div>
            <div><strong>In-progress:</strong> {(parsed.in_progress_courses || []).join(', ') || '—'}</div>
            <div style={{ marginTop: 12 }}>
              <strong>General Education</strong>
              <ul style={{ listStyle: 'none', paddingLeft: 0, marginTop: 8, marginBottom: 0, columnCount: 2, columnGap: 24 }}>
                {[
                  'Communication A',
                  'Communication B',
                  'Quantitative Reasoning A',
                  'Quantitative Reasoning B',
                  'Humanities / Literature / Arts',
                  'Literature',
                  'Social Studies',
                  'Biological Science',
                  'Physical Science',
                  'Ethnic Studies',
                ]
                  .map((category) => {
                    const blocks = parsed.remaining_blocks_summary || parsed.remaining_blocks || []
                    const search = category.toLowerCase().replace(/\s*\/\s*/g, ' ').replace(/\s*&\s*/g, ' ').replace(/\s+/g, ' ').trim()
                    const b = blocks.find((x) => {
                      const name = (x.block_name || x.name || '').toLowerCase().replace(/\s*&\s*/g, ' ').replace(/\s+/g, ' ')
                      return name.includes(search) || search.split(/\s+/).every((w) => w.length > 1 && name.includes(w))
                    })
                    const cred = b != null ? (b.credits_needed ?? b.block_credits_needed) : null
                    const courses = b != null ? (b.courses_needed ?? b.block_courses_needed) : null
                    return { category, cred, courses }
                  })
                  .filter(({ cred }) => cred != null && cred > 0)
                  .map(({ category, cred, courses }) => (
                    <li key={category} style={{ marginTop: 6, color: BRAND.dark }}>
                      {category}
                      <div style={{ fontSize: '0.9em', color: BRAND.dark, opacity: 0.8, marginTop: 2 }}>
                        {cred} credits needed
                      </div>
                      {courses != null && courses > 0 && (
                        <div style={{ fontSize: '0.9em', color: BRAND.dark, opacity: 0.7, marginTop: 1 }}>
                          {courses} course{courses !== 1 ? 's' : ''} needed
                        </div>
                      )}
                    </li>
                  ))}
              </ul>
            </div>
            <div style={{ marginTop: 12 }}>
              <strong>Computer Science Major</strong>
              <ul style={{ listStyle: 'none', paddingLeft: 0, marginTop: 8, marginBottom: 0 }}>
                {[
                  'Basic Computer Science',
                  'Basic Calculus',
                  'Core / Intermediate & Advanced',
                  'Theory',
                  'Software / Hardware',
                  'Applications',
                  'Electives',
                  'Additional Mathematics',
                ]
                  .map((category) => {
                    const fullBlocks = parsed.remaining_blocks || []
                    const summaryOrCs = [...(parsed.remaining_blocks_summary || []), ...(parsed.cs_major_requirements || [])]
                    const search = category.toLowerCase().replace(/\s*\/\s*/g, ' ').replace(/\s*&\s*/g, ' ').replace(/\s+/g, ' ').trim()
                    const matchBlock = (list) =>
                      list.find((x) => {
                        const name = (x.block_name || x.name || '').toLowerCase().replace(/\s*&\s*/g, ' ').replace(/\s+/g, ' ')
                        return name.includes(search) || search.split(/\s+/).every((w) => w.length > 1 && name.includes(w))
                      })
                    const b = matchBlock(fullBlocks) || matchBlock(summaryOrCs)
                    const cred = b != null ? (b.credits_needed ?? b.block_credits_needed) : null
                    const courses = b != null ? (b.courses_needed ?? b.block_courses_needed) : null
                    const courseOptions = (() => {
                      if (!b) return []
                      const opts = new Set()
                      for (const g of b.select_from_groups || []) {
                        for (const c of g.options || []) if (c) opts.add(c)
                      }
                      for (const c of b.needs_to_courses || b.needed_courses || []) if (c) opts.add(c)
                      return [...opts].sort()
                    })()
                    return { category, cred, courses, courseOptions }
                  })
                  .filter(({ cred, courses, courseOptions }) =>
                    (cred != null && cred > 0) || (courses != null && courses > 0) || courseOptions.length > 0
                  )
                  .map(({ category, cred, courses, courseOptions }) => (
                    <li key={category} style={{ marginTop: 10, color: BRAND.dark, paddingBottom: 8, borderBottom: `1px solid ${BRAND.accent}` }}>
                      {category}
                      <div style={{ fontSize: '0.9em', color: BRAND.dark, opacity: 0.8, marginTop: 2 }}>
                        {cred != null ? `${cred} credits needed` : '—'}
                      </div>
                      {courses != null && courses > 0 && (
                        <div style={{ fontSize: '0.9em', color: BRAND.dark, opacity: 0.7, marginTop: 1 }}>
                          {courses} course{courses !== 1 ? 's' : ''} needed
                        </div>
                      )}
                      {courseOptions.length > 0 && (
                        <div style={{ fontSize: '0.85em', color: BRAND.dark, opacity: 0.85, marginTop: 4 }}>
                          Select from: {courseOptions.join(', ')}
                        </div>
                      )}
                    </li>
                  ))}
              </ul>
            </div>
            {parsed.credits_earned != null && <div><strong>Credits earned:</strong> {parsed.credits_earned}</div>}
            {(parsed.credits_in_progress != null && parsed.credits_in_progress > 0) && (
              <div><strong>Credits in progress:</strong> {parsed.credits_in_progress}</div>
            )}
            {parsed.credits_required_total != null && <div><strong>Credits required (total):</strong> {parsed.credits_required_total}</div>}
            {(parsed.credits_remaining != null || parsed.remaining_credits != null) && (
              <div><strong>Credits remaining:</strong> {parsed.credits_remaining ?? parsed.remaining_credits}</div>
            )}
          </div>
        )}
        </section>
      </div>

      {warnings.length > 0 && (
        <div style={{ color: '#c00', marginTop: 16 }}>
          <strong>Warnings:</strong>
          <ul style={{ margin: '4px 0 0 0', paddingLeft: 20 }}>
            {warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <section style={sectionStyle}>
        <h2 style={heading2Style}>4. Plans</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 20 }}>
          {(plans.length ? plans : [null, null, null]).slice(0, 3).map((plan, idx) => (
            <div
              key={idx}
              style={{
                border: `2px solid ${BRAND.accent}`,
                borderRadius: 12,
                padding: 16,
                minWidth: 0,
                background: BRAND.lightBg,
              }}
            >
              <h3 style={{ marginTop: 0, color: BRAND.primary, fontSize: '1.1rem' }}>
                {plans.length === 1 ? 'Your plan' : PLAN_NAMES[idx]}
              </h3>
              {plan && plan.length > 0 ? (
                plan.map((sem, sidx) => (
                  <div
                    key={sidx}
                    style={{
                      background: '#fff',
                      marginBottom: 10,
                      padding: 10,
                      borderRadius: 8,
                      border: `1px solid ${BRAND.accent}`,
                    }}
                  >
                    <strong style={{ color: BRAND.dark }}>{sem.semester}</strong>
                    <div style={{ color: BRAND.dark }}>{(sem.courses || []).join(', ') || '—'}</div>
                    <div style={{ color: BRAND.dark, opacity: 0.8, fontSize: '0.9em', marginTop: 4 }}>
                      {sem.total_credits ?? sem.credits ?? 0} credits
                    </div>
                  </div>
                ))
              ) : (
                <div style={{ color: BRAND.dark, opacity: 0.7 }}>
                  {idx === 0 && plans.length === 0 ? 'Generate a plan above.' : 'No plan (enable summer for Summer-Optimized)'}
                </div>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
