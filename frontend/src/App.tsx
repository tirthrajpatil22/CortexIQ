import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './hooks/useAuth'
import LoginPage from './pages/LoginPage'
import ChatPage from './pages/ChatPage'
import AdminPage from './pages/AdminPage'

export default function App() {
  const auth = useAuth()

  if (!auth.isAuthenticated) {
    return <LoginPage onAuth={() => window.location.reload()} />
  }

  // Admin access: Admin Dashboard ONLY — admin cannot access the chat interface
  if (auth.role === 'admin') {
    return (
      <Routes>
        <Route path="/admin/*" element={<AdminPage auth={auth} />} />
        <Route path="*" element={<Navigate to="/admin/analytics" replace />} />
      </Routes>
    )
  }

  // Students and faculty go ONLY to chat — no access to admin
  return (
    <Routes>
      <Route path="/chat" element={<ChatPage auth={auth} />} />
      <Route path="*" element={<Navigate to="/chat" replace />} />
    </Routes>
  )
}