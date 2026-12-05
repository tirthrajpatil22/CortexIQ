import { useState, useRef, useEffect, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  Brain, Send, Zap, BookOpen, ChevronDown, ChevronUp,
  LogOut, Plus, Clock, CheckCircle2, Mic, MicOff,
  Volume2, VolumeX, Trash2, Check, BarChart2, ShieldAlert
} from 'lucide-react'
import { chatApi } from '../api/client'
import clsx from 'clsx'

interface Citation {
  source: string
  chunk_index: number
  relevance_score: number
  text_preview: string
}

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  confidence?: number
  from_cache?: boolean
  cache_type?: 'direct' | 'assisted' | 'guardrail' | null
  latency_ms?: number
  error?: boolean
  timestamp: Date
}

interface ConvSummary {
  id: string
  title: string
  created_at: string
}

interface Props { auth: any }

const SUGGESTIONS = [
  'What is the attendance policy at MIT-WPU?',
  'How are grades calculated for end-semester exams?',
  'What are the rules for supplementary examinations?',
  'How do I apply for a merit scholarship?',
]

// ── Voice hook ─────────────────────────────────────────────────────────────
function useVoice(onTranscript: (t: string) => void) {
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [supported, setSupported] = useState(false)
  const [ttsOk, setTtsOk] = useState(false)
  const recogRef = useRef<any>(null)

  useEffect(() => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (SR) {
      setSupported(true)
      const r = new SR()
      r.continuous = true       // keeps listening until user clicks stop
      r.interimResults = false
      r.lang = 'en-IN'
      recogRef.current = r
    }
    if ('speechSynthesis' in window) setTtsOk(true)
  }, [])

  const startListening = () => {
    if (!recogRef.current || listening) return
    setListening(true)
    let finalTranscript = ''

    recogRef.current.onresult = (e: any) => {
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) {
          finalTranscript += e.results[i][0].transcript + ' '
        }
      }
    }
    recogRef.current.onerror = () => {
      setListening(false)
      if (finalTranscript.trim()) onTranscript(finalTranscript.trim())
    }
    recogRef.current.onend = () => {
      // onend fires when we call .stop() — deliver transcript then
      setListening(false)
      if (finalTranscript.trim()) onTranscript(finalTranscript.trim())
    }

    try { recogRef.current.start() } catch { setListening(false) }
  }

  const stopListening = () => {
    if (recogRef.current && listening) recogRef.current.stop()
  }

  const speak = (text: string, msgId: string, onDone: () => void) => {
    if (!ttsOk) return
    window.speechSynthesis.cancel()
    const plain = text
      .replace(/\*\*(.*?)\*\*/g, '$1')
      .replace(/\*(.*?)\*/g, '$1')
      .replace(/#{1,6} /g, '')
      .replace(/`([^`]+)`/g, '$1')
      .replace(/Confidence:\s*(High|Medium|Low)/gi, '')
      .trim()
    const utt = new SpeechSynthesisUtterance(plain)
    utt.lang = 'en-IN'; utt.rate = 0.93; utt.pitch = 1.0
    const voices = window.speechSynthesis.getVoices()
    const pick = voices.find(v => v.lang.startsWith('en') && v.name.includes('Google'))
      || voices.find(v => v.lang.startsWith('en'))
    if (pick) utt.voice = pick
    utt.onstart = () => setSpeaking(true)
    utt.onend = () => { setSpeaking(false); onDone() }
    utt.onerror = () => { setSpeaking(false); onDone() }
    window.speechSynthesis.speak(utt)
  }

  const stopSpeaking = () => { window.speechSynthesis.cancel(); setSpeaking(false) }

  return { listening, speaking, supported, ttsOk, startListening, stopListening, speak, stopSpeaking }
}

// ── Component ───────────────────────────────────────────────────────────────
export default function ChatPage({ auth }: Props) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [convId, setConvId] = useState<string>('')
  const [convs, setConvs] = useState<ConvSummary[]>([])
  const [expandedCitations, setExpandedCitations] = useState<Set<string>>(new Set())
  const [speakingId, setSpeakingId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const voice = useVoice((transcript) => {
    // Voice done: put text in input bar, do NOT send
    setInput(transcript)
    setTimeout(() => inputRef.current?.focus(), 100)
  })

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  useEffect(() => {
    loadConvs()
  }, [])

  const loadConvs = async () => {
    try {
      const r = await chatApi.listConversations()
      setConvs(r.data)
    } catch {}
  }

  const startNewConv = async () => {
    try {
      const r = await chatApi.newConversation()
      setConvId(r.data.conversation_id)
      setMessages([])
    } catch {
      setConvId(`local_${Date.now()}`)
      setMessages([])
    }
  }

  const loadConv = async (id: string) => {
    setConvId(id)
    try {
      const r = await chatApi.history(id)
      setMessages(r.data.map((m: any) => ({
        id: m.id, role: m.role, content: m.content,
        citations: m.citations, confidence: m.confidence,
        from_cache: m.cache_hit,
        cache_type: m.content?.includes("outside this institutional scope") ? 'guardrail' : (m.cache_hit ? 'direct' : null),
        latency_ms: m.latency_ms,
        timestamp: new Date(m.created_at || Date.now()),
      })))
    } catch { setMessages([]) }
  }

  const deleteConv = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation()
    setDeletingId(id)
    try {
      await chatApi.deleteConversation(id)
      setConvs(prev => prev.filter(c => c.id !== id))
      if (id === convId) startNewConv()
    } catch {}
    setDeletingId(null)
  }

  const sendMessage = useCallback(async (text?: string) => {
    const query = (text ?? input).trim()
    if (!query || loading) return

    setMessages(prev => [...prev, {
      id: `u_${Date.now()}`, role: 'user', content: query, timestamp: new Date()
    }])
    setInput('')
    setLoading(true)

    try {
      const res = await chatApi.query(query, convId)
      const d = res.data
      if (d.conversation_id && d.conversation_id !== convId) setConvId(d.conversation_id)
      setMessages(prev => [...prev, {
        id: d.message_id, role: 'assistant', content: d.answer,
        citations: d.citations, confidence: d.confidence,
        from_cache: d.from_cache, cache_type: d.cache_type, latency_ms: d.latency_ms,
        error: d.error, timestamp: new Date(),
      }])
      loadConvs()
    } catch (err: any) {
      setMessages(prev => [...prev, {
        id: `err_${Date.now()}`, role: 'assistant',
        content: err?.response?.data?.detail || '⚠️ Backend not reachable. Is it running on port 8000?',
        timestamp: new Date(), error: true,
      }])
    }
    setLoading(false)
    inputRef.current?.focus()
  }, [input, loading, convId])

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() }
  }

  const handleSpeak = (msg: Message) => {
    if (speakingId === msg.id) { voice.stopSpeaking(); setSpeakingId(null); return }
    setSpeakingId(msg.id)
    voice.speak(msg.content, msg.id, () => setSpeakingId(null))
  }

  const confLabel = (c?: number) => {
    if (c == null) return null
    if (c >= 0.7) return { label: 'High confidence', cls: 'text-emerald-600' }
    if (c >= 0.45) return { label: 'Medium confidence', cls: 'text-amber-600' }
    return { label: 'Low confidence', cls: 'text-red-500' }
  }

  const today = new Date().toDateString()
  const yesterday = new Date(Date.now() - 86400000).toDateString()
  const grouped: Record<string, ConvSummary[]> = {}
  convs.forEach(c => {
    const k = new Date(c.created_at).toDateString()
    const label = k === today ? 'Today' : k === yesterday ? 'Yesterday' : 'Earlier'
    ;(grouped[label] = grouped[label] || []).push(c)
  })

  return (
    <div className="h-screen flex bg-neutral-50 overflow-hidden">
      {/* Sidebar */}
      <aside className="w-64 bg-white border-r border-neutral-200 flex flex-col shrink-0">
        <div className="flex items-center gap-2.5 px-4 py-4 border-b border-neutral-100">
          <div className="w-8 h-8 rounded-xl bg-brand-500 flex items-center justify-center">
            <Brain size={16} className="text-white" />
          </div>
          <span className="font-semibold text-sm">CortexIQ</span>
        </div>

        <div className="px-3 py-3">
          <button onClick={startNewConv} className="btn-primary w-full justify-center text-xs py-2">
            <Plus size={13} /> New chat
          </button>
        </div>

        {/* History */}
        <div className="flex-1 overflow-y-auto px-2 pb-2">
          {convs.length === 0 ? (
            <p className="text-xs text-neutral-400 px-3 py-2 text-center">No chats yet</p>
          ) : (
            ['Today', 'Yesterday', 'Earlier'].map(group => {
              const items = grouped[group]
              if (!items?.length) return null
              return (
                <div key={group} className="mb-3">
                  <p className="text-xs font-medium text-neutral-400 px-3 py-1">{group}</p>
                  {items.map(c => (
                    <div
                      key={c.id}
                      onClick={() => loadConv(c.id)}
                      className={clsx(
                        'group flex items-center gap-1 w-full px-3 py-2 rounded-xl cursor-pointer transition-colors',
                        c.id === convId ? 'bg-brand-50 text-brand-700' : 'hover:bg-neutral-100 text-neutral-600'
                      )}
                    >
                      <span className="flex-1 text-xs truncate">{c.title}</span>
                      <button
                        onClick={(e) => deleteConv(c.id, e)}
                        className="opacity-0 group-hover:opacity-100 p-1 rounded text-neutral-400 hover:text-red-500 transition-all"
                      >
                        {deletingId === c.id ? <Clock size={11} /> : <Trash2 size={11} />}
                      </button>
                    </div>
                  ))}
                </div>
              )
            })
          )}
        </div>

        {/* Footer */}
        <div className="border-t border-neutral-100 px-3 py-3 space-y-1">
          <button onClick={auth.logout} className="sidebar-link w-full text-xs">
            <LogOut size={14} /> Sign out
          </button>
          <div className="px-1 pt-2">
            <p className="text-xs text-neutral-400">Signed in as</p>
            <p className="text-xs font-semibold text-neutral-700">{auth.username}</p>
            <span className="text-xs px-2 py-0.5 rounded-full bg-brand-50 text-brand-600 font-medium capitalize">
              {auth.role}
            </span>
          </div>
        </div>
      </aside>

      {/* Chat area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-13 bg-white border-b border-neutral-200 flex items-center px-5 gap-3 shrink-0 py-3">
          <BookOpen size={15} className="text-neutral-400" />
          <span className="text-sm font-medium text-neutral-700">Institutional Knowledge Assistant</span>
          {voice.listening && (
            <span className="flex items-center gap-1.5 text-xs text-red-600 px-2 py-0.5 rounded-full bg-red-50 border border-red-200">
              <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-pulse" /> Listening…
            </span>
          )}
          <div className="ml-auto text-xs text-neutral-400 flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" /> Connected
          </div>
        </header>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center px-8 text-center max-w-xl mx-auto">
              <div className="w-14 h-14 rounded-2xl bg-brand-50 border border-brand-200 flex items-center justify-center mb-4">
                <Brain size={26} className="text-brand-500" />
              </div>
              <h2 className="text-xl font-semibold mb-1">Ask CortexIQ anything</h2>
              <p className="text-sm text-neutral-500 mb-6 max-w-xs">
                Citation-backed answers about MIT-WPU's academic policies, exams, and procedures.
              </p>
              <div className="grid grid-cols-2 gap-2 w-full">
                {SUGGESTIONS.map(s => (
                  <button key={s} onClick={() => sendMessage(s)}
                    className="text-left p-3 rounded-xl border border-neutral-200 bg-white hover:border-brand-300 hover:bg-brand-50 text-xs text-neutral-600 hover:text-brand-700 transition-colors">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="max-w-3xl mx-auto px-5 py-5 space-y-5">
              {messages.map(msg => (
                <div key={msg.id} className={clsx('flex gap-3', msg.role === 'user' && 'justify-end')}>
                  {msg.role === 'assistant' && (
                    <div className={clsx(
                      'w-8 h-8 rounded-xl flex items-center justify-center shrink-0 mt-0.5',
                      msg.error ? 'bg-red-100' : 'bg-brand-500'
                    )}>
                      <Brain size={14} className={msg.error ? 'text-red-500' : 'text-white'} />
                    </div>
                  )}
                  <div className={clsx('max-w-[83%]', msg.role === 'user' && 'flex flex-col items-end')}>
                    {msg.role === 'user' ? (
                      <div className="bg-brand-500 text-white px-4 py-2.5 rounded-2xl rounded-tr-sm text-sm leading-relaxed">
                        {msg.content}
                      </div>
                    ) : (
                      <div className={clsx('card p-4', msg.error && 'border-red-200 bg-red-50')}>
                        {/* Status row */}
                        {!msg.error && msg.from_cache !== undefined && (
                          <div className="flex items-center gap-2 mb-3 pb-2.5 border-b border-neutral-100 flex-wrap">
                            {msg.cache_type === 'guardrail' ? (
                              <span className="badge-guardrail" title="Blocked by institutional scope guardrails">
                                <ShieldAlert size={10} /> Guardrail
                              </span>
                            ) : msg.from_cache ? (
                              <span className="badge-hit">
                                <Zap size={10} /> Cache hit
                              </span>
                            ) : (
                              <span className="badge-miss">
                                <CheckCircle2 size={10} /> RAG · Groq
                              </span>
                            )}
                            {msg.latency_ms != null && (
                              <span className="flex items-center gap-1 text-xs text-neutral-400">
                                <Clock size={10} /> {msg.latency_ms}ms
                              </span>
                            )}
                            {msg.cache_type !== 'guardrail' && (() => {
                              const cl = confLabel(msg.confidence)
                              return cl ? <span className={clsx('text-xs font-medium ml-auto', cl.cls)}>{cl.label}</span> : null
                            })()}
                          </div>
                        )}

                        <div className={clsx('prose-chat text-sm', msg.error ? 'text-red-700' : 'text-neutral-800')}>
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                        </div>

                        {/* Bottom row */}
                        <div className="mt-3 pt-2.5 border-t border-neutral-100 flex items-center gap-3 flex-wrap">
                          {msg.citations && msg.citations.length > 0 && (
                            <button
                              onClick={() => setExpandedCitations(prev => {
                                const next = new Set(prev)
                                next.has(msg.id) ? next.delete(msg.id) : next.add(msg.id)
                                return next
                              })}
                              className="flex items-center gap-1.5 text-xs font-medium text-brand-600 hover:text-brand-700"
                            >
                              <BookOpen size={11} />
                              {msg.citations.length} source{msg.citations.length > 1 ? 's' : ''}
                              {expandedCitations.has(msg.id) ? <ChevronUp size={11} /> : <ChevronDown size={11} />}
                            </button>
                          )}

                          {voice.ttsOk && !msg.error && (
                            <button
                              onClick={() => handleSpeak(msg)}
                              className={clsx(
                                'ml-auto flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-lg transition-colors',
                                speakingId === msg.id
                                  ? 'bg-brand-100 text-brand-700 border border-brand-200'
                                  : 'text-neutral-500 hover:text-brand-600 hover:bg-brand-50'
                              )}
                            >
                              {speakingId === msg.id ? <><VolumeX size={11} /> Stop</> : <><Volume2 size={11} /> Listen</>}
                            </button>
                          )}
                        </div>

                        {/* Citations expanded */}
                        {msg.citations && expandedCitations.has(msg.id) && (
                          <div className="mt-2 space-y-2">
                            {msg.citations.map((c, i) => (
                              <div key={i} className="bg-neutral-50 border border-neutral-200 rounded-xl p-3">
                                <div className="flex items-center justify-between mb-1">
                                  <span className="text-xs font-medium text-neutral-700 truncate">{c.source}</span>
                                  <span className="text-xs text-neutral-400 ml-2">{Math.round(c.relevance_score * 100)}% match</span>
                                </div>
                                <p className="text-xs text-neutral-500 leading-relaxed">{c.text_preview}</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                    <span className="text-xs text-neutral-400 mt-1 px-1">
                      {msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </span>
                  </div>
                </div>
              ))}

              {loading && (
                <div className="flex gap-3">
                  <div className="w-8 h-8 rounded-xl bg-brand-500 flex items-center justify-center shrink-0">
                    <Brain size={14} className="text-white" />
                  </div>
                  <div className="card px-4 py-3 flex items-center gap-2">
                    {[0, 120, 240].map(d => (
                      <span key={d} className="w-2 h-2 rounded-full bg-brand-400 animate-bounce" style={{ animationDelay: `${d}ms` }} />
                    ))}
                    <span className="text-xs text-neutral-400 ml-1">Calling Groq…</span>
                  </div>
                </div>
              )}
              <div ref={endRef} />
            </div>
          )}
        </div>

        {/* Input bar */}
        <div className="bg-white border-t border-neutral-200 px-5 py-3 shrink-0">
          <div className="max-w-3xl mx-auto">
            <div className="flex gap-2 items-end">
              <textarea
                ref={inputRef}
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={handleKey}
                placeholder={voice.listening ? 'Listening — click mic to stop…' : 'Ask about policies, exams, attendance…'}
                rows={1}
                className={clsx(
                  'input flex-1 resize-none overflow-hidden min-h-[44px] max-h-28 py-3',
                  voice.listening && 'border-red-300 bg-red-50'
                )}
                style={{ height: 'auto' }}
                onInput={e => {
                  const t = e.target as HTMLTextAreaElement
                  t.style.height = 'auto'
                  t.style.height = Math.min(t.scrollHeight, 112) + 'px'
                }}
              />

              {/* Mic button — toggle start/stop. Does NOT auto-send. */}
              {voice.supported && (
                <button
                  onClick={voice.listening ? voice.stopListening : voice.startListening}
                  disabled={loading}
                  title={voice.listening ? 'Click to stop recording' : 'Voice input'}
                  className={clsx(
                    'h-11 w-11 rounded-xl flex items-center justify-center transition-colors shrink-0',
                    voice.listening
                      ? 'bg-red-500 text-white hover:bg-red-600'
                      : 'bg-neutral-100 text-neutral-600 hover:bg-neutral-200'
                  )}
                >
                  {voice.listening ? <MicOff size={16} /> : <Mic size={16} />}
                </button>
              )}

              <button
                onClick={() => sendMessage()}
                disabled={!input.trim() || loading}
                className="btn-primary h-11 w-11 justify-center p-0 rounded-xl shrink-0"
              >
                <Send size={15} />
              </button>
            </div>
            <p className="text-xs text-neutral-400 mt-1.5 text-center">
              <kbd className="font-mono bg-neutral-100 px-1 rounded">Enter</kbd> to send
              {voice.supported && ' · mic to speak, click again to stop, then edit and press Enter'}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}