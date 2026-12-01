"""常駐 NSFW 審核程序：模型只載入一次，透過 Unix socket 提供批次標籤。

由 `backend/services/landlord_nsfw_service.py` 在需要時自動拉起，也可用
systemd 管理；手動停止請執行 `python -m scripts.nsfw_daemon --stop`。
只讀呼叫端提供的本機暫存圖，不連資料庫、物件儲存，也不下載權重。
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import sys

from scripts.landlord_nsfw_worker import classify, configure_environment, load_model

MAX_REQUEST_BYTES = 64 * 1024
MAX_IMAGES = 20
# Keras 會依 batch 大小各追蹤一次計算圖（每次約 1 秒）。把常見的 1–4 張
# 補到固定 4 張，之後所有常見請求都能共用同一張圖。
PAD_TO = 4


def _socket_path(value):
    return Path(value).expanduser().absolute()


def _connect(path, timeout=1.0):
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    probe.settimeout(timeout)
    try:
        probe.connect(str(path))
    except OSError:
        probe.close()
        raise
    return probe


def _ask(path, payload, timeout=5.0):
    connection = _connect(path, timeout)
    try:
        connection.sendall(json.dumps(payload).encode() + b"\n")
        buffer = b""
        while b"\n" not in buffer:
            chunk = connection.recv(4096)
            if not chunk:
                break
            buffer += chunk
    finally:
        connection.close()
    return json.loads(buffer.split(b"\n", 1)[0] or b"{}")


def _running(path):
    """已有常駐程序在服務同一個 socket 時回傳 True（只看 ping，不會停掉它）。"""
    try:
        return isinstance(_ask(path, {"ping": True}, timeout=2.0), dict)
    except (OSError, ValueError, json.JSONDecodeError):
        return False


def _bind(path):
    """建立監聽 socket；已有其他常駐程序時回傳 None。"""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        if _running(path):
            return None
        path.unlink()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    os.chmod(path, 0o600)
    server.listen(8)
    return server


def handle(payload, model):
    """處理單一請求；回傳 (回應內容, 是否結束常駐程序)。"""
    if not isinstance(payload, dict):
        return {"error": "請求格式無效"}, False
    if payload.get("stop"):
        return {"ok": True}, True
    if payload.get("ping"):
        return {"ok": True}, False
    images = payload.get("images")
    if (not isinstance(images, list) or not 1 <= len(images) <= MAX_IMAGES
            or any(not isinstance(item, str) or not item for item in images)):
        return {"error": "審核圖片清單無效"}, False
    try:
        batch = images if len(images) >= PAD_TO else images + [images[-1]] * (PAD_TO - len(images))
        labels = [item["label"] for item in classify(model, batch)][:len(images)]
    except Exception as error:  # 回應一律是 JSON，讓呼叫端維持 fail closed。
        return {"error": f"{type(error).__name__}: {error}"[:500]}, False
    return {"labels": labels}, False


def serve(server, model, timeout):
    stop = False
    while not stop:
        try:
            connection, _ = server.accept()
        except OSError:
            break
        with connection:
            connection.settimeout(timeout)
            try:
                buffer = b""
                while b"\n" not in buffer:
                    chunk = connection.recv(MAX_REQUEST_BYTES)
                    if not chunk:
                        break
                    buffer += chunk
                    if len(buffer) > MAX_REQUEST_BYTES:
                        raise ValueError("請求過大")
                payload = json.loads(buffer.split(b"\n", 1)[0] or b"{}")
                reply, stop = handle(payload, model)
            except Exception as error:
                reply = {"error": f"{type(error).__name__}: {error}"[:500]}
            try:
                connection.sendall(json.dumps(reply).encode() + b"\n")
            except OSError:
                pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="常駐 NSFW 審核程序")
    parser.add_argument("--socket", default=os.environ.get("WOW_NSFW_SOCKET", "data/run/nsfw.sock"))
    parser.add_argument("--weights", default=os.environ.get("WOW_NSFW_WEIGHTS", "data/models/open_nsfw_weights.h5"))
    parser.add_argument("--stop", action="store_true", help="請已執行的常駐程序結束")
    parser.add_argument("--timeout", type=float, default=180.0, help="單次請求的處理上限（秒）")
    args = parser.parse_args(argv)

    path = _socket_path(args.socket)
    if args.stop:
        try:
            _ask(path, {"stop": True}, timeout=5.0)
        except (OSError, ValueError, json.JSONDecodeError):
            print("沒有執行中的常駐程序")
            return 1
        print("已請常駐程序結束")
        return 0

    weights = Path(args.weights).expanduser().absolute()
    if not weights.is_file():
        print(f"權重不存在：{weights}", file=sys.stderr)
        return 1
    if _running(path):
        print(f"已有常駐程序在服務同一個 socket：{path}", file=sys.stderr)
        return 0

    configure_environment()
    print(f"載入權重 {weights}", file=sys.stderr, flush=True)
    model = load_model(str(weights))
    server = _bind(path)
    if server is None:
        print(f"已有常駐程序在服務同一個 socket：{path}", file=sys.stderr)
        return 0
    print(f"常駐審核程序就緒：{path}", file=sys.stderr, flush=True)

    def shutdown(*_args):
        raise SystemExit(0)

    for signal_name in ("SIGTERM", "SIGINT"):
        if hasattr(signal, signal_name):
            signal.signal(getattr(signal, signal_name), shutdown)

    try:
        serve(server, model, args.timeout)
    finally:
        server.close()
        try:
            path.unlink()
        except OSError:
            pass
        print("常駐審核程序結束", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
