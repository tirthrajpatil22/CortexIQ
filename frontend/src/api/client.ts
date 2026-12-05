import axios from 'axios'

const BASE_URL = 'http://localhost:8000'

export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 60000,
})

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('cortexiq_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

export const authApi = {
  login: (username: string, password: string) =>
    apiClient.post('/api/auth/login', { username, password }),
  register: (username: string, password: string, role = 'student') =>
    apiClient.post('/api/auth/register', { username, password, role }),
}

export const chatApi = {
  query: (query: string, conversationId?: string) =>
    apiClient.post('/api/chat/query', { query, conversation_id: conversationId }),
  history: (conversationId: string) =>
    apiClient.get(`/api/chat/history/${conversationId}`),
  listConversations: () =>
    apiClient.get('/api/chat/conversations'),
  newConversation: () =>
    apiClient.post('/api/chat/conversations/new'),
  deleteConversation: (id: string) =>
    apiClient.delete(`/api/chat/conversations/${id}`),
}

export const analyticsApi = {
  summary: () => apiClient.get('/api/analytics/summary'),
  timeseries: (hours = 24) => apiClient.get(`/api/analytics/timeseries?hours=${hours}`),
  latencyDistribution: () => apiClient.get('/api/analytics/latency-distribution'),
  recentQueries: (limit = 20) => apiClient.get(`/api/analytics/recent-queries?limit=${limit}`),
}

export const adminApi = {
  documents: () => apiClient.get('/api/admin/documents'),
  deleteDocument: (id: string) => apiClient.delete(`/api/admin/documents/${id}`),
  cacheEntries: () => apiClient.get('/api/admin/cache/entries'),
  deleteCacheEntry: (id: string) => apiClient.delete(`/api/admin/cache/entries/${id}`),
  clearCache: () => apiClient.delete('/api/admin/cache/clear'),
  resetStatistics: () => apiClient.delete('/api/admin/statistics/reset'),
  systemStats: () => apiClient.get('/api/admin/system/stats'),
  users: () => apiClient.get('/api/admin/users'),
  toggleUser: (id: string) => apiClient.patch(`/api/admin/users/${id}/toggle`),
  conversations: () => apiClient.get('/api/admin/conversations'),
  deleteConversation: (id: string) => apiClient.delete(`/api/admin/conversations/${id}`),
  clearUserHistory: (userId: string) => apiClient.delete(`/api/admin/conversations/user/${userId}`),
}

export const ingestApi = {
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return apiClient.post('/api/ingest/upload', form)
  },
  status: (docId: string) => apiClient.get(`/api/ingest/status/${docId}`),
}