# superjoker v1.0.1

Say **Hey superjoker**. The sphere and three particle rings now show how much sound reaches the app while it waits. If it misses the phrase, choose **Talk now** to start a conversation.

## What changed

- Local speech recognition handles more pronunciations, short pauses after “Hey” and repeated calls. An optional acoustic check confirms uncertain short wake phrases. It cannot send a command on its own.
- A lower-pitched bilingual voice adds subtle electronic effects. Choose a natural male voice or Windows speech in Settings. Common wake responses are pre-rendered to reduce delay.
- Reminders understand more word orders. Dismissed alerts stay dismissed after restart.
- Widget transitions run on the Windows UI thread to prevent freezes. The default installation adds one desktop shortcut.

## Installation and privacy

Close the earlier version before installing. Verify the SHA-256 digest of the unsigned Windows x64 installer. Existing data stays in the Windows user profile. Each launch starts with the microphone off.

The base recognition download is about 238 MB. In Settings you can separately install enhanced wake recognition (33 MB) and Kokoro speech (350 MB). Model weights are separate downloads. Without the voice pack, the app uses Windows speech.

Local commands and speech processing incur no DeepSeek charges. General chat sends text and context to the selected model and is billed by token. See the [privacy summary](README.md#where-data-goes).

Wake-up and speech tests used synthetic audio. Microphone selection, room noise and pronunciation can affect real-world performance.