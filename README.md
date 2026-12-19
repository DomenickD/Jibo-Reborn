# Jibo-Reborn

Local Windows companion dashboard, guarded Ollama relay, hand/vision detector, and Docker/BEefy stack configuration for a revived **5x1** Jibo robot.

## Key Components

- **`jibo_dashboard.py`** — Desktop GUI showing Jibo/relay/Ollama/Docker health, live conversation log, in-memory camera preview with MediaPipe hand-detection markers, **Setup & Memory** manager (Weather location, Google Calendar iCal sync to BEacon, and Personal Memory editor), opt-in **Read PC** toggle, **Start all** one-click boot, and `--boot-all` support.
- **`jibo_bridge.py`** — Restricted local Ollama relay (`:11435`) with encrypted 7-day SQLite turn logging (`%LOCALAPPDATA%\Jibo Reborn\turns.sqlite`), in-memory camera preview state, varied unclear-hand responses, live Weather/Calendar/Memory/PC-reader routing, and automatic Ollama & Docker/BEefy startup helpers.
- **`jibo_tools.py`** — DPAPI-encrypted local settings & persistent personal memory (`%LOCALAPPDATA%\Jibo Reborn\`), live Open-Meteo weather & 3-day forecast, Google Calendar `.ics` parser (including recurring `RRULE` events), one-click sync to Jibo BEacon (`/api/people/home` & `/api/people/calendar`), and opt-in PC clipboard/screen capture.
- **`jibo_guard.py`** — Response guardrails blocking unsolicited `DO:` / `LOOK` / `BYE` commands and visual hallucinations, preserving 75-second visual retry context, supporting natural goodbye phrases, and allowing spontaneous music on a 30-minute cooldown.
- **`jibo_hands.py`** — Local MediaPipe `HandLandmarker` finger counter with gamma lift, autocontrast, upscaling, and zoomed-crop passes for low-light and distant hands. Never writes camera images to disk.
- **`test_jibo_guard.py`** — Unit tests covering guardrails, goodbye detection, varied unclear-hand replies, streaming relay handling, hand analysis/preview lifecycle, and Docker startup helpers.
- **`compose.yaml` / `gateway.conf` / `Start server.cmd` / `Stop server.cmd` / `server-status.ps1`** — Isolated BEefy Docker Compose service and nginx loopback gateway.

## Setup Notes

```powershell
pip install -r requirements.txt
python -m unittest discover -p "test_jibo_guard.py" -v
pythonw -B jibo_dashboard.py --boot-all
```

Notes:
- Keep secrets (`beefy-private.env`), Python virtual environments (`jibo-dash-env/`), encrypted turn logs, and eMMC backups out of Git.
- Local model weights (`hand_landmarker.task`), Docker volumes, and `../../work/` paths are expected outside this repo when running directly from the original Codex workspace layout.
- LAN addresses in `jibo_bridge.py` / `compose.yaml` / docs default to `192.168.1.25` (PC) and `192.168.1.128` (Jibo) — update them if your network differs.
