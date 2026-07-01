# Server Optimizer - API Reference

## Base URL
```
http://localhost:5000/api
```

## Authentication
Currently open (JWT auth coming in next phase)

## Response Format
All responses are JSON:
```json
{
  "data": { ... },
  "timestamp": "2026-06-03T08:37:00Z",
  "error": null (if any)
}
```

---

## Metrics Endpoints

### Get All Metrics
```
GET /api/metrics
```
**Response**:
```json
{
  "timestamp": "2026-06-03T08:37:00Z",
  "cpu": {
    "usage": 45.2,
    "cores": 8,
    "model": "Intel Core i7",
    "speed": "2.4 GHz"
  },
  "memory": {
    "total": 16000000000,
    "used": 9000000000,
    "available": 7000000000,
    "percentUsed": 56.25
  },
  "disk": [
    {
      "filesystem": "/dev/sda1",
      "size": 100000000000,
      "used": 45000000000,
      "available": 55000000000,
      "percentUsed": 45,
      "mount": "/"
    }
  ],
  "processes": {
    "total": 234,
    "running": 15,
    "blocked": 2,
    "sleep": 210,
    "zombie": 1,
    "stopped": 6
  },
  "topCpuProcesses": [
    {
      "pid": 1234,
      "name": "node",
      "cpu": 12.5
    }
  ],
  "topMemoryProcesses": [
    {
      "pid": 5678,
      "name": "postgres",
      "mem": 4200
    }
  ]
}
```

### Get Current Status (Simplified)
```
GET /api/metrics/current
```
Lightweight version for dashboard:
```json
{
  "cpu": 45.2,
  "memory": 56.25,
  "disk": [
    { "mount": "/", "percentUsed": 45 }
  ],
  "processes": { ... },
  "timestamp": "2026-06-03T08:37:00Z"
}
```

### Get Top Processes
```
GET /api/processes?limit=20
```
Query params:
- `limit`: Number of results (default: 20, max: 100)

---

## Optimization Endpoints

### Trigger Optimization
```
POST /api/optimize
```
Body:
```json
{
  "mode": "auto"  // or "manual"
}
```
Response:
```json
{
  "optimization": {
    "timestamp": "2026-06-03T08:37:00Z",
    "mode": "auto",
    "optimizations": [
      {
        "action": "KILL_ZOMBIES",
        "status": "completed",
        "processesKilled": 3,
        "message": "Cleaned 3 zombie processes"
      },
      {
        "action": "CLEAN_CACHE",
        "status": "completed",
        "message": "System caches cleaned successfully"
      }
    ],
    "issues": [
      {
        "type": "HIGH_MEMORY_USAGE",
        "processes": [ ... ],
        "recommendation": "Monitor or optimize these processes"
      }
    ]
  },
  "newAlerts": [ ... ]
}
```

### Get Recommendations
```
GET /api/recommendations
```
Response:
```json
{
  "recommendations": [
    {
      "severity": "HIGH",
      "type": "MEMORY_PRESSURE",
      "message": "Memory usage is critical (>85%)",
      "action": "Consider killing unnecessary processes or adding RAM"
    },
    {
      "severity": "MEDIUM",
      "type": "CPU_HIGH",
      "message": "CPU usage is high (>70%)",
      "action": "Identify CPU hogs and consider load balancing"
    }
  ],
  "count": 2
}
```

---

## Alert Endpoints

### Get Active Alerts
```
GET /api/alerts
```
Response:
```json
{
  "alerts": [
    {
      "id": "alert_1717395000000_mem",
      "type": "MEMORY_HIGH",
      "severity": "CRITICAL",
      "value": 96.5,
      "threshold": 85,
      "message": "Memory usage at 96.50%",
      "timestamp": "2026-06-03T08:37:00Z",
      "acknowledged": false
    }
  ],
  "count": 2,
  "critical": 1,
  "warning": 1
}
```

### Get Alert History
```
GET /api/alerts/history?limit=100
```
Query params:
- `limit`: Number of results (default: 100, max: 1000)

Returns array of alerts (reversed chronological order)

### Acknowledge Alert
```
POST /api/alerts/{alertId}/acknowledge
```
Response:
```json
{
  "success": true,
  "alertId": "alert_1717395000000_mem",
  "timestamp": "2026-06-03T08:37:00Z"
}
```

---

## Configuration Endpoints

### Get Alert Thresholds
```
GET /api/config/thresholds
```
Response:
```json
{
  "thresholds": {
    "cpu": 80,
    "memory": 85,
    "disk": 90
  }
}
```

### Update Alert Thresholds
```
PUT /api/config/thresholds
```
Body:
```json
{
  "cpu": 75,
  "memory": 80,
  "disk": 85
}
```
All three values required. Must be 0-100.

Response: Updated thresholds

---

## System Endpoints

### Health Check
```
GET /api/health
```
Response:
```json
{
  "status": "healthy",
  "timestamp": "2026-06-03T08:37:00Z",
  "uptime": 3600,
  "version": "1.0.0"
}
```

### System Status
```
GET /api/status
```
Response:
```json
{
  "status": "running",
  "uptime": 3600,
  "metrics": {
    "available": true,
    "age": 1234  // milliseconds since last collection
  },
  "alerts": {
    "active": 2,
    "critical": 1
  }
}
```

### Version
```
GET /api/version
```
Response:
```json
{
  "version": "1.0.0",
  "name": "Server Optimizer",
  "environment": "production"
}
```

---

## Error Responses

### 503 Service Unavailable
Metrics not yet collected:
```json
{
  "error": "Metrics not yet available"
}
```

### 400 Bad Request
Invalid parameters:
```json
{
  "error": "All thresholds (cpu, memory, disk) are required"
}
```

### 500 Internal Server Error
```json
{
  "error": "Error message here",
  "path": "/api/optimize",
  "timestamp": "2026-06-03T08:37:00Z"
}
```

---

## WebSocket Connection

Connect to: `ws://localhost:5000`

### Message Types

**Initial**:
```json
{
  "type": "init",
  "servers": ["local"],
  "timestamp": "2026-06-03T08:37:00Z"
}
```

**Metrics Update** (every 5 seconds):
```json
{
  "type": "metrics",
  "data": { /* full metrics object */ },
  "timestamp": "2026-06-03T08:37:00Z"
}
```

---

## Rate Limiting

- 100 requests per minute per IP
- WebSocket: No limit (but monitor bandwidth)

---

## Examples

### cURL: Get Current Metrics
```bash
curl http://localhost:5000/api/metrics/current
```

### cURL: Trigger Optimization
```bash
curl -X POST http://localhost:5000/api/optimize \
  -H "Content-Type: application/json" \
  -d '{"mode":"auto"}'
```

### cURL: Update Thresholds
```bash
curl -X PUT http://localhost:5000/api/config/thresholds \
  -H "Content-Type: application/json" \
  -d '{"cpu":75,"memory":80,"disk":85}'
```

### JavaScript: WebSocket
```javascript
const ws = new WebSocket('ws://localhost:5000');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  if (data.type === 'metrics') {
    console.log('CPU:', data.data.cpu.usage);
    console.log('Memory:', data.data.memory.percentUsed);
  }
};
```

---

## Performance Notes

- Response time: <50ms for metrics
- Optimization: <5s including all operations
- WebSocket broadcast: 5 second interval
- Acceptable values: CP < 100, Memory < 100, Disk < 100
