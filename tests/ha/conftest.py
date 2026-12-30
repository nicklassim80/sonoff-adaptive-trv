"""Home Assistant tests (need pytest-homeassistant-custom-component).

On Linux (CI, HA's supported platform) nothing special happens. On Windows, asyncio's event
loop needs a loopback socket pair, which the harness's socket blocker refuses; there the
harness's socket blocker is turned into a no-op. Tests still never reach the network: the
integration has no network code.
"""

import logging
import sys

import pytest

from custom_components.trv_crack_point.const import CONF_OPEN_SPAN, DEFAULT_OPTIONS

pytest_plugins = "pytest_homeassistant_custom_component"


if sys.platform == "win32":
    import pytest_socket

    pytest_socket.disable_socket = lambda *args, **kwargs: None

    # The test clients' DNS library refuses Windows' event loop; they only talk to this machine.
    import aiohttp

    aiohttp.connector.DefaultResolver = aiohttp.ThreadedResolver


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


# Frozen time makes asyncio's slow-callback warning fire on every tick; it is noise here.
logging.getLogger("asyncio").setLevel(logging.ERROR)


@pytest.fixture(autouse=True)
def range_of_two(request, monkeypatch):
    """The tests are written for a valve range of 2 %: crack 21, band 20-23. The real default is 1 % (see test_default_range)."""
    if request.node.name != "test_default_range":
        monkeypatch.setitem(DEFAULT_OPTIONS, CONF_OPEN_SPAN, 2)
