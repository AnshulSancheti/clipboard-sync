// server.js - Main server entry point
const express = require('express');
const http = require('http');
const { Server } = require('socket.io');
const cors = require('cors');
const jwt = require('jsonwebtoken');
const crypto = require('crypto');

// Configuration
const PORT = process.env.PORT || 3000;
const JWT_SECRET = process.env.JWT_SECRET || crypto.randomBytes(32).toString('hex');
const PAIRING_CODE_EXPIRY = 5 * 60 * 1000; // 5 minutes

// Initialize Express and Socket.IO
const app = express();
const server = http.createServer(app);
const io = new Server(server, {
  cors: {
    origin: "*", // For hackathon - restrict in production
    methods: ["GET", "POST"]
  },
  pingTimeout: 60000,
  pingInterval: 25000
});

// Middleware
app.use(cors());
app.use(express.json());

// =====================================================
// DATA STORES (In-memory for hackathon - use Redis in production)
// =====================================================

// Store active pairing codes
// Format: { code: { roomId, createdAt, devices: [] } }
const pairingCodes = new Map();

// Store active rooms
// Format: { roomId: { devices: Set, clipboardVersion: 0, lastUpdate: {} } }
const rooms = new Map();

// Store device information
// Format: { deviceId: { socketId, roomId, name, os, online } }
const devices = new Map();

// Store socket to device mapping
const socketToDevice = new Map();

// =====================================================
// UTILITY FUNCTIONS
// =====================================================

/**
 * Generate a random 6-character pairing code (ABC-123 format)
 */
function generatePairingCode() {
  const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const numbers = '0123456789';
  
  const letterPart = Array(3).fill(0)
    .map(() => letters[Math.floor(Math.random() * letters.length)])
    .join('');
  
  const numberPart = Array(3).fill(0)
    .map(() => numbers[Math.floor(Math.random() * numbers.length)])
    .join('');
  
  return `${letterPart}-${numberPart}`;
}

/**
 * Generate a unique room ID
 */
function generateRoomId() {
  return `room_${crypto.randomBytes(16).toString('hex')}`;
}

/**
 * Generate a unique device ID
 */
function generateDeviceId() {
  return `device_${crypto.randomBytes(8).toString('hex')}`;
}

/**
 * Create JWT token for device authentication
 */
function createToken(deviceId, roomId) {
  return jwt.sign(
    { deviceId, roomId },
    JWT_SECRET,
    { expiresIn: '30d' }
  );
}

/**
 * Verify JWT token
 */
function verifyToken(token) {
  try {
    return jwt.verify(token, JWT_SECRET);
  } catch (error) {
    return null;
  }
}

/**
 * Clean up expired pairing codes
 */
function cleanupExpiredCodes() {
  const now = Date.now();
  for (const [code, data] of pairingCodes.entries()) {
    if (now - data.createdAt > PAIRING_CODE_EXPIRY) {
      pairingCodes.delete(code);
      console.log(`🧹 Cleaned up expired pairing code: ${code}`);
    }
  }
}

// Run cleanup every minute
setInterval(cleanupExpiredCodes, 60000);

// =====================================================
// REST API ENDPOINTS
// =====================================================

/**
 * Health check endpoint
 */
app.get('/health', (req, res) => {
  res.json({
    status: 'healthy',
    uptime: process.uptime(),
    activeRooms: rooms.size,
    activeDevices: devices.size,
    activePairingCodes: pairingCodes.size
  });
});

/**
 * Generate a new pairing code
 * POST /api/pairing/generate
 * Body: { deviceName: string, os: string }
 */
app.post('/api/pairing/generate', (req, res) => {
  const { deviceName, os } = req.body;
  
  if (!deviceName || !os) {
    return res.status(400).json({ error: 'deviceName and os are required' });
  }
  
  // Generate unique pairing code
  let code;
  do {
    code = generatePairingCode();
  } while (pairingCodes.has(code));
  
  // Create new room for this pairing session
  const roomId = generateRoomId();
  const deviceId = generateDeviceId();
  
  // Store pairing code
  pairingCodes.set(code, {
    roomId,
    createdAt: Date.now(),
    initiatorDevice: { deviceId, deviceName, os }
  });
  
  // Create room
  rooms.set(roomId, {
    devices: new Set([deviceId]),
    clipboardVersion: 0,
    lastUpdate: null
  });
  
  // Store device
  devices.set(deviceId, {
    deviceId,
    roomId,
    name: deviceName,
    os,
    online: false
  });
  
  // Generate token
  const token = createToken(deviceId, roomId);
  
  console.log(`🔑 Generated pairing code: ${code} for room: ${roomId}`);
  
  res.json({
    code,
    deviceId,
    roomId,
    token,
    expiresIn: PAIRING_CODE_EXPIRY
  });
});

/**
 * Join a room using pairing code
 * POST /api/pairing/join
 * Body: { code: string, deviceName: string, os: string }
 */
app.post('/api/pairing/join', (req, res) => {
  const { code, deviceName, os } = req.body;
  
  if (!code || !deviceName || !os) {
    return res.status(400).json({ error: 'code, deviceName and os are required' });
  }
  
  // Check if pairing code exists
  const pairingData = pairingCodes.get(code.toUpperCase());
  
  if (!pairingData) {
    return res.status(404).json({ error: 'Invalid or expired pairing code' });
  }
  
  // Check if code is expired
  if (Date.now() - pairingData.createdAt > PAIRING_CODE_EXPIRY) {
    pairingCodes.delete(code);
    return res.status(410).json({ error: 'Pairing code has expired' });
  }
  
  const { roomId } = pairingData;
  const deviceId = generateDeviceId();
  
  // Add device to room
  const room = rooms.get(roomId);
  room.devices.add(deviceId);
  
  // Store device
  devices.set(deviceId, {
    deviceId,
    roomId,
    name: deviceName,
    os,
    online: false
  });
  
  // Generate token
  const token = createToken(deviceId, roomId);
  
  console.log(`✅ Device ${deviceId} (${deviceName}) joined room: ${roomId}`);
  
  res.json({
    deviceId,
    roomId,
    token,
    message: 'Successfully paired!'
  });
});

/**
 * Get room information
 * GET /api/room/:roomId
 * Headers: { Authorization: Bearer <token> }
 */
app.get('/api/room/:roomId', (req, res) => {
  const token = req.headers.authorization?.replace('Bearer ', '');
  
  if (!token) {
    return res.status(401).json({ error: 'No token provided' });
  }
  
  const decoded = verifyToken(token);
  if (!decoded || decoded.roomId !== req.params.roomId) {
    return res.status(403).json({ error: 'Invalid token or unauthorized' });
  }
  
  const room = rooms.get(req.params.roomId);
  
  if (!room) {
    return res.status(404).json({ error: 'Room not found' });
  }
  
  // Get device details
  const deviceList = Array.from(room.devices).map(deviceId => {
    const device = devices.get(deviceId);
    return {
      deviceId: device.deviceId,
      name: device.name,
      os: device.os,
      online: device.online
    };
  });
  
  res.json({
    roomId: req.params.roomId,
    devices: deviceList,
    clipboardVersion: room.clipboardVersion
  });
});

// =====================================================
// WEBSOCKET CONNECTION HANDLING
// =====================================================

/**
 * Middleware to authenticate WebSocket connections
 */
io.use((socket, next) => {
  const token = socket.handshake.auth.token;
  
  if (!token) {
    return next(new Error('Authentication token required'));
  }
  
  const decoded = verifyToken(token);
  
  if (!decoded) {
    return next(new Error('Invalid or expired token'));
  }
  
  // Attach device info to socket
  socket.deviceId = decoded.deviceId;
  socket.roomId = decoded.roomId;
  
  next();
});

/**
 * Handle WebSocket connections
 */
io.on('connection', (socket) => {
  const { deviceId, roomId } = socket;
  
  console.log(`🔌 Device connected: ${deviceId} (Socket: ${socket.id})`);
  
  // Update device status
  const device = devices.get(deviceId);
  if (device) {
    device.online = true;
    device.socketId = socket.id;
  }
  
  // Map socket to device
  socketToDevice.set(socket.id, deviceId);
  
  // Join the room
  socket.join(roomId);
  
  // Notify other devices in the room
  socket.to(roomId).emit('device_status_changed', {
    deviceId,
    online: true,
    name: device?.name,
    os: device?.os
  });
  
  // Send current room state to the newly connected device
  const room = rooms.get(roomId);
  if (room) {
    const deviceList = Array.from(room.devices)
      .filter(id => id !== deviceId)
      .map(id => {
        const d = devices.get(id);
        return {
          deviceId: d.deviceId,
          name: d.name,
          os: d.os,
          online: d.online
        };
      });
    
    socket.emit('room_state', {
      devices: deviceList,
      clipboardVersion: room.clipboardVersion,
      lastUpdate: room.lastUpdate
    });
  }
  
  // =====================================================
  // CLIPBOARD UPDATE HANDLER
  // =====================================================
  socket.on('clipboard_update', (data) => {
    const { contentType, encryptedData, timestamp, version } = data;
    
    console.log(`📋 Clipboard update from ${deviceId} (v${version})`);
    
    const room = rooms.get(roomId);
    
    if (!room) {
      socket.emit('error', { message: 'Room not found' });
      return;
    }
    
    // Update room clipboard version
    room.clipboardVersion = version;
    room.lastUpdate = {
      deviceId,
      contentType,
      encryptedData,
      timestamp,
      version
    };
    
    // Broadcast to all other devices in the room
    socket.to(roomId).emit('clipboard_update', {
      fromDevice: deviceId,
      contentType,
      encryptedData,
      timestamp,
      version
    });
    
    // Send acknowledgment
    socket.emit('clipboard_ack', {
      version,
      timestamp: Date.now()
    });
  });
  
  // =====================================================
  // HEARTBEAT HANDLER
  // =====================================================
  socket.on('heartbeat', () => {
    socket.emit('heartbeat_ack', { timestamp: Date.now() });
  });
  
  // =====================================================
  // REQUEST DEVICE LIST
  // =====================================================
  socket.on('request_devices', () => {
    const room = rooms.get(roomId);
    if (room) {
      const deviceList = Array.from(room.devices).map(id => {
        const d = devices.get(id);
        return {
          deviceId: d.deviceId,
          name: d.name,
          os: d.os,
          online: d.online
        };
      });
      
      socket.emit('device_list', { devices: deviceList });
    }
  });
  
  // =====================================================
  // DISCONNECTION HANDLER
  // =====================================================
  socket.on('disconnect', () => {
    console.log(`🔌 Device disconnected: ${deviceId} (Socket: ${socket.id})`);
    
    // Update device status
    const device = devices.get(deviceId);
    if (device) {
      device.online = false;
      device.socketId = null;
    }
    
    // Remove socket mapping
    socketToDevice.delete(socket.id);
    
    // Notify other devices
    socket.to(roomId).emit('device_status_changed', {
      deviceId,
      online: false,
      name: device?.name,
      os: device?.os
    });
  });
  
  // =====================================================
  // ERROR HANDLER
  // =====================================================
  socket.on('error', (error) => {
    console.error(`❌ Socket error for ${deviceId}:`, error);
  });
});

// =====================================================
// START SERVER
// =====================================================

server.listen(PORT, () => {
  console.log(`
╔═══════════════════════════════════════════════════╗
║  🚀 Universal Clipboard Server is running!       ║
║                                                  ║
║  📡 Server: http://localhost:${PORT}             ║
║  🔌 WebSocket: ws://localhost:${PORT}            ║
║  🔐 JWT Secret: ${JWT_SECRET.substring(0, 16)}   ║
║                                                   ║
║  Ready to sync clipboards! 📋                    ║
╚═══════════════════════════════════════════════════╝
  `);
});

// Graceful shutdown
process.on('SIGTERM', () => {
  console.log('🛑 SIGTERM signal received: closing HTTP server');
  server.close(() => {
    console.log('✅ HTTP server closed');
    process.exit(0);
  });
});

process.on('SIGINT', () => {
  console.log('\n🛑 SIGINT signal received: closing HTTP server');
  server.close(() => {
    console.log('✅ HTTP server closed');
    process.exit(0);
  });
});