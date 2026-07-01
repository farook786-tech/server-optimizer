import si from 'systeminformation';
import http from 'http';
import dotenv from 'dotenv';

dotenv.config();

const AGENT_ID = process.env.AGENT_ID || 'server-001';
const SERVER_URL = process.env.SERVER_URL || 'http://localhost:5000';
const HEARTBEAT_INTERVAL = parseInt(process.env.HEARTBEAT_INTERVAL || 10000);

class ServerAgent {
  constructor() {
    this.agentId = AGENT_ID;
    this.serverUrl = SERVER_URL;
    this.isRunning = false;
    console.log(`🤖 Agent initialized: ${this.agentId}`);
  }

  async start() {
    this.isRunning = true;
    console.log(`✅ Server Agent starting...`);
    
    // Send heartbeat every interval
    setInterval(() => {
      this.sendHeartbeat();
    }, HEARTBEAT_INTERVAL);

    // Initial heartbeat
    await this.sendHeartbeat();
  }

  async sendHeartbeat() {
    try {
      const metrics = await this.collectLocalMetrics();
      
      const payload = {
        agentId: this.agentId,
        timestamp: new Date().toISOString(),
        metrics,
        status: 'healthy',
      };

      // Send to central server
      await this.post('/api/agents/heartbeat', payload);
      console.log(`💓 Heartbeat sent to ${this.serverUrl}`);
    } catch (error) {
      console.error('Heartbeat failed:', error.message);
    }
  }

  async collectLocalMetrics() {
    try {
      const cpu = await si.currentLoad();
      const mem = await si.mem();
      const disk = await si.fsSize();
      
      return {
        cpu: cpu.currentLoad,
        memory: (mem.used / mem.total) * 100,
        disk: disk.map(d => ({
          mount: d.mount,
          percentUsed: (d.used / d.size) * 100,
        })),
      };
    } catch (error) {
      console.error('Metrics collection error:', error);
      return null;
    }
  }

  async post(endpoint, data) {
    return new Promise((resolve, reject) => {
      const url = new URL(this.serverUrl + endpoint);
      const options = {
        hostname: url.hostname,
        port: url.port || 80,
        path: url.pathname + url.search,
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
      };

      const req = http.request(options, (res) => {
        let body = '';
        res.on('data', (chunk) => { body += chunk; });
        res.on('end', () => {
          if (res.statusCode === 200 || res.statusCode === 201) {
            resolve(JSON.parse(body));
          } else {
            reject(new Error(`HTTP ${res.statusCode}`));
          }
        });
      });

      req.on('error', reject);
      req.write(JSON.stringify(data));
      req.end();
    });
  }

  async stop() {
    this.isRunning = false;
    console.log('👋 Agent stopped');
  }
}

const agent = new ServerAgent();
agent.start();

process.on('SIGINT', async () => {
  console.log('\nShutting down agent...');
  await agent.stop();
  process.exit(0);
});
