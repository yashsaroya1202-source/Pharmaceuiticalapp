# PharmaPrint Inspector v2.0 — Vision Quality Suite

A Windows desktop academic prototype for screening pharmaceutical package micro-print differences against a trusted reference image. It uses local OpenCV image processing; it is not a certified pharmaceutical authentication system.

## Interface and implemented modules
- Dark industrial-style desktop interface with workspace navigation.
- Reference and sample image loading (PNG, JPG, BMP, TIFF).
- USB webcam / microscope camera single-frame capture.
- ORB feature-based alignment (with resize fallback).
- Optional manually selected micro-print ROI.
- Structural similarity approximation, changed-pixel area, edge mismatch and sharpness metrics.
- Defect overlay and difference heatmap.
- Folder-based batch screening.
- Local SQLite inspection archive.
- JSON, CSV or TXT report export plus annotated overlay image.

## Requirements
- Windows 10/11
- Python 3.10 or newer (64-bit recommended)
- A webcam or USB microscope is optional; image upload works without it.

## Run
1. Extract this folder.
2. Double-click `launch.bat`, or open a terminal in this folder.
3. Run `python -m pip install -r requirements.txt`
4. Run `python app.py`

## Sample data
Open `samples/reference_packaging.png` as the trusted reference. Try `samples/sample_clean_variation.png` and `samples/sample_with_print_defect.png` as sample images.

## Important spectral limitation
The RGB / Visible selection is a label for ordinary visible-light images. Selecting UV or NIR does not transform an RGB image. Real UV/NIR inspection needs a compatible sensor, appropriate illumination, separately captured band images and calibration. The current analysis engine compares the image data supplied to it.

## Interpretation
Similarity and difference thresholds are configurable screening heuristics. A low-difference result does not prove that a medicine is genuine or safe; a high-difference result can also be caused by focus, lighting, rotation, camera distance or alignment. Verify flagged samples with a qualified human and trusted packaging references.

## Build an EXE (optional)
After installing requirements, run:
`python -m pip install pyinstaller`
`pyinstaller --noconfirm --windowed --name PharmaPrintInspector --collect-all customtkinter app.py`
The build output is placed in `dist/PharmaPrintInspector/`. Keep the `vision_engine.py` file alongside the packaged application as PyInstaller includes it as an imported module.
