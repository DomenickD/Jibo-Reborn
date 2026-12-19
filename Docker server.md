# Jibo Reborn on this PC

BEefy 1.0.20 runs in Docker Desktop with an isolated backend and an nginx gateway. Ollama runs separately on Windows. Keep the PC awake with Docker Desktop and Ollama running. Start server.cmd brings up the Docker services, Check server.cmd tests the PC endpoints and Stop server.cmd stops the Docker services while retaining data.

## Connection details for the 5x1 setup

| Setting | Value |
|---|---|
| BEefy entrypoint and hub host | 192.168.1.25 |
| Entrypoint and hub TCP port | 24667 |
| Health | http://192.168.1.25:24667/health |
| Voice | ws://192.168.1.25:24667/v1/listen |
| Proactive | ws://192.168.1.25:24667/v1/proactive |
| Native Ollama base URL | http://192.168.1.25:11434 |
| Model | qwen3:4b-instruct |

Use a compatible 5x1 client that supports a local HTTP entrypoint, WebSocket hub and direct Ollama connection. Both services use plaintext on this network. Keep them private. Never forward these ports through the router. The server alone cannot change stock Jibo settings. Test by asking Jibo a question and listening for a specific answer. A greeting alone does not confirm the connection.

Windows forwards the PC Wi-Fi port to the Docker loopback gateway once the administrator approves the network setup. The expected robot IP is 192.168.1.128. Reserve both addresses in the router if possible. IP filtering depends on those addresses staying assigned to the correct devices. If they change, review the port forward and firewall rules before reconnecting.

## Keep the data

Keep this folder together with the adjacent workspace's work directory. Preserve work/beefy-private.env privately along with both Docker volumes jibo-reborn_state and jibo-reborn_appdata. The state volume stores cloud-state.db and personal-memory.db. Stop the services before copying volume contents. Avoid deleting volumes or regenerating keys. Robot eMMC backups do not include these PC files.

This build uses BEefy source 51e9715 with local English Sherpa speech recognition. Sports graphics and profile photo uploads are disabled to omit ImageSharp. Internet-dependent skills are unavailable on the isolated backend. Simulator lessons are separate from BEefy memory.
