import type { ReactNode } from "react";

/**
 * 標題區的副標題：手機上在第一個逗號後換行（窄螢幕一行放不下，自然斷行常落在
 * 句子中間），桌面維持一行。
 */
export function HeroSubtitle({ text }: { text: string }) {
  const comma = text.indexOf("，");
  if (comma === -1) return <>{text}</>;
  return (
    <>
      {text.slice(0, comma + 1)}
      <br className="sm:hidden" />
      {text.slice(comma + 1)}
    </>
  );
}

export function MemberPage({ title, description, children }: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="member-page space-y-7">
      <header className="home-hero search-hero relative isolate overflow-hidden">
        <div className="relative z-10 mx-auto max-w-xl text-center">
          <p className="mb-3 text-xs font-semibold tracking-[0.2em] text-forest/75 dark:text-cream/75">每一種生活，都值得一個好窩。</p>
          <h1 className="font-display text-4xl font-black tracking-tight text-forest sm:text-5xl dark:text-cream">{title}</h1>
          <p className="mt-4 text-sm leading-6 text-forest/80 dark:text-cream/80">
            <HeroSubtitle text={description} />
          </p>
        </div>
      </header>
      <div className="mx-auto max-w-[96rem] px-4 sm:px-6 lg:px-8">{children}</div>
    </div>
  );
}
