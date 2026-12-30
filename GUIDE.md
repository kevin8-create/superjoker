# superjoker

本地 Windows 桌面助手。界面、识别和本地合成在本机处理。网络用于天气、你主动测试密钥、发送需要 DeepSeek 的对话，以及你在设置里手动下载的可选模型。

A local Windows desktop assistant. The interface, recognition, and local synthesis stay on this machine. Network access is used for weather, a key test you start, a DeepSeek chat you send, and optional models you download yourself in Settings.

## 启动 / Start

开发目录中，用 Python 3.12 运行：

```text
python app.py
python app.py --widget
```

打包后从桌面的 **superjoker** 快捷方式打开。安装器默认只创建这一个快捷方式。小组件在应用内切换。`--widget` 仍可直接以桌面组件启动。

After packaging, open the **superjoker** desktop shortcut. The default installation adds one desktop shortcut. Switch to the widget inside the app. `--widget` still starts the desktop widget directly.

数据目录 / Data folder: `%LOCALAPPDATA%\Superjoker\UserData`  
测试可用环境变量 `SJ_TEST_ROOT` 指向临时目录。  
Set `SJ_TEST_ROOT` to a temporary folder for QA.

模型和 `hud` 目录需与 `app.py` 或 `superjoker.exe` 同级。  
Keep `models` and `hud` next to `app.py` or `superjoker.exe`.

## 使用 / Use

- 右上角 **EN / ZH** 切换界面语言，设置会保存。  
  Use **EN / ZH** at the top right to switch language. The choice is saved.
- 默认城市是南京。天气来源为 Open-Meteo。  
  The default city is Nanjing. Weather comes from Open-Meteo.
- 每次打开时麦克风默认关闭。点麦克风后，初次识别需下载约 238 MB 的 SenseVoice 和 Silero。下载完成后再点一次麦克风。  
  The microphone starts off every time. The first recognition download is about 238 MB for SenseVoice and Silero. Once it finishes, click the microphone again.
- 等待唤醒时会显示输入电平，三环和球体跟随收音。支持停顿和重复唤醒。没有反应时，点「直接对话 / Talk now」。约 25 秒没有语音后回到等待。  
  Waiting shows the input level. The three rings and the sphere follow incoming speech. Pauses and a repeated wake are accepted. If nothing happens, click **Talk now**. About 25 seconds with no speech returns to waiting.
- 设置页可分别手动下载增强唤醒（约 33 MB）和中英男声（约 350 MB）。增强唤醒只确认疑似短唤醒词，未随包分发。男声未下载时使用 Windows 原声。  
  Settings can separately download enhanced wake (about 33 MB) and the male voice (about 350 MB). Enhanced wake only confirms a suspected short wake word and is not bundled. Without the male voice, replies use the Windows voice.
- 朗读可以选择沉稳男声、自然男声或 Windows 原声。合成语音时文字留在本机。  
  Choose **Low · subtle electronic tone**, **Natural male voice** or **Windows system voice**. Speech synthesis keeps the text on your device.
- 本地指令示例：现在几点、今天有什么安排、记住……、列出记忆、明天晚上八点半提醒我跑步、完成第 1 条、天气。  
  English examples: time, today's agenda, remember..., list memories, remind me tomorrow at 09:30 to..., complete task 1, weather.
- 自由对话默认 `deepseek-flash`，按 token 计费。一般闲聊也可能调用。应用不会按问题复杂度自动切换模型。  
  Open chat defaults to `deepseek-flash`, billed by token. Ordinary chat may call the API. The app does not switch models by question complexity.
- 设置里分开保存密钥和测试密钥。清除或测试前会确认。密钥不会显示在界面上。  
  Settings has separate Save key and Test key buttons. Clear and test ask for confirmation. The key is never shown back.
- 地图点开后在应用内查看，不会跳到外部网页。  
  The map opens inside the app. It does not jump to an external site.
- 快捷键：`T` 换皮肤，`R` 换星环，`1` `2` `3` `4` 切页，`F11` 全屏，`Esc` 关闭浮层或回到控制台。在输入框内打字时不会触发字母或数字快捷键。  
  Shortcuts: `T` skin, `R` rings, `1` `2` `3` `4` pages, `F11` fullscreen, `Esc` close overlay or return to console. Number and letter shortcuts are disabled while typing.

## 开发检查 / Development checks

```text
python -m tools.fetch_speaker
python -m tools.fetch_keyword
python app.py --self-test
python app.py --voice-test
python app.py --neural-test
node test_pulse.js
```

这些命令用于下载可选包或做本地检查。语音效果这轮只验证过合成音。  
These commands fetch optional packs or run local checks. Voice behaviour in this release was checked with synthesized speech only.

## 打包 / Packaging

```text
pyinstaller superjoker.spec
iscc install.iss
```

安装器未签名。安装目录是 `%LOCALAPPDATA%\Programs\superjoker`，不需要管理员权限，也不会覆盖用户数据。  
The installer is unsigned. It writes to `%LOCALAPPDATA%\Programs\superjoker`, does not need admin rights, and does not overwrite user data.

## 限制 / Limits

助手不能控制电脑、任意读写文件或打开外部网址。  
The assistant cannot control the computer, browse arbitrary files, or open external URLs.

合成音检查不等于所有电脑都能用。  
A synthesized-speech check does not mean every computer will work the same way.
