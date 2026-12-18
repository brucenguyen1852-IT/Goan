"""OSRM: đọc đúng quãng đường/đường vẽ, và rơi về Haversine khi mạng lỗi."""

from decimal import Decimal

import httpx
import pytest

from app.integrations.maps import OsrmMapsProvider


class _Resp:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class _Client:
    def __init__(self, data=None, error=None, **_):
        self.data, self.error = data, error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None):
        if self.error:
            raise self.error
        return _Resp(self.data)


@pytest.mark.asyncio
async def test_osrm_reads_distance_duration_and_polyline(monkeypatch):
    data = {
        "routes": [
            {
                "distance": 4210.4,
                "duration": 600,
                "geometry": {
                    "coordinates": [[108.2242, 16.068], [108.23, 16.07], [108.24, 16.075]]
                },
            }
        ]
    }
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _Client(data=data))
    r = await OsrmMapsProvider("http://osrm").get_route(16.068, 108.2242, 16.075, 108.24)
    assert r.distance_km == Decimal("4.21")
    assert r.duration_minutes == 13  # 600 s × 1,25 = 12,5 phút → 13
    assert r.polyline.split(";")[0] == "16.06800,108.22420"
    assert len(r.polyline.split(";")) == 3


@pytest.mark.asyncio
async def test_osrm_falls_back_to_haversine_on_network_error(monkeypatch):
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: _Client(error=httpx.ConnectError("down"))
    )
    r = await OsrmMapsProvider("http://osrm").get_route(16.068, 108.2242, 16.075, 108.24)
    assert r.distance_km > 0
    assert r.polyline.count(";") == 1  # chỉ điểm đầu–cuối
