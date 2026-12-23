# RaahSaathi

RaahSaathi is an Android application foundation for an AI-powered smart glasses
assistance system. It is built with Kotlin, Jetpack Compose, Material 3, and
Navigation Compose.

## Build

Open this repository in Android Studio and sync the Gradle project, or run:

```powershell
.\gradlew.bat :app:assembleDebug
.\gradlew.bat :app:testDebugUnitTest
```

The UI includes welcome and mode selection, login/create-account preview forms,
accessible and companion navigation, voice-assistant states, language and alert
preferences, emergency-contact entry, and disconnected/empty states. Language
choices include English, Hindi, Kannada, and Marathi. Android speech recognition
and TextToSpeech are used for voice interactions. Account forms are presentation
only; entered data is not sent or saved. Demo-only glasses and hazard previews
are clearly identified as simulated.

Camera OCR, object detection, Bluetooth glasses control, location collection
or sharing, caregiver authentication, backend calls, and automatic SOS
notifications are not integrated. The SOS flow only opens the phone dialer for
the user to place a call.
