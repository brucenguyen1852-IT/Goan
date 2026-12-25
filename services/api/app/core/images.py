"""Nhận dạng ảnh theo NỘI DUNG, không tin nhãn Content-Type do máy khách khai."""

from app.core.exceptions import AppError

_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}


def sniff(data: bytes) -> str | None:
    """Đuôi file đúng với nội dung, hoặc None nếu không phải ảnh được nhận."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        return "heic"
    return None


def require_image(data: bytes) -> str:
    """Đuôi file thật. Khai là ảnh mà bên trong là HTML/chương trình thì từ chối."""
    ext = sniff(data)
    if ext is None:
        raise AppError("Tệp gửi lên không phải ảnh. Chụp lại rồi gửi")
    return ext
