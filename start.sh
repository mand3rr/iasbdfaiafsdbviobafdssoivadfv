#!/bin/bash
# panel on 8080, steam-auth on 8081
cd "$(dirname "$0")"
echo "Starting Steam auth on http://localhost:8081"
cd steam-auth && python3 -m http.server 8081 &
AUTH_PID=$!
echo "Starting panel on http://localhost:8080"
cd ../panel && python3 -m http.server 8080 &
PANEL_PID=$!
echo "panel: http://localhost:8080"
echo "steam auth: http://localhost:8081/loginform.html"
echo "PIDs: auth=$AUTH_PID panel=$PANEL_PID"
wait
