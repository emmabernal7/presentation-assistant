# Optional Lecture Narration & Audio Workflow (TTS)

Converts study guides or slide speaker notes into narrated audio using the optional TTS engines listed in `dependencies.json`.

## 1. Choosing a TTS Engine
| Engine | Mode | Best For |
| :--- | :--- | :--- |
| **`edge-tts`** | Cloud (Microsoft Edge neural voices, no API key) | **Default:** fast, lightweight, natural multilingual voices, no GPU needed. |
| **`piper1-gpl`** | Local (fast CPU ONNX models) | Fast offline narration on machines without a dedicated GPU. |
| **`kokoro`** | Local (high naturalness, lightweight) | Natural local narration with low hardware overhead. |
| **`coqui-ai-TTS`** | Local (voice cloning / XTTS) | Custom instructor voice cloning (use an isolated `.venv-tts/` and ideally a GPU). |

## 2. Recommended Workflow
1. Prepare a clean narration script (expand chemical formulas into spoken form, e.g., `\ce{H2O}` → *"water"* or *"H two O"*).
2. Generate audio inside an isolated virtual environment (`.venv-tts/`) to avoid dependency conflicts with `rdkit` or `browser-use`:
   ```powershell
   edge-tts --voice en-US-AndrewNeural --file lecture01_script.txt --write-media lecture01_audio.mp3
   ```
3. Keep large audio files (>20–50 MB) outside Git or host them via your LMS / cloud storage.
