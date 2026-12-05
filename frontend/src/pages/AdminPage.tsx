import { useState, useEffect, useRef } from 'react'
import { Routes, Route, useNavigate, useLocation } from 'react-router-dom'
import {
  Brain, BarChart2, FileText, Database, Users, Server,
  LogOut, Upload, Trash2, RefreshCw, Zap, Clock,
  DollarSign, CheckCircle2, AlertCircle, Loader2,
  MessageSquare, AlertTriangle, X, ShieldOff, ShieldAlert
} from 'lucide-react'
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer, Legend
} from 'recharts'
import { adminApi, analyticsApi, ingestApi } from '../api/client'
import clsx from 'clsx'

interface Props { auth: any }

// ── Tooltip helper ──────────────────────────────────────────────────────────
function Hint({ text }: { text: string }) {
  return (
    <span className="ml-1.5 text-xs text-neutral-400 font-normal normal-case">
      — {text}
    </span>
  )
}

// ── Stat card ──────────────────────────────────────────────────────────────
function StatCard({ label, value, hint, icon: Icon, color = 'brand' }: any) {
  const colors: any = {
    brand: 'bg-brand-50 text-brand-600',
    green: 'bg-emerald-50 text-emerald-600',
    violet: 'bg-violet-50 text-violet-600',
    amber: 'bg-amber-50 text-amber-600',
    red: 'bg-red-50 text-red-600',
  }
  return (
    <div className="card p-5">
      <div className={clsx('w-9 h-9 rounded-xl flex items-center justify-center mb-3', colors[color])}>
        <Icon size={17} />
      </div>
      <p className="text-2xl font-semibold text-neutral-900">{value}</p>
      <p className="text-sm text-neutral-600 mt-0.5 font-medium">{label}</p>
      {hint && <p className="text-xs text-neutral-400 mt-0.5">{hint}</p>}
    </div>
  )
}

// ── Reset statistics dialog ────────────────────────────────────────────────
function ResetDialog({ onConfirm, onCancel, loading }: any) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="bg-white rounded-2xl shadow-panel p-6 max-w-sm w-full mx-4 border border-red-200">
        <div className="flex items-center gap-3 mb-4">
          <div className="w-10 h-10 rounded-xl bg-red-100 flex items-center justify-center shrink-0">
            <AlertTriangle size={20} className="text-red-600" />
          </div>
          <div>
            <p className="font-semibold text-neutral-900">Reset all statistics?</p>
            <p className="text-xs text-neutral-500 mt-0.5">This cannot be undone.</p>
          </div>
        </div>
        <div className="bg-red-50 border border-red-200 rounded-xl p-3 mb-5">
          <p className="text-xs text-red-700 leading-relaxed">
            <strong>This will permanently delete:</strong><br />
            • All analytics events from the database<br />
            • All semantic cache entries (in-memory)<br />
            • Hit rate, latency, and cost data
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={onCancel} className="btn-ghost flex-1 justify-center">Cancel</button>
          <button
            onClick={onConfirm}
            disabled={loading}
            className="flex-1 justify-center inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-red-500 text-white text-sm font-medium hover:bg-red-600 disabled:opacity-50"
          >
            {loading ? <Loader2 size={14} className="animate-spin" /> : <ShieldOff size={14} />}
            Reset everything
          </button>
        </div>
      </div>
    </div>
  )
}

// ── Analytics tab ──────────────────────────────────────────────────────────
function AnalyticsTab({ onReset }: { onReset: () => void }) {
  const [summary, setSummary] = useState<any>(null)
  const [timeseries, setTimeseries] = useState<any[]>([])
  const [latency, setLatency] = useState<any>(null)
  const [recentQ, setRecentQ] = useState<any[]>([])
  const [showReset, setShowReset] = useState(false)
  const [resetting, setResetting] = useState(false)

  const load = async () => {
    try {
      const [s, t, l, r] = await Promise.all([
        analyticsApi.summary(), analyticsApi.timeseries(24),
        analyticsApi.latencyDistribution(), analyticsApi.recentQueries(15),
      ])
      setSummary(s.data); setTimeseries(t.data); setLatency(l.data); setRecentQ(r.data)
    } catch {}
  }

  useEffect(() => { load(); const i = setInterval(load, 10000); return () => clearInterval(i) }, [])

  const doReset = async () => {
    setResetting(true)
    try { await adminApi.resetStatistics(); onReset() } catch {}
    setResetting(false)
    setShowReset(false)
    load()
  }

  return (
    <div className="space-y-5">
      {showReset && <ResetDialog onConfirm={doReset} onCancel={() => setShowReset(false)} loading={resetting} />}

      <div className="flex justify-end">
        <button onClick={() => setShowReset(true)} className="btn-danger text-xs py-1.5 px-3">
          <ShieldOff size={13} /> Reset statistics
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total queries" value={summary?.total_queries ?? 0} icon={MessageSquare}
          hint="All questions asked across all users" />
        <StatCard label="Cache hit rate" value={`${summary?.cache_hit_rate_pct ?? 0}%`} icon={Zap} color="green"
          hint={`${summary?.total_cache_hits ?? 0} hits / ${summary?.total_cache_misses ?? 0} misses`} />
        <StatCard label="Avg latency" value={`${summary?.avg_latency_ms ?? 0}ms`} icon={Clock} color="violet"
          hint={`Cache: ${summary?.avg_hit_latency_ms ?? 0}ms · RAG: ${summary?.avg_miss_latency_ms ?? 0}ms`} />
        <StatCard label="Estimated savings" value={`$${summary?.estimated_savings_usd?.toFixed(4) ?? '0.0000'}`} icon={DollarSign} color="amber"
          hint="LLM API cost avoided by returning cached responses" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-neutral-800 mb-1">
            Query volume (last 24h)
            <Hint text="hourly breakdown of cache hits vs RAG calls" />
          </h3>
          {timeseries.length > 0 ? (
            <ResponsiveContainer width="100%" height={190}>
              <AreaChart data={timeseries}>
                <defs>
                  <linearGradient id="gH" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#059669" stopOpacity={0.3} />
                    <stop offset="100%" stopColor="#059669" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="gM" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#7c3aed" stopOpacity={0.3} />
                    <stop offset="100%" stopColor="#7c3aed" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 10 }} tickFormatter={v => v.slice(11, 16)} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Legend />
                <Area dataKey="hits" name="Cache Hits" stroke="#059669" fill="url(#gH)" strokeWidth={2} />
                <Area dataKey="misses" name="RAG Misses" stroke="#7c3aed" fill="url(#gM)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          ) : <EmptyChart />}
        </div>

        <div className="card p-5">
          <h3 className="text-sm font-semibold text-neutral-800 mb-1">
            Latency comparison
            <Hint text="avg response time in ms — cache hits are typically 10–100x faster" />
          </h3>
          {latency ? (
            <ResponsiveContainer width="100%" height={190}>
              <BarChart data={[
                { name: 'Cache Hit', avg: latency.cache_hits.avg },
                { name: 'RAG Miss', avg: latency.cache_misses.avg },
              ]}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} unit="ms" />
                <Tooltip />
                <Bar dataKey="avg" name="Avg latency (ms)" radius={[6, 6, 0, 0]} fill="#5b6bff" />
              </BarChart>
            </ResponsiveContainer>
          ) : <EmptyChart />}
        </div>
      </div>

      <div className="card">
        <div className="px-5 py-4 border-b border-neutral-100">
          <h3 className="text-sm font-semibold">
            Recent queries
            <Hint text="last 15 questions — ⚡ = served from cache, ✓ = Groq was called" />
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                <th className="text-left px-5 py-2.5">Query</th>
                <th className="px-5 py-2.5">Result</th>
                <th className="px-5 py-2.5">Latency</th>
                <th className="px-5 py-2.5">Similarity</th>
                <th className="px-5 py-2.5">Tokens</th>
                <th className="px-5 py-2.5">Time</th>
              </tr>
            </thead>
            <tbody>
              {recentQ.map(q => (
                <tr key={q.id} className="border-b border-neutral-50 hover:bg-neutral-50">
                  <td className="px-5 py-2.5 max-w-xs">
                    <span className="truncate block text-xs text-neutral-700">{q.query || '—'}</span>
                  </td>
                  <td className="px-5 py-2.5 text-center">
                    {q.event_type === 'out_of_scope' ? (
                      <span className="badge-guardrail" title="Institutional guardrail"><ShieldAlert size={9} /> Guardrail</span>
                    ) : (q.cache_hit || q.event_type === 'cache_hit' || q.event_type === 'cache_assisted') ? (
                      <span className="badge-hit"><Zap size={9} /> Cache Hit</span>
                    ) : (
                      <span className="badge-miss"><CheckCircle2 size={9} /> RAG Miss</span>
                    )}
                  </td>
                  <td className="px-5 py-2.5 text-xs text-center text-neutral-600">{q.latency_ms ? `${q.latency_ms}ms` : '—'}</td>
                  <td className="px-5 py-2.5 text-xs text-center text-neutral-600">
                    {q.similarity_score ? `${(q.similarity_score * 100).toFixed(1)}%` : '—'}
                  </td>
                  <td className="px-5 py-2.5 text-xs text-center text-neutral-600">{q.tokens_used || '—'}</td>
                  <td className="px-5 py-2.5 text-xs text-center text-neutral-400">
                    {q.created_at ? new Date(q.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}
                  </td>
                </tr>
              ))}
              {recentQ.length === 0 && (
                <tr><td colSpan={6} className="px-5 py-8 text-center text-xs text-neutral-400">No queries yet</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

// ── Documents tab ──────────────────────────────────────────────────────────
function DocumentsTab() {
  const [docs, setDocs] = useState<any[]>([])
  const [uploading, setUploading] = useState(false)
  const [msg, setMsg] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  const load = async () => {
    try { const r = await adminApi.documents(); setDocs(r.data) } catch {}
  }
  useEffect(() => { load(); const t = setInterval(load, 3000); return () => clearInterval(t) }, [])

  const upload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; if (!f) return
    setUploading(true); setMsg('')
    try { await ingestApi.upload(f); setMsg('✅ Uploaded — indexing in background…'); load() }
    catch (err: any) { setMsg('❌ ' + (err?.response?.data?.detail || 'Upload failed')) }
    setUploading(false)
    if (fileRef.current) fileRef.current.value = ''
  }

  const statusBadge = (s: string, errorMsg?: string) => {
    const m: any = {
      indexed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      processing: 'bg-amber-50 text-amber-700 border-amber-200',
      pending: 'bg-neutral-100 text-neutral-500 border-neutral-200',
      failed: 'bg-red-50 text-red-700 border-red-200',
    }
    return (
      <span
        title={errorMsg || s}
        className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs border', m[s] || m.pending, errorMsg && 'cursor-help')}
      >
        {s === 'processing' && <Loader2 size={10} className="animate-spin" />}{s}
        {s === 'failed' && errorMsg && (
          <span className="block text-[10px] text-red-600 max-w-[140px] truncate">({errorMsg})</span>
        )}
      </span>
    )
  }

  return (
    <div className="space-y-5">
      <div className="card p-6">
        <h3 className="text-sm font-semibold text-neutral-800">Upload institutional document</h3>
        <p className="text-xs text-neutral-400 mt-0.5 mb-4">PDF, DOCX, TXT, MD — auto-chunked into ChromaDB for RAG retrieval</p>
        <div onClick={() => fileRef.current?.click()}
          className="border-2 border-dashed border-neutral-200 rounded-xl p-7 text-center cursor-pointer hover:border-brand-300 hover:bg-brand-50/20 transition-colors">
          <Upload size={22} className="text-neutral-400 mx-auto mb-2" />
          <p className="text-sm text-neutral-600 font-medium">Click to select file</p>
          <p className="text-xs text-neutral-400 mt-0.5">PDF · DOCX · TXT · MD</p>
        </div>
        <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.md" className="hidden" onChange={upload} />
        {uploading && <p className="mt-3 text-sm text-brand-600 flex items-center gap-2"><Loader2 size={13} className="animate-spin" /> Uploading…</p>}
        {msg && <p className="mt-3 text-sm">{msg}</p>}
      </div>

      <div className="card">
        <div className="px-5 py-4 border-b border-neutral-100 flex items-center justify-between">
          <h3 className="text-sm font-semibold">
            Knowledge base ({docs.length} documents)
            <Hint text="each doc is split into ~400-word chunks and embedded for semantic search" />
          </h3>
          <button onClick={load} className="btn-ghost text-xs py-1.5 px-3"><RefreshCw size={12} /> Refresh</button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                <th className="text-left px-5 py-2.5">Name</th>
                <th className="px-5 py-2.5">Type</th>
                <th className="px-5 py-2.5">Chunks</th>
                <th className="px-5 py-2.5">Status</th>
                <th className="px-5 py-2.5">Uploaded</th>
                <th className="px-5 py-2.5"></th>
              </tr>
            </thead>
            <tbody>
              {docs.map(d => (
                <tr key={d.id} className="border-b border-neutral-50 hover:bg-neutral-50 text-sm">
                  <td className="px-5 py-2.5 max-w-xs">
                    <span className="text-xs font-medium text-neutral-700 truncate block">{d.original_name}</span>
                  </td>
                  <td className="px-5 py-2.5 text-center text-xs uppercase text-neutral-500">{d.file_type}</td>
                  <td className="px-5 py-2.5 text-center text-xs text-neutral-600">{d.chunk_count}</td>
                  <td className="px-5 py-2.5 text-center">{statusBadge(d.status, d.error_msg)}</td>
                  <td className="px-5 py-2.5 text-center text-xs text-neutral-400">
                    {d.created_at ? new Date(d.created_at).toLocaleDateString() : '—'}
                  </td>
                  <td className="px-5 py-2.5">
                    <button onClick={async () => { await adminApi.deleteDocument(d.id); load() }} className="btn-danger py-1 px-2 text-xs">
                      <Trash2 size={11} />
                    </button>
                  </td>
                </tr>
              ))}
              {docs.length === 0 && (
                <tr><td colSpan={6} className="py-10 text-center text-xs text-neutral-400">No documents uploaded yet</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

// ── Cache tab ──────────────────────────────────────────────────────────────
function CacheTab() {
  const [data, setData] = useState<any>(null)
  const [search, setSearch] = useState('')
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [clearing, setClearing] = useState(false)

  const load = async () => {
    try {
      const r = await adminApi.cacheEntries()
      setData(r.data)
    } catch {}
  }

  useEffect(() => {
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [])

  const handleDeleteEntry = async (id: string) => {
    if (!confirm('Delete this entry from the semantic cache?')) return
    setDeletingId(id)
    try {
      await adminApi.deleteCacheEntry(id)
      await load()
    } catch {}
    setDeletingId(null)
  }

  const handleClearAll = async () => {
    if (!confirm('Clear all semantic cache entries?')) return
    setClearing(true)
    try {
      await adminApi.clearCache()
      await load()
    } catch {}
    setClearing(false)
  }

  if (!data) return <Spinner />

  const filteredEntries = (data.entries || []).filter((e: any) => {
    if (!search.trim()) return true
    const term = search.toLowerCase()
    return (
      (e.query && e.query.toLowerCase().includes(term)) ||
      (e.response_preview && e.response_preview.toLowerCase().includes(term))
    )
  })

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Total Entries"
          value={data.stats.total_entries}
          icon={Database}
          hint={`${data.stats.utilization_pct}% capacity (${data.stats.total_entries}/${data.stats.max_entries} max)`}
        />
        <StatCard
          label="Total Cache Hits"
          value={data.stats.session_hits}
          icon={Zap}
          color="green"
          hint="Total queries served from cache"
        />
        <StatCard
          label="Cache Misses"
          value={data.stats.session_misses ?? 0}
          icon={AlertCircle}
          color="amber"
          hint="Queries routed to RAG pipeline"
        />
        <StatCard
          label="Hit Rate (Session)"
          value={`${data.stats.session_hit_rate_pct}%`}
          icon={BarChart2}
          color="violet"
          hint={`Similarity threshold: ≥${data.stats.threshold || data.stats.direct_threshold || 0.75}`}
        />
      </div>

      <div className="card">
        <div className="px-5 py-4 border-b border-neutral-100 flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h3 className="text-sm font-semibold text-neutral-800">
              Semantic Cache Entries ({filteredEntries.length})
              <Hint text="LSH indexed in-memory + persisted locally to disk" />
            </h3>
            <p className="text-xs text-neutral-400 mt-0.5">
              Similarity threshold: {data.stats.threshold || data.stats.direct_threshold || 0.75} · Eviction: Recency + Frequency + Centrality (RFS)
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="text"
              placeholder="Search cached questions…"
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="input text-xs py-1.5 px-3 w-56"
            />
            <button onClick={load} className="btn-ghost text-xs py-1.5 px-3" title="Refresh">
              <RefreshCw size={12} />
            </button>
            <button
              onClick={handleClearAll}
              disabled={clearing || (data.entries && data.entries.length === 0)}
              className="btn-danger text-xs py-1.5 px-3 disabled:opacity-50"
            >
              {clearing ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />} Clear all
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                <th className="text-left px-5 py-2.5">Cached Query</th>
                <th className="text-left px-5 py-2.5">Response Preview</th>
                <th className="px-5 py-2.5 text-center">Hits</th>
                <th className="px-5 py-2.5 text-center">Tagged Docs</th>
                <th className="px-5 py-2.5 text-center">RFS Score</th>
                <th className="px-5 py-2.5 text-center">Last Used</th>
                <th className="px-5 py-2.5 text-center"></th>
              </tr>
            </thead>
            <tbody>
              {filteredEntries.map((e: any) => (
                <tr key={e.id} className="border-b border-neutral-50 hover:bg-neutral-50">
                  <td className="px-5 py-2.5 max-w-xs">
                    <span className="text-xs font-semibold text-neutral-800 block truncate" title={e.query}>
                      {e.query || '—'}
                    </span>
                  </td>
                  <td className="px-5 py-2.5 max-w-sm">
                    <span className="text-xs text-neutral-600 block line-clamp-2" title={e.full_response}>
                      {e.response_preview}
                    </span>
                  </td>
                  <td className="px-5 py-2.5 text-center">
                    <span className="badge-hit font-semibold">{e.freq}x</span>
                  </td>
                  <td className="px-5 py-2.5 text-center text-xs text-neutral-500">
                    {e.doc_ids && e.doc_ids.length > 0 ? (
                      <span className="px-2 py-0.5 rounded-full bg-neutral-100 text-[11px] font-medium text-neutral-600" title={e.doc_ids.join(', ')}>
                        {e.doc_ids.length} doc{e.doc_ids.length > 1 ? 's' : ''}
                      </span>
                    ) : (
                      <span className="text-neutral-400">—</span>
                    )}
                  </td>
                  <td className="px-5 py-2.5">
                    <div className="flex items-center justify-center gap-2">
                      <div className="w-12 h-1.5 rounded-full bg-neutral-200">
                        <div className="h-full rounded-full bg-brand-500" style={{ width: `${Math.min(100, (e.rfs_score || 0.5) * 100)}%` }} />
                      </div>
                      <span className="text-xs text-neutral-600">{e.rfs_score}</span>
                    </div>
                  </td>
                  <td className="px-5 py-2.5 text-xs text-center text-neutral-400">
                    {e.last_accessed ? new Date(e.last_accessed).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}
                  </td>
                  <td className="px-5 py-2.5 text-center">
                    <button
                      onClick={() => handleDeleteEntry(e.id)}
                      disabled={deletingId === e.id}
                      className="p-1 rounded text-neutral-400 hover:text-red-500 hover:bg-red-50 transition-colors"
                      title="Delete cache entry"
                    >
                      {deletingId === e.id ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
                    </button>
                  </td>
                </tr>
              ))}
              {filteredEntries.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-xs text-neutral-400">
                    {search ? 'No matching cache entries found' : 'Semantic cache is currently empty. Institutional queries will be indexed here automatically.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

// ── Users tab ──────────────────────────────────────────────────────────────
function UsersTab() {
  const [users, setUsers] = useState<any[]>([])
  const [convMap, setConvMap] = useState<Record<string, number>>({})
  const [clearing, setClearing] = useState<string | null>(null)

  const load = async () => {
    try {
      const [ur, cr] = await Promise.all([adminApi.users(), adminApi.conversations()])
      setUsers(ur.data)
      const cm: Record<string, number> = {}
      cr.data.forEach((c: any) => { if (c.user_id) cm[c.user_id] = (cm[c.user_id] || 0) + 1 })
      setConvMap(cm)
    } catch {}
  }

  useEffect(() => { load() }, [])

  const clearHistory = async (userId: string) => {
    if (!confirm('Clear all chat history for this user?')) return
    setClearing(userId)
    try { await adminApi.clearUserHistory(userId); load() } catch {}
    setClearing(null)
  }

  return (
    <div className="card">
      <div className="px-5 py-4 border-b border-neutral-100 flex items-center justify-between">
        <h3 className="text-sm font-semibold">
          Registered users
          <Hint text="each user's chat history is private and isolated" />
        </h3>
        <button onClick={load} className="btn-ghost text-xs py-1.5 px-3"><RefreshCw size={12} /></button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="border-b border-neutral-100 text-xs text-neutral-500">
              <th className="text-left px-5 py-2.5">Username</th>
              <th className="px-5 py-2.5">Role</th>
              <th className="px-5 py-2.5">Conversations</th>
              <th className="px-5 py-2.5">Active</th>
              <th className="px-5 py-2.5">Joined</th>
              <th className="px-5 py-2.5">Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map(u => (
              <tr key={u.id} className="border-b border-neutral-50 hover:bg-neutral-50">
                <td className="px-5 py-3 text-xs font-medium text-neutral-700">{u.username}</td>
                <td className="px-5 py-3 text-center">
                  <span className="text-xs px-2 py-0.5 rounded-full bg-brand-50 text-brand-600 font-medium capitalize">{u.role}</span>
                </td>
                <td className="px-5 py-3 text-center text-xs text-neutral-600">{convMap[u.id] || 0}</td>
                <td className="px-5 py-3 text-center">
                  {u.is_active
                    ? <CheckCircle2 size={14} className="text-emerald-500 mx-auto" />
                    : <AlertCircle size={14} className="text-red-400 mx-auto" />}
                </td>
                <td className="px-5 py-3 text-center text-xs text-neutral-400">
                  {u.created_at ? new Date(u.created_at).toLocaleDateString() : '—'}
                </td>
                <td className="px-5 py-3">
                  <div className="flex gap-1.5 justify-center">
                    <button
                      onClick={() => adminApi.toggleUser(u.id).then(load)}
                      className="btn-ghost text-xs py-1 px-2"
                      title={u.is_active ? 'Deactivate' : 'Activate'}
                    >
                      {u.is_active ? <ShieldOff size={12} /> : <CheckCircle2 size={12} />}
                    </button>
                    <button
                      onClick={() => clearHistory(u.id)}
                      disabled={clearing === u.id}
                      className="btn-danger text-xs py-1 px-2"
                      title="Clear chat history"
                    >
                      {clearing === u.id ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {users.length === 0 && (
              <tr><td colSpan={6} className="py-10 text-center text-xs text-neutral-400">No users registered yet</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ── System tab ─────────────────────────────────────────────────────────────
function SystemTab() {
  const [stats, setStats] = useState<any>(null)
  const load = async () => { try { const r = await adminApi.systemStats(); setStats(r.data) } catch {} }
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t) }, [])
  if (!stats) return <Spinner />

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
        <StatCard label="Registered users" value={stats.users} icon={Users} hint="student + faculty accounts" />
        <StatCard label="Documents" value={stats.documents} icon={FileText} color="violet" hint="total uploaded" />
        <StatCard label="Vector chunks" value={stats.vector_chunks} icon={Database} color="amber"
          hint="text segments indexed in ChromaDB for retrieval" />
        <StatCard label="Indexed docs" value={stats.indexed_documents} icon={CheckCircle2} color="green"
          hint="successfully processed and searchable" />
        <StatCard label="Conversations" value={stats.conversations} icon={MessageSquare}
          hint="across all users" />
        <StatCard label="Total messages" value={stats.messages} icon={MessageSquare} color="violet"
          hint="combined user + assistant messages" />
      </div>

      <div className="card p-5">
        <h3 className="text-sm font-semibold mb-3">Cache engine
          <Hint text="in-memory — clears on backend restart" />
        </h3>
        <div className="grid grid-cols-2 gap-3 text-sm">
          {[
            ['Entries', `${stats.cache.total_entries} / ${stats.cache.max_entries}`],
            ['Utilization', `${stats.cache.utilization_pct}%`],
            ['Threshold', `${stats.cache.threshold} cosine similarity`],
            ['Session hits', stats.cache.session_hits],
          ].map(([k, v]) => (
            <div key={k as string} className="bg-neutral-50 rounded-xl p-3">
              <p className="text-xs text-neutral-500">{k}</p>
              <p className="text-sm font-semibold text-neutral-800 mt-0.5">{v}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// ── Helpers ────────────────────────────────────────────────────────────────
function Spinner() {
  return <div className="flex justify-center py-16"><Loader2 size={22} className="text-brand-500 animate-spin" /></div>
}
function EmptyChart() {
  return <div className="h-44 flex items-center justify-center text-xs text-neutral-400">No data yet — start chatting</div>
}

// ── Main admin page ────────────────────────────────────────────────────────
const NAV = [
  { key: 'analytics', label: 'Analytics', icon: BarChart2 },
  { key: 'documents', label: 'Documents', icon: FileText },
  { key: 'cache', label: 'Semantic Cache', icon: Database },
  { key: 'users', label: 'Users', icon: Users },
  { key: 'system', label: 'System', icon: Server },
]

export default function AdminPage({ auth }: Props) {
  const nav = useNavigate()
  const loc = useLocation()
  const active = loc.pathname.split('/')[2] || 'analytics'
  const [resetKey, setResetKey] = useState(0)

  return (
    <div className="h-screen flex bg-neutral-50 overflow-hidden">
      <aside className="w-56 bg-white border-r border-neutral-200 flex flex-col shrink-0">
        <div className="flex items-center gap-2.5 px-4 py-4 border-b border-neutral-100">
          <div className="w-8 h-8 rounded-xl bg-brand-500 flex items-center justify-center">
            <Brain size={15} className="text-white" />
          </div>
          <div>
            <p className="font-semibold text-sm text-neutral-900 leading-tight">CortexIQ</p>
            <p className="text-xs text-neutral-400">Admin</p>
          </div>
        </div>

        <nav className="flex-1 px-2 py-3 space-y-0.5">
          {NAV.map(n => (
            <button key={n.key} onClick={() => nav(`/admin/${n.key}`)}
              className={clsx('sidebar-link w-full', active === n.key && 'active')}>
              <n.icon size={14} /><span>{n.label}</span>
            </button>
          ))}
        </nav>

        <div className="border-t border-neutral-100 px-2 py-3">
          <button onClick={auth.logout} className="sidebar-link w-full text-xs">
            <LogOut size={14} /> Sign out
          </button>
          <div className="mt-2 px-2">
            <p className="text-xs text-neutral-400">Signed in as</p>
            <p className="text-xs font-semibold text-neutral-700">{auth.username}</p>
            <span className="text-xs px-1.5 py-0.5 rounded-full bg-red-50 text-red-600 font-medium">Admin</span>
          </div>
        </div>
      </aside>

      <div className="flex-1 overflow-y-auto">
        <header className="h-13 bg-white border-b border-neutral-200 flex items-center px-7 sticky top-0 z-10 py-3">
          <h1 className="text-sm font-semibold capitalize">
            {NAV.find(n => n.key === active)?.label || 'Admin'}
          </h1>
          <div className="ml-auto text-xs text-neutral-400 flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" /> Live
          </div>
        </header>

        <main className="p-7">
          <Routes>
            <Route path="/" element={<AnalyticsTab onReset={() => setResetKey(k => k + 1)} />} />
            <Route path="/analytics" element={<AnalyticsTab onReset={() => setResetKey(k => k + 1)} />} />
            <Route path="/documents" element={<DocumentsTab />} />
            <Route path="/cache" element={<CacheTab />} />
            <Route path="/users" element={<UsersTab />} />
            <Route path="/system" element={<SystemTab />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}