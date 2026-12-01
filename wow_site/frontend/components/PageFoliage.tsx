"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

export function PageFoliage() {
  const pathname = usePathname();
  const enabled = ["/", "/search", "/favorites", "/compare", "/assistant", "/landlord"].includes(pathname) || pathname.startsWith("/listing/");
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    setVisible(false);
    if (!enabled) return;
    const update = () => setVisible(window.scrollY > 0 && window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 8);
    const observer = new ResizeObserver(update);
    observer.observe(document.body);
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    update();
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [pathname, enabled]);

  if (!enabled) return null;

  return (
    <div className="page-foliage" data-visible={visible} aria-hidden="true">
      <svg width={0} height={0} className="absolute" aria-hidden="true">
        <defs>
          <filter id="foliage-paper" x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
            <feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -1.7008 -5.7216 -0.5776 0 7.52" />
            <feComposite in2="SourceGraphic" operator="in" />
          </filter>
        </defs>
      </svg>
      <img src="/decor/user-leaf-corner.png" width={161} height={265} alt="" loading="lazy" style={{ filter: "url(#foliage-paper)" }} />
      <img src="/decor/user-leaf-corner.png" width={161} height={265} alt="" loading="lazy" style={{ filter: "url(#foliage-paper)" }} />
    </div>
  );
}
