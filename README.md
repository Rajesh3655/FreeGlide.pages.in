# Freeglide

A floating Python desktop assistant for voice, typing and on-screen guidance. Freeglide uses Gemini Live by default. Its Lite option keeps the original one-step screenshot loop.

## Start on Windows

For the packaged app, run **dist/Freeglide-Setup.exe** and open Freeglide from the Start menu. The installer is unsigned and installs for the current Windows user. Alternatively, run **dist/Freeglide/Freeglide.exe** directly. Keep the adjacent `_internal` folder with it.

For the source checkout, double-click **start-windows.bat**. Use a 64-bit Python 3.11–3.14 installation with the Windows launcher or Python on PATH. The launcher creates a private environment and installs dependencies. The first run needs an internet connection.

## First session

1. Close banking, password managers, private tabs and confidential documents before sharing. Read the privacy notice.
2. Create a key at [Google AI Studio](https://aistudio.google.com/apikey). Paste it **only into Freeglide's masked Gemini key field**. Test & save contacts Google to check model access. Live access and quota are checked when connecting.
3. Allow screen access for screen-based tasks. Allow control to enable global shortcuts and desktop actions. With control off, requests are limited to guidance and previews. Microphone access is optional. Change these choices later in **Settings → Permissions**.
4. Choose a shortcut and open the three-dot menu. Turn on **Practice mode** for your first requests. Try “Show me where the search box is”. Freeglide can draw without clicking. Use “Now do it” with Practice turned off only when you are ready to act.
5. Type a request and press Enter. Shift+Enter adds a line. Select the microphone to start voice. Select the waveform to end it. Use Mute to stop audio input temporarily. Live switches between voice and text with Ctrl+D on Windows or Command+D on Mac. Lite records one request at a time.

## Stay in control

- **Stop** ends a task and keeps the bar available. Two presses of Esc in one second stop when global controls are enabled. One Esc in the draft clears the draft. Spoken Stop depends on receiving a transcript. Use the button for immediate local cancellation.
- Moving the pointer outside the bar or typing in another app interrupts an action. After a short idle period Freeglide takes a new look. Watch for paused or refused actions. Already completed changes cannot be undone by Stop.
- A risky action requires a click on Yes or a physical F8 after the reading delay. Say “no” in Live or click No to decline. Review both the target and preview. Never approve an unexpected prompt. Model labels, window titles and automatic risk detection can be wrong. Do not use the assistant for unattended sensitive work.
- The default global shortcut is Ctrl+Shift+Space on Windows and Linux, Control+Space on Mac. Closing the bar ends the session. Drag the logo to move it. Use the tray menu to reopen, report a problem locally, change settings or quit.
- **Settings → Usage** shows local daily usage. The higher percentage of listening time or requests determines notices. Defaults are 60 minutes and 100 requests. The first crossing of 50% pauses for Continue. At the daily cutoff change your budget or wait until the next local day. A Google Live service limit is separate. If Live is unavailable, choose Lite, review the draft and press Enter.
- In **Settings → Usage**, preview each notice without using the network. **History → Do this again** puts the request back in the bar for review.
- On speakers the microphone is suppressed during playback. Choose headphones in Settings to allow voice interruptions during playback. Voice recognition can mishear speech. Check what the app is doing.

## Privacy and storage

During a task Google receives requests, screen images, enabled voice input, user settings relevant to the task, saved preferences and necessary action context. On the free tier Google may use submitted data to improve products. The live session can keep sharing while it listens. Stop or hide the bar to end sharing. Avoid passwords, payment information and one-time codes in your requests.

Freeglide keeps image and audio buffers in memory. The key is stored using the OS keyring. On migration the old `~/.freeglide_key` is removed only after a verified keyring write. The settings, local usage, up to 100 text history entries and optional problem report are under `~/.freeglide/`. History may contain sensitive text. **Settings → Privacy** deletes history, resets memory or removes the key. Report a problem saves a text file locally without sending it. The private-app list uses visible title and app-name matches. Minimized, embedded or renamed windows may escape detection. Close private material before starting.

## Mac and Linux

Use `sh start-mac-linux.sh`. On Mac grant Screen Recording, Accessibility, Input Monitoring and optional Microphone access to the host terminal or Python when running source. Reopen the host if requested. The packaged app needs its own permissions. On Linux use X11 with a working Secret Service keyring, PortAudio, Python venv and Qt xcb dependencies. Wayland is unsupported.

## Development and verification

- Run `.venv\Scripts\python.exe -m unittest discover -v` on Windows or `.venv/bin/python -m unittest discover -v` on a graphical Unix desktop. These tests use synthetic inputs and simulated Gemini calls.
- Run `start-windows.bat --self-test` or `Freeglide.exe --self-test` to check UI startup, audio-library loading, keyring availability and tool schemas without reading your API key or starting a capture session.
- See [CHECKLIST.md](CHECKLIST.md) for real device, network, approval and security checks.
- Build locally with PyInstaller 6.22 using `python -m PyInstaller --noconfirm Freeglide.spec` inside the environment. Run `python release.py` to compare packaged Python modules against the source and gather third-party notices before signing. On Windows compile `installer.iss` with Inno Setup 6.7. On macOS the same PyInstaller spec builds `dist/Freeglide.app`. Signing and notarization require the distributor's own certificates.
- The Lite model can be overridden with `FREEGLIDE_MODEL`. The Lite microphone threshold is `FREEGLIDE_LOUDNESS` (default 500). The Atkinson Hyperlegible font license is bundled at [glide/assets/OFL.txt](glide/assets/OFL.txt).
