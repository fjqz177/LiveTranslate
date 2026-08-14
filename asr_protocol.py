"""Wire protocol shared by the GUI process and the ASR worker process.

Messages are plain dicts exchanged over a multiprocessing Pipe:

    request:  {"id": <hex>, "type": <str>, "payload": <dict>}
    response: {"id": <hex>, "ok": True, "type": <str>, "payload": <any>}
    error:    {"id": <hex>, "ok": False, "type": "error",
               "error": {"message": ..., "traceback": ..., "recoverable": ...}}

Command types: transcribe / set_language / set_input_padding / shutdown.
"""

import traceback as _traceback

PROTOCOL_VERSION = 1


def ok_response(msg_id, response_type: str, payload=None) -> dict:
    return {
        "id": msg_id,
        "ok": True,
        "type": response_type,
        "payload": payload,
    }


def error_response(msg_id, exc: BaseException, recoverable: bool) -> dict:
    return {
        "id": msg_id,
        "ok": False,
        "type": "error",
        "error": {
            "message": str(exc),
            # Format from the exception object itself: format_exc() depends on
            # an active except context and returns garbage without one.
            "traceback": "".join(
                _traceback.format_exception(type(exc), exc, exc.__traceback__)
            ),
            "recoverable": recoverable,
        },
    }
