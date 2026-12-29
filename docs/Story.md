# Building superjoker

We wanted to tell whether a voice assistant was listening or answering without reading a status label. That gave us a test for each design. Could we follow the sphere, the three orbits and the conversation at the same time?

![Three iterations of the same sphere with wide bands, dashed paths and particle rings](process.png)

## Finding the center

In the first version, the rings were broad bands of light. At desktop size, the crossing points were brighter than the center of the sphere. The next version used dashed paths. The silhouette was easier to read, but the dashes made the orbits look rigid.

We kept one level ring and two diagonals. Each strip makes a half twist around its loop. Fine particles trace the three surfaces, with a little more weight on the outer stroke. The sphere keeps a bright horizontal line through its center. A similar silhouette survived at 16 pixels in the Windows icon.

## Giving the rings a voice

At rest, the rings breathe slowly. While listening, the app smooths the microphone level so a syllable can move the particles without making the whole frame jump. The rings contract during thinking and open again as a reply streams or plays aloud. The demo drives these states with simulated input and uses sample data.

![Gold and white console](dashboard.png)

## Keeping the rest quiet

The console shows time, device load, weather, today's agenda, and routes drawn from Nanjing. A missing weather reading breaks the graph. A single processor reading appears as a point. The routes are illustrations.

Focus mode keeps the sphere and the conversation. The widget fits next to a document. In Earth view, dragging turns a globe textured with day and night imagery from NASA.

<p align="center"><img src="focus.png" width="40%" alt="Focus view"> <img src="widget.png" width="16%" alt="Windows widget"> <img src="earth.png" width="40%" alt="Earth view"></p>

## From prototype to Windows

The visual layer uses local HTML, CSS, Canvas and WebGL. A Python host runs it inside WebView2 using pywebview. A local command parser handles common queries and reminders. For voice, Silero VAD detects speech, SenseVoiceSmall transcribes it, and Windows SAPI reads replies aloud. Open-ended questions use DeepSeek with a personal API key.

Grok Build and Codex helped implement and review the interface, local services, tests and release assets. We checked short and long input levels, exchanged simulated voice states, and passed synthesized speech through the local recognizer. A render review also caught a caption over the listening indicator. Giving the label its own space kept the center clear even when the frame moved.

[Getting started and privacy](../README.md) · [中文说明](../README.zh-CN.md) · [Credits and licenses](../NOTICE.md)
