from asr_protocol import PROTOCOL_VERSION, error_response, ok_response


def test_ok_response_shape():
    assert ok_response("abc", "result", {"text": "hi"}) == {
        "id": "abc",
        "ok": True,
        "type": "result",
        "payload": {"text": "hi"},
    }


def test_ok_response_none_payload():
    assert ok_response("abc", "ack")["payload"] is None


def test_ok_response_ready_with_none_id():
    r = ok_response(None, "ready", {"engine_type": "funasr"})
    assert r["id"] is None
    assert r["payload"]["engine_type"] == "funasr"


def test_error_response_shape():
    r = error_response("abc", ValueError("boom"), True)
    assert r["id"] == "abc"
    assert r["ok"] is False
    assert r["type"] == "error"
    assert r["error"]["message"] == "boom"
    assert r["error"]["recoverable"] is True
    assert "ValueError" in r["error"]["traceback"]


def test_error_response_recoverable_flag():
    assert error_response(None, RuntimeError("x"), False)["error"]["recoverable"] is False


def test_protocol_version_is_int():
    assert isinstance(PROTOCOL_VERSION, int)
    assert PROTOCOL_VERSION >= 1
