"""任何照片寫入前整批審核；模型在常駐程序載入一次，失敗與內容拒絕分開。

審核預設停用。啟用後 API 程序仍不載入模型，而是把暫存圖的路徑送給同機的
Unix socket 常駐程序 `scripts/nsfw_daemon.py`：TensorFlow 與權重只初始化
一次，不必每次上傳都重付數秒的啟動成本。常駐程序不在時會自動拉起；啟動
失敗、逾時或回應無效一律 fail closed（拒絕本批上傳）。
"""
import json
import os
from contextlib import contextmanager
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

import structlog

from backend.config.settings import PROJECT_ROOT, settings

try:  # Windows 沒有 flock；單機部署以 Linux/macOS 為主。
    import fcntl
except ImportError:  # pragma: no cover - 僅 Windows 會走到
    fcntl = None

logger = structlog.get_logger("landlord.nsfw")

MAX_RESPONSE_BYTES = 1 << 20
DAEMON_LOG = PROJECT_ROOT / "logs" / "nsfw-daemon.log"


class PhotoRejected(Exception):
    def __init__(self, index):
        self.index = index
        super().__init__("照片未通過安全審核")


class SafetyUnavailable(Exception):
    pass


def review_timeout():
    """單次審核的等待上限；程式內部再夾一層 180 秒。"""
    return min(settings.landlord_nsfw_timeout_seconds, 180.0)


def _socket_path():
    return Path(settings.landlord_nsfw_socket).expanduser()


def _connect(timeout):
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(timeout)
    try:
        connection.connect(str(_socket_path()))
    except Exception:
        connection.close()
        raise
    return connection


def _spawn_daemon():
    """以受限環境啟動常駐程序；stdout/stderr 進 logs/nsfw-daemon.log。"""
    path = _socket_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    env = {key: value for key, value in os.environ.items()
           if key in ("PATH", "HOME", "TMPDIR", "SYSTEMROOT", "LANG", "LC_ALL")}
    env.update({
        "KERAS_HOME": str(path.parent / "keras"),
        "MPLCONFIGDIR": str(path.parent / "matplotlib"),
        "WOW_NSFW_SOCKET": str(path),
        "WOW_NSFW_WEIGHTS": str(settings.landlord_nsfw_model_path.resolve()),
    })
    DAEMON_LOG.parent.mkdir(parents=True, exist_ok=True)
    python = str(Path(settings.landlord_nsfw_python).expanduser().absolute())
    with DAEMON_LOG.open("ab") as handle:
        return subprocess.Popen(
            [python, "-B", "-m", "scripts.nsfw_daemon"],
            cwd=PROJECT_ROOT, env=env, stdin=subprocess.DEVNULL,
            stdout=handle, stderr=handle, start_new_session=True, close_fds=True,
        )


@contextmanager
def _spawn_lock():
    """同一台機器只讓一個請求嘗試拉起常駐程序，避免同時 bind 同一個 socket。"""
    if fcntl is None:  # pragma: no cover
        yield
        return
    path = _socket_path().parent / "nsfw.lock"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _ensure_daemon():
    """回傳已連上的 socket；必要時啟動常駐程序並等待就緒。"""
    try:
        return _connect(min(5.0, review_timeout()))
    except OSError:
        pass
    with _spawn_lock():
        try:  # 等其他請求剛拉起的程序就緒，避免重複載入模型。
            return _connect(min(5.0, review_timeout()))
        except OSError:
            pass
        process = _spawn_daemon()
        deadline = time.monotonic() + settings.landlord_nsfw_start_timeout_seconds
        while time.monotonic() < deadline:
            try:
                return _connect(2.0)
            except OSError:
                pass
            if process is not None and process.poll() is not None:
                # 可能輸給了同時啟動的另一個程序；再試一次才失敗。
                try:
                    return _connect(2.0)
                except OSError:
                    raise RuntimeError(
                        f"NSFW 常駐程序啟動失敗（exit {process.returncode}），詳見 {DAEMON_LOG}")
            time.sleep(0.1)
        raise RuntimeError("NSFW 常駐程序未能在時限內就緒")


def classify(images, timeout):
    """把圖檔路徑送給常駐程序，回傳標籤清單。"""
    connection = _ensure_daemon()
    try:
        connection.settimeout(timeout)
        connection.sendall(json.dumps({"images": images}).encode() + b"\n")
        buffer = b""
        while b"\n" not in buffer:
            chunk = connection.recv(65536)
            if not chunk:
                break
            buffer += chunk
            if len(buffer) > MAX_RESPONSE_BYTES:
                raise ValueError("NSFW 常駐程序回應過大")
    finally:
        connection.close()
    reply = json.loads(buffer.split(b"\n", 1)[0] or b"{}")
    if not isinstance(reply, dict):
        raise ValueError("NSFW 常駐程序回應無效")
    if "error" in reply:
        raise RuntimeError(str(reply["error"])[:500])
    return reply.get("labels")


def review_uploads(uploads):
    if not settings.landlord_nsfw_enabled or not uploads:
        return
    try:
        if not settings.landlord_nsfw_python or not settings.landlord_nsfw_model_path.is_file():
            raise RuntimeError("NSFW 獨立環境或權重尚未設定")
        timeout = review_timeout()
        with TemporaryDirectory(prefix="wow-photo-safety-") as directory:
            images = []
            for index, (data, _) in enumerate(uploads):
                path = Path(directory) / f"photo-{index}"
                path.write_bytes(data)
                images.append(str(path))
            labels = classify(images, timeout)
            if (not isinstance(labels, list) or len(labels) != len(uploads)
                    or any(label not in ("sfw", "nsfw") for label in labels)):
                raise ValueError("NSFW 程序回傳無效結果")
            if "nsfw" in labels:
                raise PhotoRejected(labels.index("nsfw"))
    except PhotoRejected:
        raise
    except Exception as error:
        # 不記錄原圖、檔名或模型分數；保留技術錯誤供維運查看。
        logger.exception("房東照片審核無法完成；本次照片不送入儲存", daemon_log=str(DAEMON_LOG))
        raise SafetyUnavailable("審核服務暫時無法使用，請稍後再試。") from error


def warmup():
    """服務啟動時先把常駐程序叫起來並跑一次暖機；失敗只記錄，不影響網站啟動。"""
    if not settings.landlord_nsfw_enabled:
        return
    if not settings.landlord_nsfw_python or not settings.landlord_nsfw_model_path.is_file():
        logger.warning("nsfw.warmup.skipped", reason="環境或權重未設定")
        return
    try:
        # 第一次推論要先追蹤 TensorFlow 計算圖（約 1 秒），先墊一張灰圖，
        # 讓第一位使用者的上傳不必等這筆成本。
        from PIL import Image

        with TemporaryDirectory(prefix="wow-nsfw-warmup-") as directory:
            path = Path(directory) / "warmup.png"
            Image.new("RGB", (224, 224), (127, 127, 127)).save(path)
            classify([str(path)], review_timeout())
        logger.info("nsfw.warmup.done", socket=str(_socket_path()))
    except Exception:
        logger.warning("nsfw.warmup.failed", exc_info=True)
