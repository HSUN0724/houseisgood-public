"""本機測試郵件伺服器：解碼並顯示信件，不轉寄到真實信箱。"""

import asyncio
from email import policy
from email.parser import BytesParser

from aiosmtpd.controller import Controller


class ReadableMailHandler:
    """收到信件後，解析 MIME 編碼並顯示純文字內容。"""

    async def handle_DATA(self, server, session, envelope):
        # 解析原始郵件，由標準函式庫處理標頭與內文編碼。
        message = BytesParser(policy=policy.default).parsebytes(
            envelope.original_content
        )

        # 選取純文字內文，支援 Base64 等傳輸編碼。
        body = message.get_body(preferencelist=("plain",))

        print("\n========== 測試郵件 ==========", flush=True)
        print(f"收件人：{message['To']}", flush=True)
        print(f"主旨：{message['Subject']}", flush=True)

        if body is not None:
            print(body.get_content(), flush=True)
        else:
            print("此郵件沒有純文字內文。", flush=True)

        print("========== 郵件結束 ==========\n", flush=True)

        # 回覆 SMTP 用戶端：此測試伺服器已接收郵件。
        return "250 Message accepted"


async def main() -> None:
    """僅監聽本機 8025，與目前 .env 的 SMTP 設定一致。"""

    controller = Controller(
        ReadableMailHandler(),
        hostname="127.0.0.1",
        port=8025,
    )
    controller.start()

    print("測試郵件伺服器已啟動：127.0.0.1:8025", flush=True)

    try:
        # 保持程式執行，直到使用者按 Ctrl+C。
        await asyncio.Event().wait()
    finally:
        controller.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n測試郵件伺服器已停止。")