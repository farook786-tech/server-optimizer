FROM node:18-alpine

WORKDIR /app

# Copy package files
COPY package*.json ./
COPY backend/package*.json ./backend/ 2>/dev/null || true
COPY frontend/package*.json ./frontend/ 2>/dev/null || true

# Install dependencies
RUN npm install --production

# Copy source code
COPY backend ./backend
COPY agents ./agents

# Expose port
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD node -e "require('http').get('http://localhost:5000/api/health', (r) => {if (r.statusCode !== 200) throw new Error(r.statusCode)})"

# Start server
CMD ["node", "backend/src/server.js"]
