"""eKYC giấy tờ bên thứ 3 — interface chuẩn + mock cho MVP. So khuôn mặt ở `integrations/face.py`."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class IdVerificationResult:
    verified: bool
    provider: str


class EkycProvider(ABC):
    @abstractmethod
    async def verify_national_id(
        self, national_id: str, full_name: str
    ) -> IdVerificationResult: ...


class MockEkycProvider(EkycProvider):
    async def verify_national_id(self, national_id: str, full_name: str) -> IdVerificationResult:
        return IdVerificationResult(verified=bool(national_id and full_name), provider="mock")


class ThirdPartyEkycProvider(EkycProvider):
    """TODO: tích hợp nhà cung cấp eKYC thật (VNPT eKYC / FPT.AI) khi rời MVP."""

    async def verify_national_id(self, national_id: str, full_name: str) -> IdVerificationResult:
        raise NotImplementedError("Chưa tích hợp eKYC provider thật")


_provider: EkycProvider = MockEkycProvider()


def get_ekyc_provider() -> EkycProvider:
    return _provider


def set_ekyc_provider(provider: EkycProvider) -> None:
    global _provider
    _provider = provider
