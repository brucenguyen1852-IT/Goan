import re

_NON_DIGIT = re.compile(r"[^\d+]")
VN_MOBILE = re.compile(r"^0\d{9}$")


class InvalidPhoneError(ValueError):
    pass


def normalize_phone(raw: str) -> str:
    if not raw:
        raise InvalidPhoneError("Số điện thoại không được để trống")

    cleaned = _NON_DIGIT.sub("", raw.strip())

    if cleaned.startswith("+84"):
        cleaned = "0" + cleaned[3:]
    elif cleaned.startswith("84") and len(cleaned) == 11:
        cleaned = "0" + cleaned[2:]

    if not VN_MOBILE.match(cleaned):
        raise InvalidPhoneError(
            "Số điện thoại không hợp lệ. Cần 10 số bắt đầu bằng 0 (vd: 0912345678)"
        )
    return cleaned
