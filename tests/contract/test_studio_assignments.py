"""Numbered Studio effects share content but not a lamp's destinations."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.ha_govee_led_ble.const import EFFECT_CUSTOM
from custom_components.ha_govee_led_ble.effects.content import Item
from custom_components.ha_govee_led_ble.runtime.commands import CompiledSubmission
from custom_components.ha_govee_led_ble.runtime.exchange import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.storage import StorageError
from custom_components.ha_govee_led_ble.studio import Session, SessionError, Studio, get_studio
from custom_components.ha_govee_led_ble.studio.playback import pending
from custom_components.ha_govee_led_ble.studio.saved import Keep
from custom_components.ha_govee_led_ble.studio.store import DEVICE_CACHE, ConflictError, Destination, LimitError
from tests.identified import resolve_for
from tests.lamps import HRGBIC
from tests.studio_client import ws

BLUE = {"kind": "palette", "family": 0, "variant": 0, "speed": 50, "palette": [[0, 0, 255]]}


@pytest.mark.parametrize("lamp", [HRGBIC.sku], indirect=True)
async def test_live_does_not_retarget_a_session_claimed_during_allocation(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(HRGBIC.sku)
    studio = get_studio(hass)
    assert studio is not None
    session = Session("race", object())
    allocating, resume = asyncio.Event(), asyncio.Event()

    async def allocate(*_args):
        allocating.set()
        await resume.wait()
        return 1

    with patch.object(studio.saved, "destination", allocate):
        request = asyncio.create_task(studio.live.preview(session, entry, 2, BLUE))
        await allocating.wait()
        session.entry_id, session.sequence = "other", 1
        resume.set()
        with pytest.raises(SessionError, match="one light"):
            await request
    assert session.entry_id == "other" and session.sequence == 1 and session.task is None


@pytest.mark.parametrize("lamp", [HRGBIC.sku], indirect=True)
@pytest.mark.parametrize(
    ("attempted", "error", "phase", "disposition"),
    [
        (False, None, "unconfirmed", "not_started"),
        (False, UnansweredError, "failed", "not_started"),
        (True, RejectedError, "failed", "may_have_started"),
        (True, UnansweredError, "failed", "may_have_started"),
        (True, None, "unconfirmed", "completed"),
    ],
)
async def test_live_write_disposition_is_per_preview(
    hass, setup_entry, lamp, attempted, error, phase, disposition
) -> None:
    lamp.power = True
    entry = await setup_entry(HRGBIC.sku)
    studio = get_studio(hass)
    assert studio is not None
    session = Session("preview", object())
    await studio.live.preview(session, entry, 1, BLUE, diy_code=1)
    assert session.task is not None
    await session.task
    assert session.status is not None and session.status["phase"] == "confirmed"
    assert session.status["write_disposition"] == "completed"
    await studio.live.stop(session, 1)
    assert session.status["phase"] == "stopped" and session.status["write_disposition"] == "completed"
    mode = entry.runtime_data.device.state.value("mode")
    assert studio.view.current_effect(entry, mode) == EFFECT_CUSTOM

    async def submit(_intent, *, submission, **_kwargs):
        submission.attempted = attempted
        if error:
            raise error
        return False

    with patch.object(entry.runtime_data, "submit", submit):
        await studio.live.preview(session, entry, 2, {**BLUE, "speed": 60}, diy_code=1)
        assert session.task is not None
        await session.task
    assert session.status["sequence"] == 2 and session.status["phase"] == phase
    assert session.status["write_disposition"] == disposition
    assert studio.view.current_effect(entry, mode) == (None if attempted else EFFECT_CUSTOM)
    record = studio.docs[DEVICE_CACHE].data["devices"][entry.entry_id]
    assert record["diy_code"] == 1 and record["phase"] == ("uncertain" if attempted else "confirmed")
    session.listeners.add(lambda _: None)
    await studio.live.release(session)
    assert session.status["phase"] == "cancelled" and session.status["write_disposition"] == disposition


@pytest.mark.parametrize("lamp", [HRGBIC.sku], indirect=True)
@pytest.mark.parametrize("override", [None, 1])
async def test_live_holds_number_until_cancelled_or_failed(hass, setup_entry, lamp, override) -> None:
    lamp.power = True
    entry = await setup_entry(HRGBIC.sku)
    studio = get_studio(hass)
    assert studio is not None
    saved = await studio.saved.create("First", BLUE, None, entry=entry)
    session = Session("race", object())
    sending, resume = asyncio.Event(), asyncio.Event()

    async def submit(_intent, *, submission, **_kwargs):
        submission.attempted = True
        sending.set()
        await resume.wait()
        raise ValueError

    with patch.object(entry.runtime_data, "submit", submit):
        await studio.live.preview(session, entry, 1, BLUE, diy_code=override)
        assert session.task is not None
        async with asyncio.timeout(5):
            await sending.wait()
        pin = studio.saved.pin(entry, BLUE, override or 2)
        assert pin is not None and pin in studio.library.uploading
        with studio.library.upload(pin):
            if override:
                with pytest.raises(ConflictError, match="uploading"):
                    await studio.saved.delete(saved.id, saved.version, saved.updated_at)
                session.task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await session.task
            else:
                session.listeners.add(lambda _: None)
                drain = asyncio.create_task(studio.live.release(session))
                await asyncio.sleep(0)
                assert not drain.done()
                resume.set()
                await drain
            assert pin in studio.library.uploading
        assert not studio.library.uploading
    if override:
        await studio.live.stop(session, 1)
    assert session.status is not None and session.status["phase"] == ("stopped" if override else "cancelled")
    assert session.status["write_disposition"] == "may_have_started"
    reopened = Studio(hass)
    await reopened.load()
    assert reopened.docs[DEVICE_CACHE].data["devices"][entry.entry_id]["phase"] == "uncertain"
    assert await reopened.saved.destination(entry, BLUE, saved.id, saved.version) == 1
    assert await reopened.saved.destination(entry, BLUE) == 2


async def test_delete_with_keep_releases_only_the_design_number(hass) -> None:
    studio = Studio(hass)
    await studio.load()
    design = await studio.saved.create("Ocean", BLUE, None)
    groups = {"kind": "grouped", "groups": [{"bulbs": [1], "design_id": design.id}]}
    effect = await studio.saved.create("Patio", groups, None)
    pool = Destination("lamp/diy", (1, 2))
    assert await studio.library.reserve(pool, design.id, design.version) == 1
    assert await studio.library.reserve(pool, effect.id, effect.version) == 2
    keep = Keep(effect.id, effect.version, effect.updated_at, resolve_for(HRGBIC))
    kept = await studio.saved.delete(design.id, design.version, design.updated_at, keep)
    assert kept is not None and kept.content["groups"][0]["child"] == BLUE
    assert await studio.library.reserve(pool, kept.id, kept.version) == 2
    assert await studio.library.reserve(pool, None, None) == 1


@pytest.mark.parametrize("lamp", [HRGBIC.sku], indirect=True)
async def test_save_reserves_before_first_apply(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(HRGBIC.sku)
    client = await hass_ws_client(hass)
    studio = get_studio(hass)
    assert studio is not None
    for name in ("Blue fade", "Other fade"):
        result = await ws(client, "library/create", config_entry_id=entry.entry_id, name=name, content=BLUE)
        assert result["success"]
    first, second = studio.library.items()
    reopened = Studio(hass)
    await reopened.load()
    assert await reopened.saved.destination(entry, BLUE, second.id, second.version) == 2
    assert await reopened.saved.destination(entry, BLUE) == 3
    assert await reopened.saved.destination(entry, BLUE, first.id, first.version) == 1
    assert await reopened.saved.destination(entry, BLUE) == 3


@pytest.mark.parametrize("assignments", [[], {"lamp/diy": {"missing": 1}}, {"lamp/diy": {"draft": True}}])
async def test_invalid_assignments_do_not_silently_free_numbers(hass, assignments) -> None:
    studio = Studio(hass)
    await studio.load()
    studio.library.document.data["assignments"] = assignments
    with pytest.raises(StorageError, match="invalid effect assignment"):
        studio.library.validate()


async def test_numbered_saves_are_atomic_at_capacity_and_release_offline_lamps(hass) -> None:
    studio = Studio(hass)
    await studio.load()
    library = studio.library
    first = Destination("first/diy", (1, 2))
    second = Destination("second/diy", (1, 2))
    one, two, three = (Item.new(name, BLUE) for name in ("One", "Two", "Three"))
    await asyncio.gather(*(library.put(item, new=True, destination=first) for item in (one, two)))
    assert await library.reserve(first, two.id, two.version) == 2
    with pytest.raises(ConflictError, match="changed"):
        await library.reserve(second, one.id, one.version + 1)
    assert await library.reserve(second, two.id, two.version) == 1
    generation = library.generation
    with pytest.raises(LimitError, match="Delete"):
        await library.put(three, new=True, destination=first)
    assert library.generation == generation
    assert library.items() == [one, two]
    await library.put(one, new=False, destination=first)
    with library.upload((second.pool, 1)), pytest.raises(ConflictError, match="uploading"):
        await library.delete(two.id)
    with (
        patch.object(library.document.store, "async_save", AsyncMock(side_effect=StorageError)),
        pytest.raises(StorageError),
    ):
        await library.delete(two.id)
    with pytest.raises(LimitError):
        await library.put(three, new=True, destination=first)
    await library.delete(two.id)
    reopened = Studio(hass)
    await reopened.load()
    await reopened.library.put(three, new=True, destination=first)
    assert await reopened.library.reserve(first, three.id, three.version) == 2
    assert await reopened.library.reserve(second, three.id, three.version) == 1


@pytest.mark.parametrize("lamp", [HRGBIC.sku], indirect=True)
async def test_pending_upload_restores_only_when_nothing_was_sent(hass, setup_entry, lamp) -> None:
    entry = await setup_entry(HRGBIC.sku)
    studio = get_studio(hass)
    assert studio is not None
    cache = studio.docs[DEVICE_CACHE]
    previous = {"phase": "confirmed", "diy_code": 1}
    await cache.update(lambda _: {"devices": {entry.entry_id: previous}})
    submission = CompiledSubmission(entry.runtime_data.resolved)

    async def fail(*, attempted: bool) -> None:
        async with pending(cache, entry, submission, 2):
            assert cache.data["devices"][entry.entry_id]["phase"] == "pending"
            submission.attempted = attempted
            raise TimeoutError

    for attempted in (False, True):
        with pytest.raises(TimeoutError):
            await fail(attempted=attempted)
        observed = cache.data["devices"][entry.entry_id]
        if attempted:
            assert observed["phase"] == "uncertain" and observed["diy_code"] == 2
        else:
            assert observed == previous
    await cache.update(lambda _: {"devices": {entry.entry_id: {"phase": "pending", "diy_code": 2}}})
    reopened = Studio(hass)
    await reopened.load()
    assert reopened.docs[DEVICE_CACHE].data["devices"][entry.entry_id] == {"phase": "uncertain", "diy_code": 2}
