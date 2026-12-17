# ThirdEye AI Engine (`thirdeye-ai`)

Modular deep-learning foundation and preliminary crime scene object detection engine for the **ThirdEye** forensic investigation and evidence intelligence platform.

> **Current Scope (Phase 5, Task 5.5):**  
> Implements **general-purpose image object detection** (`PekingU/rtdetr_r18vd` via ONNX Runtime CPU), **CCTV video intelligence** (bounded sequential frame sampling, RT-DETR detection, MIT-aligned ByteTrack tracking, `EXTRACTED_FRAME` derivatives), and **independent digital evidence authenticity examination** (deterministic image/video indicators, ELA/noise/timeline/spectrogram derivatives, and safe learned-model extension points for image & audio).  
> **Not implemented yet:** Backend worker integration, bundled learned image/audio tampering checkpoints, or domain-specific forensic fine-tuning.

---

## Selected Model & License Verification

| Attribute | Verified Value |
| :--- | :--- |
| **Model Architecture** | RT-DETR (Real-Time DEtection Transformer, ResNet-18vd backbone) |
| **Official Repository** | https://github.com/lyuwenyu/RT-DETR (**Apache-2.0**) |
| **Official Checkpoint** | https://huggingface.co/PekingU/rtdetr_r18vd (**Apache-2.0**, trained on COCO 2017, 80 classes) |
| **ONNX Artifact** | https://huggingface.co/onnx-community/rtdetr_r18vd (`onnx/model.onnx`, **82,572,357 bytes**, derived from `PekingU/rtdetr_r18vd`) |
| **Verified SHA-256** | `11843b02455cc24009aed24d4c40db721b1093be5ccd6bbe7b9c441abb1d0558` |
| **Input Tensor** | `pixel_values`: `float32[batch, 3, 640, 640]` (RGB, rescaled to `[0, 1]`) |
| **Output Tensors** | `logits`: `float32[batch, 300, 80]`; `pred_boxes`: `float32[batch, 300, 4]` (normalized `[cx, cy, w, h]`) |

> **Why not Ultralytics?** Ultralytics YOLO implementations carry AGPL-3.0 licensing constraints unless a commercial license is purchased. RT-DETR (`lyuwenyu/RT-DETR` and `PekingU/rtdetr_r18vd`) is permissively licensed under **Apache-2.0** for both code and weights.

---

### Dedicated AI Environment (Windows PowerShell)

`onnxruntime` provides official Windows wheels for Python `3.11`–`3.14` (not `3.15`). Keep `ai-engine/.venv` completely separate from `backend/.venv`.

```powershell
# 1. Create dedicated Python 3.12 virtual environment
cd D:\Projects\ThirdEye\ai-engine
py -3.12 -m venv .venv

# 2. Activate environment
.\.venv\Scripts\Activate.ps1

# 3. Install core + CPU inference + imaging + video dependencies
python -m pip install --upgrade pip
pip install -e ".[imaging,onnx,video]"
```

### Model Download

Download the verified ONNX checkpoint to `ai-engine/models/rtdetr_r18vd.onnx` (registered in `config/models.yaml`):

```powershell
mkdir -Force D:\Projects\ThirdEye\ai-engine\models
Invoke-WebRequest -Uri "https://huggingface.co/onnx-community/rtdetr_r18vd/resolve/main/onnx/model.onnx" -OutFile "D:\Projects\ThirdEye\ai-engine\models\rtdetr_r18vd.onnx"
```

---

## Inference & Annotation Usage

```python
from pathlib import Path
from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.model_loader import ModelRegistry
from thirdeye_ai.image_analysis import (
    RTDETROnnxDetector,
    annotate_image_detections,
    create_onnx_cpu_session_loader,
)

config = AiEngineConfig.from_env()
registry = ModelRegistry.from_yaml(
    Path("config/models.yaml"),
    model_dir=Path("models"),
    loader_fn=create_onnx_cpu_session_loader(config),
)
detector = RTDETROnnxDetector(registry=registry, config=config)

raw_bytes = Path("sample.jpg").read_bytes()
result = detector.detect(raw_bytes, declared_extension="jpg", confidence_threshold=0.5)
annotated = annotate_image_detections(raw_bytes, result.output.observations, declared_extension="jpg")
registry.release_all()
```

### Output Contract

`detector.detect(...)` returns `ImageAnalysisResult`:
- `output`: `AnalysisOutputPayload` (`analysis_id`, `model_name`, `model_version`, `inference_mode="AI_ENGINE_PRELIMINARY"`, `task_type="IMAGE_OBJECT_DETECTION"`, `observations`, `processing_metadata`, `uncertainty_statement`, `human_review_required=True`).
- `image_width`, `image_height`, `inference_duration_ms`, `confidence_threshold`, `device`.

`annotate_image_detections(...)` returns `AnnotatedImageResult` with non-destructive PNG/JPEG bytes, `source_sha256`, `sha256_hash`, dimensions, and `AnalysisDerivative`-compatible `derivative_metadata`.

---

## Configuration (`THIRDEYE_AI_*`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `THIRDEYE_AI_DEVICE` | `auto` | `cpu`, `cuda`, or `auto` (defaults safely to `cpu` when modern CUDA is unavailable) |
| `THIRDEYE_AI_MODEL_DIR` | `./models` | Base directory for local model artifacts |
| `THIRDEYE_AI_MAX_IMAGE_WIDTH` | `8192` | Maximum allowed input image width |
| `THIRDEYE_AI_MAX_IMAGE_HEIGHT` | `8192` | Maximum allowed input image height |
| `THIRDEYE_AI_MAX_IMAGE_BYTES` | `104857600` | Maximum allowed input payload size (100 MiB) |
| `THIRDEYE_AI_MAX_MEMORY_MB` | `2048` | Soft memory budget in MiB |
| `THIRDEYE_AI_LOG_LEVEL` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |

---

## Testing & Measured CPU Performance

```powershell
# Isolated unit tests + real CPU ONNX inference test (when models/rtdetr_r18vd.onnx is present)
$env:THIRDEYE_PRINT_REAL_METRICS = "1"
D:\Projects\ThirdEye\ai-engine\.venv\Scripts\python.exe -m unittest discover -s D:\Projects\ThirdEye\ai-engine\tests -v
```

- **Measured Local CPU Inference (`onnxruntime` `CPUExecutionProvider`, `intra_op_num_threads=2`, `inter_op_num_threads=1`):**
  - Sample image (`airport.jpg`, `640x427`): **`703.98 ms`**, `5` detections (`bus:0.930`, `bus:0.852`, `aeroplane:0.828`, `person:0.802`, `person:0.686`).

---

## Google Colab Evaluation & Dataset Strategy

- **Colab Notebook:** `training/colab_notebooks/rtdetr_r18vd_baseline_evaluation.ipynb` — evaluates `PekingU/rtdetr_r18vd` on COCO 2017 `val2017` (`pycocotools` precision, recall, mAP), measures GPU/CPU latency, exports ONNX, and computes SHA-256.
- **Dataset Strategy:** Documented in `training/datasets/README.md`.

---

## CCTV Video Intelligence & Multi-Object Tracking

- **Video Decoding:** `opencv-python-headless` (`5.1.0.95`, **Apache-2.0**) for sequential frame decoding without buffering entire videos in memory.
- **Multi-Object Tracker:** `ByteTracker` (`thirdeye_ai.video_intelligence.tracker`), implementing the two-stage ByteTrack association algorithm (`FoundationVision/ByteTrack`, **MIT License**).
- **Supported Formats:** `mp4`, `avi`, `mov`, `mkv`, `webm` (verified via container magic bytes and `cv2.VideoCapture` probe).
- **Conservative `VideoConfig` Defaults (8 GB RAM / Intel Core i5-4590S):**
  - `max_file_bytes`: `104,857,600` (100 MiB)
  - `max_duration_seconds`: `120.0` s
  - `max_width x max_height`: `3840 x 2160`
  - `sampling_fps`: `1.0` FPS, `max_sampled_frames`: `60`
  - `max_active_jobs`: `1` (single-job lock)
- **Tracking Limitations:** Temporary tracking IDs (`track_id: 1, 2, ...`) represent frame-to-frame bounding-box associations only. They never represent real-world identities, facial recognition, or biometrics, and can fragment under occlusion or low sampling FPS.
- **Measured Local CPU Video Performance:**
  - `test_real_rtdetr_video_pipeline_and_tracking` (`3` sampled frames at `640x427`, `rtdetr_r18vd` `1.0.0` + `ByteTracker`): **`4,729.56 ms`** total (`7` temporary tracks).
- **Local Demonstration Script:**
  ```powershell
  D:\Projects\ThirdEye\ai-engine\.venv\Scripts\python.exe D:\Projects\ThirdEye\ai-engine\scripts\demo_video_intelligence.py --video path\to\test_video.mp4
  ```

---

## Digital Evidence Authenticity Examination

Independent from object detection and CCTV tracking (`thirdeye_ai.authenticity`). Never returns definitive `AUTHENTIC` or `FAKE` verdicts; all outputs require qualified human forensic review.

- **Implemented Deterministic Techniques:**
  - **Image (`ImageAuthenticityAnalyzer`):** Error Level Analysis (`ELA_COMPARISON` PNG), 64x64 block high-pass Noise Residual (`NOISE_RESIDUAL` PNG), 8x8 JPEG block-boundary gradient ratio, and 2D FFT spectral ratio.
  - **Video (`VideoAuthenticityAnalyzer`):** Sequential frame property consistency, inter-frame MAD discontinuity indicators, duplicate/frozen frame indicators, temporal noise residual dispersion, and `VIDEO_ANOMALY_TIMELINE` PNG.
  - **Audio (`AudioAuthenticityAnalyzer`):** PCM WAV magic-byte/header validation, mono float32 decoding, pure-NumPy Log-Mel spectrogram (`AUDIO_SPECTROGRAM` PNG). Returns `INCONCLUSIVE` when no verified spoofing model is loaded.
- **Researched Learned Models & Datasets (Extension Points Only — No Unverified Weights Bundled):**
  - *Image:* **CAT-Net** (`mjkwon2021/CAT-Net`: Apache-2.0 code, CC-BY-4.0 weights/tampCOCO/compRAISE); **TruFor** (`grip-unina/TruFor`: non-commercial/informational only); **MVSS-Net** (`dong03/MVSS-Net`: no explicit root `LICENSE`). Interface: `LearnedImageForensicsModel`.
  - *Audio:* **AASIST** (`clovaai/aasist`: MIT code); **ASVspoof 2019/2021** datasets (**ODC-By**). Interface: `AudioSpoofingModel`.
- **Known False-Positive Sources & Limitations:** Social-media/messaging recompression, camera HDR/denoising, flat backgrounds, static CCTV scenes, variable-bitrate encoding, and microphone/codec domain shift can trigger deterministic indicators. No dataset-wide tampering accuracy is claimed without completed evaluation.

---

## Known Limitations

1. **General-purpose COCO classes only:** Baseline detections reflect everyday COCO categories, **not** validated forensic evidence identification.
2. **Uncalibrated confidence scores:** Raw sigmoid scores are not calibrated probabilities.
3. **Colab COCOeval metrics:** Not yet executed on Colab in this task; only local CPU sample latency has been measured.
4. **Hardware target:** Configured conservatively for CPU execution (`Intel Core i5-4590S`, `8 GB RAM`, `GT 730` not used for CUDA).
