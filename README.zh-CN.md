<p align="center"><img src="docs/icon.png" width="86" alt="superjoker"></p>
<h1 align="center">superjoker</h1>

<p align="center">让声音带动三条莫比乌斯环的 Windows 中英双语桌面助手。</p>

[English](README.md) · [下载 Windows x64 版](https://raw.githubusercontent.com/kevin8-create/superjoker/0502b5b33e8ac88b5ed6d6d6365dae298bea89bc/v1.0.1/superjoker-Setup-x64.exe) · [20 秒演示视频](https://raw.githubusercontent.com/kevin8-create/superjoker/0502b5b33e8ac88b5ed6d6d6365dae298bea89bc/v1.0.1/demo.mp4) · [设计过程](docs/Story.md) · [v1.0.1 说明](RELEASE.md)

![金白主界面，中央为粒子球与三条莫比乌斯环，右侧有天气、日程和世界地图](docs/dashboard.png)

三条莫比乌斯粒子环围绕金白色球心。麦克风打开后，等待状态会显示输入电平，三环和球体跟随收音起伏。思考时轨道向内收拢，回答开始后再展开。想把桌面留给手头的工作，可以在应用里切换到置顶小组件。

<p align="center">
  <img src="docs/focus.png" width="40%" alt="雾灰粉专注界面">
  <img src="docs/earth.png" width="40%" alt="可拖动的地球">
  <img src="docs/widget.png" width="16%" alt="桌面组件">
</p>

## 第一次使用

1. 从[发布页](https://github.com/kevin8-create/superjoker/releases/latest)或此处下载 [**superjoker-Setup-x64.exe**](https://raw.githubusercontent.com/kevin8-create/superjoker/0502b5b33e8ac88b5ed6d6d6365dae298bea89bc/v1.0.1/superjoker-Setup-x64.exe)。需要 Windows x64 和 [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/)。本版未做代码签名，安装前可运行 `Get-FileHash .\superjoker-Setup-x64.exe`，对照发布页里的 [SHA256SUMS.txt](https://raw.githubusercontent.com/kevin8-create/superjoker/0502b5b33e8ac88b5ed6d6d6365dae298bea89bc/v1.0.1/SHA256SUMS.txt) 校验。
2. 打开桌面上的 **superjoker**。安装器默认只创建一个桌面快捷方式。小组件在应用内切换。点 **EN** 或 **ZH** 即可切换整个界面的语言。先输入「现在几点了」或「今天有什么安排」，这两条指令无需 API 密钥。
3. 想自由对话，在设置中保存自己的 [DeepSeek API 密钥](https://platform.deepseek.com/api_keys)。默认使用 `deepseek-flash`，可选 `deepseek-v4-pro`。DeepSeek Flash 按 token 计费。一般闲聊也可能调用接口。应用不会按问题复杂度自动切换模型。
4. 需要语音时，点击麦克风。初次识别需下载约 238 MB 的 SenseVoice 和 Silero。下载完成后再点一次麦克风。说 **Hey superjoker**，接着用中文或英语提问。支持停顿和重复唤醒。如果没有反应，点「直接对话」。约 25 秒没有语音后回到等待唤醒。再次点击麦克风即可关闭监听。每次打开时麦克风默认关闭。

## 语音朗读

[试听本地中英双语男声](https://raw.githubusercontent.com/kevin8-create/superjoker/0502b5b33e8ac88b5ed6d6d6365dae298bea89bc/v1.0.1/superjoker-voice-preview.wav)

设置页可以分别手动下载两个可选包，安装器都不附带。

| 可选包 | 大小 | 作用 |
| --- | --- | --- |
| 增强唤醒 | 约 33 MB | `sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20`。只用来确认疑似的短唤醒词。 |
| 中英男声 | 约 350 MB | Kokoro multi-lang v1.0。中文 `zm_yunjian`，英文 `bm_george`。离线合成。 |

选择沉稳男声、自然男声或 Windows 原声，然后保存。没有下载男声时，使用 Windows 语音。本地合成不会另开音频云服务。这两个扩展包托管在 GitHub `k2-fsa/sherpa-onnx`，下载后校验 SHA-256。

本版语音只验证过合成音，不代表所有电脑上的效果都相同。

## 常用操作

| 想做什么 | 操作或示例 |
| --- | --- |
| 主界面、专注、地球、小组件 | 在输入框外按 `1`、`2`、`3`、`4` |
| 轮换五种配色、切换单环与三环 | `T`、`R` |
| 全屏、返回 | `F11`、`Esc` |
| 设置提醒，提醒时需保持程序运行 | `明天上午九点半提醒我给花浇水` |
| 保存和查看偏好 | `记住我喜欢简短的回答`，然后输入 `列出记忆` |
| 查看所选城市的天气 | `天气` |

主界面提供设备状态、天气和从南京出发的世界城市示意线。切到地球视图后可以拖动旋转。演示使用示例数据和模拟语音状态。

## 数据与隐私

- 每次启动时麦克风都处于关闭状态。语音活动检测和识别通过 sherpa-onnx 在本机运行 Silero VAD 和 SenseVoiceSmall，音频留在电脑上。语音合成使用 %LOCALAPPDATA%\Superjoker\Speech。识别与唤醒模型位于 `%LOCALAPPDATA%\Superjoker\Models`。
- API 密钥由 Windows DPAPI 加密。聊天记录、日程、记忆和偏好以明文存放在 `%LOCALAPPDATA%\Superjoker\UserData`，请勿公开此文件夹。应用没有控制电脑的功能。
- 自由对话时，[DeepSeek](https://api-docs.deepseek.com/zh-cn/) 会收到当前问题、最近最多 20 条消息与 20 条记忆、当日日程、本地时间、城市和天气。消息历史可能包含之前执行的本地指令。
- [Open-Meteo](https://open-meteo.com/) 会收到所选城市的坐标，部分城市还需发送城市名进行查询。免费接口适用于非商业用途。
- 增强唤醒和男声需在设置里手动下载，来源为 GitHub。本地合成留在本机。

## 从源码运行

准备 Windows x64、Python 3.12 和 WebView2。在项目根目录运行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover
.\.venv\Scripts\python.exe app.py
```

最后一条命令加 `--widget` 即可直接打开小组件。可用 `.\.venv\Scripts\python.exe tools\fetch_models.py` 预先下载语音模型。可选下载和检查命令包括 `python -m tools.fetch_speaker`、`python -m tools.fetch_keyword`、`python app.py --self-test`、`python app.py --voice-test`、`python app.py --neural-test`，以及 `node test_pulse.js`。制作安装包需要将 Inno Setup 6.7 加入 PATH，依次运行 `.\.venv\Scripts\python.exe -m PyInstaller --clean -y superjoker.spec` 和 `ISCC.exe install.iss`。安装包出现在 `dist\`。

## 许可与致谢

按 [GPL-3.0](LICENSE) 开源。设计灵感来自 [GDDXX-Jarvis](https://github.com/shitoudaidi/GDDXX-Jarvis)。NASA 地球贴图、字体、运行库、服务和可选语音模型的许可说明请见[第三方声明](NOTICE.md)。使用说明见 [GUIDE.md](GUIDE.md)。
