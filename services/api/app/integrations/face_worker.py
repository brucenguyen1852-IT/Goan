import importlib
import json
import sys
from pathlib import Path
from typing import Any

MODELS = Path(__file__).parent / "face_models"
LONGEST_SIDE = 640
MIN_FACE_PX = 60
RIVAL_FACE = 0.6
MIN_BRIGHTNESS = 14
THUMB_PX = 240
STRAIGHT_MAX = 0.3
TURN_MIN = 0.25
DIM_BRIGHTNESS = 60
PORTRAIT_FACE_PX = 110
PORTRAIT_BRIGHTNESS = 45
PORTRAIT_SHARPNESS = 25
LIVE_MODELS = (("MiniFASNetV2.onnx", 2.7), ("MiniFASNetV1SE.onnx", 4.0))


class Problem(Exception):
    pass


class Faces:
    def __init__(self) -> None:
        self.cv2: Any = importlib.import_module("cv2")
        self.cv2.setNumThreads(1)
        self.detector = self.cv2.FaceDetectorYN.create(
            str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.8
        )
        self._recognizer: Any = None

    def read(self, path: str) -> Any:
        cv2 = self.cv2
        try:
            image = cv2.imread(path)
            if image is None:
                raise Problem("unreadable")
            scale = LONGEST_SIDE / max(image.shape[:2])
            return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        except cv2.error as exc:
            raise Problem("unreadable") from exc

    def detect(self, image: Any) -> list:
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        found = self.detector.detect(image)[1]
        if found is None:
            raise Problem("no_face")
        return sorted(found, key=lambda f: f[2] * f[3], reverse=True)

    def crop(self, image: Any, face: Any) -> Any:
        x, y = max(0, int(face[0])), max(0, int(face[1]))
        return image[y : y + int(face[3]), x : x + int(face[2])]

    def one(self, path: str) -> tuple[Any, Any]:
        image = self.read(path)
        faces = self.detect(image)
        face = faces[0]
        if len(faces) > 1 and faces[1][2] >= face[2] * RIVAL_FACE:
            raise Problem("many_faces")
        if face[2] < MIN_FACE_PX:
            raise Problem("too_small")
        crop = self.crop(image, face)
        if crop.size == 0 or crop.mean() < MIN_BRIGHTNESS:
            raise Problem("too_dark")
        return image, face

    def brighten(self, image: Any, face: Any) -> Any:
        cv2 = self.cv2
        if self.crop(image, face).mean() >= DIM_BRIGHTNESS:
            return image
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        lab[..., 0] = cv2.createCLAHE(3, (8, 8)).apply(lab[..., 0])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    def feature(self, image: Any, face: Any) -> Any:
        if self._recognizer is None:
            self._recognizer = self.cv2.FaceRecognizerSF.create(
                str(MODELS / "face_recognition_sface_2021dec_int8.onnx"), ""
            )
        aligned = self._recognizer.alignCrop(self.brighten(image, face), face)
        feature = self._recognizer.feature(aligned).copy()
        return feature + self._recognizer.feature(self.cv2.flip(aligned, 1))

    def similar(self, a: Any, b: Any) -> float:
        score = self._recognizer.match(a, b, self.cv2.FaceRecognizerSF_FR_COSINE)
        return round(float(score), 4)

    def live(self, image: Any, face: Any) -> float:
        cv2 = self.cv2
        height, width = image.shape[:2]
        x, y, w, h = (int(v) for v in face[:4])
        total = 0.0
        for name, zoom in LIVE_MODELS:
            zoom = min((height - 1) / h, (width - 1) / w, zoom)
            left, right = int(x + w / 2 - w * zoom / 2), int(x + w / 2 + w * zoom / 2)
            top, bottom = int(y + h / 2 - h * zoom / 2), int(y + h / 2 + h * zoom / 2)
            crop = image[max(0, top) : bottom + 1, max(0, left) : right + 1]
            net = cv2.dnn.readNetFromONNX(str(MODELS / name))
            net.setInput(cv2.dnn.blobFromImage(crop, 1.0, (80, 80)))
            logits = net.forward()
            odds = cv2.exp(logits - logits.max()).ravel()
            total += float(odds[1] / odds.sum())
        return round(total / len(LIVE_MODELS), 4)


def turned(face: Any) -> float:
    right_eye, left_eye, nose = float(face[4]), float(face[6]), float(face[8])
    return (nose - (right_eye + left_eye) / 2) / max(1.0, abs(left_eye - right_eye))


def thumb(source: str, target: str) -> dict:
    faces = Faces()
    cv2 = faces.cv2
    image = faces.read(source)
    face = max(faces.detect(image), key=lambda f: f[2] * f[3])
    height, width = image.shape[:2]
    side = int(min(max(face[2], face[3]) * 1.9, height, width))
    x = int(min(max(face[0] + face[2] / 2 - side / 2, 0), width - side))
    y = int(min(max(face[1] + face[3] / 2 - side / 2, 0), height - side))
    small = cv2.resize(
        image[y : y + side, x : x + side], (THUMB_PX, THUMB_PX), interpolation=cv2.INTER_AREA
    )
    if not cv2.imwrite(target, small, [cv2.IMWRITE_JPEG_QUALITY, 80]):
        raise Problem("unwritable")
    return {"ok": True}


def shrink(source: str, target: str, longest: str) -> dict:
    cv2: Any = importlib.import_module("cv2")
    cv2.setNumThreads(1)
    image = cv2.imread(source)
    if image is None:
        raise Problem("unreadable")
    scale = int(longest) / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if not cv2.imwrite(target, image, [cv2.IMWRITE_JPEG_QUALITY, 82]):
        raise Problem("unwritable")
    if Path(target).stat().st_size >= Path(source).stat().st_size:
        raise Problem("no_gain")
    return {"ok": True}


def portrait(path: str) -> dict:
    faces = Faces()
    cv2 = faces.cv2
    image, face = faces.one(path)
    gray = cv2.cvtColor(faces.crop(image, face), cv2.COLOR_BGR2GRAY)
    if face[2] < PORTRAIT_FACE_PX:
        raise Problem("too_small")
    if gray.mean() < PORTRAIT_BRIGHTNESS:
        raise Problem("too_dark")
    if abs(turned(face)) > STRAIGHT_MAX:
        raise Problem("not_straight")
    if cv2.Laplacian(cv2.resize(gray, (160, 160)), cv2.CV_64F).var() < PORTRAIT_SHARPNESS:
        raise Problem("blurry")
    return {"ok": True}


def compare(reference: str, selfie: str, side: str, turn: str) -> dict:
    faces = Faces()
    stage = "reference"
    try:
        known = faces.feature(*faces.one(reference))
        stage = "selfie"
        image, face = faces.one(selfie)
        ahead = turned(face)
        if abs(ahead) > STRAIGHT_MAX:
            raise Problem("not_straight")
        seen = faces.feature(image, face)
        live = faces.live(image, face)
        stage = "turned"
        image, face = faces.one(side)
        moved = turned(face) - ahead
        if abs(moved) < TURN_MIN:
            raise Problem("not_turned")
        same = faces.similar(seen, faces.feature(image, face))
    except Problem as exc:
        problem = str(exc)
        if stage == "turned" and problem == "no_face":
            problem = "turned_too_far"
        return {"problem": problem, "on": stage}
    return {
        "score": faces.similar(known, seen),
        "same": same,
        "live": live,
        "right_way": (moved > 0) == (turn == "left"),
    }


def main(args: list[str]) -> dict:
    try:
        if args[0] == "--thumb":
            return thumb(args[1], args[2])
        if args[0] == "--shrink":
            return shrink(*args[1:])
        if args[0] == "--portrait":
            return portrait(args[1])
    except Problem as exc:
        return {"problem": str(exc)}
    return compare(*args)


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:])))
