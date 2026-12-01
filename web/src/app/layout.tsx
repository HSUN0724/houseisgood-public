import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "租得準｜租屋搜尋結果",
  description: "瀏覽房源刊登資訊、租屋條件與租金比較參考。",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-Hant">
      <body>{children}</body>
    </html>
  );
}
