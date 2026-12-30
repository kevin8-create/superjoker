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
- Optional conversations use the [DeepSeek API](https://api-docs.deepseek.com/). Bring your own account and API key. DeepSeek Flash is billed by token. Charges and service terms apply.

## Optional model downloads

The repository and installer exclude speech weights. Optional packs are downloaded only when you start them. The app verifies the expected size and SHA-256 digest of each file before installation. The models retain their own terms. Review those terms before use or redistribution.

- [SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) by FunAudioLLM, FunASR Model License. [Quantized model and tokens](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09). First recognition uses this pack with Silero, about 238 MB together.
- [Silero VAD](https://github.com/snakers4/silero-vad) by Silero, MIT license. [Model for sherpa-onnx](https://huggingface.co/csukuangfj/sherpa-onnx-silero-vad).
- The base recognition downloads use Hugging Face and can fall back to hf-mirror.com if the primary download fails. Speech detection and transcription run on the computer.
- The [enhanced wake model](https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html) is about 33 MB and uses `sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20`. It only confirms a suspected short wake word. It is not bundled. Hosted with the other optional sherpa-onnx packs on GitHub [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). Review that model's own terms before use.
- The [Kokoro bilingual pack](https://k2-fsa.github.io/sherpa/onnx/tts/all/Chinese-English/kokoro-multi-lang-v1_0.html) is about 350 MB and uses [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), Apache 2.0. Chinese voice `zm_yunjian`, English voice `bm_george`. Offline synthesis on the computer. No extra audio cloud service is used. Hosted on GitHub [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) and checked with SHA-256.

The four short prompts in hud/voice and the voice preview are synthesized with Kokoro. No audio from a film or user recordings is included.

The product names above remain the property of their respective owners.
