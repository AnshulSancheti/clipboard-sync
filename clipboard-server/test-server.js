// test-server.js
// Simple test script to verify server functionality
// Run with: node test-server.js

const io = require('socket.io-client');
const axios = require('axios');

const SERVER_URL = 'http://localhost:3000';

// Colors for console output
const colors = {
  reset: '\x1b[0m',
  green: '\x1b[32m',
  red: '\x1b[31m',
  yellow: '\x1b[33m',
  blue: '\x1b[34m',
  cyan: '\x1b[36m'
};

function log(message, color = 'reset') {
  console.log(`${colors[color]}${message}${colors.reset}`);
}

async function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function testServer() {
  log('\n🧪 Starting Universal Clipboard Server Tests\n', 'cyan');
  
  try {
    // Test 1: Health Check
    log('📊 Test 1: Health Check', 'yellow');
    const healthResponse = await axios.get(`${SERVER_URL}/health`);
    log(`✅ Server is healthy!`, 'green');
    log(`   Active rooms: ${healthResponse.data.activeRooms}`, 'blue');
    log(`   Active devices: ${healthResponse.data.activeDevices}\n`, 'blue');
    
    // Test 2: Generate Pairing Code (Device A)
    log('📱 Test 2: Generate Pairing Code (Device A)', 'yellow');
    const deviceAResponse = await axios.post(`${SERVER_URL}/api/pairing/generate`, {
      deviceName: 'Test Laptop',
      os: 'Linux'
    });
    
    const { code, token: tokenA, deviceId: deviceA, roomId } = deviceAResponse.data;
    log(`✅ Pairing code generated: ${code}`, 'green');
    log(`   Device ID: ${deviceA}`, 'blue');
    log(`   Room ID: ${roomId}`, 'blue');
    log(`   Token: ${tokenA.substring(0, 20)}...\n`, 'blue');
    
    // Test 3: Join with Pairing Code (Device B)
    log('📱 Test 3: Join Room (Device B)', 'yellow');
    await sleep(1000); // Wait a bit before joining
    
    const deviceBResponse = await axios.post(`${SERVER_URL}/api/pairing/join`, {
      code: code,
      deviceName: 'Test Phone',
      os: 'Android'
    });
    
    const { token: tokenB, deviceId: deviceB } = deviceBResponse.data;
    log(`✅ Device B joined successfully!`, 'green');
    log(`   Device ID: ${deviceB}`, 'blue');
    log(`   Token: ${tokenB.substring(0, 20)}...\n`, 'blue');
    
    // Test 4: Get Room Info
    log('🏠 Test 4: Get Room Information', 'yellow');
    const roomResponse = await axios.get(`${SERVER_URL}/api/room/${roomId}`, {
      headers: { Authorization: `Bearer ${tokenA}` }
    });
    
    log(`✅ Room information retrieved:`, 'green');
    log(`   Devices in room: ${roomResponse.data.devices.length}`, 'blue');
    roomResponse.data.devices.forEach(device => {
      log(`   - ${device.name} (${device.os}) - ${device.online ? 'Online' : 'Offline'}`, 'blue');
    });
    log('');
    
    // Test 5: WebSocket Connection (Device A)
    log('🔌 Test 5: WebSocket Connections', 'yellow');
    
    const socketA = io(SERVER_URL, {
      auth: { token: tokenA }
    });
    
    const socketB = io(SERVER_URL, {
      auth: { token: tokenB }
    });
    
    // Wait for connections
    await new Promise((resolve) => {
      let connectedCount = 0;
      
      socketA.on('connect', () => {
        log(`✅ Device A connected (Socket ID: ${socketA.id})`, 'green');
        connectedCount++;
        if (connectedCount === 2) resolve();
      });
      
      socketB.on('connect', () => {
        log(`✅ Device B connected (Socket ID: ${socketB.id})`, 'green');
        connectedCount++;
        if (connectedCount === 2) resolve();
      });
    });
    
    log('');
    
    // Test 6: Clipboard Sync
    log('📋 Test 6: Clipboard Synchronization', 'yellow');
    
    // Set up listener on Device B
    socketB.on('clipboard_update', (data) => {
      log(`✅ Device B received clipboard update!`, 'green');
      log(`   From: ${data.fromDevice}`, 'blue');
      log(`   Content Type: ${data.contentType}`, 'blue');
      log(`   Data: ${data.encryptedData}`, 'blue');
      log(`   Version: ${data.version}`, 'blue');
      log(`   Timestamp: ${new Date(data.timestamp).toISOString()}\n`, 'blue');
    });
    
    // Device A sends clipboard update
    await sleep(1000);
    log(`📤 Device A sending clipboard update...`, 'yellow');
    
    socketA.emit('clipboard_update', {
      contentType: 'text',
      encryptedData: 'dGVzdF9lbmNyeXB0ZWRfZGF0YQ==', // base64 encoded "test_encrypted_data"
      timestamp: Date.now(),
      version: 1
    });
    
    // Wait for acknowledgment
    await new Promise((resolve) => {
      socketA.on('clipboard_ack', (data) => {
        log(`✅ Device A received acknowledgment`, 'green');
        log(`   Version: ${data.version}`, 'blue');
        log(`   Server Timestamp: ${new Date(data.timestamp).toISOString()}\n`, 'blue');
        resolve();
      });
    });
    
    // Give time for Device B to receive
    await sleep(1000);
    
    // Test 7: Device Status Changes
    log('📊 Test 7: Device Status Changes', 'yellow');
    
    socketA.on('device_status_changed', (data) => {
      log(`🔔 Device A notified: ${data.name} is now ${data.online ? 'online' : 'offline'}`, 'cyan');
    });
    
    log(`📤 Disconnecting Device B...`, 'yellow');
    socketB.disconnect();
    
    await sleep(1000);
    
    // Test 8: Heartbeat
    log('\n💓 Test 8: Heartbeat', 'yellow');
    
    socketA.emit('heartbeat');
    
    await new Promise((resolve) => {
      socketA.on('heartbeat_ack', (data) => {
        log(`✅ Heartbeat acknowledged`, 'green');
        log(`   Server Timestamp: ${new Date(data.timestamp).toISOString()}\n`, 'blue');
        resolve();
      });
    });
    
    // Clean up
    log('🧹 Cleaning up...', 'yellow');
    socketA.disconnect();
    
    await sleep(500);
    
    log('\n🎉 All tests passed successfully!\n', 'green');
    
    // Final health check
    const finalHealth = await axios.get(`${SERVER_URL}/health`);
    log('📊 Final Server Stats:', 'cyan');
    log(`   Active rooms: ${finalHealth.data.activeRooms}`, 'blue');
    log(`   Active devices: ${finalHealth.data.activeDevices}`, 'blue');
    log(`   Uptime: ${finalHealth.data.uptime.toFixed(2)}s\n`, 'blue');
    
    process.exit(0);
    
  } catch (error) {
    log(`\n❌ Test failed: ${error.message}`, 'red');
    if (error.response) {
      log(`   Status: ${error.response.status}`, 'red');
      log(`   Data: ${JSON.stringify(error.response.data, null, 2)}`, 'red');
    }
    process.exit(1);
  }
}

// Check if server is running
async function checkServer() {
  try {
    await axios.get(`${SERVER_URL}/health`, { timeout: 3000 });
    return true;
  } catch (error) {
    return false;
  }
}

// Main execution
(async () => {
  const serverRunning = await checkServer();
  
  if (!serverRunning) {
    log('\n❌ Server is not running!', 'red');
    log('   Please start the server first with: npm start\n', 'yellow');
    process.exit(1);
  }
  
  await testServer();
})();