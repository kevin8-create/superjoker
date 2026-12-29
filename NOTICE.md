# superjoker · third-party notices

superjoker is distributed under the GNU General Public License v3.0. See [LICENSE](LICENSE).
This is an independent Windows project. The particle geometry, dashboard implementation, brand and integrations were developed for superjoker. The desktop workflow was inspired by [GDDXX-Jarvis](https://github.com/shitoudaidi/GDDXX-Jarvis) by shitoudaidi and contributors (GPL-3.0). We used its published asset references, font subsets and Earth textures, and its model manifest to verify speech model files. The original authors do not endorse this project.

## Graphics and type

- Day and night Earth images are from NASA Blue Marble and NASA Earth Observatory Black Marble, via [three-globe](https://github.com/vasturiano/three-globe) and the GDDXX-Jarvis distribution. Credits are in hud/SOURCE.txt. The lines are illustrative arcs from Nanjing. No live connections or locations are inferred.
- The local Saira, Michroma and JetBrains Mono subsets are distributed under the SIL Open Font License 1.1. See the accompanying license texts in hud/fonts.

## Runtime and services

- The package includes Python, pywebview, pythonnet, pywin32, NumPy, requests, PortAudio, sounddevice, sherpa-onnx, ONNX Runtime and supporting libraries. See the [licenses directory](licenses) for distribution notices and [requirements.txt](requirements.txt) for pinned versions. PyInstaller builds the executable under its bootloader exception. Inno Setup is used to create the per-user installer.
- Microsoft Edge WebView2 Runtime and installed Windows SAPI voices are provided separately on the target computer. See [Microsoft's WebView2 distribution page](https://developer.microsoft.com/microsoft-edge/webview2/).
- Weather and geocoding use [Open-Meteo](https://open-meteo.com/) with attribution. See [usage terms](https://open-meteo.com/en/terms) and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The free endpoint is intended for non-commercial use. Forecasts are localized, sampled and plotted. Seek appropriate service access for a commercial deployment.
- Optional conversations use the [DeepSeek API](https://api-docs.deepseek.com/). Bring your own account and API key. Charges and service terms apply.

## Optional model downloads

The repository and installer exclude speech weights. The app verifies the expected size and SHA-256 digest of each file before installation. The models retain their own terms. Review those terms before use or redistribution.

- [SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) by FunAudioLLM, FunASR Model License. [Quantized model and tokens](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09).
- [Silero VAD](https://github.com/snakers4/silero-vad) by Silero, MIT license. [Model for sherpa-onnx](https://huggingface.co/csukuangfj/sherpa-onnx-silero-vad).
- Downloads use Hugging Face and can fall back to hf-mirror.com if the primary download fails. Speech detection and transcription run on the computer.

The product names above remain the property of their respective owners.
