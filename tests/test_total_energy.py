"""Total energy sensor (issue #5)."""
import pytest
from homeassistant.helpers import entity_registry as er

from .conftest import entity_id, transactions


async def test_total_energy_adds_up_sessions(hass, api, setup_integration, refresh_live):
    api["state"]["live"] = transactions(session="old", wh=9000)
    entry = await setup_integration()
    total = entity_id(hass, "sensor", "clever_energy_total")
    state = hass.states.get(total)
    # a session that was already there at install time is not counted
    assert float(state.state) == 0
    assert state.attributes["state_class"] == "total_increasing"
    assert state.attributes["unit_of_measurement"] == "kWh"

    for session, wh in (("s1", 1500), ("s1", 4000), ("s2", 500), ("s2", 2250)):
        api["state"]["live"] = transactions(session=session, wh=wh)
        await refresh_live(entry)
    assert float(hass.states.get(total).state) == pytest.approx(6.25)

    # between sessions there is no live data, but the total stays available
    api["state"]["live"] = {}
    await refresh_live(entry)
    assert float(hass.states.get(total).state) == pytest.approx(6.25)


async def test_charging_away_is_kept_apart(hass, api, setup_integration, refresh_live):
    """Sessions on a public charger (same account) don't count as charging at home."""
    entry = await setup_integration()
    home = entity_id(hass, "sensor", "clever_energy_total")
    away = entity_id(hass, "sensor", "clever_energy_away")

    for session, wh, point in (("h1", 2000, None), ("pub", 1000, "PUBLIC-DC-1"),
                               ("pub", 3775, "PUBLIC-DC-1"), ("h2", 1500, None)):
        kwargs = {"charge_point": point} if point else {}
        api["state"]["live"] = transactions(session=session, wh=wh, **kwargs)
        await refresh_live(entry)

    assert float(hass.states.get(home).state) == pytest.approx(3.5)
    assert float(hass.states.get(away).state) == pytest.approx(3.775)
    assert hass.states.get(home).attributes["last_session_kwh"] == pytest.approx(1.5)
    assert hass.states.get(away).attributes["last_session_kwh"] == pytest.approx(3.775)
    # both stay on the home charger's device
    reg = er.async_get(hass)
    assert reg.async_get(home).device_id == reg.async_get(away).device_id is not None
