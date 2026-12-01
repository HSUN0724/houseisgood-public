"use client";

import type { ReactNode } from "react";
import { usePathname } from "next/navigation";

import { SearchProvider } from "@/components/SearchProvider";
import { AssistantConversationProvider } from "@/components/AssistantConversationProvider";
import { isAdminPath } from "@/lib/admin-path";

/**
 * 租客網站的外框（導覽列、頁尾、聊天按钮、搜尋狀態）。
 *
 * 管理後台使用自己的版面，不需要也不應該載入這些東西：
 * 隱藏之後 `/admin` 就不會打會員的 `/api/me`，也不會出現「找房」導覽。
 *
 * `usePathname` 必須無條件呼叫，因此先取得值再判斷。
 */
export function SiteChrome({
  header,
  footer,
  chat,
  children,
}: {
  header: ReactNode;
  footer: ReactNode;
  chat: ReactNode;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const admin = isAdminPath(pathname ?? "");

  if (admin) {
    return (
      <main id="main" className="flex-1">
        {children}
      </main>
    );
  }

  return (
    <>
      {header}
      <SearchProvider>
        <AssistantConversationProvider>
          <main
            id="main"
            className="mx-auto w-full max-w-7xl flex-1 px-4 pb-16 pt-6 sm:px-6 lg:px-8"
          >
            {children}
          </main>
          {chat}
        </AssistantConversationProvider>
      </SearchProvider>
      {footer}
    </>
  );
}
