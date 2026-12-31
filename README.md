# Gesture Control

Control your Windows PC with hand signs and a webcam. Pause YouTube, change the volume, and open or close apps without touching the keyboard. Built with Python, MediaPipe and OpenCV.

**Status:** v1 is in development on the `v1` branch and isn't ready to use yet.

## Versions

Each version has its own branch, with one commit per step.

| Branch | Adds | Status |
|---|---|---|
| `v1` | Hand signs for YouTube, volume and apps | In development |
| `v2` | Hand mouse and floating keyboard | Planned |
| `v3` | WhatsApp control | Planned |
| `v4` | Training your own signs | Planned |
| `v5` | System tray app and installer | Planned |

## Privacy

Your webcam pictures stay on your PC and are never saved. MediaPipe, the Google library that finds your hand, does send Google data about its performance and how it is used ([privacy policy](https://policies.google.com/privacy)). The app can't turn this off, so it asks for your permission before MediaPipe first starts.

## Licence

[MIT](LICENSE)
