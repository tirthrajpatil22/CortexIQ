import { useState } from 'react'
import { useAuth } from '../hooks/useAuth'
import { Brain, ArrowRight, Eye, EyeOff } from 'lucide-react'

interface Props { onAuth: () => void }

export default function LoginPage({ onAuth }: Props) {
  const { login, register } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('student')
  const [showPw, setShowPw] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!username || !password) { setError('Fill in all fields.'); return }
    setLoading(true); setError('')
    try {
      if (mode === 'login') await login(username, password)
      else await register(username, password, role)
      onAuth()
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-neutral-50 flex">
      {/* Left panel — branding */}
      <div className="hidden lg:flex flex-col justify-between w-[44%] bg-neutral-900 p-12 text-white">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-brand-500 flex items-center justify-center">
            <Brain size={20} className="text-white" />
          </div>
          <span className="font-semibold text-lg tracking-tight">CortexIQ</span>
        </div>

        <div>
          <p className="text-3xl font-light leading-relaxed text-neutral-100 mb-8">
            Answers grounded in your institution's actual documents — not hallucinated from nowhere.
          </p>
          <div className="grid grid-cols-2 gap-4">
            {[
              { label: 'Retrieval-Augmented', desc: 'Every answer cites its source' },
              { label: 'Semantic Cache', desc: 'Instant replies on repeat queries' },
              { label: 'Real-time Analytics', desc: 'Hit rate, cost & latency live' },
              { label: 'Admin Control', desc: 'Upload docs, manage users' },
            ].map(f => (
              <div key={f.label} className="bg-white/5 rounded-xl p-4 border border-white/10">
                <p className="text-sm font-medium text-brand-300 mb-1">{f.label}</p>
                <p className="text-xs text-neutral-400">{f.desc}</p>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-neutral-500">MIT World Peace University — Group P37 Capstone</p>
      </div>

      {/* Right panel — form */}
      <div className="flex-1 flex items-center justify-center p-8">
        <div className="w-full max-w-sm">
          <div className="flex items-center gap-2 mb-8 lg:hidden">
            <div className="w-8 h-8 rounded-xl bg-brand-500 flex items-center justify-center">
              <Brain size={16} className="text-white" />
            </div>
            <span className="font-semibold">CortexIQ</span>
          </div>

          <h1 className="text-2xl font-semibold text-neutral-900 mb-1">
            {mode === 'login' ? 'Welcome back' : 'Create account'}
          </h1>
          <p className="text-sm text-neutral-500 mb-8">
            {mode === 'login'
              ? 'Sign in to your CortexIQ account'
              : 'Register as a student or faculty'}
          </p>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-neutral-700 mb-1.5">Username</label>
              <input
                className="input"
                placeholder="your-username"
                value={username}
                onChange={e => setUsername(e.target.value)}
                autoComplete="username"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-neutral-700 mb-1.5">Password</label>
              <div className="relative">
                <input
                  className="input pr-10"
                  type={showPw ? 'text' : 'password'}
                  placeholder="••••••••"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
                <button
                  type="button"
                  onClick={() => setShowPw(!showPw)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-600"
                >
                  {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            {mode === 'register' && (
              <div>
                <label className="block text-xs font-medium text-neutral-700 mb-1.5">Role</label>
                <select
                  className="input"
                  value={role}
                  onChange={e => setRole(e.target.value)}
                >
                  <option value="student">Student</option>
                  <option value="faculty">Faculty</option>
                </select>
              </div>
            )}

            {error && (
              <p className="text-xs text-red-600 bg-red-50 border border-red-200 px-3 py-2 rounded-lg">
                {error}
              </p>
            )}

            <button type="submit" className="btn-primary w-full justify-center py-3" disabled={loading}>
              {loading ? (
                <span className="flex items-center gap-2">
                  <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  {mode === 'login' ? 'Signing in…' : 'Creating account…'}
                </span>
              ) : (
                <span className="flex items-center gap-2">
                  {mode === 'login' ? 'Sign in' : 'Create account'}
                  <ArrowRight size={15} />
                </span>
              )}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-neutral-500">
            {mode === 'login' ? "Don't have an account? " : 'Already registered? '}
            <button
              onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError('') }}
              className="text-brand-600 font-medium hover:underline"
            >
              {mode === 'login' ? 'Register' : 'Sign in'}
            </button>
          </p>

        </div>
      </div>
    </div>
  )
}