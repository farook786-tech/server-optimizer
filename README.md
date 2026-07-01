# Server Optimizer - Production Real-Time Monitoring & Optimization

A comprehensive, production-grade platform for real-time server monitoring, anomaly detection, and intelligent optimization.

## 🎯 Key Features

### Real-Time Monitoring
- **Live Metrics**: CPU, Memory, Disk, Network usage updated every 5-10 seconds
- **Process Tracking**: Top resource consumers, zombie processes, service health
- **Multi-Server Support**: Monitor 100s of servers from centralized dashboard
- **Historical Analytics**: 24h, 7d, 30d trends and patterns

### Intelligent Optimization
- **Auto-Optimization**: Safe rules-based optimization (kill zombies, clear caches)
- **Anomaly Detection**: ML-based detection of abnormal patterns
- **Predictive Alerts**: Proactive warnings before resource exhaustion
- **Service Health**: Auto-restart crashed services, detect hangs

### Enterprise-Grade
- **Audit Logging**: Track all optimizations with timestamps and results
- **Security**: JWT auth, API key management, encrypted communications
- **High Availability**: Redis caching, graceful degradation, failover support
- **Scalability**: Horizontal scaling, distributed agents, load-balanced APIs

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  React Dashboard                        │
│         Real-time WebSocket Updates + REST API          │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│         Express Backend (Central Optimizer Engine)      │
│  ├─ MetricsCollector    (5-10s interval)               │
│  ├─ OptimizationEngine  (Rules + ML)                   │
│  ├─ AlertManager        (Thresholds + Predictions)     │
│  ├─ JobQueue            (Bull + Redis)                 │
│  └─ APIGateway          (REST + WebSocket)             │
└──────────────────────┬──────────────────────────────────┘
                       │
      ┌────────────────┼────────────────┐
      │                │                │
  ┌───▼──┐         ┌───▼──┐         ┌──▼───┐
  │Agent │         │Agent │         │Agent │
  │Srv-1 │         │Srv-2 │         │Srv-N │
  └──────┘         └──────┘         └──────┘
  (Local)          (Remote)         (Remote)
  Collection       Collection       Collection
```

## 🚀 Quick Start

### Prerequisites
- Node.js 18+
- Docker & Docker Compose (for full stack)
- PostgreSQL 15+
- InfluxDB 2.7+
- Redis 7+

### Local Development (with Docker)
```bash
cd 'c:\Users\HP\OneDrive\Desktop\server optimizer'
npm install
npm run docker:up
npm run dev
```

### Manual Setup
```bash
# Install dependencies
npm install

# Configure environment
cp .env.example .env
# Edit .env with your settings

# Start backend
npm run dev

# In another terminal, start frontend
npm run frontend

# In another terminal, start local agent
npm run agent
```

## 📊 API Endpoints

### Health & Status
```
GET  /api/health              - System health status
GET  /api/version             - API version
```

### Metrics & Monitoring
```
GET  /api/metrics/servers     - List all monitored servers
GET  /api/metrics/:serverId   - Current metrics for server
GET  /api/metrics/:serverId/history?period=24h - Historical data
GET  /api/processes/:serverId - Top processes
```

### Optimization
```
POST /api/optimize/:serverId  - Trigger optimization
GET  /api/optimize/jobs       - Optimization job history
GET  /api/optimize/:jobId     - Job details & results
```

### Alerts
```
GET  /api/alerts              - Current alerts
POST /api/alerts/acknowledge  - Mark alert as read
GET  /api/alerts/history      - Alert history
```

### Configuration
```
GET  /api/config/thresholds   - Current alert thresholds
PUT  /api/config/thresholds   - Update thresholds
```

## 🔧 Configuration

Edit `.env` to customize:
- Alert thresholds (CPU, Memory, Disk %)
- Collection intervals (5-60 seconds)
- Optimization rules (enable/disable auto-fixes)
- Database connections
- Security (JWT secret, API keys)

## 📈 Real-World Optimizations

### Memory Management
- Kill zombie processes (processes in defunct state)
- Clear page caches safely
- Identify memory leaks
- OOM prevention alerts

### CPU Optimization
- Identify CPU-heavy processes
- Adjust process priority (nice/renice)
- Detect CPU hotspots
- Load balancing recommendations

### Disk Management
- Cleanup old logs (configurable age)
- Remove temporary files
- Identify large files/directories
- Disk usage alerts

### Network
- Identify bandwidth-heavy connections
- Detect connection leaks
- Monitor packet drops
- Network latency tracking

### Service Health
- Monitor critical services (DB, web server, etc.)
- Auto-restart failed services
- Detect service hangs
- Graceful shutdown/restart

## 📝 Logging

All actions are logged to:
- **Console**: Development output
- **File**: `logs/optimizer.log`
- **Database**: Audit table for compliance
- **AlertManager**: Critical events

## 🔒 Security

- **Authentication**: JWT tokens with 24h expiry
- **Authorization**: Role-based access control (RBAC)
- **Encryption**: HTTPS + TLS for transport
- **Rate Limiting**: 100 req/min per IP
- **Input Validation**: Joi schema validation
- **Audit Logging**: All modifications tracked

## 🧪 Testing

```bash
npm test                  # Run all tests
npm test -- --coverage   # With coverage report
npm run lint             # Lint code
```

## 📦 Deployment

### Docker
```bash
docker build -t server-optimizer .
docker run -p 5000:5000 --env-file .env server-optimizer
```

### Kubernetes
```bash
kubectl apply -f k8s/deployment.yaml
kubectl expose deployment server-optimizer --port=5000
```

## 📚 Documentation

- `/docs/ARCHITECTURE.md` - System design details
- `/docs/API.md` - Full API reference
- `/docs/DEPLOYMENT.md` - Production deployment guide
- `/docs/TROUBLESHOOTING.md` - Common issues & solutions

## 🤝 Contributing

1. Create feature branch: `git checkout -b feature/your-feature`
2. Make changes and test
3. Submit PR with description

## 📄 License

MIT

## 🆘 Support

For issues, create a GitHub issue with:
- System details (OS, Node version)
- Error logs
- Steps to reproduce
- Expected vs actual behavior
