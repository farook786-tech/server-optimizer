const API_BASE = '/api';

function getAuthHeaders() {
  const token = localStorage.getItem('inframind_token');
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handleJson(res) {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data?.error?.message || data?.detail || `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data;
}

export async function fetchSseTicket() {
  const res = await fetch(`${API_BASE}/metrics/stream-ticket`, {
    method: 'POST',
    headers: { ...getAuthHeaders() },
  });
  return handleJson(res);
}

/**
 * Subscribe to real-time SSE telemetry stream.
 * Requests a short-lived ticket when authenticated so long-lived JWTs are never placed in URLs,
 * and reconnects with a fresh ticket on disconnect/error.
 */
export function subscribeTelemetryStream(onMessage, onStatusChange) {
  let active = true;
  let es = null;
  let reconnectTimer = null;

  async function connect() {
    if (!active) return;
    try {
      let url = `${API_BASE}/metrics/stream`;
      if (localStorage.getItem('inframind_token')) {
        const { ticket } = await fetchSseTicket();
        url = `${API_BASE}/metrics/stream?ticket=${encodeURIComponent(ticket)}`;
      }
      if (!active) return;
      es = new EventSource(url);
      es.onopen = () => { if (onStatusChange) onStatusChange('LIVE'); };
      es.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (onStatusChange) onStatusChange('LIVE');
          onMessage(payload);
        } catch (err) {
          console.error('SSE parse error:', err);
        }
      };
      es.onerror = () => {
        if (es) { es.close(); es = null; }
        if (onStatusChange) onStatusChange('RECONNECTING');
        if (active) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };
    } catch (err) {
      if (onStatusChange) onStatusChange('RECONNECTING');
      if (active) {
        reconnectTimer = setTimeout(connect, 5000);
      }
    }
  }

  connect();
  return () => {
    active = false;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    if (es) es.close();
  };
}

export async function downloadReport(format = 'csv') {
  const res = await fetch(`${API_BASE}/saas/reports/export?format=${encodeURIComponent(format)}`, {
    headers: { ...getAuthHeaders() },
  });
  if (!res.ok) {
    throw new Error(`Report download failed (HTTP ${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `inframind-report.${format}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const fetchSystemHealth = () => fetch(`${API_BASE}/health`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchSelfServer = () => fetch(`${API_BASE}/servers/self`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchServers = () => fetch(`${API_BASE}/servers`, { headers: getAuthHeaders() }).then(handleJson);
export const registerServer = (payload) => fetch(`${API_BASE}/servers`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify(payload) }).then(handleJson);
export const fetchIntelligenceOverview = () => fetch(`${API_BASE}/intelligence/overview`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchPredictiveRisk = (hostname = '') => fetch(`${API_BASE}/intelligence/predictive${hostname ? `?hostname=${encodeURIComponent(hostname)}` : ''}`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchDiscoveryInventory = () => fetch(`${API_BASE}/observability/discovery`, { headers: getAuthHeaders() }).then(handleJson);
export const probeHttpApp = (url) => fetch(`${API_BASE}/observability/probe-http?url=${encodeURIComponent(url)}`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchLogs = (q = '') => fetch(`${API_BASE}/observability/logs${q ? `?q=${encodeURIComponent(q)}` : ''}`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchTraces = () => fetch(`${API_BASE}/observability/traces`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchDeployments = () => fetch(`${API_BASE}/observability/deployments`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchTopology = () => fetch(`${API_BASE}/digital-twin/topology`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchBlastRadius = (nodeId) => fetch(`${API_BASE}/digital-twin/blast-radius/${encodeURIComponent(nodeId)}`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchIncidents = () => fetch(`${API_BASE}/incidents`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchMaintenanceWindows = () => fetch(`${API_BASE}/incidents/maintenance-windows`, { headers: getAuthHeaders() }).then(handleJson);
export const createMaintenanceWindow = (payload) => fetch(`${API_BASE}/incidents/maintenance-windows`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify(payload) }).then(handleJson);
export const fetchIncidentReplay = (id) => fetch(`${API_BASE}/incidents/${id}/replay`, { headers: getAuthHeaders() }).then(handleJson);
export const acknowledgeIncident = (id) => fetch(`${API_BASE}/incidents/${id}/acknowledge`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ actor: 'lead-sre' }) }).then(handleJson);
export const resolveIncident = (id) => fetch(`${API_BASE}/incidents/${id}/resolve`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ actor: 'lead-sre', resolution_note: 'Resolved via Command Center' }) }).then(handleJson);
export const fetchPostmortem = (id) => fetch(`${API_BASE}/incidents/${id}/postmortem`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchRecommendations = () => fetch(`${API_BASE}/recommendations`, { headers: getAuthHeaders() }).then(handleJson);
export const approveRecommendation = (id, dryRun = false) => fetch(`${API_BASE}/recommendations/${id}/approve?approver=lead-sre&dry_run=${dryRun}`, { method: 'POST', headers: getAuthHeaders() }).then(handleJson);
export const fetchKillSwitch = () => fetch(`${API_BASE}/recommendations/kill-switch`, { headers: getAuthHeaders() }).then(handleJson);
export const toggleKillSwitch = (enabled) => fetch(`${API_BASE}/recommendations/kill-switch`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ enabled, actor: 'lead-sre' }) }).then(handleJson);
export const runSimulation = (delta) => fetch(`${API_BASE}/simulate?traffic_delta_percent=${delta}`, { headers: getAuthHeaders() }).then(handleJson);
export const askOrion = (query, server_id = null) => fetch(`${API_BASE}/orion/investigate`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ query, server_id }) }).then(handleJson);
export const fetchOrionStatus = () => fetch(`${API_BASE}/orion/status`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchBusinessImpact = (days = 30) => fetch(`${API_BASE}/analytics/business-impact?window_days=${days}`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchSystemMetrics = () => fetch(`${API_BASE}/system/metrics`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchIntegrations = () => fetch(`${API_BASE}/integrations`, { headers: getAuthHeaders() }).then(handleJson);
export const createIntegration = (payload) => fetch(`${API_BASE}/integrations`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify(payload) }).then(handleJson);
export const testIntegration = (id) => fetch(`${API_BASE}/integrations/${id}/test`, { method: 'POST', headers: getAuthHeaders() }).then(handleJson);
export const registerOrg = (payload) => fetch(`${API_BASE}/auth/register`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }).then(handleJson);
export const loginUser = (payload) => fetch(`${API_BASE}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }).then(handleJson);
export const fetchCurrentUser = () => fetch(`${API_BASE}/auth/me`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchApiKeys = () => fetch(`${API_BASE}/org/api-keys`, { headers: getAuthHeaders() }).then(handleJson);
export const createApiKey = (name) => fetch(`${API_BASE}/org/api-keys`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ name }) }).then(handleJson);
export const rotateApiKey = (id) => fetch(`${API_BASE}/org/api-keys/${id}/rotate`, { method: 'POST', headers: getAuthHeaders() }).then(handleJson);
export const fetchPlans = () => fetch(`${API_BASE}/saas/plans`).then(handleJson);
export const checkoutSandbox = (plan_tier, gateway = 'stripe_sandbox') => fetch(`${API_BASE}/saas/billing/checkout-sandbox`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ plan_tier, gateway }) }).then(handleJson);
export const createSupportTicket = (payload) => fetch(`${API_BASE}/saas/support-tickets`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify(payload) }).then(handleJson);
export const fetchSupportTickets = () => fetch(`${API_BASE}/saas/support-tickets`, { headers: getAuthHeaders() }).then(handleJson);
export const getReportExportUrl = (format = 'csv') => `${API_BASE}/saas/reports/export?format=${format}`;

// Orion CyberShield APIs
export const fetchCyberShieldOverview = () => fetch(`${API_BASE}/cybershield/overview`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchSecurityEvents = () => fetch(`${API_BASE}/cybershield/events`, { headers: getAuthHeaders() }).then(handleJson);
export const updateSecurityEventStatus = (id, status) => fetch(`${API_BASE}/cybershield/events/${id}/status`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ new_status: status }) }).then(handleJson);
export const fetchSecurityDoctor = (serverId = '') => fetch(`${API_BASE}/cybershield/doctor${serverId ? `?server_id=${encodeURIComponent(serverId)}` : ''}`, { headers: getAuthHeaders() }).then(handleJson);
export const fetchSecurityPolicies = () => fetch(`${API_BASE}/cybershield/policies`, { headers: getAuthHeaders() }).then(handleJson);
export const createSecurityPolicy = (payload) => fetch(`${API_BASE}/cybershield/policies`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify(payload) }).then(handleJson);
export const simulateNodeIsolation = (nodeId) => fetch(`${API_BASE}/cybershield/digital-twin/simulate-isolation`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ node_id: nodeId }) }).then(handleJson);
export const fetchDualModeReplay = (incidentId, mode = 'technical') => fetch(`${API_BASE}/cybershield/incident-replay/${incidentId}?mode=${mode}`, { headers: getAuthHeaders() }).then(handleJson);
export async function downloadCyberShieldReport(format = 'csv') {
  const res = await fetch(`${API_BASE}/cybershield/reports/export?format=${encodeURIComponent(format)}`, { headers: { ...getAuthHeaders() } });
  if (!res.ok) throw new Error(`Security report download failed (HTTP ${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `orion-cybershield-report.${format}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
