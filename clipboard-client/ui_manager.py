#!/usr/bin/env python3
"""
UI Manager for Desktop Client
System tray icon and dialogs
"""

import sys
import threading
from pystray import Icon, Menu, MenuItem
from PIL import Image, ImageDraw
import tkinter as tk
from tkinter import messagebox, simpledialog


class UIManager:
    """Manages system tray icon and user interface"""
    
    def __init__(self, client):
        self.client = client
        self.icon = None
        self.is_running = False
    
    def create_icon_image(self, connected=False):
        """Create the system tray icon image"""
        # Create a 64x64 image
        size = 64
        image = Image.new('RGB', (size, size), color='white')
        draw = ImageDraw.Draw(image)
        
        # Draw clipboard shape
        # Main rectangle
        draw.rectangle([10, 15, 54, 58], fill='lightgray', outline='black', width=2)
        
        # Clip at top
        draw.rectangle([25, 10, 39, 20], fill='darkgray', outline='black', width=2)
        
        # Draw status indicator
        if connected:
            # Green circle for connected
            draw.ellipse([42, 42, 54, 54], fill='green', outline='darkgreen', width=2)
        else:
            # Red circle for disconnected
            draw.ellipse([42, 42, 54, 54], fill='red', outline='darkred', width=2)
        
        return image
    
    def update_status(self, connected):
        """Update the icon based on connection status"""
        if self.icon:
            self.icon.icon = self.create_icon_image(connected)
    
    def show_notification(self, title, message):
        """Show a system notification"""
        if self.icon:
            self.icon.notify(title=title, message=message)
    
    def show_pairing_dialog(self):
        """Show pairing dialog"""
        root = tk.Tk()
        root.withdraw()
        
        # Ask if user wants to generate or join
        result = messagebox.askyesnocancel(
            "Clipboard Sync Setup",
            "Do you want to:\n\n"
            "YES - Generate a pairing code (first device)\n"
            "NO - Join with an existing code\n"
            "CANCEL - Skip for now"
        )
        
        if result is None:  # Cancel
            root.destroy()
            return
        
        if result:  # Generate code
            self.generate_code_dialog(root)
        else:  # Join with code
            self.join_code_dialog(root)
        
        root.destroy()
    
    def generate_code_dialog(self, root):
        """Show dialog to generate pairing code"""
        # Get device name
        device_name = simpledialog.askstring(
            "Device Name",
            "Enter a name for this device:",
            parent=root,
            initialvalue=f"Desktop-{sys.platform}"
        )
        
        if not device_name:
            return
        
        self.client.device_name = device_name
        
        # Generate code
        code = self.client.generate_pairing_code()
        
        if code:
            messagebox.showinfo(
                "Pairing Code Generated",
                f"Your pairing code is:\n\n{code}\n\n"
                f"Enter this code on your other device to sync.\n"
                f"Code expires in 5 minutes.",
                parent=root
            )
            
            # Try to connect
            threading.Thread(target=self.client.connect_to_server, daemon=True).start()
        else:
            messagebox.showerror(
                "Error",
                "Failed to generate pairing code.\n"
                "Make sure the server is running.",
                parent=root
            )
    
    def join_code_dialog(self, root):
        """Show dialog to join with pairing code"""
        # Get device name
        device_name = simpledialog.askstring(
            "Device Name",
            "Enter a name for this device:",
            parent=root,
            initialvalue=f"Desktop-{sys.platform}"
        )
        
        if not device_name:
            return
        
        self.client.device_name = device_name
        
        # Get pairing code
        code = simpledialog.askstring(
            "Enter Pairing Code",
            "Enter the pairing code from your other device\n(format: ABC-123):",
            parent=root
        )
        
        if not code:
            return
        
        # Join room
        if self.client.join_with_code(code):
            messagebox.showinfo(
                "Success",
                "Successfully paired with other device!\n"
                "Clipboard sync is now active.",
                parent=root
            )
            
            # Try to connect
            threading.Thread(target=self.client.connect_to_server, daemon=True).start()
        else:
            messagebox.showerror(
                "Error",
                "Failed to join with pairing code.\n"
                "Check the code and try again.",
                parent=root
            )
    
    def show_about_dialog(self):
        """Show about dialog"""
        root = tk.Tk()
        root.withdraw()
        
        status = "Connected ✅" if self.client.connected else "Disconnected ⚠️"
        sync_status = "Enabled ✅" if self.client.sync_enabled else "Disabled ⏸️"
        
        info = f"""Universal Clipboard Sync
Desktop Client v1.0

Status: {status}
Sync: {sync_status}
Device: {self.client.device_name or 'Not configured'}
Server: {self.client.server_url}

Cross-platform clipboard synchronization
"""
        
        messagebox.showinfo("About", info, parent=root)
        root.destroy()
    
    def show_server_dialog(self):
        """Show dialog to change server URL"""
        root = tk.Tk()
        root.withdraw()
        
        new_url = simpledialog.askstring(
            "Server URL",
            "Enter server URL:",
            parent=root,
            initialvalue=self.client.server_url
        )
        
        if new_url:
            self.client.server_url = new_url
            self.client.save_config()
            messagebox.showinfo(
                "Server Updated",
                f"Server URL updated to:\n{new_url}\n\n"
                "Reconnecting...",
                parent=root
            )
            
            # Reconnect
            self.client.disconnect_from_server()
            threading.Thread(target=self.client.connect_to_server, daemon=True).start()
        
        root.destroy()
    
    def toggle_sync(self):
        """Toggle clipboard sync on/off"""
        self.client.sync_enabled = not self.client.sync_enabled
        status = "enabled" if self.client.sync_enabled else "disabled"
        print(f"📋 Clipboard sync {status}")
        self.show_notification("Sync Status", f"Clipboard sync {status}")
    
    def on_quit(self, icon, item):
        """Handle quit action"""
        print("👋 Quitting...")
        self.is_running = False
        self.client.stop()
        if self.icon:
            self.icon.stop()
    
    def create_menu(self):
        """Create the system tray menu"""
        return Menu(
            MenuItem(
                "Status",
                lambda: self.show_about_dialog(),
                default=True
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Pair Devices",
                lambda: self.show_pairing_dialog()
            ),
            MenuItem(
                "Change Server",
                lambda: self.show_server_dialog()
            ),
            Menu.SEPARATOR,
            MenuItem(
                lambda text: f"Sync: {'✅ Enabled' if self.client.sync_enabled else '⏸️ Disabled'}",
                lambda: self.toggle_sync()
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Quit",
                self.on_quit
            )
        )
    
    def run(self):
        """Run the system tray icon"""
        self.is_running = True
        
        # Create icon
        self.icon = Icon(
            "clipboard-sync",
            self.create_icon_image(False),
            "Clipboard Sync",
            self.create_menu()
        )
        
        # If not configured, show pairing dialog after a short delay
        if not self.client.token:
            def delayed_pairing():
                import time
                time.sleep(1)  # Wait for icon to appear
                self.show_pairing_dialog()
            
            threading.Thread(target=delayed_pairing, daemon=True).start()
        
        # Run icon (blocking)
        self.icon.run()
    
    def stop(self):
        """Stop the UI"""
        self.is_running = False
        if self.icon:
            self.icon.stop()