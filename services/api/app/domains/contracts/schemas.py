from datetime import datetime

from pydantic import BaseModel, Field


class ContractSection(BaseModel):
    heading: str
    body: str


class ContractOut(BaseModel):
    version: str
    title: str
    sections: list[ContractSection]
    content_sha256: str
    signed: bool
    signed_at: datetime | None = None
    signer_name: str | None = None


class ContractSignRequest(BaseModel):
    version: str = Field(max_length=20)
    signer_name: str = Field(min_length=2, max_length=120)
    agree: bool
