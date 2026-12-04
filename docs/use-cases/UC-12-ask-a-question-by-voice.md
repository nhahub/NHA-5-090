# UC-12 — Ask a question by voice

## Summary

|                     |                                                                                                                  |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 10, weight 9 (Section 5)                                                                                    |
| Goal                | Ask a question by voice                                                                                          |
| Primary actor       | Visitor                                                                                                          |
| Supporting systems  | Local STT / TTS models                                                                                           |
| Linked requirements | REQ16, REQ18, REQ26                                                                                              |
| Delivery            | Only if time remains: Home and Explore pages, Leaflet map, tours UI, accounts, voice (tasks 20–24, Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                      | Type       | Priority | Weight |
|:------|:-----------------------------------------------------------------------------------------------------------------|:-----------|:---------|:-------|
| REQ16 | Push-to-talk voice: record one question, review the transcript, get the normal text answer, optional speech      | Functional | P6       | 1      |
| REQ18 | Every generated visitor answer passes the Safety and Provenance Guard (allow, qualify, clarify, redirect, block) | Security   | P0       | 7      |
| REQ26 | Microphone only after explicit action, visible transcript, raw audio discarded, text fallback                    | Privacy    | P6       | 1      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.12)

    Feature: Ask a question by voice

      @REQ26
      Scenario: Microphone only after an explicit action
        Then the browser does not ask for the microphone when the page loads
        When the visitor presses the record button
        Then the browser asks for permission to use the microphone

      @REQ26
      Scenario: Permission denied
        When the visitor denies microphone permission
        Then the text input stays available
        And a message explains that voice is not available

      @REQ16 @REQ26
      Scenario: Transcript review before sending
        When the visitor records one question
        Then the transcript is shown
        And the visitor can edit it before sending

      @REQ16 @REQ17
      Scenario: Mixed Arabic and English question
        When the visitor records a question that mixes Arabic and English
        Then the transcript is shown for review
        And the visitor can correct it before sending

      @REQ18
      Scenario: Voice goes through the same checks as text
        When the visitor sends the reviewed transcript
        Then the request follows the same path as a typed message
        And the Guard decision is applied before the answer is shown

      @REQ26
      Scenario: Raw audio is discarded
        When the transcription is finished
        Then the raw audio is deleted
        And no audio is written to logs

      @REQ16
      Scenario: Speech recognition fails
        Given the local speech recognition model is unavailable
        When the visitor records a question
        Then a message states that voice input failed
        And the visitor can type the question instead

      @REQ16
      Scenario: Optional spoken answer
        When the visitor selects "play answer"
        Then the answer is read aloud
        And if speech output fails the text answer stays visible

## Interface contract (Section 10)

### Voice endpoints (Section 10.7)

| Method and path                 | Input                                          | Returns                                    |
|:--------------------------------|:-----------------------------------------------|:-------------------------------------------|
| `POST /api/v1/voice/transcribe` | Multipart: `audio` (one question) and `locale` | `{ "request_id", "transcript", "locale" }` |
| `POST /api/v1/voice/speak`      | `{ "request_id", "text", "locale" }`           | Audio of the text                          |

The audio is processed by local models on the application server and deleted after transcription. It is never sent to an external speech API, stored or logged. The transcript goes back to the visitor for review, and the reviewed text is sent through `POST /api/v1/chat` like any typed message (Appendix A.5, D6).

`locale` in `transcribe` is a hint. Visitors may mix Egyptian Arabic and English in one question, so the endpoint also accepts `auto`. The transcript always goes back to the visitor for review, so a wrong transcription can be corrected before the question is sent. Whisper runs locally with a multilingual model. Optional Arabic playback uses Meta MMS-TTS's general Arabic model; it is not specifically Egyptian dialect. English playback uses local Piper.

### Implementation

The application uses faster-whisper 1.2.1 for local multilingual recognition, `facebook/mms-tts-ara` through Transformers 4.57.3 and PyTorch 2.15.0 for Arabic speech, and Piper 1.8.0 for English synthesis. The Arabic MMS-TTS model is CC-BY-NC 4.0 and is restricted to non-commercial use. The backend converts the in-memory PCM samples directly for recognition and synthesizes audio in memory. Model weights are downloaded once into `SPEECH_MODELS_DIR` (the Docker deployment mounts this to a persistent volume); no API keys or metered speech service are required. The backend runs the models on CPU by default. The browser converts each recording to mono 16 kHz PCM WAV, and the backend accepts one recording of up to 30 seconds and 10 MB. First use needs internet access to download the models; afterward the cached models can run locally.

## Diagrams (Section 11)

![Sequence diagram — voice question (UC-12)](figures/figSeqVoice.png)

*Sequence diagram — voice question (UC-12)*

The browser sends the audio to the API, which transcribes it with a local model and discards the in-memory audio after transcription. The visitor reviews the transcript before it is sent. From then on the request follows the typed-text path, including the specialists the Concierge selects. If speech recognition fails, the visitor can type the question instead.

## QA refinements (Section 9)

| ID    | Gap found in the draft               | Refinement                                                                                                                                                | Requirement |
|:------|:-------------------------------------|:----------------------------------------------------------------------------------------------------------------------------------------------------------|:------------|
| QA-20 | The audio retention rule was unclear | Raw audio is processed by local models, never sent to a speech API, deleted after transcription and never logged (Appendix A.5, D6) | REQ26       |
| QA-21 | Voice input might skip the Guard     | The reviewed transcript follows exactly the same path as a typed message                                                                                  | REQ18       |
