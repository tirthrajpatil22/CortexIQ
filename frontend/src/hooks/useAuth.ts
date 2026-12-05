import { useState } from 'react'
import { authApi } from '../api/client'

interface AuthState {
  isAuthenticated: boolean
  username: string
  role: string
  token: string | null
}

function getStoredAuth(): AuthState {
  const token = localStorage.getItem('cortexiq_token')
  const storedUser = localStorage.getItem('cortexiq_user')

  if (!token) {
    return {
      isAuthenticated: false,
      username: '',
      role: '',
      token: null,
    }
  }

  let user: any = {}

  // Try stored user first
  try {
    user = storedUser ? JSON.parse(storedUser) : {}
  } catch {
    user = {}
  }

  // If user data isn't stored, read the JWT payload
  if (!user.username || !user.role) {
    try {
      const payload = JSON.parse(
        atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))
      )

      user = {
        username: payload.username || payload.name || payload.sub || '',
        role: payload.role || '',
      }
    } catch {
      user = {}
    }
  }

  return {
    isAuthenticated: true,
    username: user.username || '',
    role: user.role || '',
    token,
  }
}

export function useAuth() {
  const [auth] = useState<AuthState>(() => getStoredAuth())

  const login = async (username: string, password: string) => {
    const res = await authApi.login(username, password)
    localStorage.setItem('cortexiq_token', res.data.access_token)
    localStorage.setItem('cortexiq_user', JSON.stringify(res.data.user))
  }

  const register = async (username: string, password: string, role: string) => {
    const res = await authApi.register(username, password, role)
    localStorage.setItem('cortexiq_token', res.data.access_token)
    localStorage.setItem('cortexiq_user', JSON.stringify(res.data.user))
  }

  const logout = () => {
    localStorage.removeItem('cortexiq_token')
    localStorage.removeItem('cortexiq_user')
    window.location.reload()
  }

  return {
    ...auth,
    login,
    register,
    logout,
  }
}