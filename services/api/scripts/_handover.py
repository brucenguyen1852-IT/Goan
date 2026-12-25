"""Lập biên bản nhận/trả xe cho các kịch bản chạy trên server thật (smoke, audit).

Biên bản là bước bắt buộc trước khi quét QR và trước khi kết thúc chuyến; thiếu nó thì cả kịch bản
đổ dây chuyền từ bước quét mã trở đi.
"""

import base64

# Ảnh JPEG 1×1 hợp lệ, đệm thêm cho quá ngưỡng "ảnh trống".
_JPEG = (
    base64.b64decode(
        "/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcp"
        "LDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/"
        "2gAIAQEAAD8AVN//2Q=="
    )
    + b"\x00" * 2048
)


def submit(driver, trip_id: str, phase: str):
    """Tải bốn ảnh rồi gửi biên bản; trả về response cuối cùng."""
    keys = []
    for i in range(4):
        r = driver.post(
            f"/trips/{trip_id}/handover/photos",
            files={"file": (f"{i}.jpg", _JPEG, "image/jpeg")},
        )
        if r.status_code != 201:
            return r
        keys.append(next(v for v in r.json().values() if str(v).startswith("handover/")))
    return driver.post(
        f"/trips/{trip_id}/handover",
        json={"phase": phase, "photo_keys": keys, "odometer_km": 10000, "fuel_level": "1/2"},
    )
