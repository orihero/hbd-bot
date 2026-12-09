"""``/api/config/commerce`` — the owner's prices, sale switches and welcome gift (D34).

What these tests pin: every role can read; only an OWNER with a step-up scoped to
``commerce.write:commerce`` can save; one save is one version row plus one audit row carrying
``field_names`` and ``config_version``; a stale base version is a 409; a bad bound is a 422
naming the key; a no-op writes nothing; and ``welcome_credits_since`` is stamped on the
false -> true transition only.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

import httpx
import pytest
import sqlalchemy as sa

from bayram.admin.container import AdminContainer
from bayram.admin.errors import AdminErrorCode
from bayram.admin.routers.commerce import COMMERCE_HISTORY_PATH, COMMERCE_PATH
from bayram.commerce.published import COMMERCE_ENV_DEFAULTS_KEY
from bayram.commerce.settings import WELCOME_SINCE_KEY
from bayram.db.enums import AdminRole, AuditAction, AuditReasonCode
from bayram.db.models.admin_audit import AdminAuditRow
from bayram.db.models.commerce_settings_version import CommerceSettingsVersionRow
from tests.test_admin.conftest import (
    PASSWORD,
    FakeRedis,
    MemoryRateLimits,
    create_account,
    csrf_headers,
    make_settings,
    open_client,
    open_container,
    sign_in,
)

TWENTY_THOUSAND_SOM: Final[int] = 2_000_000
SUBJECT: Final[str] = "commerce"


@dataclass(frozen=True, slots=True)
class Panel:
    container: AdminContainer
    http: httpx.AsyncClient
    redis: FakeRedis


@pytest.fixture
async def panel() -> AsyncIterator[Panel]:
    redis = FakeRedis()
    async with (
        open_container(make_settings(), redis, MemoryRateLimits()) as container,
        open_client(container) as http,
    ):
        yield Panel(container=container, http=http, redis=redis)


async def signed_in(panel: Panel, *, role: AdminRole = AdminRole.OWNER) -> str:
    name = f"{role.value}-account"
    await create_account(panel.container, username=name, role=role)
    assert (await sign_in(panel.http, username=name, password=PASSWORD)).status_code == 200
    return name


async def step_up(panel: Panel, *, scope: str = "commerce.write") -> httpx.Response:
    return await panel.http.post(
        "/api/auth/step-up",
        json={"password": PASSWORD, "scope": scope, "subjectId": SUBJECT},
        headers=csrf_headers(panel.http),
    )


async def post_save(
    panel: Panel, changes: dict[str, Any], *, base_version: int = 0
) -> httpx.Response:
    return await panel.http.post(
        COMMERCE_PATH,
        json={
            "baseVersion": base_version,
            "changes": changes,
            "reasonCode": AuditReasonCode.ROUTINE_OPS.value,
            "reasonRef": "OPS-42",
        },
        headers=csrf_headers(panel.http),
    )


async def version_rows(container: AdminContainer) -> list[CommerceSettingsVersionRow]:
    async with container.session_factory.begin() as db:
        rows = await db.scalars(
            sa.select(CommerceSettingsVersionRow).order_by(CommerceSettingsVersionRow.version)
        )
        return list(rows)


async def commit_rows(container: AdminContainer) -> list[AdminAuditRow]:
    async with container.session_factory.begin() as db:
        rows = await db.scalars(
            sa.select(AdminAuditRow)
            .where(AdminAuditRow.action == AuditAction.CONFIG_COMMIT)
            .order_by(AdminAuditRow.seq)
        )
        return list(rows)


def item(body: dict[str, Any], key: str) -> dict[str, Any]:
    found: dict[str, Any] = next(entry for entry in body["items"] if entry["key"] == key)
    return found


# ---------------------------------------------------------------------------
# read
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "role", [AdminRole.VIEWER, AdminRole.SUPPORT, AdminRole.ADMIN, AdminRole.OWNER]
)
async def test_every_role_can_read_the_settings(panel: Panel, role: AdminRole) -> None:
    # Arrange
    await signed_in(panel, role=role)

    # Act
    response = await panel.http.get(COMMERCE_PATH)

    # Assert — nothing saved: version 0, every item tracking its default.
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == 0
    assert body["ttlSeconds"] == 10
    assert body["welcomeGrantedToday"] == 0
    assert len(body["items"]) == 9
    assert all(entry["override"] is None for entry in body["items"])
    assert item(body, "welcome_credits_enabled")["value"] is False
    assert item(body, "song_sale_enabled")["value"] is True
    assert (await panel.http.get(COMMERCE_HISTORY_PATH)).json() == {"versions": []}


async def test_an_unpublished_env_price_reads_as_unknown_rather_than_a_guess(
    panel: Panel,
) -> None:
    # Arrange — no bot publish, no admin mirror.
    await signed_in(panel)

    # Act
    body = (await panel.http.get(COMMERCE_PATH)).json()

    # Assert
    song = item(body, "song_price_minor")
    assert body["envDefaultsKnown"] is False
    assert song["envDefault"] is None
    assert song["value"] is None
    assert song["min"] == 100_000
    assert song["step"] == 100
    assert item(body, "postcard_price_minor")["isPrepared"] is True


async def test_the_bots_published_defaults_are_shown_as_env_defaults(panel: Panel) -> None:
    # Arrange
    await panel.redis.set(
        COMMERCE_ENV_DEFAULTS_KEY,
        json.dumps({"song_price_minor": 1_500_000, "postcard_sale_enabled": False}),
    )
    await signed_in(panel)

    # Act
    body = (await panel.http.get(COMMERCE_PATH)).json()

    # Assert
    assert body["envDefaultsKnown"] is True
    assert item(body, "song_price_minor")["envDefault"] == 1_500_000
    assert item(body, "song_price_minor")["value"] == 1_500_000
    assert item(body, "postcard_sale_enabled")["value"] is False


# ---------------------------------------------------------------------------
# write: who may
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", [AdminRole.VIEWER, AdminRole.SUPPORT, AdminRole.ADMIN])
async def test_a_non_owner_cannot_save(panel: Panel, role: AdminRole) -> None:
    # Arrange
    await signed_in(panel, role=role)

    # Act
    response = await post_save(panel, {"song_sale_enabled": False})

    # Assert
    assert response.status_code == 403
    assert response.json()["error"]["code"] == AdminErrorCode.FORBIDDEN.value
    assert await version_rows(panel.container) == []


async def test_an_owner_without_a_step_up_is_asked_for_one(panel: Panel) -> None:
    # Arrange
    await signed_in(panel)

    # Act
    response = await post_save(panel, {"song_sale_enabled": False})

    # Assert — the refusal names the scope the SPA must collect.
    assert response.status_code == 403
    error = response.json()["error"]
    assert error["code"] == AdminErrorCode.STEP_UP_REQUIRED.value
    assert error["details"] == {"stepUpAction": "commerce.write", "subjectId": SUBJECT}
    assert await version_rows(panel.container) == []


async def test_a_step_up_for_another_action_does_not_authorise_a_save(panel: Panel) -> None:
    # Arrange — a grant for comping a customer must not authorise a price change.
    await signed_in(panel)
    assert (await step_up(panel, scope="credit.grant")).status_code == 200

    # Act
    response = await post_save(panel, {"song_sale_enabled": False})

    # Assert
    assert response.status_code == 403
    assert response.json()["error"]["code"] == AdminErrorCode.STEP_UP_REQUIRED.value


# ---------------------------------------------------------------------------
# write: what a save does
# ---------------------------------------------------------------------------
async def test_a_save_writes_one_version_and_one_audit_row(panel: Panel) -> None:
    # Arrange
    owner = await signed_in(panel)
    assert (await step_up(panel)).status_code == 200

    # Act
    response = await post_save(
        panel, {"song_price_minor": TWENTY_THOUSAND_SOM, "song_sale_enabled": False}
    )

    # Assert — the response is the re-read view.
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["version"] == 1
    assert body["updatedBy"] == owner
    assert item(body, "song_price_minor")["value"] == TWENTY_THOUSAND_SOM
    assert item(body, "song_price_minor")["override"] == TWENTY_THOUSAND_SOM
    assert item(body, "song_sale_enabled")["value"] is False

    rows = await version_rows(panel.container)
    assert [row.version for row in rows] == [1]
    assert rows[0].payload == {"song_price_minor": TWENTY_THOUSAND_SOM, "song_sale_enabled": False}
    assert rows[0].changed_keys == ["song_price_minor", "song_sale_enabled"]
    assert rows[0].created_by_username == owner
    assert rows[0].reason_code == AuditReasonCode.ROUTINE_OPS.value
    assert rows[0].reason_ref == "OPS-42"

    audits = await commit_rows(panel.container)
    assert len(audits) == 1
    assert audits[0].subject_type == "config"
    assert audits[0].subject_id == "commerce:v1"
    assert audits[0].config_version == 1
    assert list(audits[0].field_names or []) == ["song_price_minor", "song_sale_enabled"]

    history = (await panel.http.get(COMMERCE_HISTORY_PATH)).json()["versions"]
    assert [entry["version"] for entry in history] == [1]
    assert history[0]["changedKeys"] == ["song_price_minor", "song_sale_enabled"]
    assert history[0]["values"]["song_price_minor"] == TWENTY_THOUSAND_SOM


async def test_null_reverts_a_key_to_its_env_default(panel: Panel) -> None:
    # Arrange
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200
    assert (await post_save(panel, {"song_price_minor": TWENTY_THOUSAND_SOM})).status_code == 200

    # Act
    response = await post_save(panel, {"song_price_minor": None}, base_version=1)

    # Assert
    assert response.status_code == 200
    assert item(response.json(), "song_price_minor")["override"] is None
    rows = await version_rows(panel.container)
    assert rows[-1].version == 2
    assert rows[-1].payload == {}
    assert rows[-1].changed_keys == ["song_price_minor"]


async def test_a_stale_base_version_is_a_conflict(panel: Panel) -> None:
    # Arrange — somebody saved version 1 after this screen loaded version 0.
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200
    assert (await post_save(panel, {"song_sale_enabled": False})).status_code == 200

    # Act
    response = await post_save(panel, {"song_sale_enabled": True}, base_version=0)

    # Assert
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == AdminErrorCode.CONFLICT.value
    assert error["details"]["currentVersion"] == 1
    assert [row.version for row in await version_rows(panel.container)] == [1]


@pytest.mark.parametrize(
    "changes",
    [
        {"song_price_minor": 99_900},
        {"song_price_minor": 1_500_050},
        {"song_price_minor": 100_000_100},
        {"welcome_credits": 6},
        {"welcome_daily_cap": 0},
        {"namevideo_price_credits": -1},
        {"song_sale_enabled": 1},
        {"song_price_minor": True},
        {"no_such_key": 1},
        {WELCOME_SINCE_KEY: 1},
        {"welcome_credits_enabled": True, "welcome_credits": 0},
    ],
    ids=str,
)
async def test_an_out_of_bounds_change_is_refused_naming_the_key(
    panel: Panel, changes: dict[str, Any]
) -> None:
    # Arrange
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200

    # Act
    response = await post_save(panel, changes)

    # Assert
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INVALID_INPUT"
    assert await version_rows(panel.container) == []
    assert await commit_rows(panel.container) == []


async def test_a_bounds_refusal_names_the_key_in_its_details(panel: Panel) -> None:
    # Arrange
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200

    # Act
    response = await post_save(panel, {"welcome_credits": 9})

    # Assert
    details = response.json()["error"]["details"]
    assert details["key"] == "welcome_credits"
    assert details["fields"] == ["welcome_credits"]


async def test_a_save_that_changes_nothing_writes_nothing(panel: Panel) -> None:
    # Arrange — reverting a key that has no override is not a change.
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200

    # Act
    response = await post_save(panel, {"song_price_minor": None})

    # Assert
    assert response.status_code == 200
    assert response.json()["version"] == 0
    assert await version_rows(panel.container) == []
    assert await commit_rows(panel.container) == []


async def test_saving_the_same_value_again_writes_nothing(panel: Panel) -> None:
    # Arrange
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200
    assert (await post_save(panel, {"welcome_daily_cap": 50})).status_code == 200

    # Act
    response = await post_save(panel, {"welcome_daily_cap": 50}, base_version=1)

    # Assert
    assert response.json()["version"] == 1
    assert [row.version for row in await version_rows(panel.container)] == [1]


# ---------------------------------------------------------------------------
# the welcome stamp
# ---------------------------------------------------------------------------
async def test_since_is_stamped_on_the_off_to_on_transition_only(panel: Panel) -> None:
    # Arrange
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200

    # Act — on; then change N with the switch still on; then off; then on again.
    turned_on = await post_save(panel, {"welcome_credits_enabled": True, "welcome_credits": 2})
    first_since = turned_on.json()["welcomeSince"]
    changed_n = await post_save(panel, {"welcome_credits": 3}, base_version=1)
    turned_off = await post_save(panel, {"welcome_credits_enabled": False}, base_version=2)
    turned_on_again = await post_save(panel, {"welcome_credits_enabled": True}, base_version=3)

    # Assert
    assert first_since is not None
    assert changed_n.json()["welcomeSince"] == first_since
    rows = await version_rows(panel.container)
    assert WELCOME_SINCE_KEY in rows[0].changed_keys
    assert WELCOME_SINCE_KEY not in rows[1].changed_keys
    assert WELCOME_SINCE_KEY not in rows[2].changed_keys
    assert turned_off.json()["welcomeSince"] == first_since
    assert WELCOME_SINCE_KEY in rows[3].changed_keys
    assert datetime.fromisoformat(turned_on_again.json()["welcomeSince"]) >= datetime.fromisoformat(
        first_since
    )
    assert item(turned_on_again.json(), "welcome_credits")["value"] == 3
    audits = await commit_rows(panel.container)
    assert WELCOME_SINCE_KEY in (audits[0].field_names or [])


async def test_since_cannot_be_set_from_a_request(panel: Panel) -> None:
    # Arrange
    await signed_in(panel)
    assert (await step_up(panel)).status_code == 200

    # Act
    response = await post_save(panel, {WELCOME_SINCE_KEY: "2020-01-01T00:00:00+00:00"})

    # Assert — refused by the body schema (a string is not a setting value) or by the key set.
    assert response.status_code == 422
    assert await version_rows(panel.container) == []
