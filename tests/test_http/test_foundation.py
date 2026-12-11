"""``bayram.http``: the shared web foundation extracted from the admin panel.

WEB_AND_MINI_APP_BUILD_PLAN §4.6. The admin suite (``tests/test_admin``) still pins every
behaviour through the old import paths, unchanged; these tests pin what is NEW about the
extraction — the parts a second process (the web API) configures differently — and that the
admin paths re-export the very same objects rather than drifting copies.
"""

from __future__ import annotations

import logging
from ipaddress import IPv6Address, ip_address
from pathlib import Path
from typing import Final

import httpx
import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.types import Message, Receive, Scope, Send

from bayram.admin import csrf as admin_csrf
from bayram.admin import logging_mw as admin_logging_mw
from bayram.admin import shell as admin_shell
from bayram.admin.middleware import correlation as admin_correlation
from bayram.admin.middleware import security_headers as admin_headers
from bayram.admin.middleware import unhandled as admin_unhandled
from bayram.admin.security import clientip as admin_clientip
from bayram.errors import ConfigError
from bayram.http import clientip, correlation, origin, request_log, shell, spa, unhandled
from bayram.http.errors import MAX_MESSAGE_CHARS, error_envelope, validation_fields
from bayram.http.security_headers import (
    IMMUTABLE_CACHE_CONTROL,
    NO_STORE,
    STYLE_NONCE_STATE_KEY,
    SecurityHeadersMiddleware,
    SecurityPolicy,
    cache_control_for,
    security_headers_middleware,
)
from bayram.logging import correlation_scope

#: The shape the web API's policy will take: Telegram runs the Mini App in an iframe.
_WEB_CSP: Final[str] = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'nonce-{nonce}'; "
    "frame-ancestors https://web.telegram.org"
)
_WEB_POLICY: Final[SecurityPolicy] = SecurityPolicy(csp_template=_WEB_CSP)


# ---------------------------------------------------------------------------
# The admin import paths re-export the shared objects, not copies
# ---------------------------------------------------------------------------
def test_the_admin_paths_re_export_the_shared_objects() -> None:
    # Assert
    assert admin_correlation.CorrelationIdMiddleware is correlation.CorrelationIdMiddleware
    assert admin_unhandled.UnhandledErrorMiddleware is unhandled.UnhandledErrorMiddleware
    assert admin_clientip.resolve_client_ip is clientip.resolve_client_ip
    assert admin_clientip.is_trusted_peer is clientip.is_trusted_peer
    assert admin_csrf.ANY_ORIGIN is origin.ANY_ORIGIN
    assert admin_shell.CSP_NONCE_PLACEHOLDER == shell.CSP_NONCE_PLACEHOLDER
    assert issubclass(admin_logging_mw.RequestLogMiddleware, request_log.RequestLogMiddleware)
    assert issubclass(admin_headers.SecurityHeadersMiddleware, SecurityHeadersMiddleware)  # type: ignore[arg-type]


def test_the_admin_policy_is_the_frozen_admin_csp() -> None:
    # Assert - the T7 policy, bound through the factory and unchanged.
    assert admin_headers.ADMIN_SECURITY_POLICY.csp_template == admin_headers.CSP_TEMPLATE
    assert "frame-ancestors 'none'" in admin_headers.build_csp("n")
    assert admin_headers.SECURITY_HEADERS == (
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"cache-control", b"no-store"),
    )


def test_the_admin_clientip_reports_its_own_variable_name() -> None:
    # Act
    with pytest.raises(ConfigError) as caught:
        admin_clientip.parse_trusted_proxies(["not-a-cidr"])

    # Assert
    assert "BAYRAM_ADMIN_TRUSTED_PROXY_CIDRS" in str(caught.value)


def test_the_shared_parser_names_the_setting_it_is_given() -> None:
    # Act
    with pytest.raises(ConfigError) as caught:
        clientip.parse_trusted_proxies(["10.0.0.0/8", "bogus"], setting="BAYRAM_WEBAPI_X")

    # Assert
    assert "BAYRAM_WEBAPI_X" in str(caught.value)
    assert "bogus" in str(caught.value)


# ---------------------------------------------------------------------------
# Security headers: a factory taking a policy
# ---------------------------------------------------------------------------
def _app_with(policy: SecurityPolicy) -> FastAPI:
    application = FastAPI()

    @application.get("/page")
    async def page(request: Request) -> Response:
        nonce = request.scope["state"][STYLE_NONCE_STATE_KEY]
        return PlainTextResponse(nonce, headers={"Cache-Control": "public, max-age=60"})

    application.add_middleware(security_headers_middleware(policy))
    return application


async def _get(application: FastAPI, path: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(path)


async def test_a_web_policy_stamps_its_own_csp_with_the_published_nonce() -> None:
    # Act
    response = await _get(_app_with(_WEB_POLICY), "/page")

    # Assert
    policy = response.headers["content-security-policy"]
    assert "frame-ancestors https://web.telegram.org" in policy
    assert f"'nonce-{response.text}'" in policy
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"


async def test_a_handler_cannot_opt_a_data_path_into_caching() -> None:
    # Act
    response = await _get(_app_with(_WEB_POLICY), "/page")

    # Assert - replaced, not duplicated.
    assert response.headers.get_list("cache-control") == ["no-store"]


async def test_the_immutable_carve_out_follows_the_policy() -> None:
    # Arrange
    cached = SecurityPolicy(csp_template=_WEB_CSP)
    never = SecurityPolicy(csp_template=_WEB_CSP, immutable_path_prefix=None)

    # Act
    under_cached = await _get(_app_with(cached), "/assets/app-abc.js")
    under_never = await _get(_app_with(never), "/assets/app-abc.js")

    # Assert
    assert under_cached.headers["cache-control"] == IMMUTABLE_CACHE_CONTROL.decode()
    assert under_never.headers["cache-control"] == NO_STORE.decode()


def test_cache_control_is_a_prefix_match_and_nothing_wider() -> None:
    # Assert
    assert cache_control_for({"path": "/assets/x.js"}) == IMMUTABLE_CACHE_CONTROL
    assert cache_control_for({"path": "/assets-of-customers"}) == NO_STORE
    assert cache_control_for({"path": "/assets/x.js"}, None) == NO_STORE


def test_a_referrer_policy_is_a_policy_field() -> None:
    # Arrange
    policy = SecurityPolicy(csp_template=_WEB_CSP, referrer_policy="same-origin")

    # Assert
    assert (b"referrer-policy", b"same-origin") in policy.constant_headers()


@pytest.mark.parametrize(
    ("template", "prefix"),
    [
        ("default-src 'self'", "/assets/"),
        ("style-src 'nonce-{{nonce}}'", "/assets/"),
        ("style-src 'nonce-{nonce}' {other}", "/assets/"),
        ("style-src 'nonce-{nonce}' {0}", "/assets/"),
        ("style-src 'nonce-{nonce}' {", "/assets/"),
        (_WEB_CSP, "assets/"),
        (_WEB_CSP, "/assets"),
    ],
    ids=[
        "no-nonce-slot",
        "escaped-nonce-slot",
        "other-named-field",
        "positional-field",
        "unbalanced-brace",
        "no-leading-slash",
        "no-trailing-slash",
    ],
)
def test_a_policy_that_cannot_work_is_refused_at_construction(template: str, prefix: str) -> None:
    with pytest.raises(ValueError):
        SecurityPolicy(csp_template=template, immutable_path_prefix=prefix)


async def test_the_unbound_middleware_takes_the_policy_as_a_keyword() -> None:
    # Arrange
    application = FastAPI()
    application.add_middleware(SecurityHeadersMiddleware, policy=_WEB_POLICY)

    # Act
    response = await _get(application, "/missing")

    # Assert
    assert "web.telegram.org" in response.headers["content-security-policy"]


async def test_a_non_http_scope_passes_through_untouched() -> None:
    # Arrange
    seen: list[str] = []

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])

    middleware = SecurityHeadersMiddleware(inner, policy=_WEB_POLICY)

    async def receive() -> Message:
        return {"type": "lifespan.startup"}

    async def send(message: Message) -> None:
        del message

    # Act
    await middleware({"type": "lifespan"}, receive, send)

    # Assert
    assert seen == ["lifespan"]


# ---------------------------------------------------------------------------
# Request log: the event name is a parameter
# ---------------------------------------------------------------------------
def _logged_app(event: str) -> FastAPI:
    application = FastAPI()

    @application.get("/orders/{order_id}")
    async def order(order_id: str) -> Response:
        return PlainTextResponse(order_id)

    @application.get("/broken")
    async def broken() -> Response:
        return PlainTextResponse("no", status_code=503)

    application.add_middleware(request_log.RequestLogMiddleware, event=event)
    return application


async def test_the_request_line_carries_the_given_event_and_the_template(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Act
    with caplog.at_level(logging.INFO, logger=request_log.__name__):
        await _get(_logged_app("webapi.request"), "/orders/secret-123?token=x")
        await _get(_logged_app("webapi.request"), "/nope/abc")

    # Assert
    lines = [r for r in caplog.records if getattr(r, "event", None) == "webapi.request"]
    assert [r.getMessage() for r in lines] == ["webapi request", "webapi request"]
    assert [getattr(r, "route", None) for r in lines] == [
        "/orders/{order_id}",
        request_log.UNMATCHED_ROUTE,
    ]
    assert all("secret-123" not in str(r.__dict__) for r in lines)


async def test_a_server_error_is_logged_at_error_as_failed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Act
    with caplog.at_level(logging.INFO, logger=request_log.__name__):
        await _get(_logged_app("webapi.request"), "/broken")

    # Assert
    [line] = [r for r in caplog.records if getattr(r, "event", None) == "webapi.request"]
    assert line.levelno == logging.ERROR
    assert line.getMessage() == "webapi request failed"
    assert getattr(line, "status", None) == 503


def test_an_empty_event_name_is_refused() -> None:
    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        del scope, receive, send

    with pytest.raises(ValueError):
        request_log.RequestLogMiddleware(inner, event="")


async def test_the_admin_binding_still_logs_admin_request_on_its_own_logger(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    application = FastAPI()
    application.add_middleware(admin_logging_mw.RequestLogMiddleware)

    # Act
    with caplog.at_level(logging.INFO, logger=admin_logging_mw.__name__):
        await _get(application, "/x")

    # Assert
    [line] = [r for r in caplog.records if getattr(r, "event", None) == "admin.request"]
    assert line.name == "bayram.admin.logging_mw"
    assert line.getMessage() == "admin request"


# ---------------------------------------------------------------------------
# Client IP: the Payme gateway's rule, absorbed without changing it
# ---------------------------------------------------------------------------
def _legacy_payme_normalised_ip(value: str | None) -> str | None:
    """The gateway's own copy as it stood before the extraction — the oracle for parity."""
    if value is None:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    if candidate.startswith("["):
        candidate = candidate.partition("]")[0][1:]
    elif candidate.count(":") == 1:
        candidate = candidate.split(":", 1)[0]
    try:
        parsed = ip_address(candidate)
    except ValueError:
        return None
    if isinstance(parsed, IPv6Address) and parsed.ipv4_mapped is not None:
        return str(parsed.ipv4_mapped)
    return str(parsed)


def _legacy_payme_peer_ip(peer: str | None, forwarded: str | None, hops: int) -> str | None:
    normalised_peer = _legacy_payme_normalised_ip(peer)
    if hops <= 0:
        return normalised_peer
    if not forwarded:
        return normalised_peer
    entries = forwarded.split(",")[-32:]
    index = len(entries) - hops
    if index < 0:
        return normalised_peer
    return _legacy_payme_normalised_ip(entries[index]) or normalised_peer


_PEERS: Final = (None, "", "127.0.0.1", "::ffff:10.0.0.9", "[2001:db8::1]:443", "garbage")
_HEADERS: Final = (
    None,
    "",
    "203.0.113.7",
    "198.51.100.66, 203.0.113.7",
    "203.0.113.7:443, not-an-ip",
    " ::ffff:185.234.113.4 ,[2001:db8::2]:80",
    ",".join(f"10.0.0.{n}" for n in range(40)),
)


@pytest.mark.parametrize("hops", [-1, 0, 1, 2, 3, 50])
@pytest.mark.parametrize("forwarded", _HEADERS)
@pytest.mark.parametrize("peer", _PEERS)
def test_forwarded_client_ip_matches_the_gateways_old_copy_exactly(
    peer: str | None, forwarded: str | None, hops: int
) -> None:
    # Act
    shared = clientip.forwarded_client_ip(peer_ip=peer, forwarded_for=forwarded, hops=hops)

    # Assert
    assert shared == _legacy_payme_peer_ip(peer, forwarded, hops)


@pytest.mark.parametrize("value", [*_PEERS, " 203.0.113.7 ", "203.0.113.7:8080", "::1"])
def test_normalise_ip_matches_the_gateways_old_copy(value: str | None) -> None:
    assert clientip.normalise_ip(value) == _legacy_payme_normalised_ip(value)


def test_the_gateway_uses_the_shared_rule() -> None:
    # Arrange - imported late: the gateway module builds its application at import.
    from bayram.payme import app as payme_app

    # Assert
    assert payme_app.FORWARDED_FOR_HEADER == clientip.FORWARDED_FOR_HEADER == "X-Forwarded-For"
    assert payme_app._normalised_ip("::ffff:10.1.2.3") == "10.1.2.3"


# ---------------------------------------------------------------------------
# Origin
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("given", "accepted", "expected"),
    [
        ("https://app.example", {"https://app.example"}, origin.OriginDecision.ALLOWED),
        (None, {"https://app.example"}, origin.OriginDecision.ORIGIN_MISSING),
        ("", {"https://app.example"}, origin.OriginDecision.ORIGIN_MISSING),
        ("https://evil.example", {"https://app.example"}, origin.OriginDecision.ORIGIN_MISMATCH),
        ("https://sub.app.example", {"https://app.example"}, origin.OriginDecision.ORIGIN_MISMATCH),
        (None, {origin.ANY_ORIGIN}, origin.OriginDecision.ALLOWED),
    ],
)
def test_verify_origin_is_an_exact_match(
    given: str | None, accepted: set[str], expected: origin.OriginDecision
) -> None:
    assert origin.verify_origin(given, accepted_origins=frozenset(accepted)) is expected


def test_every_origin_decision_maps_onto_the_admin_csrf_decision() -> None:
    for decision in origin.OriginDecision:
        assert admin_csrf.CsrfDecision(decision.value).value == decision.value


# ---------------------------------------------------------------------------
# Error envelope
# ---------------------------------------------------------------------------
def test_the_envelope_has_one_shape_and_carries_the_bound_correlation_id() -> None:
    # Act
    with correlation_scope("a" * 32):
        response = error_envelope(
            code="NOT_FOUND",
            message="x" * (MAX_MESSAGE_CHARS + 50),
            status=404,
            details={"field": "name", "api_key": "sk-should-not-appear"},
            headers={"Retry-After": "5"},
        )

    # Assert
    body = bytes(response.body).decode()
    assert response.status_code == 404
    assert response.headers["retry-after"] == "5"
    assert '"correlationId":"' + "a" * 32 + '"' in body
    assert "sk-should-not-appear" not in body
    assert "x" * (MAX_MESSAGE_CHARS + 1) not in body


def test_an_envelope_without_details_omits_the_key() -> None:
    # Act
    response = error_envelope(code="CONFLICT", message="no", status=409)

    # Assert
    assert b'"details"' not in response.body
    assert "retry-after" not in response.headers


def test_validation_fields_reports_locations_only() -> None:
    # Arrange
    exc = RequestValidationError(
        [{"loc": ("body", "name"), "msg": "attacker <script>", "type": "value_error"}]
    )

    # Assert
    assert validation_fields(exc) == ["body.name"]
    assert validation_fields(ValueError("not a validation error")) == []


# ---------------------------------------------------------------------------
# Shell + SPA mount
# ---------------------------------------------------------------------------
def test_the_shared_shell_logs_under_the_event_it_is_given(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Act
    with caplog.at_level(logging.WARNING):
        rendered = shell.render_shell("<html></html>", "abc", missing_event="webapi.spa.stale")
        default = shell.render_shell("<html></html>", "abc")

    # Assert
    assert rendered == default == "<html></html>"
    events = [r.__dict__.get("event") for r in caplog.records]
    assert "webapi.spa.stale" in events
    assert shell.DEFAULT_MISSING_EVENT in events


def test_the_admin_shell_warning_keeps_the_admin_logger_name(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Act
    with caplog.at_level(logging.WARNING):
        admin_shell.render_shell("<html></html>", "abc")

    # Assert
    names = {
        r.name
        for r in caplog.records
        if r.__dict__.get("event") == admin_shell.MISSING_PLACEHOLDER_EVENT
    }
    assert names == {"bayram.admin.shell"}


def _bundle(root: Path) -> Path:
    static = root / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text(
        f'<meta name="csp-nonce" content="{shell.CSP_NONCE_PLACEHOLDER}">', encoding="utf-8"
    )
    (static / "assets" / "app-abc.js").write_text("console.log(1)", encoding="utf-8")
    return static


def _spa_app(static: Path) -> FastAPI:
    application = FastAPI()

    @application.get("/api/ping")
    async def ping() -> Response:
        return PlainTextResponse("pong")

    endpoint = spa.spa_index_endpoint(index=lambda: static / "index.html", api_prefix="/api")
    spa.mount_spa(application, static_dir=static, endpoint=endpoint)
    spa.mount_spa(application, static_dir=static, endpoint=endpoint)  # idempotent
    application.add_middleware(security_headers_middleware(_WEB_POLICY))
    return application


async def test_a_deep_link_gets_the_shell_with_this_responses_nonce(tmp_path: Path) -> None:
    # Arrange
    application = _spa_app(_bundle(tmp_path))

    # Act
    response = await _get(application, "/library/some-order")

    # Assert
    assert response.status_code == 200
    assert shell.CSP_NONCE_PLACEHOLDER not in response.text
    nonce = response.text.split('content="')[1].split('"')[0]
    assert f"'nonce-{nonce}'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    assert "etag" not in response.headers


async def test_the_spa_mount_leaves_the_api_alone(tmp_path: Path) -> None:
    # Arrange
    application = _spa_app(_bundle(tmp_path))

    # Act
    ping = await _get(application, "/api/ping")
    typo = await _get(application, "/api/nothing")
    bare = await _get(application, "/api")
    chunk = await _get(application, "/assets/app-abc.js")

    # Assert
    assert ping.text == "pong"
    assert typo.status_code == bare.status_code == 404
    assert "csp-nonce" not in typo.text
    assert chunk.status_code == 200
    assert chunk.headers["cache-control"] == IMMUTABLE_CACHE_CONTROL.decode()
    assert [getattr(r, "name", None) for r in application.routes].count(
        spa.SPA_INDEX_ROUTE_NAME
    ) == 1


async def test_an_unbuilt_bundle_is_a_404(tmp_path: Path) -> None:
    # Arrange
    application = _spa_app(tmp_path / "missing")

    # Act
    response = await _get(application, "/anything")

    # Assert
    assert response.status_code == 404
