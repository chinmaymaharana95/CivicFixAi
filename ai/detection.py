
"""YOLOv8 pothole detection and image quality validation for CivicFix AI."""

import os
import uuid
import logging
from pathlib import Path

import cv2
from ultralytics import YOLO


# -------------------- PROJECT CONFIGURATION --------------------

BASE_DIR = Path(__file__).resolve().parent.parent

# YOLO model location
configured_path = os.getenv(
    "POTHOLE_MODEL_PATH",
    "models/best_pothole.pt"
)

MODEL_PATH = Path(configured_path)

if not MODEL_PATH.is_absolute():
    MODEL_PATH = BASE_DIR / MODEL_PATH


# YOLO result images folder
RESULT_FOLDER = BASE_DIR / "static" / "uploads" / "results"
RESULT_FOLDER.mkdir(parents=True, exist_ok=True)

_model = None


# -------------------- IMAGE QUALITY CHECK --------------------

def is_image_blurry(image_path, threshold=80):
    """Check whether an image is too blurry."""

    image = cv2.imread(str(image_path))

    if image is None:
        return True

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    blur_value = cv2.Laplacian(
        gray,
        cv2.CV_64F
    ).var()

    return blur_value < threshold


# -------------------- YOLO POTHOLE DETECTION --------------------

def analyse_image(image_path):
    """Detect potholes and estimate image quality."""

    global _model

    # Check whether model exists
    if not MODEL_PATH.is_file():

        logging.error(
            "YOLO model not found: %s",
            MODEL_PATH
        )

        return {
            "model_available": False,
            "image_blurry": False,
            "detection_count": 0,
            "confidence": 0.0,
            "severity": "Needs review",
            "priority_score": 0,
            "result_filename": None
        }

    try:

        # Load YOLO model only once
        if _model is None:
            _model = YOLO(str(MODEL_PATH))

        # Read uploaded image
        image = cv2.imread(str(image_path))

        if image is None:
            raise ValueError(
                "Unable to read uploaded image."
            )

        # ---------------- IMAGE QUALITY ----------------

        gray = cv2.cvtColor(
            image,
            cv2.COLOR_BGR2GRAY
        )

        blur_value = cv2.Laplacian(
            gray,
            cv2.CV_64F
        ).var()

        if blur_value < 80:

            logging.info(
                "Blurry image rejected: %s",
                image_path
            )

            return {
                "model_available": True,
                "image_blurry": True,
                "blur_value": round(float(blur_value), 2),
                "detection_count": 0,
                "confidence": 0.0,
                "severity": "Needs review",
                "priority_score": 0,
                "result_filename": None
            }

        # ---------------- YOLO DETECTION ----------------

        prediction = _model.predict(
            source=image,
            conf=0.35,
            verbose=False
        )[0]

        boxes = prediction.boxes

        detection_count = (
            len(boxes)
            if boxes is not None
            else 0
        )

        confidences = []
        largest_fraction = 0.0

        height, width = image.shape[:2]
        image_area = height * width

        if boxes is not None:

            for box in boxes:

                confidence_value = float(
                    box.conf[0].item()
                )

                confidences.append(
                    confidence_value
                )

                x1, y1, x2, y2 = (
                    box.xyxy[0].tolist()
                )

                box_area = (
                    max(0, x2 - x1)
                    * max(0, y2 - y1)
                )

                fraction = box_area / image_area

                largest_fraction = max(
                    largest_fraction,
                    fraction
                )

        max_confidence = max(
            confidences,
            default=0.0
        )

        # ---------------- NO POTHOLE DETECTED ----------------

        # Important: Return before saving any YOLO result image.

        if detection_count == 0:

            logging.info(
                "No pothole detected: %s",
                image_path
            )

            return {
                "model_available": True,
                "image_blurry": False,
                "blur_value": round(float(blur_value), 2),
                "result_filename": None,
                "detection_count": 0,
                "confidence": 0.0,
                "severity": "Needs review",
                "priority_score": 0
            }

        # ---------------- SEVERITY CALCULATION ----------------

        if largest_fraction < 0.02:

            severity = "Low"
            priority_score = 1

        elif largest_fraction < 0.08:

            severity = "Medium"
            priority_score = 2

        else:

            severity = "High"
            priority_score = 3

        # ---------------- SAVE YOLO RESULT ----------------

        result_filename = (
            f"result_{uuid.uuid4().hex}.jpg"
        )

        result_path = RESULT_FOLDER / result_filename

        annotated_image = prediction.plot()

        saved = cv2.imwrite(
            str(result_path),
            annotated_image
        )

        if not saved:

            raise IOError(
                "Could not save YOLO result image."
            )

        logging.info(
            "YOLO result saved: %s",
            result_path
        )

        # ---------------- RETURN RESULTS ----------------

        return {
            "model_available": True,
            "image_blurry": False,
            "blur_value": round(float(blur_value), 2),
            "result_filename": result_filename,
            "detection_count": detection_count,
            "confidence": max_confidence,
            "severity": severity,
            "priority_score": priority_score
        }

    except Exception:

        logging.exception(
            "YOLO pothole detection failed"
        )

        return {
            "model_available": False,
            "image_blurry": False,
            "detection_count": 0,
            "confidence": 0.0,
            "severity": "Needs review",
            "priority_score": 0,
            "result_filename": None
        }
