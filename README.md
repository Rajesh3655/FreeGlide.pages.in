# Freeglide

Freeglide is a voice and screen AI assistant for Windows, macOS and Linux. It keeps a small floating bar on your desktop so you can ask about the app in front of you, get guidance, or request a carefully reviewed action.

The Gemini Live engine supports continuous voice and screen sharing. You can also connect a ChatGPT account in your browser, use an OpenAI, Anthropic Claude or DeepSeek API key, connect with OpenRouter, or point Freeglide at a trusted OpenAI-compatible server such as Ollama or LM Studio. Choose a compatible model in **Settings → AI & Models**. Providers handle their own access and usage limits.

## Windows download

Download the [latest Windows 64-bit installer](docs/downloads/Freeglide-Setup.exe). It installs per Windows user and does not require Python. During setup, you can choose whether to create a desktop shortcut; a Start menu shortcut is also available. The window’s close button exits Freeglide; use **Hide to tray** in the menu to leave it running in the background. During an upgrade, Setup detects and asks before closing apps that are using files to be replaced. Finish or stop any active task first. The installer is currently unsigned, so Microsoft Defender SmartScreen may show a “Windows protected your PC” or unknown publisher warning. Only download it from the official Freeglide site. The app can also run from its packaged folder; keep the adjacent `_internal` folder beside `Freeglide.exe`.

## Start from source

For a source checkout, double-click `start-windows.bat` on Windows or run `sh start-mac-linux.sh` on macOS or Linux. The launcher creates a private environment and installs dependencies. Use 64-bit Python 3.11–3.14. The first run needs an internet connection.

## First session

1. Read the privacy notice and close private windows before allowing screen sharing.
2. Choose a provider in the first-run screen. ChatGPT and OpenRouter can open browser sign-in. Gemini, OpenAI, Claude, DeepSeek and compatible servers can use provider credentials. Enter secrets only in Freeglide’s masked field; keys are kept in the operating system credential store.
3. Allow screen access for screen tasks. Allow desktop control only if you want Freeglide to operate apps. Microphone access is optional. You can change these choices later in **Settings → Permissions**.
4. Start in **Practice mode** to review guidance without acting. Try “Show me where the search box is”. Freeglide can point and draw without clicking. Turn Practice off only when you want desktop actions.
5. Type a request and press Enter, or use the microphone. During voice input, the draft displays a live waveform. Select the waveform to finish a Lite voice request; use the Stop button for immediate cancellation.

## AI, voice and models

- **Gemini Live** offers continuous voice, screen updates and selectable Google voices. Gemini Lite provides one screenshot per step.
- **ChatGPT** supports browser sign-in when the account and OpenAI’s current offering allow it. OpenAI API keys use separate API billing.
- **Claude, DeepSeek and OpenRouter** support API keys; OpenRouter also offers browser sign-in. Direct API access and subscription access are separate.
- **Local servers** can connect over a trusted OpenAI-compatible `/v1` endpoint. HTTPS is required for network hosts; HTTP is accepted only on loopback addresses.
- Voice requests use the selected provider's speech service when available: Gemini audio, OpenAI GPT-Transcribe, DeepSeek speech recognition, OpenRouter Whisper, or an audio-capable ChatGPT model. Windows dictation is the fallback for providers without a speech endpoint. Choose a reply voice and speed in **Settings → Voice**. Cloud transcription may use provider credits.
- In **Settings → AI & Models**, choose an available provider and a vision-capable model. Connect the provider first to load its available models.

## Stay in control

- **Stop** ends a task but leaves the bar open. Press Esc twice within one second to stop when global controls are enabled. Esc once in the draft clears the draft.
- Moving the pointer or typing in another app interrupts a desktop action. Freeglide reassesses the screen after a short idle period and does not replay the old action.
- Sensitive actions pause for review and require a mouse click or physical F8. Voice cannot approve. Check the destination and preview before continuing.
- With control off, requests are limited to guidance and previews. Keep Practice mode on while learning the app.
- **Settings → Usage** shows a local budget for requests and listening minutes. Provider service limits are separate.
- **Settings → Privacy** manages connections, history and saved preferences. History, settings and usage remain on this computer.

## Privacy

The selected AI provider receives the user request and the screenshot needed to perform it. Voice audio is sent to the selected provider's speech service when available; Windows dictation runs locally for other providers. Freeglide does not save screen frames or audio to disk. Provider keys use the operating system credential store. Text history and settings are stored under `~/.freeglide/` and can be deleted in **Settings → Privacy**. Review the selected provider’s data terms before connecting. On Google’s free tier, Google may use submitted data to improve its products.

## Publish the website on GitHub Pages

The site lives in `docs/`, and the workflow at `.github/workflows/pages.yml` publishes it on pushes to `main` or `master`. Push the repository to GitHub, then set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. The workflow creates the site’s canonical URL, social image URL, `robots.txt` and sitemap from the Pages URL. The current Windows download is included at `docs/downloads/Freeglide-Setup.exe`.

## Development and verification

- Run `.venv\Scripts\python.exe -m unittest discover -v` on Windows or `.venv/bin/python -m unittest discover -v` on a graphical Unix desktop. Tests use synthetic inputs and simulated provider responses; they do not prove access to a paid service or a physical-device installation.
- Run `start-windows.bat --self-test` or `Freeglide.exe --self-test` to check UI startup, audio-library loading, keyring availability and tool schemas without reading credentials or starting a capture session.
- See [CHECKLIST.md](CHECKLIST.md) for hands-on checks. A real provider sign-in, paid service acceptance, clean-account installation, macOS permissions and Linux X11 session must be verified on the target setup.
- Build locally with PyInstaller: `python -m PyInstaller --noconfirm Freeglide.spec`. On Windows, compile `installer.iss` with Inno Setup, then run `python release.py` to verify packaged Python modules, gather third-party notices and refresh the website’s latest installer download.
- The Gemini Lite model can be overridden with `FREEGLIDE_MODEL`. The Lite microphone threshold is `FREEGLIDE_LOUDNESS` (default 500). Atkinson Hyperlegible and the website fonts include their license notices in the source tree.
