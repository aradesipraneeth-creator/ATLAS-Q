ATLAS-Q (Phase 2 Build)

Team: Quantum Leapers (HWA26-UTXR) | Event: HACKWITHADITYA 2026
Guided by: Prof. S.T.G. Raghukanth | Institution: Aditya University, Surampalem, Andhra Pradesh

WHY WE BUILT THIS
Most weather apps tell you it's raining after the storm has already hit. For coastal regions like Kakinada, emergency teams need a single view that shows what is building up over the next 0-60 minutes and where water is likely to pool.

ATLAS-Q combines an 8x8 thunderstorm/lightning nowcast grid with a 2D terrain-aware flood simulation and live Telegram alerts. Everything in this repo is built, run, and tested on our NVIDIA DGX B200 setup.

MODELS & ALGORITHMIC STACK
- Liquid Neural Networks (LNN): Used for continuous-time temporal dynamics to track fast-changing storm intensity and atmospheric telemetry over 0-60 minute windows.
- Graph Neural Networks (GNN): Models spatial relationships across neighboring grid cells, radar stations, and terrain elevation nodes so convective spread and runoff propagation are captured together.
- Quantum-Inspired Annealing (QUBO + Simulated Annealing): Formulates flood pooling and alert prioritization as a QUBO optimization problem solved using quantum-inspired simulated annealing on CPU.

WHAT WORKS IN PHASE 2
- 8x8 Thunderstorm & Lightning Nowcast Grid: Live operational view tracking convective buildup and strike risk across a local grid.
- 2D CPU Flood Simulation (QUBO + Quantum-Inspired Annealing): Uses SRTM/Cartosat elevation data (kakinada_dem.tif) to model runoff and pooling zones.
- Role-Based Access: Scoped views so coordinators and analysts only see the controls they need.
- Live Telegram Map Alerts: Sends warning summaries and hazard maps out of the browser to Telegram automatically.
- Multilingual Interface: Switches live between English, తెలుగు (Telugu), and हिन्दी (Hindi), with a replayable guided tour for first-time users.
- SEO & Accessibility Proxy: A small aiohttp reverse proxy (robots_proxy.py) sits in front of Streamlit to serve a valid plain-text /robots.txt while forwarding HTTP and WebSocket traffic cleanly.

DATA PROVENANCE (HONEST LABELING)
So nobody confuses live instrument data with test runs, every metric in the UI is tagged:
- REAL: Direct sensor/observation feeds (weather stations, elevation GeoTIFFs).
- DERIVED: Values calculated from raw inputs (storm centroids, area, flash density).
- PREDICTED: 0-60 minute short-term extrapolation outputs.
- SIMULATED: Deterministic test scenarios used for repeatable demos and stress testing.

PROJECT LAYOUT
atlasq_agent/
  r1_nowcast_live/
    dashboard_unified.py   # Main Phase 2 Streamlit dashboard (port 8502)
    robots_proxy.py        # Lightweight aiohttp HTTP/WebSocket proxy + /robots.txt (port 8500)
  phase2_mc3/
    app/                   # Backend logic, LNN/GNN pipelines, QUBO/SA solver, and flood simulation modules
  .git/                    # Full commit history included
  README.md

HOW TO RUN IT
Prerequisites:
- OS: Linux (tested on NVIDIA DGX B200)
- Python: 3.10+
- Packages: streamlit, aiohttp, numpy, pandas (plus backend dependencies inside phase2_mc3/app)

1. Start the Streamlit Dashboard (Port 8502):
cd /home/jupyter-25b11ec038@adityau-e57fc/atlasq_agent
PYTHONPATH="$PWD/phase2_mc3/app" \
  nohup python3 -m streamlit run r1_nowcast_live/dashboard_unified.py \
  --server.address 0.0.0.0 --server.port 8502 --server.headless true \
  > r1_nowcast_live/dash_8502.log 2>&1 &
sleep 4 && curl -sf http://127.0.0.1:8502/_stcore/health && echo " -> HEALTH OK"

2. Start the robots.txt & WebSocket Reverse Proxy (Port 8500):
Streamlit serves its SPA HTML on /robots.txt by default, which breaks automated SEO audits. Running our proxy fixes that cleanly:
nohup python3 r1_nowcast_live/robots_proxy.py \
  > r1_nowcast_live/proxy_8500.log 2>&1 &
sleep 2 && curl -s http://127.0.0.1:8500/robots.txt
curl -sf http://127.0.0.1:8500/_stcore/health && echo " -> PROXY OK"

Open http://<HOST_IP>:8500/ in your browser (or :8502 to hit Streamlit directly).

VERIFICATION & QUALITY CHECKS
- Best Practices: 100 / 100 (image-aspect-ratio, image-size-responsive, doctype, and paste-preventing-inputs pass).
- Accessibility: Hardened (svg-img-alt, ARIA roles, labels, and meta-viewport pass; muted captions/markdown overridden to high-contrast #5f524b / #3a302b on #fff7f5).
- SEO: Proxy Ready (valid plain-text /robots.txt served at http://<HOST_IP>:8500/robots.txt via robots_proxy.py).
- Performance: Optimized (unsized-images passes with CLS: 0).

CREDITS
- Guided by: Prof. S.T.G. Raghukanth
- Team: Quantum Leapers (HWA26-UTXR)
- Event: HACKWITHADITYA 2026
- Institution: Aditya University, Surampalem, Andhra Pradesh