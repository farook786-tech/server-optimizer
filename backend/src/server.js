import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import dotenv from 'dotenv';
import { fileURLToPath } from 'url';
import { dirname } from 'path';
import logger from './utils/logger.js';
import MetricsCollector from './collectors/MetricsCollector.js';
import OptimizationEngine from './optimizers/OptimizationEngine.js';
import AlertManager from './alerts/AlertManager.js';
import setupRoutes from './api/routes.js';
import { WebSocketServer } from 'ws';
import http from 'http';

dotenv.config();

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const app = express();
const port = process.env.PORT || 5000;

// Middleware
app.use(helmet());
app.use(cors());
app.use(express.json());
app.use(express.urlencoded({ extended: true }));

// Request logging middleware
app.use((req, res, next) => {
  logger.info(`${req.method} ${req.path}`);
  next();
});

// Initialize core systems
const metricsCollector = new MetricsCollector();
const optimizationEngine = new OptimizationEngine();
const alertManager = new AlertManager();

// Store instances globally for access in routes
app.locals.metricsCollector = metricsCollector;
app.locals.optimizationEngine = optimizationEngine;
app.locals.alertManager = alertManager;

// Setup routes
setupRoutes(app);

// Health check endpoint
app.get('/api/health', (req, res) => {
  res.json({
    status: 'healthy',
    timestamp: new Date().toISOString(),
    uptime: process.uptime(),
    version: '1.0.0',
  });
});

// Error handling middleware
app.use((err, req, res, next) => {
  logger.error('Request error:', err);
  res.status(err.status || 500).json({
    error: err.message || 'Internal Server Error',
    path: req.path,
    timestamp: new Date().toISOString(),
  });
});

// HTTP server for WebSocket support
const server = http.createServer(app);

// WebSocket setup for real-time updates
const wss = new WebSocketServer({ server });

wss.on('connection', (ws) => {
  logger.info('WebSocket client connected');
  
  // Send initial server list
  ws.send(JSON.stringify({
    type: 'init',
    servers: metricsCollector.getServers(),
    timestamp: new Date().toISOString(),
  }));

  ws.on('close', () => {
    logger.info('WebSocket client disconnected');
  });
});

// Attach WebSocket to app for route access
app.locals.wss = wss;

// Start metrics collection
metricsCollector.start();
logger.info('Metrics collector started');

// Start alert manager
alertManager.start();
logger.info('Alert manager started');

// Broadcast metrics to WebSocket clients every 5 seconds
setInterval(() => {
  const metrics = metricsCollector.getLatestMetrics();
  wss.clients.forEach((client) => {
    if (client.readyState === 1) { // WebSocket.OPEN
      client.send(JSON.stringify({
        type: 'metrics',
        data: metrics,
        timestamp: new Date().toISOString(),
      }));
    }
  });
}, 5000);

// Start server
server.listen(port, () => {
  logger.info(`✅ Server Optimizer running on port ${port}`);
  logger.info(`📊 Dashboard: http://localhost:${port}`);
  logger.info(`🔗 API: http://localhost:${port}/api`);
});

// Graceful shutdown
process.on('SIGINT', async () => {
  logger.info('Shutting down gracefully...');
  metricsCollector.stop();
  alertManager.stop();
  wss.clients.forEach((client) => client.close());
  server.close(() => {
    logger.info('Server closed');
    process.exit(0);
  });
});

export default app;
