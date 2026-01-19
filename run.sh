#!/bin/bash

# Scalping Trading Bot - Launch Script
# Starts both backend (FastAPI) and frontend (React/Vite) servers

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}"
echo "╔══════════════════════════════════════════════════════╗"
echo "║       🤖 Scalping Trading Bot - Launcher             ║"
echo "║          Binance Futures Testnet                     ║"
echo "╚══════════════════════════════════════════════════════╝"
echo -e "${NC}"

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Function to cleanup on exit
cleanup() {
    echo -e "\n${YELLOW}Shutting down servers...${NC}"
    kill $(jobs -p) 2>/dev/null || true
    exit 0
}

trap cleanup SIGINT SIGTERM

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}Error: Python 3 is not installed${NC}"
    exit 1
fi

# Check if Node.js is installed
if ! command -v node &> /dev/null; then
    echo -e "${RED}Error: Node.js is not installed${NC}"
    exit 1
fi

# Setup Backend
echo -e "${YELLOW}Setting up Backend...${NC}"
cd "$SCRIPT_DIR/backend"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo -e "${BLUE}Creating Python virtual environment...${NC}"
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo -e "${BLUE}Installing Python dependencies...${NC}"
pip install -q -r requirements.txt

# Setup Frontend
echo -e "\n${YELLOW}Setting up Frontend...${NC}"
cd "$SCRIPT_DIR/frontend"

# Install npm dependencies if needed
if [ ! -d "node_modules" ]; then
    echo -e "${BLUE}Installing Node.js dependencies...${NC}"
    npm install
fi

# Start servers
echo -e "\n${GREEN}Starting servers...${NC}"
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"

# Start backend
cd "$SCRIPT_DIR/backend"
echo -e "${GREEN}▶ Backend:${NC}  http://localhost:8000"
echo -e "${GREEN}▶ API Docs:${NC} http://localhost:8000/docs"
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &

# Wait for backend to start
sleep 3

# Start frontend
cd "$SCRIPT_DIR/frontend"
echo -e "${GREEN}▶ Frontend:${NC} http://localhost:3000"
npm run dev &

echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "\n${GREEN}✓ All servers started!${NC}"
echo -e "${YELLOW}Press Ctrl+C to stop all servers${NC}\n"

# Wait for any process to exit
wait
