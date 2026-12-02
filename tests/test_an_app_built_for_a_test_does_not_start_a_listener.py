"""Whether a test that builds a whole app has to pay for a listener it never asks anything of."""

from fastapi.testclient import TestClient

from ziomek.config import Settings
from ziomek.server import create_app


def test_an_app_built_the_way_tests_build_it_leaves_the_listener_asleep():
    """The listener is weights, threads and seconds which no page test uses.

    `pytest --setup-show` says where an app test's time goes: 5.07 s of setup against 0.01 s of call, and
    the setup prints the speech library converting a model's weights to a different compute type. That is
    a listener coming up for a test about HTTP routes. An app asked for by a test should be as quiet as the
    setting already allows (`no_stt` exists for the command line), so that routes can be tested at all.
    """
    from ziomek import server

    with TestClient(create_app(Settings(no_gamepad=True))) as app:
        # If this next line were the only assertion, a broken fixture could pass it by never starting.
        assert app.get("/api/tts/status").status_code == 200
        assert server._stt_engine is None, "a test's app woke the listener, and paid for its weights"


def test_a_test_which_asks_for_the_listener_still_sees_it_offered(a_listener):
    """The guard has to stand aside for the tests that are about listening, or it hides a real path.

    What a test can ask for here is only that the app would try to come up with a listener — starting one for
    real is `tests/test_stt.py`'s business, and it is slow enough to be marked for that.
    """
    from ziomek import server

    assert a_listener is True
    assert server.stt_installed() is True
