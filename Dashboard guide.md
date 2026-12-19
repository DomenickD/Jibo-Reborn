# Jibo Reborn Dashboard

Double-click **Jibo Reborn Dashboard** on the Windows desktop after signing in. The app reuses Ollama or starts it on the PC. Opening the shortcut again restores the window. The X and Hide leave the relay running. Quit relay stops Agent Mode's connection until you reopen the app.

## Trace a missed reply

1. Click **Watch next turn** immediately before asking Jibo a question in Agent Mode. Say “Hey Jibo, let's chat” to begin a new chat.
2. With no request in 25 seconds, check the wake word, Agent Mode, Wi-Fi and Hub. The PC cannot directly sense his microphone. **Test PC** bypasses the robot and checks the relay and text model only.
3. Compare **Jibo heard** with what you said. This is the last user message included by the robot, which may have been processed. Multiple requests can belong to one question.
4. **LOOK** asks for a photo. A second row should show image received. Explicit finger questions use local hand landmarks. Keep your whole hand in frame, facing the camera with fingers separated. The detector can still miscount.
5. **BYE** can end a chat. A normal reply with no sound suggests checking playback and the robot. HTTP 200 alone doesn't prove he spoke. **Issues only** highlights slow calls, errors and possible conversation endings.

## Conversation controls

The relay checks the whole response before sending it. It blocks unsolicited DO commands, tool calls, model-issued LOOK requests and unexpected BYE markers. Simple animation tags remain available. A requested skill handoff requires a matching command, so paraphrases may be blocked. The log shows the original flagged output separately from the reply sent to Jibo.

**Surprise music** is enabled at launch. During positive casual chat the model may suggest a simple song or radio command. The relay permits at most one surprise per 30 minutes while running. Explicit music requests do not count toward that limit. Uncheck the box for quiet time. A music handoff can still end Agent Mode. Say “Hey Jibo, let's chat” to start again.

After a visual question, say “try again” or “how about now” within 75 seconds, before changing topics. Jibo should request a new photo. The relay tracks only the visual topic in memory. It discards earlier images and never saves camera files. If the image is unclear, show your whole hand, spread your fingers and use even light. The vision model and hand detector can make mistakes.

## Local setup

The dashboard uses Windows account encryption for text and diagnostics in %LOCALAPPDATA%\Jibo Reborn\turns.sqlite. The time column is unencrypted. It displays the latest 100 requests and prunes entries older than seven days when running. Pause logging applies until resumed or the process restarts. Hiding the window keeps logging active. Anyone using your unlocked account can read the dashboard. The app saves no photos or audio. The community Hub is separate and remains configured. Local HTTP traffic is unencrypted.

BEacon → More → Agent Mode uses Ollama at http://192.168.1.25:11435 and model qwen3-vl:4b. The relay sends ordinary text to qwen3:4b-instruct and pictures to qwen3-vl:4b-instruct or MediaPipe. The Windows firewall rule uses private Wi-Fi and Jibo's IP 192.168.1.128. Keep both addresses stable. Docker health is informational and doesn't indicate which Hub Jibo uses.

The original direct address http://192.168.1.25:11434 bypasses the dashboard and requires a LAN-enabled Ollama instance. Ollama instances started by the dashboard use loopback only. Keep the project and its work folder in place for the shortcut, virtual environment and hand model.
