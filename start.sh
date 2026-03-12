#!/bin/bash
# CodeBud - Start all services locally
# Usage: ./start.sh        (start all)
#        ./start.sh stop   (stop all)
#        ./start.sh restart (restart all)

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_PID_FILE="$ROOT_DIR/.backend.pid"
FRONTEND_PID_FILE="$ROOT_DIR/.frontend.pid"
WORKER_PID_FILE="$ROOT_DIR/.worker.pid"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

stop_services() {
    echo -e "${YELLOW}Stopping services...${NC}"

    if [ -f "$BACKEND_PID_FILE" ]; then
        PID=$(cat "$BACKEND_PID_FILE")
        kill "$PID" 2>/dev/null && echo -e "${RED}Backend stopped (PID $PID)${NC}"
        rm -f "$BACKEND_PID_FILE"
    fi
    pkill -f "uvicorn app.main:app" 2>/dev/null

    if [ -f "$FRONTEND_PID_FILE" ]; then
        PID=$(cat "$FRONTEND_PID_FILE")
        kill "$PID" 2>/dev/null && echo -e "${RED}Frontend stopped (PID $PID)${NC}"
        rm -f "$FRONTEND_PID_FILE"
    fi
    pkill -f "next dev" 2>/dev/null

    if [ -f "$WORKER_PID_FILE" ]; then
        PID=$(cat "$WORKER_PID_FILE")
        kill "$PID" 2>/dev/null && echo -e "${RED}Worker stopped (PID $PID)${NC}"
        rm -f "$WORKER_PID_FILE"
    fi
    pkill -f "arq worker.main.WorkerSettings" 2>/dev/null

    sleep 1
    echo -e "${GREEN}All services stopped.${NC}"
}

start_services() {
    echo -e "${YELLOW}Starting CodeBud services...${NC}"
    echo ""

    # ── Backend ──────────────────────────────────────────────────────
    echo -e "${GREEN}[1/3] Starting Backend (FastAPI) on :8000${NC}"
    cd "$ROOT_DIR/backend"
    if [ ! -d ".venv" ]; then
        echo "  Setting up Python virtual environment..."
        python3 -m venv .venv
        source .venv/bin/activate
        pip install -e .
    else
        source .venv/bin/activate
    fi

    if ! python3 -c "import intentgraph" 2>/dev/null; then
        echo -e "  ${BLUE}Installing intentgraph (dependency agent)...${NC}"
        pip install intentgraph -q
    fi

    nohup "$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app --reload --port 8000 > "$ROOT_DIR/.backend.log" 2>&1 &
    echo $! > "$BACKEND_PID_FILE"
    echo "  PID: $(cat $BACKEND_PID_FILE) | Log: .backend.log"

    # ── Worker (ARQ) ─────────────────────────────────────────────────
    echo -e "${GREEN}[2/3] Starting Worker (ARQ) ${NC}"
    # Worker reuses the backend venv — it imports from backend/app and shares deps
    cd "$ROOT_DIR/workers"
    source "$ROOT_DIR/backend/.venv/bin/activate"

    # Install worker deps into the backend venv if arq is missing
    if ! python3 -c "import arq" 2>/dev/null; then
        echo "  Installing worker dependencies into backend venv..."
        pip install -e . -q
    fi

    # PYTHONPATH includes both workers/ and backend/ so imports resolve correctly
    PYTHONPATH="$ROOT_DIR/workers:$ROOT_DIR/backend" \
    nohup "$ROOT_DIR/backend/.venv/bin/python" "$ROOT_DIR/workers/run_worker.py" > "$ROOT_DIR/.worker.log" 2>&1 &
    echo $! > "$WORKER_PID_FILE"
    echo "  PID: $(cat $WORKER_PID_FILE) | Log: .worker.log"

    # ── Frontend ─────────────────────────────────────────────────────
    echo -e "${GREEN}[3/3] Starting Frontend (Next.js) on :3000${NC}"
    cd "$ROOT_DIR/frontend"
    if [ ! -d "node_modules" ]; then
        echo "  Installing Node.js dependencies..."
        npm install
    fi
    nohup npm run dev > "$ROOT_DIR/.frontend.log" 2>&1 &
    echo $! > "$FRONTEND_PID_FILE"
    echo "  PID: $(cat $FRONTEND_PID_FILE) | Log: .frontend.log"

    echo ""
    echo -e "${GREEN}All services starting...${NC}"
    echo ""

    # Wait for backend
    echo -n "Waiting for backend..."
    for i in $(seq 1 20); do
        if curl -s http://localhost:8000/health > /dev/null 2>&1; then
            echo -e " ${GREEN}ready${NC}"
            break
        fi
        echo -n "."
        sleep 1
    done

    # Wait for worker (check process is still alive)
    echo -n "Waiting for worker..."
    sleep 3
    if kill -0 "$(cat $WORKER_PID_FILE 2>/dev/null)" 2>/dev/null; then
        echo -e " ${GREEN}ready${NC}"
    else
        echo -e " ${RED}failed — check .worker.log${NC}"
    fi

    # Wait for frontend
    echo -n "Waiting for frontend..."
    for i in $(seq 1 30); do
        if curl -s http://localhost:3000 > /dev/null 2>&1; then
            echo -e " ${GREEN}ready${NC}"
            break
        fi
        echo -n "."
        sleep 1
    done

    echo ""
    echo -e "${GREEN}=== CodeBud is running ===${NC}"
    echo -e "  Frontend:  ${GREEN}http://localhost:3000${NC}"
    echo -e "  Backend:   ${GREEN}http://localhost:8000${NC}"
    echo -e "  API Docs:  ${GREEN}http://localhost:8000/docs${NC}"
    echo ""
    echo -e "${BLUE}=== Logs ===${NC}"
    echo -e "  tail -f .backend.log .worker.log .frontend.log"
    echo -e "  Stop: ./start.sh stop"
}

case "${1:-start}" in
    stop)
        stop_services
        ;;
    restart)
        stop_services
        start_services
        ;;
    start|"")
        stop_services 2>/dev/null
        start_services
        ;;
    *)
        echo "Usage: $0 {start|stop|restart}"
        exit 1
        ;;
esac
