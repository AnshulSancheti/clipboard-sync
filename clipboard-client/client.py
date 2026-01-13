#!/usr/bin/env python3
"""
Universal Clipboard Desktop Client
Main application entry point
"""

import sys
import os
import json
import time
import threading
import base64
from pathlib import Path

import pyperclip
import socketio
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import requests

# Import UI components
from ui_manager import UIManager


class ClipboardClient:
    """Main clipboard sync client"""
    
    def __init__(self):
        self.config_dir = Path.home() / ".clipboard-sync"
        self.config_file = self.config_dir / "config.json"
        self.config_dir.mkdir(exist_ok=True)
        
        # Configuration
        self.server_url = "http://localhost:3000"
        self.device_name = None
        self.device_id = None
        self.room_id = None
        self.token = None
        self.encryption_key = None
        
        # State
        self.connected = False
        self.sync_enabled = True
        self.last_clipboard_content = ""
        self.clipboard_version = 0
        self.is_running = False
        
        # Socket.IO client
        self.sio = socketio.Client(
            reconnection=True,
            reconnection_attempts=0,  # Infinite
            reconnection_delay=1,
            reconnection_delay_max=5,
            logger=False,
            engineio_logger=False
        )
        
        # UI Manager
        self.ui = UIManager(self)
        
        # Setup socket.io event handlers
        self._setup_socket_handlers()
        
        # Load saved configuration
        self.load_config()
    
    def _setup_socket_handlers(self):
        """Setup Socket.IO event handlers"""
        
        @self.sio.event
        def connect():
            self.connected = True
            print("✅ Connected to server")
            self.ui.update_status(True)
            self.ui.show_notification("Connected", "Clipboard sync is active")
        
        @self.sio.event
        def disconnect():
            self.connected = False
            print("🔌 Disconnected from server")
            self.ui.update_status(False)
        
        @self.sio.event
        def connect_error(data):
            print(f"❌ Connection error: {data}")
            self.ui.update_status(False)
        
        @self.sio.on('room_state')
        def on_room_state(data):
            print(f"📊 Room state: {len(data.get('devices', []))} devices")
            self.clipboard_version = data.get('clipboardVersion', 0)
            
            # If there's a last update, apply it
            last_update = data.get('lastUpdate')
            if last_update and last_update.get('encryptedData'):
                self._apply_clipboard_update(last_update)
        
        @self.sio.on('clipboard_update')
        def on_clipboard_update(data):
            print(f"📋 Received clipboard update (v{data.get('version', 0)})")
            self._apply_clipboard_update(data)
        
        @self.sio.on('clipboard_ack')
        def on_clipboard_ack(data):
            print(f"✅ Clipboard update acknowledged (v{data.get('version', 0)})")
        
        @self.sio.on('device_status_changed')
        def on_device_status(data):
            status = "online" if data.get('online') else "offline"
            print(f"📱 {data.get('name', 'Device')} is now {status}")
    
    def _apply_clipboard_update(self, data):
        """Apply received clipboard update"""
        if not self.sync_enabled:
            print("⏸️  Sync disabled, ignoring update")
            return
        
        try:
            encrypted_data = data.get('encryptedData')
            version = data.get('version', 0)
            
            # Decrypt the data
            decrypted = self.decrypt_data(encrypted_data)
            
            if decrypted and decrypted != self.last_clipboard_content:
                # Update clipboard
                self.last_clipboard_content = decrypted
                self.clipboard_version = version
                pyperclip.copy(decrypted)
                print(f"📋 Clipboard updated: {decrypted[:50]}...")
                self.ui.show_notification("Clipboard Updated", f"From {data.get('fromDevice', 'device')}")
        
        except Exception as e:
            print(f"❌ Error applying clipboard update: {e}")
    
    def load_config(self):
        """Load saved configuration"""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r') as f:
                    config = json.load(f)
                    self.server_url = config.get('server_url', self.server_url)
                    self.device_name = config.get('device_name')
                    self.device_id = config.get('device_id')
                    self.room_id = config.get('room_id')
                    self.token = config.get('token')
                    
                    # Derive encryption key from room_id
                    if self.room_id:
                        self.encryption_key = self._derive_key(self.room_id)
                    
                    print("✅ Configuration loaded")
                    return True
            except Exception as e:
                print(f"⚠️  Error loading config: {e}")
        return False
    
    def save_config(self):
        """Save configuration"""
        try:
            config = {
                'server_url': self.server_url,
                'device_name': self.device_name,
                'device_id': self.device_id,
                'room_id': self.room_id,
                'token': self.token
            }
            with open(self.config_file, 'w') as f:
                json.dump(config, f, indent=2)
            print("✅ Configuration saved")
        except Exception as e:
            print(f"❌ Error saving config: {e}")
    
    def _derive_key(self, password: str) -> bytes:
        """Derive encryption key from password/room_id"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b'clipboard-sync-salt',
            iterations=100000,
        )
        return base64.urlsafe_b64encode(kdf.derive(password.encode()))
    
    def encrypt_data(self, data: str) -> str:
        """Encrypt clipboard data"""
        if not self.encryption_key:
            return base64.b64encode(data.encode()).decode()
        
        try:
            f = Fernet(self.encryption_key)
            encrypted = f.encrypt(data.encode())
            return base64.b64encode(encrypted).decode()
        except Exception as e:
            print(f"❌ Encryption error: {e}")
            return base64.b64encode(data.encode()).decode()
    
    def decrypt_data(self, encrypted_data: str) -> str:
        """Decrypt clipboard data"""
        if not encrypted_data:
            return ""
        
        try:
            data = base64.b64decode(encrypted_data)
            
            if not self.encryption_key:
                return data.decode()
            
            f = Fernet(self.encryption_key)
            decrypted = f.decrypt(data)
            return decrypted.decode()
        except Exception as e:
            print(f"❌ Decryption error: {e}")
            try:
                # Fallback: try without encryption
                return base64.b64decode(encrypted_data).decode()
            except:
                return ""
    
    def generate_pairing_code(self):
        """Generate a new pairing code"""
        try:
            response = requests.post(
                f"{self.server_url}/api/pairing/generate",
                json={
                    'deviceName': self.device_name,
                    'os': sys.platform
                },
                timeout=5
            )
            response.raise_for_status()
            data = response.json()
            
            self.device_id = data['deviceId']
            self.room_id = data['roomId']
            self.token = data['token']
            self.encryption_key = self._derive_key(self.room_id)
            
            self.save_config()
            
            return data['code']
        
        except Exception as e:
            print(f"❌ Error generating pairing code: {e}")
            return None
    
    def join_with_code(self, code: str):
        """Join a room using pairing code"""
        try:
            response = requests.post(
                f"{self.server_url}/api/pairing/join",
                json={
                    'code': code.upper(),
                    'deviceName': self.device_name,
                    'os': sys.platform
                },
                timeout=5
            )
            response.raise_for_status()
            data = response.json()
            
            self.device_id = data['deviceId']
            self.room_id = data['roomId']
            self.token = data['token']
            self.encryption_key = self._derive_key(self.room_id)
            
            self.save_config()
            
            return True
        
        except Exception as e:
            print(f"❌ Error joining with code: {e}")
            return False
    
    def connect_to_server(self):
        """Connect to WebSocket server"""
        if not self.token:
            print("❌ No token available. Please pair first.")
            return False
        
        try:
            self.sio.connect(
                self.server_url,
                auth={'token': self.token},
                transports=['websocket', 'polling']
            )
            return True
        except Exception as e:
            print(f"❌ Connection error: {e}")
            return False
    
    def disconnect_from_server(self):
        """Disconnect from server"""
        if self.sio.connected:
            self.sio.disconnect()
    
    def clipboard_monitor_loop(self):
        """Monitor clipboard for changes"""
        print("👀 Starting clipboard monitor...")
        
        while self.is_running:
            try:
                if not self.sync_enabled or not self.connected:
                    time.sleep(0.5)
                    continue
                
                # Get current clipboard content
                current_content = pyperclip.paste()
                
                # Check if clipboard changed
                if current_content and current_content != self.last_clipboard_content:
                    print(f"📋 Clipboard changed: {current_content[:50]}...")
                    
                    # Update local state
                    self.last_clipboard_content = current_content
                    self.clipboard_version += 1
                    
                    # Encrypt and send to server
                    encrypted = self.encrypt_data(current_content)
                    
                    self.sio.emit('clipboard_update', {
                        'contentType': 'text',
                        'encryptedData': encrypted,
                        'timestamp': int(time.time() * 1000),
                        'version': self.clipboard_version
                    })
                
                time.sleep(0.5)  # Check every 500ms
            
            except Exception as e:
                print(f"❌ Clipboard monitor error: {e}")
                time.sleep(1)
    
    def start(self):
        """Start the client"""
        self.is_running = True
        
        # Start clipboard monitor in background thread
        monitor_thread = threading.Thread(target=self.clipboard_monitor_loop, daemon=True)
        monitor_thread.start()
        
        # If we have a token, try to connect
        if self.token:
            threading.Thread(target=self.connect_to_server, daemon=True).start()
        
        # Start UI (blocking call)
        self.ui.run()
    
    def stop(self):
        """Stop the client"""
        print("🛑 Stopping client...")
        self.is_running = False
        self.disconnect_from_server()
        self.ui.stop()


def main():
    """Main entry point"""
    print("""
╔═══════════════════════════════════════════════╗
║  📋 Universal Clipboard Desktop Client       ║
║                                               ║
║  Cross-platform clipboard sync                ║
╚═══════════════════════════════════════════════╝
    """)
    
    client = ClipboardClient()
    
    try:
        client.start()
    except KeyboardInterrupt:
        print("\n\n🛑 Interrupted by user")
    finally:
        client.stop()


if __name__ == "__main__":
    main()