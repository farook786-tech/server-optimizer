# Troubleshooting Guide

## Common Issues

### Backend Won't Start

**Error**: `PORT 5000 already in use`
```bash
# Find and kill process
lsof -i :5000
kill -9 <PID>

# Or use different port
PORT=5001 npm run dev
```

**Error**: `Cannot find module 'systeminformation'`
```bash
npm install --save systeminformation
```

### Metrics Not Collecting

**Symptoms**: 
- Dashboard shows "Metrics not yet available"
- `/api/metrics` returns 503

**Solution**:
```bash
# 1. Check backend is running
curl http://localhost:5000/api/health

# 2. Check permissions (systeminformation needs OS access)
# On macOS, may need to grant permissions

# 3. Increase log level to debug
LOG_LEVEL=debug npm run dev

# 4. Check browser console for WebSocket errors
# (Open DevTools → Console)
```

### WebSocket Connection Failed

**Error**: `WebSocket connection to 'ws://localhost:5000' failed`

**Solution**:
```bash
# 1. Verify backend is running
curl http://localhost:5000/api/health

# 2. Check if port is accessible
telnet localhost 5000

# 3. Try direct WebSocket
websocat ws://localhost:5000

# 4. Check for reverse proxy/firewall issues
# If behind Nginx, ensure upgrade headers are set
```

### Alerts Not Triggering

**Symptoms**:
- CPU/Memory at 90% but no alerts
- Alert history empty

**Check**:
```bash
# 1. Verify thresholds
curl http://localhost:5000/api/config/thresholds

# 2. Check actual metrics
curl http://localhost:5000/api/metrics/current

# 3. Verify metrics exceed threshold
# If CPU=45% but threshold=80, no alert will trigger

# 4. Try manually setting lower threshold
curl -X PUT http://localhost:5000/api/config/thresholds \
  -H "Content-Type: application/json" \
  -d '{"cpu":40,"memory":80,"disk":90}'
```

### Optimization Fails

**Error**: `Cache cleaning requires elevated privileges`

**Solution**:
```bash
# Option 1: Run as sudo
sudo npm run dev

# Option 2: Grant specific capabilities
sudo setcap cap_sys_admin=ep $(which node)

# Option 3: Disable cache cleanup
ENABLE_CACHE_CLEANUP=false npm run dev
```

### Dashboard Blank

**Symptoms**:
- White screen, no errors
- Blank page load

**Solution**:
```bash
# 1. Check if frontend is running
curl http://localhost:3000

# 2. Check browser console (DevTools)
# Look for JS errors

# 3. Check if backend API is accessible
curl http://localhost:5000/api/health

# 4. Check frontend logs
npm run frontend 2>&1 | head -20

# 5. Try hard refresh (Ctrl+Shift+R)
```

### Memory Leak Suspected

**Symptoms**:
- Process memory grows over time
- Slow response times

**Check**:
```bash
# 1. Monitor process
node --inspect backend/src/server.js

# 2. Connect DevTools to chrome://inspect
# Take heap snapshots over time
# Compare for retained objects

# 3. Check for circular references in AlertManager
# (keeps growing history)
```

### High CPU Usage

**Symptoms**:
- Constant 50%+ CPU even at idle

**Causes**:
- Tight loop in metrics collection
- WebSocket clients not closing properly

**Solution**:
```bash
# 1. Increase collection interval
METRICS_COLLECTION_INTERVAL=10000 npm run dev

# 2. Check WebSocket clients
# (Should be single browser tab by default)

# 3. Profile with --prof
node --prof backend/src/server.js

# 4. Analyze results
node --prof-process isolate-*.log > output.txt
```

## Performance Troubleshooting

### Slow Metric Response

**Expected**: <100ms
**Actual**: 1000ms+

**Causes**:
- systemInformation library is slow on first call
- Too many concurrent requests
- Database bottleneck

**Solution**:
```bash
# 1. Cache metrics result
# (Already cached, 5s between collections)

# 2. Reduce metric detail
# (Limit to essential only)

# 3. Use /api/metrics/current instead of /api/metrics
# (Simpler JSON)
```

### WebSocket Slow Updates

**Expected**: 5 second updates, <10ms latency
**Actual**: Delays or missed updates

**Solution**:
```bash
# 1. Check client browser performance
# DevTools → Performance tab

# 2. Check network (DevTools → Network)
# Look for slow/failed requests

# 3. Check concurrent WebSocket connections
# Only 1 should be active per browser

# 4. Check backend CPU/Memory
curl http://localhost:5000/api/metrics/current
```

## Database Issues

### PostgreSQL Connection Failed

```bash
# Check connection string
echo $DATABASE_URL

# Test connection directly
psql postgresql://user:pass@localhost:5432/dbname

# Check if PostgreSQL running
ps aux | grep postgres

# View connection limits
psql -c "SHOW max_connections;"
```

### InfluxDB Not Responding

```bash
# Check if running
curl http://localhost:8086/health

# Check database exists
curl http://localhost:8086/query?q=SHOW%20DATABASES

# Restart
docker restart influxdb
```

## Docker Issues

### Container Won't Start

```bash
# Check logs
docker logs <container-id>

# Interactive debugging
docker run -it server-optimizer sh

# Check port binding
docker port <container-id>
```

### Container Running But API Unresponsive

```bash
# Check container health
docker inspect <container-id>

# View resource usage
docker stats <container-id>

# Check logs
docker logs --tail 50 <container-id>
```

## Network Issues

### Behind Corporate Proxy

```bash
# Set npm proxy
npm config set proxy http://proxy:8080
npm config set https-proxy http://proxy:8080

# Set Node proxy for WebSocket
HTTP_PROXY=http://proxy:8080 npm run dev
```

### CORS Issues

**Error**: `Access-Control-Allow-Origin blocked`

**Solution**:
```javascript
// Already configured in backend:
app.use(cors());

// If still issues, check:
// 1. Backend running on correct port
// 2. Frontend hitting correct backend URL
// 3. No middleware blocking CORS
```

## Debugging

### Enable Debug Mode

```bash
# View all debug messages
LOG_LEVEL=debug npm run dev

# View only errors
LOG_LEVEL=error npm run dev
```

### Inspect Network Requests

**Browser DevTools**:
1. Open DevTools (F12)
2. Network tab
3. Refresh page
4. Look for failed requests (red)

**Terminal**:
```bash
# Monitor HTTP requests
curl -v http://localhost:5000/api/metrics
```

### Inspect Database Queries

```javascript
// Add logging to routes.js
console.log('Executing query...');
const metrics = metricsCollector.getLatestMetrics();
console.log('Metrics retrieved:', metrics);
```

## Getting Help

### Collect Debug Info

```bash
# System info
node --version
npm --version
uname -a

# Environment
env | grep -E "NODE|METRICS|DATABASE"

# Recent logs
tail -50 logs/error.log

# Running processes
ps aux | grep node
```

### Ask for Help

Provide:
1. Error message (full stack trace)
2. Steps to reproduce
3. System info (Node version, OS)
4. Relevant logs (last 20-50 lines)
5. Environment (local, Docker, production)

### Create Issue

GitHub Issues template:
```
## Describe the bug
...

## Steps to reproduce
1. ...
2. ...

## Expected behavior
...

## Actual behavior
...

## Environment
- Node: X.X.X
- OS: ...
- Running in: Docker/Local/Kubernetes

## Logs
...
```

## Performance Baseline

### Expected Performance

| Metric | Expected |
|--------|----------|
| API response | <100ms |
| WebSocket latency | <10ms |
| Metrics collection | ~100ms |
| Dashboard render | <500ms |
| Memory usage | 50-100MB |
| CPU idle | <2% |

If significantly worse, file an issue with:
- Actual measurements
- System specs
- Concurrent load
- Recent changes

