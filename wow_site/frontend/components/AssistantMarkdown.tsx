import ReactMarkdown from "react-markdown";

export function AssistantMarkdown({ content }: { content: string }) {
  return (
    <div
      className="
        space-y-2
        [&_p]:whitespace-pre-line
        [&_strong]:font-semibold
        [&_ol]:list-decimal [&_ol]:space-y-1 [&_ol]:pl-5
        [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-5
        [&_li]:pl-1 [&_li>p]:mb-1 [&_li>ul]:mt-1 [&_li>ol]:mt-1
        [&_a]:break-words [&_a]:text-emerald-700 [&_a]:underline [&_a]:underline-offset-2
        dark:[&_a]:text-emerald-400
        [&_code]:rounded [&_code]:bg-slate-100 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-[0.85em]
        dark:[&_code]:bg-white/10
      "
    >
      <ReactMarkdown
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer noopener">
              {children}
            </a>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
