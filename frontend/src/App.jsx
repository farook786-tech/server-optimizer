import React, { useState, useEffect, useMemo } from 'react';
import * as api from './services/api';
import PublicSite from './components/PublicSite';
import OnboardingWizard from './components/OnboardingWizard';
import CommandPalette from './components/CommandPalette';
import CyberShield from './components/CyberShield';

const HOSTED_BETA = import.meta.env.VITE_HOSTED_BETA === 'true';
const NAV_ITEMS = [
  { id: 'overview', label: 'Overview' },
  { id: 'cybershield', label: 'CyberShield' },
  { id: 'infrastructure', label: 'Infrastructure' },
  { id: 'observability', label: 'Observability' },
  { id: 'service_health', label: 'Service Health' },
  { id: 'incidents', label: 'Incidents' },
  { id: 'orion', label: 'Orion Intelligence' },
  { id: 'optimization', label: 'Optimization' },
  { id: 'automations', label: 'Automations' },
  { id: 'reports', label: 'Reports' },
  { id: 'integrations', label: 'Integrations' },
  { id: 'settings', label: 'Settings' },
];

function Sparkline({ points = [], color = '#3b82f6', label = 'Metric' }) {
  if (!points || points.length < 2) {
    return (
      <div style={{ height: '58px', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.78rem', color: 'var(--text-muted)', background: 'var(--bg-elevated)', borderRadius: '6px' }}>
        Collecting live {label} samples...
      </div>
    );
  }
  const w = 320, h = 58, pad = 4;
  const vals = points.map(p => Number(p.value ?? p));
  const min = Math.min(...vals, 0), max = Math.max(...vals, 100), span = Math.max(max - min, 1);
  const coords = vals.map((v, i) => `${(pad + (i / (vals.length - 1)) * (w - pad * 2)).toFixed(1)},${(h - pad - ((v - min) / span) * (h - pad * 2)).toFixed(1)}`);
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: '58px', display: 'block', background: 'var(--bg-elevated)', borderRadius: '6px' }}>
      <polyline fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" points={coords.join(' ')} />
    </svg>
  );
}

export default function App() {
  const [viewMode, setViewMode] = useState(HOSTED_BETA ? 'public' : 'workspace');
  const [section, setSection] = useState('overview');
  const [theme, setTheme] = useState('dark');
  const [envFilter, setEnvFilter] = useState('all');
  const [selectedServerId, setSelectedServerId] = useState('all');
  const [timeRange, setTimeRange] = useState('30d');
  const [globalSearch, setGlobalSearch] = useState('');
  const [cmdOpen, setCmdOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [streamStatus, setStreamStatus] = useState('CONNECTING');
  const [lastUpdated, setLastUpdated] = useState(new Date());
  const [notifications, setNotifications] = useState([]);
  const [showNotifs, setShowNotifs] = useState(false);

  const [health, setHealth] = useState(null);
  const [servers, setServers] = useState([]);
  const [telemetry, setTelemetry] = useState(null);
  const [intelligence, setIntelligence] = useState(null);
  const [predictive, setPredictive] = useState(null);
  const [discovery, setDiscovery] = useState(null);
  const [probeUrl, setProbeUrl] = useState('http://localhost:8000/api/health');
  const [probeResult, setProbeResult] = useState(null);
  const [logs, setLogs] = useState([]);
  const [traces, setTraces] = useState([]);
  const [deployments, setDeployments] = useState([]);
  const [topology, setTopology] = useState(null);
  const [blastResult, setBlastResult] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [maintenanceWindows, setMaintenanceWindows] = useState([]);
  const [mwForm, setMwForm] = useState({ name: '', target_hostname: '', reason: '' });
  const [replay, setReplay] = useState(null);
  const [replayStep, setReplayStep] = useState(1);
  const [postmortem, setPostmortem] = useState(null);
  const [recommendations, setRecommendations] = useState([]);
  const [killSwitch, setKillSwitch] = useState(false);
  const [simDelta, setSimDelta] = useState(50);
  const [simResult, setSimResult] = useState(null);
  const [orionQuery, setOrionQuery] = useState('Which servers require immediate attention and when could disk fill?');
  const [orionResponse, setOrionResponse] = useState(null);
  const [orionStatus, setOrionStatus] = useState(null);
  const [orionLoading, setOrionLoading] = useState(false);
  const [businessImpact, setBusinessImpact] = useState(null);
  const [sysMetrics, setSysMetrics] = useState(null);
  const [integrations, setIntegrations] = useState([]);
  const [newInteg, setNewInteg] = useState({ name: '', provider: 'slack', endpoint_url: '' });
  const [newServer, setNewServer] = useState({ hostname: '', ip_address: '', os: 'Linux Ubuntu 24.04', environment: 'production' });
  const [authUser, setAuthUser] = useState(null);
  const [publicPage, setPublicPage] = useState('home');
  const [apiKeys, setApiKeys] = useState([]);
  const [newKeyResult, setNewKeyResult] = useState(null);
  const [authForm, setAuthForm] = useState({ email: '', password: '', full_name: '', organization_name: '' });
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const workspaceActive = viewMode === 'workspace' && (!HOSTED_BETA || Boolean(authUser));

  const enterWorkspace = async () => {
    if (!HOSTED_BETA) { setViewMode('workspace'); return; }
    if (localStorage.getItem('inframind_token')) {
      try {
        setAuthUser(await api.fetchCurrentUser());
        setViewMode('workspace');
        return;
      } catch { localStorage.removeItem('inframind_token'); setAuthUser(null); }
    }
    setViewMode('login');
  };

  const signIn = async (event) => {
    event.preventDefault();
    setAuthBusy(true);
    setAuthError('');
    try {
      const result = await api.loginUser({ email: authForm.email, password: authForm.password });
      localStorage.setItem('inframind_token', result.access_token);
      setAuthUser(result);
      setAuthForm({ email: '', password: '', full_name: '', organization_name: '' });
      setViewMode('workspace');
    } catch (error) { setAuthError(error.message); }
    finally { setAuthBusy(false); }
  };

  const pushNotif = (type, message) => {
    setNotifications(prev => [{ id: Date.now(), type, message, at: new Date().toLocaleTimeString() }, ...prev].slice(0, 15));
  };

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen(o => !o);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    if (!workspaceActive) return;
    const unsub = api.subscribeTelemetryStream(
      (payload) => {
        setTelemetry(payload);
        if (payload.intelligence) setIntelligence(payload.intelligence);
        setLastUpdated(new Date());
      },
      setStreamStatus
    );
    return () => unsub();
  }, [workspaceActive, authUser?.user?.id]);

  const syncControlPlane = async () => {
    const days = timeRange === '15m' || timeRange === '1h' ? 1 : timeRange === '7d' ? 7 : 30;
    const [h, , sList, intel, pred, topo, incs, mws, recs, ks, oStatus, bi, sm, disc, lg, tr, dep, integ] = await Promise.all([
      api.fetchSystemHealth().catch(() => null),
      HOSTED_BETA ? Promise.resolve(null) : api.fetchSelfServer().catch(() => null),
      api.fetchServers().catch(() => []),
      api.fetchIntelligenceOverview().catch(() => null),
      api.fetchPredictiveRisk().catch(() => null),
      api.fetchTopology().catch(() => null),
      api.fetchIncidents().catch(() => []),
      api.fetchMaintenanceWindows().catch(() => []),
      api.fetchRecommendations().catch(() => []),
      api.fetchKillSwitch().catch(() => ({ automation_kill_switch: false })),
      api.fetchOrionStatus().catch(() => null),
      api.fetchBusinessImpact(days).catch(() => null),
      api.fetchSystemMetrics().catch(() => null),
      HOSTED_BETA ? Promise.resolve(null) : api.fetchDiscoveryInventory().catch(() => null),
      api.fetchLogs(globalSearch).catch(() => []),
      api.fetchTraces().catch(() => []),
      api.fetchDeployments().catch(() => []),
      api.fetchIntegrations().catch(() => []),
    ]);
    setHealth(h);
    setServers(sList || []);
    if (intel) {
      setIntelligence(prev => prev || intel);
      if (intel.telemetry) setTelemetry(prev => prev || intel.telemetry);
    }
    setPredictive(pred);
    setTopology(topo);
    setIncidents(incs || []);
    setMaintenanceWindows(mws || []);
    setRecommendations(recs || []);
    setKillSwitch(Boolean(ks?.automation_kill_switch));
    setOrionStatus(oStatus);
    setBusinessImpact(bi);
    setSysMetrics(sm);
    setDiscovery(disc);
    setLogs(lg || []);
    setTraces(tr || []);
    setDeployments(dep || []);
    setIntegrations(integ || []);
    setLoading(false);
    if (localStorage.getItem('inframind_token')) {
      api.fetchCurrentUser().then(setAuthUser).catch(() => null);
      api.fetchApiKeys().then(setApiKeys).catch(() => []);
    }
  };

  useEffect(() => {
    if (!workspaceActive) return;
    syncControlPlane();
    const timer = setInterval(syncControlPlane, HOSTED_BETA ? 30000 : 10000);
    return () => clearInterval(timer);
  }, [workspaceActive, timeRange, globalSearch]);

  useEffect(() => {
    if (!workspaceActive || HOSTED_BETA) return;
    api.runSimulation(simDelta).then(setSimResult).catch(() => null);
  }, [workspaceActive, simDelta]);

  const cmdItems = useMemo(() => [
    ...NAV_ITEMS.map(n => ({ id: `nav-${n.id}`, label: `Go to ${n.label}`, category: 'Navigation', action: () => setSection(n.id) })),
    { id: 'act-theme', label: `Switch to ${theme === 'dark' ? 'Light' : 'Dark'} Theme`, category: 'Appearance', action: () => setTheme(t => t === 'dark' ? 'light' : 'dark') },
    { id: 'act-onboard', label: 'Launch Guided Onboarding Wizard', category: 'Workflow', action: () => setViewMode('onboarding') },
    { id: 'act-public', label: 'View Public Product Website', category: 'Site', action: () => setViewMode('public') },
  ], [theme]);

  const filteredServers = servers.filter(s =>
    (envFilter === 'all' || s.environment === envFilter) &&
    (!globalSearch || s.hostname.toLowerCase().includes(globalSearch.toLowerCase()))
  );

  const statusBadge = (st) => {
    const s = (st || 'UNKNOWN').toUpperCase();
    const cls = s === 'HEALTHY' ? 'badge-healthy' : s === 'DEGRADED' ? 'badge-degraded' : s === 'CRITICAL' ? 'badge-critical' : 'badge-offline';
    return <span className={`badge ${cls}`}><span className="pulse-dot" style={{ background: 'currentColor' }} />{s}</span>;
  };

  if (viewMode === 'public') {
    return (
      <PublicSite
        theme={theme}
        isAuthenticated={Boolean(authUser)}
        initialPage={publicPage}
        onToggleTheme={() => setTheme(t => t === 'dark' ? 'light' : 'dark')}
        onEnterWorkspace={enterWorkspace}
        onStartOnboarding={() => setViewMode('onboarding')}
      />
    );
  }

  if (viewMode === 'login' || (HOSTED_BETA && viewMode === 'workspace' && !authUser)) {
    return <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: '24px', background: 'var(--bg-app)' }}>
      <form className="panel" onSubmit={signIn} style={{ width: '100%', maxWidth: '420px', padding: '28px', display: 'grid', gap: '14px' }}>
        <h1 style={{ fontSize: '1.4rem' }}>Sign in to InfraMind</h1>
        <label>Email<input className="input" style={{ width: '100%' }} type="email" autoComplete="email" required value={authForm.email} onChange={e => setAuthForm({ ...authForm, email: e.target.value })} /></label>
        <label>Password<input className="input" style={{ width: '100%' }} type="password" autoComplete="current-password" required value={authForm.password} onChange={e => setAuthForm({ ...authForm, password: e.target.value })} /></label>
        {authError && <div role="alert" style={{ color: '#f87171' }}>{authError}</div>}
        <button className="btn btn-primary" disabled={authBusy}>{authBusy ? 'Signing in…' : 'Sign In'}</button>
        <button type="button" className="btn" onClick={() => setViewMode('onboarding')}>Create free trial workspace</button>
        <button type="button" className="btn" onClick={() => setViewMode('public')}>Back to website</button>
      </form>
    </div>;
  }

  if (viewMode === 'onboarding') {
    return (
      <OnboardingWizard
        onComplete={() => HOSTED_BETA ? enterWorkspace() : (syncControlPlane(), setViewMode('workspace'))}
        onCancel={() => HOSTED_BETA ? enterWorkspace() : setViewMode('workspace')}
      />
    );
  }

  return (
    <div className="app-shell" style={{ display: 'flex', minHeight: '100vh' }}>
      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} items={cmdItems} />

      {/* Sidebar */}
      <aside className="sidebar-nav" style={{ width: '236px', borderRight: '1px solid var(--border-color)', background: 'var(--bg-panel)', padding: '16px 12px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
        <div style={{ padding: '4px 10px 14px', borderBottom: '1px solid var(--border-color)', marginBottom: '6px' }}>
          <div style={{ fontSize: '1.05rem', fontWeight: 800 }}>InfraMind <span style={{ color: 'var(--accent)', fontSize: '0.72rem' }}>by VMAKITEC</span></div>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>Monitor. Predict. Protect. Explain.</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', marginTop: '2px' }}>{authUser?.organization?.name || 'Default Workspace'}</div>
        </div>
        {NAV_ITEMS.map(item => (
          <button
            key={item.id}
            onClick={() => setSection(item.id)}
            style={{
              textAlign: 'left',
              padding: '8px 12px',
              borderRadius: '7px',
              border: 'none',
              cursor: 'pointer',
              fontSize: '0.83rem',
              fontWeight: section === item.id ? 700 : 500,
              background: section === item.id ? 'var(--accent-soft)' : 'transparent',
              color: section === item.id ? 'var(--accent)' : 'var(--text-secondary)',
            }}
          >
            {item.label}
          </button>
        ))}
        <div style={{ marginTop: 'auto', paddingTop: '12px', borderTop: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <button className="btn" onClick={() => setViewMode('onboarding')}>Onboarding Wizard</button>
          <button className="btn" onClick={() => { setPublicPage('home'); setViewMode('public'); }}>Public Website</button>
          <button className="btn" onClick={() => { setPublicPage('support'); setViewMode('public'); }}>Support</button>
        </div>
      </aside>

      {/* Main Content */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
        <header style={{ padding: '12px 24px', borderBottom: '1px solid var(--border-color)', background: 'var(--bg-panel)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: '1 1 260px', flexWrap: 'wrap' }}>
            <input className="input" style={{ flex: '1 1 180px', minWidth: '180px', maxWidth: '280px' }} placeholder="Search hosts, logs, trace IDs..." value={globalSearch} onChange={e => setGlobalSearch(e.target.value)} />
            <select className="input" value={envFilter} onChange={e => setEnvFilter(e.target.value)} aria-label="Environment filter">
              <option value="all">All Envs</option>
              <option value="production">Production</option>
              <option value="staging">Staging</option>
              <option value="development">Development</option>
            </select>
            <select className="input" value={selectedServerId} onChange={e => setSelectedServerId(e.target.value)} aria-label="Server filter">
              <option value="all">All Servers</option>
              {servers.map(s => <option key={s.id} value={s.id}>{s.hostname}</option>)}
            </select>
            <select className="input" value={timeRange} onChange={e => setTimeRange(e.target.value)} aria-label="Time range">
              <option value="15m">15m</option>
              <option value="1h">1h</option>
              <option value="7d">7d</option>
              <option value="30d">30d</option>
            </select>
            <button className="btn" onClick={() => setCmdOpen(true)}>Ctrl+K</button>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span className={`badge ${streamStatus === 'LIVE' ? 'badge-healthy' : 'badge-degraded'}`}>
              <span className="pulse-dot" style={{ background: 'currentColor' }} />
              {streamStatus === 'LIVE' ? 'LIVE SSE' : streamStatus}
            </span>
            <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)', fontFamily: 'monospace' }}>{lastUpdated.toLocaleTimeString()}</span>
            <button className="btn" onClick={() => setShowNotifs(v => !v)}>Alerts ({notifications.length})</button>
            <button className="btn" onClick={() => setTheme(t => t === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? 'Light' : 'Dark'}</button>
          </div>
        </header>

        {showNotifs && (
          <div className="panel" style={{ margin: '12px 24px 0', padding: '12px 16px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px', fontWeight: 700, fontSize: '0.84rem' }}>
              <span>Notification Center</span>
              <button className="btn" onClick={() => setNotifications([])}>Clear</button>
            </div>
            {notifications.length === 0 ? <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>No notifications.</div> : (
              notifications.map(n => <div key={n.id} style={{ fontSize: '0.8rem', padding: '4px 0', borderTop: '1px solid var(--border-color)' }}>[{n.at}] {n.message}</div>)
            )}
          </div>
        )}

        <main style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '18px' }}>
          {/* CYBERSHIELD (AIOps + SecOps) */}
          {section === 'cybershield' && (
            <CyberShield incidents={incidents} topology={topology} onNotify={pushNotif} />
          )}

          {/* 1. OVERVIEW */}
          {section === 'overview' && (
            <>
              {loading && !telemetry ? (
                <div className="panel" style={{ padding: '24px', color: 'var(--text-muted)' }}>Loading live infrastructure telemetry...</div>
              ) : (
                <>
                  {businessImpact && (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '12px' }}>
                      <div className="panel" style={{ padding: '16px', cursor: 'pointer' }} onClick={() => setSection('reports')}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>SLA AVAILABILITY</div>
                        <div style={{ fontSize: '1.6rem', fontWeight: 800, color: HOSTED_BETA && !telemetry?.cpu ? 'var(--text-secondary)' : businessImpact.sla_compliant ? 'var(--success)' : 'var(--danger)' }}>{HOSTED_BETA && !telemetry?.cpu ? 'Not measured' : `${businessImpact.availability_percent}%`}</div>
                        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>Target {businessImpact.sla_target_percent}%</div>
                      </div>
                      <div className="panel" style={{ padding: '16px', cursor: 'pointer' }} onClick={() => setSection('incidents')}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>OPEN INCIDENTS</div>
                        <div style={{ fontSize: '1.6rem', fontWeight: 800 }}>{businessImpact.open_incidents}</div>
                        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>MTTR: {businessImpact.mttr_minutes ?? 'N/A'}m</div>
                      </div>
                      <div className="panel" style={{ padding: '16px', cursor: 'pointer' }} onClick={() => setSection('automations')}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>PENDING APPROVALS</div>
                        <div style={{ fontSize: '1.6rem', fontWeight: 800 }}>{recommendations.filter(r => r.status === 'PENDING').length}</div>
                        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>Kill Switch: {killSwitch ? 'ON' : 'OFF'}</div>
                      </div>
                      <div className="panel" style={{ padding: '16px', cursor: 'pointer' }} onClick={() => setSection('optimization')}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>DISK EXHAUSTION</div>
                        <div style={{ fontSize: '1.25rem', fontWeight: 800, color: predictive?.disk_exhaustion?.status === 'EXHAUSTED_OR_CRITICAL' ? 'var(--danger)' : 'var(--text-primary)' }}>
                          {(predictive?.disk_exhaustion?.status || 'EVALUATING').replace(/_/g, ' ')}
                        </div>
                        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
                          {predictive?.disk_exhaustion?.estimated_minutes_to_threshold != null
                            ? `~${predictive.disk_exhaustion.estimated_minutes_to_threshold}m to 95%`
                            : 'No immediate growth'}
                        </div>
                      </div>
                    </div>
                  )}

                  {HOSTED_BETA && !telemetry?.cpu && <div className="panel" style={{ padding: '20px' }}>No live telemetry yet. Connect a monitoring agent to your workspace to see infrastructure metrics.</div>}
                  {telemetry?.cpu && (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
                      <div className="panel" style={{ padding: '16px' }}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>CPU</div>
                        <div style={{ fontSize: '1.7rem', fontWeight: 800 }}>{telemetry.cpu?.utilization_percent}%</div>
                        <div className="progress-bar-bg" style={{ marginTop: '8px' }}><div className="progress-bar-fill" style={{ width: `${telemetry.cpu?.utilization_percent}%`, background: '#3b82f6' }} /></div>
                      </div>
                      <div className="panel" style={{ padding: '16px' }}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>MEMORY</div>
                        <div style={{ fontSize: '1.7rem', fontWeight: 800 }}>{telemetry.memory?.utilization_percent}%</div>
                        <div className="progress-bar-bg" style={{ marginTop: '8px' }}><div className="progress-bar-fill" style={{ width: `${telemetry.memory?.utilization_percent}%`, background: '#8b5cf6' }} /></div>
                      </div>
                      <div className="panel" style={{ padding: '16px' }}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>DISK</div>
                        <div style={{ fontSize: '1.7rem', fontWeight: 800 }}>{telemetry.disk?.utilization_percent}%</div>
                        <div className="progress-bar-bg" style={{ marginTop: '8px' }}><div className="progress-bar-fill" style={{ width: `${telemetry.disk?.utilization_percent}%`, background: '#10b981' }} /></div>
                      </div>
                      <div className="panel" style={{ padding: '16px' }}>
                        <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>NETWORK</div>
                        <div style={{ fontSize: '1.05rem', fontWeight: 700, marginTop: '6px' }}>↓ {Math.round((telemetry.network?.rx_bytes_per_sec || 0) / 1024)} KB/s</div>
                        <div style={{ fontSize: '0.95rem', color: 'var(--text-secondary)' }}>↑ {Math.round((telemetry.network?.tx_bytes_per_sec || 0) / 1024)} KB/s</div>
                      </div>
                    </div>
                  )}

                  {intelligence?.recent_time_series && (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '12px' }}>
                      <div className="panel" style={{ padding: '16px' }}>
                        <div style={{ fontSize: '0.8rem', fontWeight: 700, marginBottom: '8px' }}>Live CPU Stream (Last 30 Samples)</div>
                        <Sparkline points={intelligence.recent_time_series.cpu} color="#3b82f6" label="CPU" />
                      </div>
                      <div className="panel" style={{ padding: '16px' }}>
                        <div style={{ fontSize: '0.8rem', fontWeight: 700, marginBottom: '8px' }}>Live Memory Stream (Last 30 Samples)</div>
                        <Sparkline points={intelligence.recent_time_series.memory} color="#8b5cf6" label="Memory" />
                      </div>
                    </div>
                  )}
                </>
              )}
            </>
          )}

          {/* 2. INFRASTRUCTURE */}
          {section === 'infrastructure' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Register Server Node</h2>
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '14px' }}>
                  <input className="input" placeholder="Hostname" value={newServer.hostname} onChange={e => setNewServer({ ...newServer, hostname: e.target.value })} />
                  <input className="input" placeholder="IP Address" value={newServer.ip_address} onChange={e => setNewServer({ ...newServer, ip_address: e.target.value })} />
                  <input className="input" placeholder="OS" value={newServer.os} onChange={e => setNewServer({ ...newServer, os: e.target.value })} />
                  <select className="input" value={newServer.environment} onChange={e => setNewServer({ ...newServer, environment: e.target.value })}>
                    <option value="production">production</option>
                    <option value="staging">staging</option>
                    <option value="development">development</option>
                  </select>
                  <button className="btn btn-primary" onClick={() => api.registerServer(newServer).then(() => { setNewServer({ hostname: '', ip_address: '', os: 'Linux Ubuntu 24.04', environment: 'production' }); syncControlPlane(); pushNotif('success', 'Server registered'); }).catch(e => pushNotif('error', e.message))}>Register</button>
                </div>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Monitored Servers ({filteredServers.length})</h2>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                  <thead><tr style={{ textAlign: 'left', borderBottom: '1px solid var(--border-color)', color: 'var(--text-muted)' }}><th style={{ padding: '8px' }}>Hostname</th><th>IP / OS</th><th>Status</th><th>Env</th></tr></thead>
                  <tbody>
                    {filteredServers.map(s => (
                      <tr key={s.id} style={{ borderBottom: '1px solid var(--border-color)' }}>
                        <td style={{ padding: '10px 8px', fontWeight: 600 }}>{s.hostname}</td>
                        <td>{s.ip_address} • {s.os}</td>
                        <td>{statusBadge(s.status)}</td>
                        <td>{s.environment}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {discovery && (
                <div className="panel" style={{ padding: '20px' }}>
                  <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Discovered Host & Unmonitored Probes</h2>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '10px', fontSize: '0.82rem' }}>
                    <div className="panel" style={{ padding: '12px', background: 'var(--bg-elevated)' }}><strong>Docker:</strong> {discovery.docker?.status}</div>
                    <div className="panel" style={{ padding: '12px', background: 'var(--bg-elevated)' }}><strong>Kubernetes:</strong> {discovery.kubernetes?.status}</div>
                    <div className="panel" style={{ padding: '12px', background: 'var(--bg-elevated)' }}><strong>GPU:</strong> {discovery.gpu?.status}</div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 3. OBSERVABILITY */}
          {section === 'observability' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Logs ({logs.length})</h2>
                {logs.length === 0 ? <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>No logs recorded.</div> : logs.slice(0, 25).map(l => (
                  <div key={l.id} style={{ padding: '6px 0', borderBottom: '1px solid var(--border-color)', fontSize: '0.8rem', fontFamily: 'monospace' }}>[{l.level}] {l.service_name}: {l.message}</div>
                ))}
              </div>
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Trace Spans ({traces.length}) & Deployments ({deployments.length})</h2>
                {traces.length === 0 && deployments.length === 0 ? <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>No traces or deployments recorded yet.</div> : (
                  traces.slice(0, 15).map(t => <div key={t.id} style={{ padding: '6px 0', borderBottom: '1px solid var(--border-color)', fontSize: '0.8rem' }}>{t.trace_id} • {t.service_name}/{t.operation_name} ({t.duration_ms}ms)</div>)
                )}
              </div>
            </div>
          )}

          {/* 4. SERVICE HEALTH (HTTP Probes & Digital Twin) */}
          {section === 'service_health' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>HTTP Endpoint Probe</h2>
                {HOSTED_BETA && <p style={{ color: 'var(--text-muted)' }}>Available in self-hosted installations; disabled in the shared beta.</p>}
                <div style={{ display: 'flex', gap: '8px', marginBottom: '10px' }}>
                  <input className="input" disabled={HOSTED_BETA} style={{ flex: 1 }} value={probeUrl} onChange={e => setProbeUrl(e.target.value)} />
                  <button className="btn btn-primary" disabled={HOSTED_BETA} onClick={() => api.probeHttpApp(probeUrl).then(setProbeResult).catch(e => pushNotif('error', e.message))}>Probe</button>
                </div>
                {probeResult && <pre style={{ fontSize: '0.78rem', background: 'var(--bg-elevated)', padding: '10px', borderRadius: '6px' }}>{JSON.stringify(probeResult, null, 2)}</pre>}
              </div>
              {topology && (
                <div className="panel" style={{ padding: '20px' }}>
                  <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Service Dependency Graph & Blast Radius</h2>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px' }}>
                    {(topology.nodes || []).map(node => (
                      <div key={node.id} onClick={() => api.fetchBlastRadius(node.id).then(setBlastResult)} style={{ padding: '12px', border: '1px solid var(--border-color)', borderRadius: '8px', cursor: 'pointer', background: 'var(--bg-elevated)' }}>
                        <div style={{ fontSize: '0.7rem', color: 'var(--accent)', fontWeight: 700 }}>{node.type}</div>
                        <div style={{ fontWeight: 700 }}>{node.name}</div>
                      </div>
                    ))}
                  </div>
                  {blastResult && <div style={{ marginTop: '12px', fontSize: '0.84rem' }}><strong>{blastResult.root_node}:</strong> {blastResult.total_impacted_components} impacted • Score {blastResult.blast_radius_score}/100</div>}
                </div>
              )}
            </div>
          )}

          {/* 5. INCIDENTS & MAINTENANCE WINDOWS */}
          {section === 'incidents' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Incidents ({incidents.length})</h2>
                {incidents.length === 0 ? <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>No incidents recorded.</div> : incidents.map(inc => (
                  <div key={inc.id} style={{ padding: '12px', border: '1px solid var(--border-color)', borderRadius: '8px', marginBottom: '8px', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
                    <div><strong>{inc.title}</strong> ({inc.severity} • {inc.status})<div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{inc.summary}</div></div>
                    <div style={{ display: 'flex', gap: '6px' }}>
                      <button className="btn" onClick={() => api.acknowledgeIncident(inc.id).then(syncControlPlane)}>Ack</button>
                      <button className="btn" onClick={() => api.resolveIncident(inc.id).then(syncControlPlane)}>Resolve</button>
                      <button className="btn" onClick={() => api.fetchIncidentReplay(inc.id).then(r => { setReplay(r); setReplayStep(1); })}>Replay</button>
                      <button className="btn" onClick={() => api.fetchPostmortem(inc.id).then(setPostmortem)}>Postmortem</button>
                    </div>
                  </div>
                ))}
                {replay && replay.replay_stages?.length > 0 && (
                  <div style={{ marginTop: '12px', padding: '12px', background: 'var(--bg-elevated)', borderRadius: '6px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
                      <button className="btn" disabled={replayStep <= 1} onClick={() => setReplayStep(s => s - 1)}>Prev</button>
                      <strong>Stage {replayStep} / {replay.total_stages}</strong>
                      <button className="btn" disabled={replayStep >= replay.total_stages} onClick={() => setReplayStep(s => s + 1)}>Next</button>
                    </div>
                    <pre style={{ fontSize: '0.76rem', overflowX: 'auto' }}>{JSON.stringify(replay.replay_stages[replayStep - 1], null, 2)}</pre>
                  </div>
                )}
                {postmortem && <pre style={{ marginTop: '12px', padding: '12px', background: 'var(--bg-elevated)', borderRadius: '6px', fontSize: '0.76rem', overflowX: 'auto' }}>{JSON.stringify(postmortem, null, 2)}</pre>}
              </div>
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Maintenance Windows (Alert Suppression)</h2>
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '10px' }}>
                  <input className="input" placeholder="Window Name" value={mwForm.name} onChange={e => setMwForm({ ...mwForm, name: e.target.value })} />
                  <input className="input" placeholder="Target Hostname (optional)" value={mwForm.target_hostname} onChange={e => setMwForm({ ...mwForm, target_hostname: e.target.value })} />
                  <button className="btn btn-primary" onClick={() => api.createMaintenanceWindow({ ...mwForm, starts_at: new Date().toISOString(), ends_at: new Date(Date.now() + 3600000).toISOString() }).then(() => { setMwForm({ name: '', target_hostname: '', reason: '' }); syncControlPlane(); })}>Suppress 1h</button>
                </div>
                {maintenanceWindows.map(mw => <div key={mw.id} style={{ fontSize: '0.8rem', padding: '4px 0' }}>{mw.name} ({mw.target_hostname || 'All Hosts'})</div>)}
              </div>
            </div>
          )}

          {/* 6. ORION INTELLIGENCE */}
          {section === 'orion' && (
            <div className="panel" style={{ padding: '20px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '12px' }}>
                <h2 style={{ fontSize: '1rem' }}>Orion Intelligence 2.0</h2>
                {orionStatus && <span className="badge badge-healthy">{orionStatus.llm_backend}</span>}
              </div>
              <form onSubmit={async e => { e.preventDefault(); setOrionLoading(true); try { setOrionResponse(await api.askOrion(orionQuery)); } finally { setOrionLoading(false); } }} style={{ display: 'flex', gap: '8px', marginBottom: '14px' }}>
                <input className="input" style={{ flex: 1 }} value={orionQuery} onChange={e => setOrionQuery(e.target.value)} />
                <button className="btn btn-primary" type="submit" disabled={orionLoading}>{orionLoading ? 'Analyzing...' : 'Ask Orion'}</button>
              </form>
              {orionResponse && (
                <pre style={{ fontSize: '0.78rem', background: 'var(--bg-elevated)', padding: '14px', borderRadius: '6px', overflowX: 'auto' }}>{JSON.stringify(orionResponse, null, 2)}</pre>
              )}
            </div>
          )}

          {/* 7. OPTIMIZATION & PREDICTIVE */}
          {section === 'optimization' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {predictive && (
                <div className="panel" style={{ padding: '20px' }}>
                  <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Predictive Risk Center</h2>
                  <pre style={{ fontSize: '0.78rem', background: 'var(--bg-elevated)', padding: '12px', borderRadius: '6px', overflowX: 'auto' }}>{JSON.stringify(predictive, null, 2)}</pre>
                </div>
              )}
              <div className="panel" style={{ padding: '20px' }}>
                <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>What-If Capacity Simulator ({simDelta > 0 ? `+${simDelta}%` : `${simDelta}%`})</h2>
                {HOSTED_BETA && <p style={{ color: 'var(--text-muted)' }}>Shared-host simulation is disabled in the hosted beta.</p>}
                <input type="range" disabled={HOSTED_BETA} min="-50" max="200" step="10" value={simDelta} onChange={e => setSimDelta(Number(e.target.value))} style={{ width: '100%', marginBottom: '12px' }} />
                {simResult && <pre style={{ fontSize: '0.78rem', background: 'var(--bg-elevated)', padding: '12px', borderRadius: '6px' }}>{JSON.stringify(simResult, null, 2)}</pre>}
              </div>
            </div>
          )}

          {/* 8. AUTOMATIONS */}
          {section === 'automations' && (
            <div className="panel" style={{ padding: '20px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
                <h2 style={{ fontSize: '1rem' }}>Safe Automation & Runbooks</h2>
                <button className={`btn ${killSwitch ? 'btn-danger' : ''}`} onClick={() => api.toggleKillSwitch(!killSwitch).then(r => setKillSwitch(r.automation_kill_switch))}>
                  Kill Switch: {killSwitch ? 'ACTIVE' : 'OFF'}
                </button>
              </div>
              {recommendations.length === 0 ? <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>No pending recommendations.</div> : recommendations.map(rec => (
                <div key={rec.id} style={{ padding: '12px', border: '1px solid var(--border-color)', borderRadius: '8px', marginBottom: '8px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <div><strong>{rec.action_type}</strong> — {rec.target_resource}<div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{rec.reason}</div></div>
                  {rec.status === 'PENDING' ? (
                    <div style={{ display: 'flex', gap: '6px' }}>
                      <button className="btn" onClick={() => api.approveRecommendation(rec.id, true).then(r => pushNotif('info', `Dry-run: ${r.status}`))}>Dry Run</button>
                      {!HOSTED_BETA && <button className="btn btn-primary" disabled={killSwitch} onClick={() => api.approveRecommendation(rec.id, false).then(() => { syncControlPlane(); pushNotif('success', `Executed ${rec.action_type}`); }).catch(e => pushNotif('error', e.message))}>Approve & Execute</button>}
                    </div>
                  ) : statusBadge(rec.status)}
                </div>
              ))}
            </div>
          )}

          {/* 9. REPORTS */}
          {section === 'reports' && (
            <div className="panel" style={{ padding: '20px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
                <h2 style={{ fontSize: '1rem' }}>Business Impact & Platform Self-Observability</h2>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button className="btn" onClick={() => api.downloadReport('csv').catch(e => pushNotif('error', e.message))}>Download CSV</button>
                  <button className="btn btn-primary" onClick={() => api.downloadReport('pdf').catch(e => pushNotif('error', e.message))}>Download PDF</button>
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' }}>
                <pre style={{ fontSize: '0.76rem', background: 'var(--bg-elevated)', padding: '12px', borderRadius: '6px', overflowX: 'auto' }}>{JSON.stringify(businessImpact, null, 2)}</pre>
                <pre style={{ fontSize: '0.76rem', background: 'var(--bg-elevated)', padding: '12px', borderRadius: '6px', overflowX: 'auto' }}>{JSON.stringify(sysMetrics, null, 2)}</pre>
              </div>
            </div>
          )}

          {/* 10. INTEGRATIONS */}
          {section === 'integrations' && (
            <div className="panel" style={{ padding: '20px' }}>
              <h2 style={{ fontSize: '1rem', marginBottom: '10px' }}>Notification Integrations</h2><p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', marginBottom: '12px' }}>Validate endpoint configuration locally. Notification delivery is not yet connected.</p>
              <div style={{ display: 'flex', gap: '8px', marginBottom: '12px', flexWrap: 'wrap' }}>
                <input className="input" placeholder="Name" value={newInteg.name} onChange={e => setNewInteg({ ...newInteg, name: e.target.value })} />
                <select className="input" value={newInteg.provider} onChange={e => setNewInteg({ ...newInteg, provider: e.target.value })}>
                  <option value="slack">Slack</option>
                  <option value="teams">Microsoft Teams</option>
                  <option value="telegram">Telegram</option>
                  <option value="webhook">Webhook</option>
                  <option value="email">Email</option>
                </select>
                <input className="input" style={{ flex: 1 }} placeholder="Endpoint URL" value={newInteg.endpoint_url} onChange={e => setNewInteg({ ...newInteg, endpoint_url: e.target.value })} />
                <button className="btn btn-primary" onClick={() => api.createIntegration(newInteg).then(() => { setNewInteg({ name: '', provider: 'slack', endpoint_url: '' }); syncControlPlane(); }).catch(e => pushNotif('error', e.message))}>Add</button>
              </div>
              {integrations.map(i => (
                <div key={i.id} style={{ padding: '10px', border: '1px solid var(--border-color)', borderRadius: '6px', marginBottom: '6px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span><strong>{i.name}</strong> ({i.provider}) • {i.last_test_status || 'Untested'}</span>
                  <button className="btn" onClick={() => api.testIntegration(i.id).then(r => { pushNotif(r.status === 'VALIDATED' ? 'info' : 'error', r.detail); syncControlPlane(); }).catch(e => pushNotif('error', e.message))}>Validate</button>
                </div>
              ))}
            </div>
          )}

          {/* 11. SETTINGS */}
          {section === 'settings' && (
            <div className="panel" style={{ padding: '20px' }}>
              <h2 style={{ fontSize: '1rem', marginBottom: '12px' }}>Organization, Auth & Agent API Keys</h2>
              {!authUser ? (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '8px' }}>
                  <input className="input" placeholder="Organization Name" value={authForm.organization_name} onChange={e => setAuthForm({ ...authForm, organization_name: e.target.value })} />
                  <input className="input" placeholder="Full Name" value={authForm.full_name} onChange={e => setAuthForm({ ...authForm, full_name: e.target.value })} />
                  <input className="input" placeholder="Email" value={authForm.email} onChange={e => setAuthForm({ ...authForm, email: e.target.value })} />
                  <input className="input" type="password" placeholder="Password (min 8 chars)" value={authForm.password} onChange={e => setAuthForm({ ...authForm, password: e.target.value })} />
                  <button className="btn btn-primary" onClick={() => api.registerOrg(authForm).then(r => { localStorage.setItem('inframind_token', r.access_token); syncControlPlane(); }).catch(e => pushNotif('error', e.message))}>Register</button>
                  <button className="btn" onClick={() => api.loginUser({ email: authForm.email, password: authForm.password }).then(r => { localStorage.setItem('inframind_token', r.access_token); syncControlPlane(); }).catch(e => pushNotif('error', e.message))}>Sign In</button>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  <div style={{ fontSize: '0.85rem' }}>Signed in as <strong>{authUser.user?.email}</strong> ({authUser.user?.role})</div>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    <button className="btn btn-primary" onClick={() => api.createApiKey('agent-key').then(k => { setNewKeyResult(k); syncControlPlane(); })}>Generate Agent API Key</button>
                    <button className="btn" onClick={() => { localStorage.removeItem('inframind_token'); if (HOSTED_BETA) { window.location.reload(); return; } setAuthUser(null); setApiKeys([]); }}>Sign Out</button>
                  </div>
                  {newKeyResult && <div style={{ padding: '10px', background: 'var(--bg-elevated)', borderRadius: '6px', fontSize: '0.8rem' }}>Key: <code>{newKeyResult.raw_key}</code></div>}
                  {apiKeys.map(k => (
                    <div key={k.id} style={{ padding: '8px 10px', border: '1px solid var(--border-color)', borderRadius: '6px', display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem' }}>
                      <span>{k.name} (<code>{k.key_prefix}...</code>) • {k.is_active ? 'Active' : 'Revoked'}</span>
                      {k.is_active && <button className="btn" onClick={() => api.rotateApiKey(k.id).then(r => { setNewKeyResult(r); syncControlPlane(); })}>Rotate</button>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
