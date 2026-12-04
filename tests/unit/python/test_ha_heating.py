"""HEATING page backend (/ha/heating, /ha/heating/set, /ha/heating/press).

The device may only change the thermostats and too-hot/too-cold buttons that
home_assistant.heating lists. Anything else must be refused before Home
Assistant is contacted.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import make_mocked_request

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.modules.setdefault("hid", type(sys)("hid"))

import input as beo_input  # noqa: E402  (services/input.py)

ROOMS = [{"name": "Amy", "climate": "climate.amy_thermostat",
          "too_cold": "button.amy_too_cold", "too_hot": "button.amy_too_hot"}]


def _cfg(rooms):
    def fake_cfg(*keys, default=None):
        if keys == ("home_assistant", "heating"):
            return rooms
        if keys == ("home_assistant", "url"):
            return "http://ha.test"
        return default
    return fake_cfg


class FakeHA:
    """Records the calls the handlers would make to Home Assistant."""

    def __init__(self):
        self.calls = []

    async def __call__(self, domain, service, body):
        self.calls.append((domain, service, body))
        return 200, None


def _post(handler, body, rooms=ROOMS):
    ha = FakeHA()
    req = make_mocked_request("POST", "/ha/heating/x")
    req.json = lambda: _async(body)  # aiohttp's request.json is a coroutine

    async def _go():
        return await handler(req)

    with patch.object(beo_input, "cfg", _cfg(rooms)), \
            patch.object(beo_input, "_ha_call", ha), \
            patch.dict("os.environ", {"HA_TOKEN": "secret"}):
        resp = asyncio.run(_go())
    return resp.status, json.loads(resp.body), ha.calls


async def _async(value):
    return value


def test_set_temperature_on_a_listed_room_is_sent_in_half_degrees():
    status, body, calls = _post(beo_input.handle_ha_heating_set,
                                {"entity": "climate.amy_thermostat", "temperature": 18.7})
    assert status == 200
    assert calls == [("climate", "set_temperature",
                      {"entity_id": "climate.amy_thermostat", "temperature": 18.5})]


def test_set_temperature_refuses_an_entity_not_in_the_heating_list():
    status, body, calls = _post(beo_input.handle_ha_heating_set,
                                {"entity": "lock.front_door", "temperature": 20})
    assert status == 403 and body["error"] == "not_a_heating_room"
    assert calls == []


def test_set_temperature_refuses_out_of_range_and_bad_values():
    for bad in ({"entity": "climate.amy_thermostat", "temperature": 40},
                {"entity": "climate.amy_thermostat", "temperature": "warm"},
                {"entity": "climate.amy_thermostat"}):
        status, body, calls = _post(beo_input.handle_ha_heating_set, bad)
        assert status == 400, bad
        assert calls == []


def test_press_only_the_listed_too_hot_and_too_cold_buttons():
    status, _, calls = _post(beo_input.handle_ha_heating_press,
                             {"entity": "button.amy_too_hot"})
    assert status == 200
    assert calls == [("button", "press", {"entity_id": "button.amy_too_hot"})]

    status, body, calls = _post(beo_input.handle_ha_heating_press,
                                {"entity": "button.front_door_unlock"})
    assert status == 403 and body["error"] == "not_a_heating_button"
    assert len(calls) == 0


def test_a_climate_entity_is_not_a_button_and_vice_versa():
    status, _, calls = _post(beo_input.handle_ha_heating_press,
                             {"entity": "climate.amy_thermostat"})
    assert status == 403 and calls == []
    status, _, calls = _post(beo_input.handle_ha_heating_set,
                             {"entity": "button.amy_too_hot", "temperature": 20})
    assert status == 403 and calls == []


def test_no_heating_rooms_configured_refuses_everything():
    status, _, calls = _post(beo_input.handle_ha_heating_set,
                             {"entity": "climate.amy_thermostat", "temperature": 20}, rooms=[])
    assert status == 403 and calls == []
