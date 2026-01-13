#!/bin/bash
# Installation script for Universal Clipboard Desktop Client

set -e  # Exit on error

echo "╔════════════════════════════════════════╗"
echo "║  📋 Clipboard Client Installer        ║"
echo "╚════════════════════════════════════════╝"
echo ""

# Detect OS
OS="unknown"
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    OS="linux"
elif [[ "$OSTYPE" == "darwin"* ]]; then
    OS="macos"
elif [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" ]]; then
    OS="windows"
fi

echo "🔍 Detected OS: $OS"
echo ""

# Check Python
echo "🐍 Checking Python..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2)
    echo "   ✅ Python $PYTHON_VERSION found"
else
    echo "   ❌ Python 3 not found!"
    echo "   Please install Python 3.8 or higher"
    exit 1
fi
echo ""

# Install system dependencies (Linux only)
if [ "$OS" == "linux" ]; then
    echo "📦 Installing system dependencies..."
    
    if command -v apt-get &> /dev/null; then
        echo "   Detected apt (Debian/Ubuntu)"
        sudo apt-get update
        sudo apt-get install -y python3-tk python3-dev xclip
    elif command -v dnf &> /dev/null; then
        echo "   Detected dnf (Fedora/RHEL)"
        sudo dnf install -y python3-tkinter python3-devel xclip
    elif command -v pacman &> /dev/null; then
        echo "   Detected pacman (Arch)"
        sudo pacman -S --noconfirm tk xclip
    else
        echo "   ⚠️  Unknown package manager"
        echo "   Please install: python3-tk, python3-dev, xclip manually"
    fi
    echo ""
fi

# Create virtual environment
echo "🏗️  Creating virtual environment..."
if [ -d "venv" ]; then
    echo "   ⚠️  Virtual environment already exists"
else
    python3 -m venv venv
    echo "   ✅ Virtual environment created"
fi
echo ""

# Activate virtual environment
echo "🔧 Activating virtual environment..."
if [ "$OS" == "windows" ]; then
    source venv/Scripts/activate
else
    source venv/bin/activate
fi
echo "   ✅ Virtual environment activated"
echo ""

# Upgrade pip
echo "📦 Upgrading pip..."
pip install --upgrade pip > /dev/null 2>&1
echo "   ✅ pip upgraded"
echo ""

# Install Python dependencies
echo "📦 Installing Python packages..."
pip install -r requirements.txt
echo "   ✅ Python packages installed"
echo ""

# Run tests
echo "🧪 Running tests..."
python test-client.py
echo ""

# Create launcher script
echo "🚀 Creating launcher script..."
if [ "$OS" == "windows" ]; then
    cat > run-client.bat << 'EOF'
@echo off
call venv\Scripts\activate
python client.py
EOF
    echo "   ✅ Created run-client.bat"
else
    cat > run-client.sh << 'EOF'
#!/bin/bash
source venv/bin/activate
python client.py
EOF
    chmod +x run-client.sh
    echo "   ✅ Created run-client.sh"
fi
echo ""

# Success message
echo "╔════════════════════════════════════════╗"
echo "║  ✅ Installation Complete!            ║"
echo "╚════════════════════════════════════════╝"
echo ""
echo "🎉 Everything is ready!"
echo ""
echo "To start the client:"
if [ "$OS" == "windows" ]; then
    echo "   run-client.bat"
else
    echo "   ./run-client.sh"
    echo "   OR"
    echo "   source venv/bin/activate && python client.py"
fi
echo ""
echo "📖 See README.md for usage instructions"
echo ""