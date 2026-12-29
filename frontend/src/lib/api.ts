
import axios from 'axios'

const TOKEN_KEY = 'edureach_access_token'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '/'),
  timeout: 20000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  return config
})

api.interceptors.response.use(response => response, error => {
  if (axios.isAxiosError(error) && error.response?.status === 401 &&
      error.config?.url !== '/api/v1/auth/login') {
    const token = getStoredToken()
    if (token && error.config?.headers.Authorization === 'Bearer ' + token) {
      clearToken()
      window.dispatchEvent(new Event('edureach:expired'))
    }
  }
  return Promise.reject(error)
})

export interface AuthUser {
  id: string
  email: string
  full_name: string
  role: 'admin' | 'user'
  is_active: boolean
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function storeToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export async function loginRequest(email: string, password: string) {
  const response = await api.post<TokenResponse>(
    '/api/v1/auth/login',
    {
      email,
      password,
    },
  )

  storeToken(response.data.access_token)
  return response.data
}

export async function getCurrentUser() {
  const response = await api.get<AuthUser>('/api/v1/auth/me')
  return response.data
}

export function getApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail

    if (typeof detail === 'string') return detail

    if (Array.isArray(detail)) {
      return detail.map((item) => item.msg || 'Invalid input').join(', ')
    }

    if (error.response?.status === 401) {
      return 'Your session has expired. Please sign in again.'
    }

    if (!error.response) {
      if (error.code === 'ERR_CANCELED') return 'Request cancelled.'
      const read = error.config?.method === 'get'
      const reason = error.code === 'ECONNABORTED' ? 'Request timed out.' : 'Connection interrupted.'
      return reason + (read ? ' Refresh to load the latest data.' : ' Check the current status before submitting again.')
    }

    return error.message || 'The request could not be completed.'
  }

  return error instanceof Error ? error.message : 'An unexpected error occurred.'
}
