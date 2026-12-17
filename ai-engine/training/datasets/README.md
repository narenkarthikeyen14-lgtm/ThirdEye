# ThirdEye AI Engine — Dataset Strategy

## 1. Initial Baseline Dataset (General-Purpose Object Detection)

For Task 5.3 baseline evaluation only, ThirdEye uses **COCO 2017 (`val2017`)**:

- **Source:** https://cocodataset.org/ (`http://images.cocodataset.org/zips/val2017.zip` and `http://images.cocodataset.org/annotations/annotations_trainval2017.zip`)
- **Scale & Scope:** 5,000 validation images across 80 everyday object categories (`person`, `car`, `knife`, `bottle`, `backpack`, `cell phone`, etc.).
- **Annotations License:** Creative Commons Attribution 4.0 International (**CC BY 4.0**).
- **Images Terms of Use:** Flickr Terms of Use as documented at https://cocodataset.org/#termsofuse.

### Explicit Forensic Limitation
General-purpose COCO categories and everyday Flickr photographs **do not** validate forensic evidence recognition (e.g., firearms/caliber distinctions, bloodstain patterns, toolmarks, tampering traces, or crime-scene contextual relevance). Detections produced by the baseline model are strictly preliminary general-purpose object detections requiring qualified human forensic review.

---

## 2. Future Domain-Specific Fine-Tuning Strategy (Deferred)

When domain-specific forensic training is approved in a future phase:
1. **Strict Evidence Isolation:** Never train on live or unredacted `thirdeye_db` case evidence in public cloud notebooks. Use approved, de-identified, or synthetic/publicly licensed forensic benchmark datasets.
2. **Taxonomy Alignment:** Define explicit forensic class taxonomies separate from COCO everyday classes, with calibrated confidence thresholds and per-class precision/recall targets.
3. **Human-Verified Ground Truth:** Require qualified forensic examiner sign-off on training/validation labels before promoting any fine-tuned checkpoint to `config/models.yaml`.
