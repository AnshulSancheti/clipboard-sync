#!/usr/bin/env python3
"""
Simple test script for clipboard client
Tests without UI for debugging
"""

import time
import sys
import pyperclip
import socketio
import requests
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64

# Configuration
SERVER_URL = "http://localhost:3000"

def derive_key(password: str) -> bytes:
    """Derive encryption key from password"""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b'clipboard-sync-salt',
        iterations=100000,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode()))

def encrypt_data(data: str, key: bytes) -> str:
    """Encrypt data"""
    f = Fernet(key)
    encrypted = f.encrypt(data.encode())
    return base64.b64encode(encrypted).decode()

def decrypt_data(encrypted_data: str, key: bytes) -> str:
    """Decrypt data"""
    data = base64.b64decode(encrypted_data)
    f = Fernet(key)
    decrypted = f.decrypt(data)
    return decrypted.decode()

def test_clipboard_read_write():
    """Test clipboard read/write"""
    print("🧪 Testing clipboard access...")
    
    try:
        # Write test
        test_text = "Hello from clipboard test!"
        pyperclip.copy(test_text)
        print(f"  ✅ Write: {test_text}")
        
        # Read test
        clipboard_content = pyperclip.paste()
        print(f"  ✅ Read: {clipboard_content}")
        
        if clipboard_content == test_text:
            print("  ✅ Clipboard read/write working!\n")
            return True
        else:
            print("  ❌ Clipboard content mismatch!\n")
            return False
    
    except Exception as e:
        print(f"  ❌ Clipboard error: {e}\n")
        return False

def test_server_connection():
    """Test server connection"""
    print("🧪 Testing server connection...")
    
    try:
        response = requests.get(f"{SERVER_URL}/health", timeout=3)
        response.raise_for_status()
        data = response.json()
        
        print(f"  ✅ Server is healthy")
        print(f"  📊 Active rooms: {data['activeRooms']}")
        print(f"  📊 Active devices: {data['activeDevices']}\n")
        return True
    
    except requests.exceptions.ConnectionError:
        print(f"  ❌ Cannot connect to server at {SERVER_URL}")
        print(f"  💡 Make sure server is running: npm start\n")
        return False
    
    except Exception as e:
        print(f"  ❌ Server error: {e}\n")
        return False

def test_pairing():
    """Test device pairing"""
    print("🧪 Testing device pairing...")
    
    try:
        # Generate pairing code
        response = requests.post(
            f"{SERVER_URL}/api/pairing/generate",
            json={'deviceName': 'Test Device', 'os': 'test'},
            timeout=5
        )
        response.raise_for_status()
        data = response.json()
        
        code = data['code']
        token = data['token']
        room_id = data['roomId']
        
        print(f"  ✅ Pairing code generated: {code}")
        print(f"  ✅ Room ID: {room_id}")
        print(f"  ✅ Token: {token[:20]}...\n")
        
        return {'code': code, 'token': token, 'room_id': room_id}
    
    except Exception as e:
        print(f"  ❌ Pairing error: {e}\n")
        return None

def test_websocket(token):
    """Test WebSocket connection"""
    print("🧪 Testing WebSocket connection...")
    
    try:
        sio = socketio.Client()
        connected = False
        
        @sio.event
        def connect():
            nonlocal connected
            connected = True
            print("  ✅ WebSocket connected!")
        
        @sio.event
        def connect_error(data):
            print(f"  ❌ Connection error: {data}")
        
        @sio.on('room_state')
        def on_room_state(data):
            print(f"  📊 Room has {len(data.get('devices', []))} device(s)")
        
        # Connect
        sio.connect(
            SERVER_URL,
            auth={'token': token},
            transports=['websocket']
        )
        
        # Wait for connection
        time.sleep(2)
        
        if connected:
            print("  ✅ WebSocket test passed!\n")
            sio.disconnect()
            return True
        else:
            print("  ❌ Failed to connect\n")
            return False
    
    except Exception as e:
        print(f"  ❌ WebSocket error: {e}\n")
        return False

def test_encryption(room_id):
    """Test encryption/decryption"""
    print("🧪 Testing encryption...")
    
    try:
        # Derive key
        key = derive_key(room_id)
        
        # Test data
        original = "Secret clipboard data! 🔒"
        
        # Encrypt
        encrypted = encrypt_data(original, key)
        print(f"  ✅ Encrypted: {encrypted[:40]}...")
        
        # Decrypt
        decrypted = decrypt_data(encrypted, key)
        print(f"  ✅ Decrypted: {decrypted}")
        
        if decrypted == original:
            print("  ✅ Encryption test passed!\n")
            return True
        else:
            print("  ❌ Decryption mismatch!\n")
            return False
    
    except Exception as e:
        print(f"  ❌ Encryption error: {e}\n")
        return False

def test_full_sync():
    """Test full clipboard sync flow"""
    print("🧪 Testing full clipboard sync flow...")
    
    pairing = test_pairing()
    if not pairing:
        return False
    
    token = pairing['token']
    room_id = pairing['room_id']
    key = derive_key(room_id)
    
    try:
        # Setup Socket.IO
        sio = socketio.Client()
        received_update = False
        
        @sio.event
        def connect():
            print("  ✅ Connected to server")
        
        @sio.on('clipboard_update')
        def on_clipboard_update(data):
            nonlocal received_update
            received_update = True
            
            # Decrypt
            decrypted = decrypt_data(data['encryptedData'], key)
            print(f"  ✅ Received clipboard update: {decrypted}")
        
        @sio.on('clipboard_ack')
        def on_ack(data):
            print(f"  ✅ Server acknowledged update (v{data['version']})")
        
        # Connect
        sio.connect(SERVER_URL, auth={'token': token})
        time.sleep(1)
        
        # Send clipboard update
        test_text = "Test clipboard sync! 📋"
        encrypted = encrypt_data(test_text, key)
        
        print(f"  📤 Sending clipboard: {test_text}")
        sio.emit('clipboard_update', {
            'contentType': 'text',
            'encryptedData': encrypted,
            'timestamp': int(time.time() * 1000),
            'version': 1
        })
        
        # Wait for response
        time.sleep(2)
        
        sio.disconnect()
        
        print("  ✅ Full sync test completed!\n")
        return True
    
    except Exception as e:
        print(f"  ❌ Sync test error: {e}\n")
        return False

def main():
    """Run all tests"""
    print("""
╔════════════════════════════════════════╗
║  🧪 Clipboard Client Test Suite       ║
╚════════════════════════════════════════╝
""")
    
    tests = [
        ("Clipboard Access", test_clipboard_read_write),
        ("Server Connection", test_server_connection),
    ]
    
    # Run basic tests
    passed = 0
    for name, test_func in tests:
        if test_func():
            passed += 1
        else:
            print(f"❌ {name} failed - stopping tests\n")
            return
    
    # Get pairing data for remaining tests
    pairing = test_pairing()