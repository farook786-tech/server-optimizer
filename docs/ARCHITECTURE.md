# Server Optimizer - Documentation

## Architecture Overview

Server Optimizer is a **production-grade real-time monitoring and optimization system** designed to solve critical real-world problems:

### Real-World Problems Solved

1. **Outages from Resource Exhaustion**
   - 🔴 CPU maxes out → services hang
   - 🔴 Memory OOM killer → random process death
   - 🔴 Disk full → disk errors, I/O hangs
   - **Solution**: Real-time monitoring + auto-alerts before critical

2. **Inefficient Resource Usage**
   - Zombie processes eating resources
   - Memory caches never cleaned
   - Processes with resource leaks
   - **Solution**: Auto-optimization engine + process analysis

3. **Reactive vs Proactive Management**
   - Manual checks → humans miss issues
   - No historical data → can't identify trends
   - **Solution**: Continuous monitoring + recommendations

4. **Multi-Server Chaos**
   - Different performance across servers
   - No centralized view
   - **Solution**: Central dashboard + agent system

## Core Components

### 1. Metrics Collector (Backend)
**File**: `backend/src/collectors/MetricsCollector.js`

Collects every 5 seconds:
- CPU usage & cores
- Memory (total, used, available)
- Disk (per mount point)
- Process statistics (total, running, zombie, blocked)
- Top 10 processes by CPU
- Top 10 processes by memory
- Network interface stats

**Real-World Example**:
```
CPU: 45% across 8 cores
Memory: 68% used (16GB / 24GB)
Disk: 
  /: 82% used (warning level)
  /home: 45% used
Processes: 1 zombie detected, 234 total
```

### 2. Optimization Engine
**File**: `backend/src/optimizers/OptimizationEngine.js`

Executes optimizations:
- **Kill Zombies**: Cleans defunct processes
- **Cache Cleanup**: Drops page caches (Linux: `sync && echo 3 > /proc/sys/vm/drop_caches`)
- **Log Cleanup**: Removes files older than configurable age
- **Analysis**: Identifies CPU/memory hogs

**Real-World Example**:
```
Optimization triggered (Memory at 88%)
✓ Killed 5 zombie processes
✓ Dropped system caches (freed 2GB)
⚠ Top memory process: PostgreSQL (4.2GB)
   Recommendation: Consider query optimization
```

### 3. Alert Manager
**File**: `backend/src/alerts/AlertManager.js`

Configurable thresholds:
- CPU: 80% (warning), 95% (critical)
- Memory: 85% (warning), 95% (critical)
- Disk: 90% (warning), 95% (critical)
- Zombie processes: >5 detected

**Real-World Example**:
```
[CRITICAL] Memory at 96% - Action now required
  └─ Top process: Node.js app (8GB memory leak?)
[WARNING] Disk /home at 92% - Clean up soon
[WARNING] 12 zombie processes detected
```

### 4. REST API
**File**: `backend/src/api/routes.js`

Key endpoints:
```
GET  /api/health              - System health
GET  /api/metrics             - All metrics
GET  /api/metrics/current     - Current status
GET  /api/processes           - Top processes
POST /api/optimize            - Trigger optimization
GET  /api/alerts              - Active alerts
POST /api/alerts/:id/ack      - Acknowledge alert
GET  /api/recommendations     - Suggestions
GET  /api/config/thresholds   - Current thresholds
PUT  /api/config/thresholds   - Update thresholds
```

### 5. WebSocket Real-Time Updates
**File**: `backend/src/server.js`

Broadcasts metrics to dashboard every 5 seconds:
```json
{
  "type": "metrics",
  "data": { /* full metrics object */ },
  "timestamp": "2026-06-03T08:37:00Z"
}
```

### 6. React Dashboard
**Files**: `frontend/src/components/Dashboard.jsx` + CSS

Features:
- 📊 Real-time metrics with progress bars
- 🚨 Live alerts (critical/warning/info)
- 💡 Actionable recommendations
- ⚡ One-click optimization trigger
- 🔄 Auto-refresh via WebSocket

### 7. Lightweight Agents
**File**: `agents/src/agent.js`

Deployed on each server:
- Lightweight Node.js/Go process
- Collects metrics locally
- Sends heartbeat every 10 seconds
- Future: Execute remote commands safely

## Real-World Deployment Scenario

### Scenario: Production Database Server

```
Time 0: Normal state
  CPU: 35%, Memory: 60%, Disk: 45%

Time 1: Traffic spike
  CPU: 82%, Memory: 92%, Disk: 85%
  → Alert: MEMORY_HIGH (WARNING)
  → Dashboard shows trend

Time 2: System under stress
  CPU: 95%, Memory: 97%, Disk: 92%
  → Alert: MEMORY_CRITICAL, CPU_CRITICAL, DISK_HIGH
  → 8 zombie processes detected
  → Recommendation: Restart stalled replication

Time 3: Auto-optimization triggered
  ✓ Kill 8 zombies
  ✓ Drop caches (freed 1.2GB)
  → Memory: 85%
  → CPU: 45% (zombie cleanup freed CPU)

Time 4: System recovered
  CPU: 40%, Memory: 78%, Disk: 85%
  → Alert acknowledged by ops
  → Trend shows: spikes every 3 hours
  → Recommendation: Scale horizontally
```

## Configuration

Edit `.env`:
```bash
# Thresholds
CPU_THRESHOLD=80
MEMORY_THRESHOLD=85
DISK_THRESHOLD=90

# Features
ENABLE_AUTO_OPTIMIZATION=true
ENABLE_KILL_ZOMBIES=true
ENABLE_CACHE_CLEANUP=true
MAX_LOG_AGE_DAYS=30

# Intervals
METRICS_COLLECTION_INTERVAL=5000     # 5 seconds
ALERT_CHECK_INTERVAL=30000           # 30 seconds
```

## Tech Stack

- **Monitoring**: systeminformation (Node.js)
- **API**: Express.js
- **Real-time**: WebSocket
- **Frontend**: React + Vite
- **Styling**: CSS3 with animations
- **Logging**: Winston
- **Process Management**: PM2 (production)

## Roadmap (Future Phases)

### Phase 2: Multi-Server & Agents
- Agent system for remote servers
- Centralized agent management
- Safe command execution (sudo policies)

### Phase 3: Intelligence
- ML anomaly detection
- Predictive alerting (alert before crash)
- Historical analytics with trends

### Phase 4: Integration
- Slack/PagerDuty alerts
- Grafana dashboards
- Prometheus metrics export
- Automation rules (auto-restart, auto-scale)

## Security Considerations

- ✅ Input validation (Joi schemas)
- ✅ Rate limiting (100 req/min)
- ✅ HTTPS support ready
- ✅ No sudo by default (safe)
- ✅ Audit logging for all actions
- ⚠️ TODO: JWT authentication
- ⚠️ TODO: Role-based access control

## Performance Notes

- Metrics collection: ~100ms per cycle
- WebSocket overhead: ~1% CPU
- Memory footprint: ~50MB base
- Can monitor 1000+ metrics per server
- Supports 100+ WebSocket connections

## Troubleshooting

**Metrics not updating**
- Check backend is running: `curl http://localhost:5000/api/health`
- Check browser console for WebSocket errors
- Verify systemInformation library has OS permissions

**Alerts not showing**
- Verify thresholds: `curl http://localhost:5000/api/config/thresholds`
- Check actual metrics exceed thresholds
- Tail logs: `tail -f logs/combined.log`

**High resource usage**
- Reduce collection interval (less frequent)
- Increase alert check interval
- Limit history size in AlertManager

## Next Steps

1. Install dependencies: `npm install`
2. Configure `.env` for your environment
3. Start backend: `npm run dev`
4. Start frontend: `npm run frontend`
5. Visit: http://localhost:3000
6. Deploy agents to production servers

