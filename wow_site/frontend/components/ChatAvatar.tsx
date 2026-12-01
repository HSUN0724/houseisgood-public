export function ChatAvatar({ kind, active = false }: {
  kind: "user" | "assistant";
  active?: boolean;
}) {
  return (
    <span className="chat-avatar" data-active={active} data-kind={kind} role="img" aria-label={kind === "assistant" ? "WOW 貓的頭像" : "你的頭像"}>
      {kind === "assistant" ? (
        <img src="/chat-cat-icon.png" alt="" width={128} height={128} />
      ) : (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 22v-2a8 8 0 0 1 16 0v2" strokeLinecap="round" />
        </svg>
      )}
    </span>
  );
}
