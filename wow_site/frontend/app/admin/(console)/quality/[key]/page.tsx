import type { Metadata } from "next";

import { QualityList } from "@/components/admin/QualityList";

export const metadata: Metadata = {
  title: "資料品質｜WOW 挖屋",
  robots: { index: false, follow: false },
};

export default async function QualityPage({
  params,
}: {
  params: Promise<{ key: string }>;
}) {
  // Next 16：`params` 是 Promise，要 await。
  const { key } = await params;
  return <QualityList listKey={key} />;
}
