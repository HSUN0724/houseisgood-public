import type { Metadata } from "next";
import { FloatingChat } from "@/components/FloatingChat";
import { Noto_Sans_TC } from "next/font/google";
import { Nav } from "@/components/Nav";
import { SiteChrome } from "@/components/SiteChrome";
import { SiteLoader } from "@/components/SiteLoader";
import { PageFoliage } from "@/components/PageFoliage";
import "./globals.css";

const displayFont = Noto_Sans_TC({
  weight: "900",
  subsets: ["latin"],
  display: "swap",
  preload: false,
  variable: "--font-display",
});

export const metadata: Metadata = {
  title: "WOW 挖屋｜台北租屋搜尋",
  description: "以租客為中心的租屋搜尋、收藏與比較",
  icons: {
    icon: [
      { url: "/favicon/favicon-16x16.png", sizes: "16x16", type: "image/png" },
      { url: "/favicon/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/favicon/favicon-48x48.png", sizes: "48x48", type: "image/png" },
      { url: "/favicon/android-chrome-192x192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: [
      { url: "/favicon/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
    ],
    shortcut: "/favicon.ico",
  },
};

const themeScript = `
try {
  var saved = localStorage.getItem("theme");
  var dark = saved === "dark" || (saved === null && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
} catch (e) {}
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-Hant" className={displayFont.variable} suppressHydrationWarning>
      <body className="flex min-h-dvh flex-col">
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:shadow dark:focus:bg-night-card dark:focus:text-slate-100"
        >
          跳到主要內容
        </a>
        <SiteChrome
          header={
            <>
              <SiteLoader />
              <Nav />
            </>
          }
          footer={
            <footer className="border-t border-slate-200 bg-white/60 py-6 text-center text-xs text-slate-500 dark:border-night-border dark:bg-night-card/60 dark:text-slate-400">
              <PageFoliage />
              WOW 挖屋 · 以租客為中心的租屋搜尋
            </footer>
          }
          chat={<FloatingChat />}
        >
          {children}
        </SiteChrome>
      </body>
    </html>
  );
}
