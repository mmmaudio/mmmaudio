"""Tests for OSCServer."""

import contextlib
import io

from mmm_python import OSCServer

def test_osc_server_handlers():
    # the default handler prints messages from any address
    server = OSCServer()
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        server.filter_handler(("10.0.0.7", 9000), "/freq", 440.0)
    assert "/freq" in printed.getvalue() and "440.0" in printed.getvalue()

    # with an address, only messages from there get through
    got = []
    server = OSCServer("10.0.0.7", 5005, lambda client, key, *args: got.append((client[0], key, args)))
    server.filter_handler(("10.0.0.7", 9000), "/a", 1)
    server.filter_handler(("10.0.0.8", 9000), "/b", 2)
    assert got == [("10.0.0.7", "/a", (1,))]
