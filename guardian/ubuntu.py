"""One Ubuntu collector for the existing Mac and iPhone clients (FR-48)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import stat

from guardian import __version__
from guardian.p1s_lan import LanConfig, LinkError, build_tls_context
from guardian.remote_read import DEFAULT_PORT, validate_identity

LOCAL_PORT = 8765


def _private(path, *, folder=False):
    info = path.lstat()
    expected = stat.S_ISDIR if folder else stat.S_ISREG
    if (not expected(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid()
            or (not folder and not 0 < info.st_size <= 4096)):
        raise ValueError("Expected private local resource")
    return path


def _printer(path):
    values = {}
    for line in _private(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if key not in ("PRINTOWL_P1S_HOST", "PRINTOWL_P1S_SERIAL") or not sep or key in values:
            raise ValueError("Invalid printer settings")
        values[key] = value.strip()
    return LanConfig(host=values["PRINTOWL_P1S_HOST"], serial=values["PRINTOWL_P1S_SERIAL"],
                     ca_file=path.with_name("printer.cer"))


def inputs(config, data):
    """The check and the live service share the same parser. Never log input values."""
    from guardian.__main__ import read_access_code, read_remote_config

    _private(config, folder=True)
    _private(data, folder=True)
    printer = _printer(config / "printer.env")
    build_tls_context(printer.ca_file)
    secret = read_access_code(_private(config / "access-code"))
    remote = read_remote_config(_private(config / "remote.json"))
    validate_identity(remote["owner"], remote["hostname"])
    if remote.get("port", DEFAULT_PORT) != DEFAULT_PORT:
        raise ValueError("The private relay must use port 8770")
    options_file = config / "monitor.json"
    options = {}
    if options_file.exists() or options_file.is_symlink():
        options = json.loads(_private(options_file).read_text(encoding="utf-8"))
        if (not isinstance(options, dict) or set(options) - {"record", "scout"}
                or any(type(v) is not bool for v in options.values())):
            raise ValueError("Invalid monitor options")
    video = _private(data / "videos", folder=True) if options.get("record") else None
    model = None
    if options.get("scout"):
        from guardian.fast_vision import verify_model
        model = data / "obico.onnx"
        if model.is_symlink() or not model.is_file():
            raise ValueError("Missing model")
        verify_model(model)
        # Check optional dependencies only when the detector was requested.
        import cv2
        import numpy
    return dict(db_path=str(data / "print_guardian.sqlite3"), host="127.0.0.1", port=LOCAL_PORT,
                lan_config=printer, secret=secret, camera_enabled=True, remote_config=remote,
                require_remote=True, wait_for_layer=True, recording_dir=video, scout_model=model)


def main(args):
    from guardian.server import serve

    try:
        settings = inputs(args.config_dir.expanduser(), args.data_dir.expanduser())
    except (KeyError, ValueError, TypeError, ImportError, OSError, LinkError, RuntimeError, SystemExit) as exc:
        if isinstance(exc, ImportError):
            raise SystemExit("보조 판독을 사용하려면 OpenCV와 NumPy가 필요합니다.") from None
        name = Path(exc.filename).name if isinstance(exc, OSError) and exc.filename else None
        label = name if name in {"access-code", "printer.env", "printer.cer", "remote.json",
                                 "videos", "obico.onnx", "monitor.json"} else "Ubuntu 설정"
        raise SystemExit(f"{label} 확인 필요 · 파일, 소유자 권한, 프린터 인증서와 원격 주소를 확인하세요.") from None
    print(f"printowl {__version__} · Ubuntu · 로컬 8765 · 원격 중계 8770")
    print("녹화", "사용" if settings["recording_dir"] else "꺼짐",
          "· 보조 판독", "사용" if settings["scout_model"] else "꺼짐")
    if args.action == "check":
        print("오프라인 설정 검사 통과 · 장비와 서버에 접속하지 않았습니다.")
        return 0
    try:
        serve(**settings, on_notice=lambda message: print(message, flush=True))
    except (ValueError, OSError, RuntimeError, sqlite3.Error):
        raise SystemExit("Ubuntu 서비스 시작 실패 · 루프백 포트 및 저장 경로를 확인하세요.") from None
    return 0
