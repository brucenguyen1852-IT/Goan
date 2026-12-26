"""Chấm khuôn mặt trong tiến trình riêng: `python -I face_worker.py <ảnh gốc> [<selfie>]`.

In một dòng JSON: {"score": 0.61} | {"problem": "no_face", "on": "selfie"} | {"ok": true}.
Chỉ được import thư viện chuẩn và OpenCV: file này chạy độc lập, không có `app` trong đường dẫn.
"""

import importlib
import json
import sys
from pathlib import Path
from typing import Any

MODELS = Path(__file__).parent / "face_models"
LONGEST_SIDE = 640
MIN_FACE_PX = 60  # trên ảnh đã thu về 640: nhỏ hơn là đứng quá xa, điểm không còn đáng tin
RIVAL_FACE = 0.6  # khuôn mặt thứ hai to gần bằng: không biết ai là người đang xác minh
MIN_BRIGHTNESS = 14


def main(reference: str, selfie: str | None) -> dict:
    cv2: Any = importlib.import_module("cv2")  # khai kiểu của OpenCV sai ở nhiều hàm

    cv2.setNumThreads(1)
    detector = cv2.FaceDetectorYN.create(
        str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.8
    )
    recognizer = cv2.FaceRecognizerSF.create(
        str(MODELS / "face_recognition_sface_2021dec_int8.onnx"), ""
    )

    def feature(path: str):
        image = cv2.imread(path)  # tự xoay theo EXIF; HEIC thì trả None
        if image is None:
            return None, "unreadable"
        scale = LONGEST_SIDE / max(image.shape[:2])
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        height, width = image.shape[:2]
        detector.setInputSize((width, height))
        found = detector.detect(image)[1]
        if found is None:
            return None, "no_face"
        faces = sorted(found, key=lambda f: f[2] * f[3], reverse=True)
        face = faces[0]
        if len(faces) > 1 and faces[1][2] >= face[2] * RIVAL_FACE:
            return None, "many_faces"
        if face[2] < MIN_FACE_PX:
            return None, "too_small"
        x, y = max(0, int(face[0])), max(0, int(face[1]))
        crop = image[y : y + int(face[3]), x : x + int(face[2])]
        if crop.size == 0 or crop.mean() < MIN_BRIGHTNESS:
            return None, "too_dark"
        return recognizer.feature(recognizer.alignCrop(image, face)).copy(), None

    first, problem = feature(reference)
    if problem:
        return {"problem": problem, "on": "reference"}
    if selfie is None:
        return {"ok": True}
    second, problem = feature(selfie)
    if problem:
        return {"problem": problem, "on": "selfie"}
    score = recognizer.match(first, second, cv2.FaceRecognizerSF_FR_COSINE)
    return {"score": round(float(score), 4)}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)))
