"""管理員帳號的維護工具。

管理後台沒有註冊頁，第一個帳號與之後的維護都靠這支腳本：

    uv run python -m scripts.admin_cli create --email ops@wow.idv.tw --name 管理員 --role super_admin
    uv run python -m scripts.admin_cli list
    uv run python -m scripts.admin_cli set-role --email a@wow.idv.tw --role reviewer
    uv run python -m scripts.admin_cli reset-password --email a@wow.idv.tw
    uv run python -m scripts.admin_cli disable --email a@wow.idv.tw
    uv run python -m scripts.admin_cli enable --email a@wow.idv.tw

密碼一律用互動輸入（`getpass`），不接受命令列參數或環境變數，避免留在 shell
history 或行程列表裡。所有操作都會寫入 `wow.admin_audit_log`。

需要 `DATABASE_URL` 指向正確的資料庫；在 `wow_site/` 目錄執行。
"""

from __future__ import annotations

import argparse
import getpass

import sys
from collections.abc import Sequence

from backend.config.settings import settings
from backend.persistence.db.session import SessionLocal
from backend.persistence.db.unit_of_work import SqlAlchemyUnitOfWork
from backend.repositories.admin_repository import (
    AdminAuditRepository,
    AdminSessionRepository,
    AdminUserRepository,
)
from backend.security.admin_permissions import role_label
from backend.services.admin_account_service import (
    AdminAccountService,
    role_from_text,
)
from backend.services.admin_errors import AdminError


def _service(session) -> AdminAccountService:
    return AdminAccountService(
        admins=AdminUserRepository(session),
        sessions=AdminSessionRepository(session),
        audits=AdminAuditRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        settings=settings,
    )


def _read_password() -> str:
    """讀兩次密碼並確認一致；不在畫面或紀錄中保留原始密碼。"""

    password = getpass.getpass("密碼：")
    confirm = getpass.getpass("再輸入一次：")
    if password != confirm:
        raise ValueError("兩次輸入的密碼不一致")
    return password


def _actor() -> str:
    """稽核用的操作者標記：CLI 執行者的作業系統帳號。"""

    return f"cli:{getpass.getuser()}"


def _print_admin(admin) -> None:
    print(
        f"{admin.admin_id:>4}  {admin.email:<40}  "
        f"{role_label(role_from_text(admin.role)):<8}  "
        f"{'啟用' if admin.status == 'A' else '停用' if admin.status == 'I' else '鎖定'}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="管理員帳號維護（密碼以互動方式輸入）"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="建立管理員帳號")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True, help="顯示名稱")
    create.add_argument(
        "--role",
        required=True,
        help="super_admin／operator／reviewer",
    )

    set_role = sub.add_parser("set-role", help="變更角色（會撤銷該帳號的登入）")
    set_role.add_argument("--email", required=True)
    set_role.add_argument("--role", required=True)

    reset = sub.add_parser("reset-password", help="重設密碼（會撤銷該帳號的登入）")
    reset.add_argument("--email", required=True)

    disable = sub.add_parser("disable", help="停用帳號並撤銷登入")
    disable.add_argument("--email", required=True)

    enable = sub.add_parser("enable", help="重新啟用帳號")
    enable.add_argument("--email", required=True)

    sub.add_parser("list", help="列出所有管理員")

    return parser


def run(args: argparse.Namespace) -> int:
    """執行子指令；回傳結束碼。"""

    with SessionLocal() as session:
        service = _service(session)
        actor = _actor()

        if args.command == "create":
            role = role_from_text(args.role)
            password = _read_password()
            admin = service.create(
                email=args.email,
                display_name=args.name,
                password=password,
                role=role,
                actor=actor,
            )
            print(
                f"已建立管理員：{admin.email}（{role_label(role)}）\n"
                "  第一次登入會被要求修改密碼。"
            )
            return 0

        if args.command == "set-role":
            admin = service.set_role(
                email=args.email,
                role=role_from_text(args.role),
                actor=actor,
            )
            print(f"已設定 {admin.email} 的角色為 {role_label(role_from_text(admin.role))}")
            return 0

        if args.command == "reset-password":
            admin = service.reset_password(
                email=args.email,
                password=_read_password(),
                actor=actor,
            )
            print(
                f"已重設 {admin.email} 的密碼，該帳號的登入紀錄已全數撤銷\n"
                "  該帳號下次登入會被要求修改密碼。"
            )
            return 0

        if args.command == "disable":
            admin = service.set_status(email=args.email, enabled=False, actor=actor)
            print(f"已停用 {admin.email}")
            return 0

        if args.command == "enable":
            admin = service.set_status(email=args.email, enabled=True, actor=actor)
            print(f"已啟用 {admin.email}")
            return 0

        if args.command == "list":
            admins = service.list_admins()
            if not admins:
                print("目前沒有任何管理員帳號")
                return 0
            for admin in admins:
                _print_admin(admin)
            return 0

    return 1


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except (ValueError, AdminError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
