# Freeglide

Talk or type, and it works your computer: opens apps and web pages, searches, clicks and types.

## Start on Windows
1. Install Python from https://www.python.org/downloads/ and tick **Add python.exe to PATH**.
2. Right-click the zip and choose **Extract All**.
3. Double-click **start-windows.bat**. The first run takes a minute or two.
4. Paste a free Gemini key from https://aistudio.google.com/apikey

## Start on Mac or Linux
Open a terminal in this folder and run `sh start-mac-linux.sh`

- Mac: use Python from python.org. In System Settings > Privacy & Security, allow Terminal under
  Screen Recording, Accessibility and Microphone, then reopen it.
- Linux: needs an X11 session. First run `sudo apt install python3-tk python3-venv libportaudio2`

## Use it
1. The first time, tick **Practice mode**. It points at what it would do and does nothing.
2. Press **Talk** (or Ctrl+Space), say what you want, then pause.

Try:
- "Search for trains from Chennai to Bengaluru"
- "Open Notepad and write a shopping list"
- "Where is the download button?"

**Stop it:** press Stop, move your mouse, or press Esc (Windows and Linux).
It asks before sending, deleting, paying or installing. F8 also means yes.

## Before you use it
- Pictures of your whole main screen and your voice recording go to Google. On the free tier,
  Google uses them to improve its products. Close banking, work and private windows first.
- It can make mistakes, and text on a web page could try to mislead it. Watch it while it works.
  The approval question is a safety net, not a guarantee.
- Don't ask it to type passwords, one-time codes or card numbers.
- Each step uses one free request. Daily limits apply.
- Your key is saved as plain text in `.freeglide_key` in your home folder. Delete it to change keys.

## Settings (environment variables)
- `FREEGLIDE_MODEL`: default `gemini-3.5-flash-lite`. `gemini-3.8-flash` is smarter but has a far
  lower free daily limit.
- `FREEGLIDE_LOUDNESS`: default 500. Raise it if listening doesn't stop in a noisy room.
