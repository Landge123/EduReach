
import {
  createContext,
  lazy,
  Suspense,
  useContext,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react'
import {
  BrowserRouter,
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useNavigate,
} from 'react-router-dom'
import {
  Activity,
  AlertCircle,
  ArrowUpRight,
  BarChart3,
  Bell,
  CheckCircle2,
  ChevronDown,
  Clock3,
  LayoutDashboard,
  LogOut,
  Megaphone,
  MessageCircle,
  Plug,
  RefreshCw,
  Settings,
  ShieldCheck,
  Users,
  XCircle,
  type LucideIcon,
} from 'lucide-react'

import {
  api,
  clearToken,
  getApiError,
  getCurrentUser,
  getStoredToken,
  loginRequest,
  type AuthUser,
} from './lib/api'

import './App.css'
import ContactsPage from './pages/ContactsPage'
import CampaignsPage from './pages/CampaignsPage'
import IntegrationsPage from './pages/IntegrationsPage'
import SettingsPage from './pages/SettingsPage'

const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage'))

interface AuthContextValue {
  expired: boolean
  user: AuthUser | null
  loading: boolean
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => void
  updateUser: (account: AuthUser) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function useAuth() {
  const context = useContext(AuthContext)

  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider')
  }

  return context
}

function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [expired, setExpired] = useState(false)
  useEffect(() => {
    function expire() {
      setExpired(true)
      setUser(null)
    }
    window.addEventListener('edureach:expired', expire)
    return () => window.removeEventListener('edureach:expired', expire)
  }, [])
  const [loading, setLoading] = useState(() => Boolean(getStoredToken()))

  useEffect(() => {
    if (!getStoredToken()) return

    let active = true
    getCurrentUser()
      .then(account => { if (active && getStoredToken()) setUser(account) })
      .catch(() => { if (active) setUser(null) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

async function signIn(email: string, password: string) {
  try {
    await loginRequest(email, password)
    const currentUser = await getCurrentUser()
    setExpired(false)
    setUser(currentUser)
  } catch (error) {
    clearToken()
    setUser(null)
    throw error
  }
}

  function signOut() {
    clearToken()
    setUser(null)
  }

  function updateUser(account: AuthUser) {
    setUser((current) => current?.id === account.id ? account : current)
  }

  return (
    <AuthContext.Provider value={{ user, expired, loading, signIn, signOut, updateUser }}>
      {children}
    </AuthContext.Provider>
  )
}

function LoadingScreen() {
  return (
    <div className="loading-screen">
      <div className="loading-brand">EduReach<span>.</span></div>
      <div className="spinner" />
      <p>Connecting to your workspace...</p>
    </div>
  )
}

function LoginPage() {
  const { signIn, user, expired } = useAuth()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (user) return <Navigate to="/" replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSubmitting(true)

    try {
      await signIn(email.trim(), password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-panel">
        <div className="login-brand">
          EduReach<span>.</span>
        </div>

        <div className="login-heading">
          <span className="eyebrow">YOUR MARKETING WORKSPACE</span>
          <h1>Welcome back.</h1>
          <p>Sign in to manage your contacts and campaigns.</p>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          {expired && !error && <p role="alert">Your session expired. Sign in again to continue.</p>}
          <label htmlFor="email">Email address</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            placeholder="you@company.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />

          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            placeholder="Enter your password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />

          {error && (
            <div className="error-message">
              <AlertCircle size={17} />
              <span>{error}</span>
            </div>
          )}

          <button className="primary-button login-button" disabled={submitting}>
            {submitting ? 'Signing in...' : 'Sign in'}
          </button>
        </form>

        <div className="login-footer">
          <ShieldCheck size={16} />
          Secure access to your EduReach workspace
        </div>
      </section>

      <aside className="login-aside">
        <div className="login-aside-content">
          <span className="eyebrow">ONE WORKSPACE. EVERY CAMPAIGN.</span>
          <h2>Reach the right people, at the right time.</h2>
          <p>
            Manage your audience, coordinate campaigns and understand delivery
            performance from one central workspace.
          </p>
          <div className="login-aside-line" />
          <span className="login-aside-caption">EDUREACH &middot; MARKETING PLATFORM</span>
        </div>
      </aside>
    </main>
  )
}

interface NavItem {
  label: string
  path: string
  icon: LucideIcon
}

const navItems: NavItem[] = [
  { label: 'Overview', path: '/', icon: LayoutDashboard },
  { label: 'Contacts', path: '/contacts', icon: Users },
  { label: 'Campaigns', path: '/campaigns', icon: Megaphone },
  { label: 'Integrations', path: '/integrations', icon: Plug },
  { label: 'Analytics', path: '/analytics', icon: BarChart3 },
  { label: 'Settings', path: '/settings', icon: Settings },
]

function ConnectionIndicator() {
  const [state, setState] = useState('Checking connection')
  useEffect(() => {
    const controller = new AbortController()
    async function check() {
      if (document.hidden) return
      try {
        await api.get('/health/ready', { signal: controller.signal, timeout: 8000 })
        if (!controller.signal.aborted) setState('Backend connected')
      } catch {
        if (!controller.signal.aborted) setState('Connection unavailable')
      }
    }
    void check()
    const timer = window.setInterval(check, 60000)
    window.addEventListener('online', check)
    document.addEventListener('visibilitychange', check)
    return () => {
      controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('online', check)
      document.removeEventListener('visibilitychange', check)
    }
  }, [])
  return <div className="connection-indicator" role="status">
    <span className="connection-dot" style={state === 'Backend connected' ? undefined : { background: '#b45309', boxShadow: 'none' }} />
    {state}
  </div>
}

function AppLayout() {
  const { user, signOut } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span>EduReach<span className="brand-dot">.</span></span>
          <small>MARKETING WORKSPACE</small>
        </div>

        <div className="workspace-label">WORKSPACE</div>

        <nav className="sidebar-nav">
          {navItems.map(({ label, path, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              end={path === '/'}
              className={({ isActive }) =>
                `nav-link ${isActive ? 'active' : ''}`
              }
            >
              <Icon size={19} strokeWidth={1.8} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-help">
            <div className="help-icon"><MessageCircle size={18} /></div>
            <div>
              <strong>Need assistance?</strong>
              <span>EduReach workspace</span>
            </div>
          </div>

          <div className="sidebar-version">EDUREACH &middot; WORKSPACE</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="mobile-brand">EduReach<span>.</span></div>

          <div className="topbar-right">
            <ConnectionIndicator />

            <button className="icon-button" title="Notifications" type="button">
              <Bell size={19} />
            </button>

            <div className="profile-wrapper">
              <button
                className="profile-button"
                type="button"
                onClick={() => setMenuOpen(!menuOpen)}
              >
                <div className="avatar">
                  {(user?.full_name || user?.email || 'U').charAt(0).toUpperCase()}
                </div>
                <div className="profile-details">
                  <strong>{user?.full_name || user?.email}</strong>
                  <span>{user?.role || 'user'}</span>
                </div>
                <ChevronDown size={16} />
              </button>

              {menuOpen && (
                <div className="profile-menu">
                  <div className="profile-menu-email">{user?.email}</div>
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false)
                      signOut()
                    }}
                  >
                    <LogOut size={16} />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function asObject(value: unknown): Record<string, unknown> {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    return value as Record<string, unknown>
  }

  return {}
}

function extractRows(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value.map(asObject)

  const object = asObject(value)

  for (const key of ['items', 'results', 'data', 'records']) {
    if (Array.isArray(object[key])) {
      return (object[key] as unknown[]).map(asObject)
    }
  }

  return []
}

function numericValue(value: unknown): number {
  const number = Number(value)
  return Number.isFinite(number) ? number : 0
}

function formatNumber(value: number) {
  return new Intl.NumberFormat('en-IN').format(value)
}

function getStatus(row: Record<string, unknown>) {
  return String(row.status || '').toLowerCase()
}

interface DashboardState {
  campaigns: Record<string, unknown>[]
  deliveries: Record<string, unknown>[]
  campaignTotal: number
  deliveryTotal: number
  monitoring: Record<string, unknown> | null
  loading: boolean
  error: string
}

function DashboardPage() {
  const { user } = useAuth()

  const [data, setData] = useState<DashboardState>({
    campaigns: [],
    deliveries: [],
    campaignTotal: 0,
    deliveryTotal: 0,
    monitoring: null,
    loading: true,
    error: '',
  })

  function refreshDashboard() {
    setData((previous) => ({ ...previous, loading: true, error: '' }))
    void loadDashboard()
  }

  async function loadDashboard() {
    const [campaignResult, deliveryResult, apiHealthResult, readinessResult] =
      await Promise.allSettled([
        api.get('/api/v1/campaigns/'),
        api.get('/api/v1/deliveries/?limit=100'),
        api.get('/health'),
        api.get('/health/ready'),
      ])

    const campaignsRaw =
      campaignResult.status === 'fulfilled' ? campaignResult.value.data : null

    const deliveriesRaw =
      deliveryResult.status === 'fulfilled' ? deliveryResult.value.data : null

    const apiHealth =
      apiHealthResult.status === 'fulfilled'
        ? asObject(apiHealthResult.value.data)
        : {}

    const readiness =
      readinessResult.status === 'fulfilled'
        ? asObject(readinessResult.value.data)
        : {}

    const readinessChecks = asObject(readiness.checks)

    const monitoringRaw = {
      api: apiHealth.status === 'alive' ? 'healthy' : 'unhealthy',
      database: readinessChecks.database === 'healthy'
        ? 'healthy'
        : readinessChecks.database === 'unhealthy'
          ? 'unhealthy'
          : 'unverified',
      redis: readinessChecks.redis === 'healthy'
        ? 'healthy'
        : readinessChecks.redis === 'unhealthy'
          ? 'unhealthy'
          : 'unverified',
    }

    const campaigns = extractRows(campaignsRaw)
    const deliveries = extractRows(deliveriesRaw)

    const campaignObject = asObject(campaignsRaw)
    const deliveryObject = asObject(deliveriesRaw)

    setData({
      campaigns,
      deliveries,
      campaignTotal: numericValue(
        campaignObject.total ?? campaignObject.count ?? campaigns.length,
      ),
      deliveryTotal: numericValue(
        deliveryObject.total ?? deliveryObject.count ?? deliveries.length,
      ),
      monitoring: monitoringRaw,
      loading: false,
      error:
        campaignResult.status === 'rejected' &&
        deliveryResult.status === 'rejected' &&
        apiHealthResult.status === 'rejected' &&
        readinessResult.status === 'rejected'
          ? 'Dashboard data could not be loaded. Check your API connection.'
          : '',
    })
  }
  useEffect(() => { void loadDashboard() }, [])
  const [pipeline, setPipeline] = useState('checking')
  useEffect(() => {
    const signal = new AbortController()
    async function check() {
      try {
        const response = await api.get('/api/v1/monitoring/pipeline', {signal: signal.signal})
        if (!signal.signal.aborted) setPipeline(response.data.status)
      } catch {
        if (!signal.signal.aborted) setPipeline('unconfirmed')
      }
    }
    void check()
    const timer = window.setInterval(() => void check(), 30000)
    return () => {
      signal.abort()
      window.clearInterval(timer)
    }
  }, [])

  const sentCount = data.deliveries.filter(
    (delivery) => getStatus(delivery) === 'sent',
  ).length

  const failedCount = data.deliveries.filter((delivery) =>
    ['failed', 'unknown'].includes(getStatus(delivery)),
  ).length

  const activeCampaigns = data.campaigns.filter((campaign) =>
    ['running', 'scheduled'].includes(getStatus(campaign)),
  ).length

  const recentCampaigns = [...data.campaigns].slice(0, 5)

  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">WORKSPACE OVERVIEW</span>
          <h1>Good to see you, {user?.full_name?.split(' ')[0] || 'there'}.</h1>
          <p>Here's what's happening across your marketing workspace.</p>
        </div>

        <button
          className="secondary-button"
          type="button"
          onClick={refreshDashboard}
          disabled={data.loading}
        >
          <RefreshCw size={16} className={data.loading ? 'spin' : ''} />
          Refresh data
        </button>
      </div>

      {data.error && (
        <div className="error-banner">
          <AlertCircle size={18} />
          {data.error}
        </div>
      )}

      <div className="metric-grid">
        <MetricCard
          title="Total campaigns"
          value={formatNumber(data.campaignTotal)}
          detail={`${activeCampaigns} currently active or scheduled`}
          icon={Megaphone}
          loading={data.loading}
        />
        <MetricCard
          title="Total deliveries"
          value={formatNumber(data.deliveryTotal)}
          detail="Based on available delivery records"
          icon={MessageCircle}
          loading={data.loading}
        />
        <MetricCard
          title="Provider accepted"
          value={formatNumber(sentCount)}
          detail="In the latest loaded delivery records"
          icon={CheckCircle2}
          loading={data.loading}
        />
        <MetricCard
          title="Failed / unknown"
          value={formatNumber(failedCount)}
          detail="In the latest loaded delivery records"
          icon={AlertCircle}
          loading={data.loading}
        />
      </div>

      <div className="dashboard-grid">
        <section className="panel campaigns-panel">
          <div className="panel-heading">
            <div>
              <h2>Recent campaigns</h2>
              <p>Your latest campaign activity</p>
            </div>
            <NavLink to="/campaigns" className="text-link">
              View campaigns
              <ArrowUpRight size={15} />
            </NavLink>
          </div>

          {data.loading ? (
            <div className="panel-empty">Loading campaigns...</div>
          ) : recentCampaigns.length === 0 ? (
            <div className="panel-empty">
              <Megaphone size={25} />
              <strong>No campaigns yet</strong>
              <span>Your campaigns will appear here.</span>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Campaign</th>
                    <th>Status</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {recentCampaigns.map((campaign, index) => (
                    <tr key={String(campaign.id || index)}>
                      <td>
                        <strong>{String(campaign.name || 'Untitled campaign')}</strong>
                        <span className="table-subtitle">
                          {String(campaign.template_name || 'Marketing campaign')}
                        </span>
                      </td>
                      <td><StatusBadge status={getStatus(campaign)} /></td>
                      <td className="muted-cell">
                        {campaign.created_at
                          ? new Date(String(campaign.created_at)).toLocaleDateString()
                          : 'No date'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="panel system-panel">
          <div className="panel-heading">
            <div>
              <h2>System status</h2>
              <p>Backend service availability</p>
            </div>
            <Activity size={19} className="muted-icon" />
          </div>

<SystemStatus
  name="API service"
  healthy={data.monitoring?.api === 'healthy'}
  detail={
    data.monitoring?.api === 'healthy'
      ? 'API responding normally'
      : 'API health not verified'
  }
/>

<SystemStatus
  name="PostgreSQL"
  healthy={data.monitoring?.database === 'healthy'}
  detail={
    data.monitoring?.database === 'healthy'
      ? 'Database connected'
      : 'Database health not verified'
  }
/>

<SystemStatus
  name="Redis service"
  healthy={data.monitoring?.redis === 'healthy'}
  detail={
    data.monitoring?.redis === 'healthy'
      ? 'Redis connected'
      : 'Redis readiness not verified'
  }
/>

          <SystemStatus name="Scheduler and workers" healthy={pipeline === 'healthy'}
            detail={pipeline === 'healthy' ? 'Heartbeat received within two minutes' :
              pipeline === 'checking' ? 'Checking task processing' : 'Heartbeat missing. Check Beat and worker logs.'} />
        </section>
      </div>

      <section className="panel activity-panel">
        <div className="panel-heading">
          <div>
            <h2>Recent delivery activity</h2>
            <p>Latest delivery records returned by the backend</p>
          </div>
          <span className="record-count">
            {data.deliveries.length} loaded
          </span>
        </div>

        {data.loading ? (
          <div className="panel-empty">Loading delivery records...</div>
        ) : data.deliveries.length === 0 ? (
          <div className="panel-empty">
            <Clock3 size={24} />
            <strong>No delivery activity yet</strong>
            <span>Delivery records will appear after campaigns are dispatched.</span>
          </div>
        ) : (
          <div className="activity-list">
            {data.deliveries.slice(0, 6).map((delivery, index) => (
              <div className="activity-row" key={String(delivery.id || index)}>
                <div className={`activity-icon ${getStatus(delivery)}`}>
                  {getStatus(delivery) === 'sent' ? (
                    <CheckCircle2 size={18} />
                  ) : getStatus(delivery) === 'failed' ? (
                    <XCircle size={18} />
                  ) : (
                    <Clock3 size={18} />
                  )}
                </div>
                <div className="activity-main">
                  <strong>Delivery {String(delivery.id || '').slice(0, 8) || `#${index + 1}`}</strong>
                  <span>{delivery.campaign_id ? `Campaign ${delivery.campaign_id}` : 'Campaign unavailable'}</span>
                </div>
                <StatusBadge status={getStatus(delivery)} />
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  )
}

function MetricCard({
  title,
  value,
  detail,
  icon: Icon,
  loading,
}: {
  title: string
  value: string
  detail: string
  icon: LucideIcon
  loading: boolean
}) {
  return (
    <section className="metric-card">
      <div className="metric-top">
        <span>{title}</span>
        <div className="metric-icon"><Icon size={19} /></div>
      </div>
      <div className="metric-value" aria-busy={loading}>
        {loading ? <span className="metric-placeholder" role="status"><span className="sr-only">Loading value</span></span> : value}
      </div>
      <div className="metric-detail">{detail}</div>
    </section>
  )
}

function StatusBadge({ status }: { status: string }) {
  const normalized = status || 'unknown'

  return (
    <span className={`status-badge status-${normalized}`}>
      <span />
      {normalized.replaceAll('_', ' ') || 'Unknown'}
    </span>
  )
}

function SystemStatus({
  name,
  healthy,
  detail,
}: {
  name: string
  healthy: boolean
  detail: string
}) {
  return (
    <div className="system-status-row">
      <div>
        <strong>{name}</strong>
        <span>{detail}</span>
      </div>
      <span className={`system-indicator ${healthy ? 'online' : 'offline'}`}>
        {healthy ? 'Reachable' : 'Unverified'}
      </span>
    </div>
  )
}

function ProtectedRoutes() {
  const { user, loading, signOut, updateUser } = useAuth()

  if (loading) return <LoadingScreen />

  return (
    <Routes>
      <Route
        path="/login"
        element={user ? <Navigate to="/" replace /> : <LoginPage />}
      />

      <Route element={user ? <AppLayout /> : <Navigate to="/login" replace />}>
        <Route index element={<DashboardPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="campaigns" element={<CampaignsPage />} />
        <Route path="integrations" element={<IntegrationsPage />} />
        <Route path="analytics" element={
          <Suspense fallback={<p role="status">Loading analytics...</p>}>
            <AnalyticsPage />
          </Suspense>
        } />
        <Route path="settings" element={<SettingsPage user={user} onRefresh={updateUser} onSignOut={signOut} />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ProtectedRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App









