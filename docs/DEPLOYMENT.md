# Deployment Guide

## Local Development

### Prerequisites
- Node.js 18+
- npm or yarn

### Setup
```bash
# Install dependencies
npm install

# Copy and configure environment
cp .env.example .env
# Edit .env as needed

# Start backend
npm run dev

# In another terminal, start frontend
cd frontend && npm install && npm start

# In another terminal (optional), start agent
npm run agent
```

Visit: http://localhost:3000

## Docker Deployment

### Single Container
```bash
# Build image
docker build -t server-optimizer .

# Run container
docker run -p 5000:5000 \
  -e NODE_ENV=production \
  -e DATABASE_URL=postgresql://... \
  server-optimizer
```

### Docker Compose (Full Stack)
```bash
# Start all services (PostgreSQL, InfluxDB, Redis, Backend)
npm run docker:up

# Check status
docker-compose ps

# View logs
docker-compose logs -f backend

# Stop
npm run docker:down
```

## Production Deployment

### With PM2
```bash
# Install PM2 globally
npm install -g pm2

# Start application
pm2 start backend/src/server.js --name "server-optimizer"

# Restart on reboot
pm2 startup
pm2 save

# Monitor
pm2 monit
```

### With Systemd
```bash
# Create /etc/systemd/system/server-optimizer.service
[Unit]
Description=Server Optimizer
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/server-optimizer
ExecStart=/usr/bin/node backend/src/server.js
Restart=always

[Install]
WantedBy=multi-user.target

# Enable and start
systemctl enable server-optimizer
systemctl start server-optimizer
```

### With Nginx (Reverse Proxy)
```nginx
upstream server_optimizer {
  server localhost:5000;
}

server {
  listen 80;
  server_name optimizer.example.com;

  # Redirect to HTTPS
  return 301 https://$server_name$request_uri;
}

server {
  listen 443 ssl http2;
  server_name optimizer.example.com;

  ssl_certificate /path/to/cert.pem;
  ssl_certificate_key /path/to/key.pem;

  location / {
    proxy_pass http://server_optimizer;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
  }
}
```

## Kubernetes Deployment

### Deployment YAML
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: server-optimizer
spec:
  replicas: 2
  selector:
    matchLabels:
      app: server-optimizer
  template:
    metadata:
      labels:
        app: server-optimizer
    spec:
      containers:
      - name: server-optimizer
        image: server-optimizer:latest
        ports:
        - containerPort: 5000
        env:
        - name: NODE_ENV
          value: "production"
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: db-secret
              key: url
        resources:
          requests:
            memory: "256Mi"
            cpu: "100m"
          limits:
            memory: "512Mi"
            cpu: "500m"
---
apiVersion: v1
kind: Service
metadata:
  name: server-optimizer
spec:
  selector:
    app: server-optimizer
  ports:
  - protocol: TCP
    port: 80
    targetPort: 5000
  type: LoadBalancer
```

## Agent Deployment

### On Remote Servers
```bash
# Copy agent.js to /opt/server-agent/
scp agents/src/agent.js user@remote:/opt/server-agent/

# SSH to remote
ssh user@remote

# Install dependencies
cd /opt/server-agent
npm install systeminformation dotenv

# Create .env
echo "AGENT_ID=server-prod-01" > .env
echo "SERVER_URL=https://optimizer.example.com" >> .env

# Start with PM2
pm2 start agent.js --name "server-agent"
pm2 startup
pm2 save
```

## Monitoring & Logs

### Logs Location
```
logs/
├── combined.log      # All logs
├── error.log         # Errors only
└── optimizer.log     # Application logs
```

### Tail Logs
```bash
tail -f logs/combined.log
```

### Log Rotation
Use logrotate:
```
/opt/server-optimizer/logs/*.log {
  daily
  rotate 14
  compress
  delaycompress
  notifempty
  create 0640 www-data www-data
}
```

## Database Setup

### PostgreSQL
```bash
# Create database
createdb server_optimizer

# Create tables (manual)
psql server_optimizer < schema.sql
```

### InfluxDB
```bash
# Create database
influx -execute "CREATE DATABASE server_metrics"
```

## Security Checklist

- [ ] Change all default passwords
- [ ] Enable HTTPS/TLS
- [ ] Configure firewall
- [ ] Set strong JWT secret
- [ ] Enable rate limiting
- [ ] Regular backups
- [ ] Monitor logs for anomalies
- [ ] Keep Node.js updated
- [ ] Keep dependencies updated: `npm audit fix`

## Performance Tuning

### Node.js
```bash
# Increase file descriptors
ulimit -n 65536

# Set memory limit
NODE_OPTIONS="--max-old-space-size=2048"
```

### Database Connection Pool
```javascript
// In config
connectionPool: {
  min: 2,
  max: 10,
  idleTimeoutMillis: 30000,
}
```

## Scaling

### Horizontal Scaling
1. Run multiple instances behind load balancer
2. Use shared database (PostgreSQL, InfluxDB)
3. Use sticky sessions for WebSocket

### Vertical Scaling
- Increase Node.js memory
- Upgrade server hardware
- Optimize queries

## Backup & Recovery

### Backup Strategy
```bash
# Daily backup of configurations
0 2 * * * tar -czf /backup/optimizer-$(date +%Y%m%d).tar.gz /opt/server-optimizer/

# Database backup
0 3 * * * pg_dump server_optimizer | gzip > /backup/db-$(date +%Y%m%d).sql.gz
```

### Recovery
```bash
# Restore from backup
tar -xzf /backup/optimizer-20260603.tar.gz
npm install
psql server_optimizer < /backup/db-20260603.sql
```

## Troubleshooting

### Port Already in Use
```bash
# Find process
lsof -i :5000

# Kill process
kill -9 <PID>
```

### High Memory Usage
```bash
# Increase Node.js memory limit
NODE_OPTIONS="--max-old-space-size=4096"

# Reduce collection interval if collecting too often
METRICS_COLLECTION_INTERVAL=10000
```

### Database Connection Failed
```bash
# Test connection
psql -h localhost -U optimizer -d server_optimizer

# Check environment variables
echo $DATABASE_URL
```

## Upgrade Path

### From 1.0 to 1.1
```bash
# Backup current data
npm run backup

# Update code
git pull origin main
npm install

# Run migrations
npm run migrate

# Restart
npm run start
```
