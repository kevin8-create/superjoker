<p align="center"><img src="docs/icon.png" width="86" alt="superjoker"></p>
<h1 align="center">superjoker</h1>

<p align="center">A bilingual Windows desktop assistant with a voice-reactive Möbius orb.</p>

[中文说明](README.zh-CN.md) · [Download for Windows x64](https://raw.githubusercontent.com/kevin8-create/superjoker/2e1c3644c3dd595321242e4d2f8ea88dea65ac1f/v1.0.0/superjoker-Setup-x64.exe) · [20-second demo](https://raw.githubusercontent.com/kevin8-create/superjoker/2e1c3644c3dd595321242e4d2f8ea88dea65ac1f/v1.0.0/demo.mp4) · [How we made it](docs/Story.md)

![Gold-white console with three particle rings, a forecast, an agenda and a map](docs/dashboard.png)

Three particle rings move around a gold-white sphere. They respond to your voice level, draw inward while the assistant thinks, and open as the reply arrives. Switch to a small, always-on-top widget when you need your desktop back.

<p align="center">
  <img src="docs/focus.png" width="40%" alt="Focus in mist pink">
  <img src="docs/earth.png" width="40%" alt="Drag to rotate the Earth">
  <img src="docs/widget.png" width="16%" alt="Desktop widget">
</p>

## Get started

1. Download [**superjoker-Setup-x64.exe**](https://raw.githubusercontent.com/kevin8-create/superjoker/2e1c3644c3dd595321242e4d2f8ea88dea65ac1f/v1.0.0/superjoker-Setup-x64.exe) from [Releases](https://github.com/kevin8-create/superjoker/releases/latest). The unsigned installer needs Windows x64 and [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/). Compare `Get-FileHash .\superjoker-Setup-x64.exe` with [SHA256SUMS.txt](https://raw.githubusercontent.com/kevin8-create/superjoker/2e1c3644c3dd595321242e4d2f8ea88dea65ac1f/v1.0.0/SHA256SUMS.txt) before installing.
2. Open **superjoker** or **superjoker widget**. Click **EN** or **ZH** to switch the entire interface. Type `what time is it?` or `today's agenda`. These commands work without an API key.
3. For open-ended chat, save your own [DeepSeek API key](https://platform.deepseek.com/api_keys) in Settings. The default model is `deepseek-flash`. You can also choose `deepseek-v4-pro`. API charges may apply.
4. For voice, click the microphone and confirm the optional model download of about 238 MB. Say **Hey superjoker**, then ask a question in English or Chinese. The conversation stays active for about 25 seconds after an exchange, then returns to wake listening. Click the microphone again to stop listening. Install the appropriate Windows voice for spoken replies.

## Everyday controls

| Action | Shortcut or example |
| --- | --- |
| Console, Focus, Earth, widget | `1`, `2`, `3`, `4` outside a text box |
| Cycle the five palettes or switch between one and three rings | `T` or `R` |
| Full screen or back | `F11` or `Esc` |
| Schedule a reminder while the app is running | `remind me tomorrow at 09:30 to water the plants` |
| Save and recall a preference | `remember I like short replies` then `list memories` |
| Read the forecast for the selected city | `weather` |

The console shows device load, a live forecast, and a map with illustrative routes from Nanjing. Drag the globe in Earth view. The demo uses sample data and simulated voice states.

## Where data goes

- The microphone starts off every time. SenseVoiceSmall and Silero VAD run locally through sherpa-onnx. Audio stays on the PC. Optional model files live under `%LOCALAPPDATA%\Superjoker\Models`.
- Windows DPAPI protects the saved key. Chat history, tasks, memories and preferences are plain text in `%LOCALAPPDATA%\Superjoker\UserData`. Keep that folder private. The app has no computer-control feature.
- General chat sends the question, up to 20 recent messages and 20 memories, today's agenda, local time, city and weather to [DeepSeek](https://api-docs.deepseek.com/). Earlier local commands can appear in that history.
- Weather requests send the selected coordinates to [Open-Meteo](https://open-meteo.com/). A city lookup may send the city name. The free endpoint is for non-commercial use.

## Run from source

Use Windows x64, Python 3.12 and WebView2. Run these commands in the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover
.\.venv\Scripts\python.exe app.py
```

For the widget, add `--widget` to the last command. To prefetch speech models, run `.\.venv\Scripts\python.exe tools\fetch_models.py`. To build the installer, run `.\.venv\Scripts\python.exe -m PyInstaller --clean -y superjoker.spec` followed by `ISCC.exe install.iss` with Inno Setup 6.7 on your PATH. The installer is written to `dist\`.

## Credits

[GPL-3.0](LICENSE). Inspired by [GDDXX-Jarvis](https://github.com/shitoudaidi/GDDXX-Jarvis). The [notices](NOTICE.md) cover the NASA Earth textures, fonts, runtime, services and separate speech model licenses.
