#!/usr/bin/env bash

# Helper script to forward SkyPilot logs to Datadog
# This can be called from the run phase after the main job starts

echo "[DATADOG] Setting up log forwarding helper..."

# Function to find the most recent log file
find_log_file() {
    # Check multiple possible locations
    for base_dir in "$HOME/sky_logs" "/root/sky_logs" "/home/ubuntu/sky_logs"; do
        if [ -d "$base_dir" ]; then
            # Find the most recent run.log file
            local log_file=$(find "$base_dir" -name "run.log" -type f 2>/dev/null | head -1)
            if [ -n "$log_file" ] && [ -f "$log_file" ]; then
                echo "$log_file"
                return 0
            fi
        fi
    done
    return 1
}

# Try to find the log file
LOG_FILE=$(find_log_file)

if [ -n "$LOG_FILE" ]; then
    echo "[DATADOG] Found SkyPilot log file: $LOG_FILE"
    
    # If Datadog container is running, try to reconfigure it
    if docker ps | grep -q dd-agent; then
        echo "[DATADOG] Reconfiguring Datadog container for specific log file..."
        
        # Create a specific configuration for this log file
        cat > /tmp/skypilot_logs.yaml <<EOF
logs:
  - type: file
    path: "${LOG_FILE}"
    service: skypilot
    source: skypilot
    tags:
      - env:production
      - metta_run_id:${METTA_RUN_ID:-unknown}
      - skypilot_task_id:${SKYPILOT_TASK_ID:-unknown}
EOF
        
        # Copy the config into the container
        docker cp /tmp/skypilot_logs.yaml dd-agent:/etc/datadog-agent/conf.d/skypilot_logs.d/conf.yaml
        
        # Restart the logs agent component
        docker exec dd-agent agent restart-service logs-agent || docker exec dd-agent supervisorctl restart logs-agent || true
        
        echo "[DATADOG] Log collection reconfigured"
        
        # Check the status
        sleep 3
        echo "[DATADOG] Checking log agent status..."
        docker exec dd-agent agent status | grep -A 20 "Logs Agent" || true
    fi
    
    # Alternative: Use netcat to send logs if Datadog container accepts them
    if command -v nc &> /dev/null && docker ps | grep -q dd-agent; then
        echo "[DATADOG] Starting log forwarding via netcat (if supported)..."
        # Get container IP
        CONTAINER_IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' dd-agent 2>/dev/null)
        if [ -n "$CONTAINER_IP" ]; then
            # Try to forward logs to the container's log intake port (if configured)
            (tail -F "$LOG_FILE" 2>/dev/null | nc "$CONTAINER_IP" 10518 2>/dev/null) &
            echo "[DATADOG] Started netcat forwarding (PID: $!)"
        fi
    fi
else
    echo "[DATADOG] Warning: Could not find SkyPilot log file"
    echo "[DATADOG] Checked locations:"
    echo "  - $HOME/sky_logs"
    echo "  - /root/sky_logs"
    echo "  - /home/ubuntu/sky_logs"
    
    # List what we can find
    echo "[DATADOG] Available directories:"
    ls -la /root/ 2>/dev/null | grep sky || true
    ls -la /home/ubuntu/ 2>/dev/null | grep sky || true
    ls -la $HOME/ 2>/dev/null | grep sky || true
fi