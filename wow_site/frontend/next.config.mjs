/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  allowedDevOrigins: ["100.64.0.10", "127.0.0.1"],
  // 共用 /api 代理：房東儲存最多處理 240 秒（含最多 180 秒的照片審核），
  // 另留回傳／清理時間。業務逾時與中斷檢查仍由後端負責。
  experimental: { proxyTimeout: 300_000 },
  images: {
    // 100.110.x 是 Tailscale CGNAT，Next 16 預設擋非公網 IP（會回 400
    // "url" parameter is not allowed）。host/port 需與後端 .env 的 S3_PUBLIC_URL 一致。
    dangerouslyAllowLocalIP: true,
    remotePatterns: [
      { protocol: "http", hostname: "100.64.0.10", port: "8333", pathname: "/**" },
      // 正式站：後端 .env 的 S3_PUBLIC_URL=https://wow.idv.tw，圖片由 nginx 代理 SeaweedFS。
      { protocol: "https", hostname: "wow.idv.tw", pathname: "/rental-images/**" },
      // 備用站（AWS 冷備）：後端 .env 的 S3_PUBLIC_URL=https://backup.wow.idv.tw，
      // 圖片由 nginx 代理 S3。少了這行 next/image 會回 400。
      { protocol: "https", hostname: "backup.wow.idv.tw", pathname: "/rental-images/**" },
      // 本機開發的 SeaweedFS 圖片；限制在租屋圖片 bucket 與指定連接埠。
      { protocol: "http", hostname: "localhost", port: "8333", pathname: "/rental-images/**", search: "" },
      { protocol: "http", hostname: "127.0.0.1", port: "8333", pathname: "/rental-images/**", search: "" },
    ],
  },
  // 開發時把 /api/* 代理到後端（wow_site/backend）。前端因此是同源請求，
  // HttpOnly 的 wow_session cookie 才會自動帶上，不必處理 CORS。
  async rewrites() {
    const target = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${target}/api/:path*` }];
  },
};

export default nextConfig;
