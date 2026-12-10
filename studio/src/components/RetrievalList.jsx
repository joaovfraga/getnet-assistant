import { CheckCircle2, CircleDashed, Scissors, TrendingDown } from "lucide-react";
import { DocCard } from "./ChainOfThought";
import { safeHref } from "@/lib/links";

// Search results of one call (US2), one collapsed card per result. Retrieved text, titles and
// sections are React text nodes only (no Markdown, no HTML, no images). A result URL is a link
// only when `safeHref` accepts it (http/https); nothing is loaded from it (FR-017).

function Flag({ icon: Icon, children }) {
  return (
    <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
      <Icon className="size-3" aria-hidden />
      {children}
    </span>
  );
}

export function ResultUrl({ url }) {
  const href = safeHref(url);
  const cls = "break-all font-mono text-[11px]";
  if (!href) return <span className={`${cls} text-muted-foreground`}>{url}</span>;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`${cls} text-foreground underline decoration-muted-foreground/50 underline-offset-2 hover:decoration-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`}
    >
      {url}
    </a>
  );
}

function Result({ result, kind }) {
  const knowledge = kind === "knowledge";
  const text = knowledge ? result.text : result.snippet;
  const title = [result.title, knowledge ? result.section : null].filter(Boolean).join(" · ");
  return (
    <DocCard
      index={result.rank}
      title={title || "(no title)"}
      aside={
        knowledge && typeof result.score === "number" ? (
          <span className="inline-flex items-center gap-1.5 font-mono text-[10.5px]">
            <span className="uppercase tracking-wider text-muted-foreground/60">score</span>
            <span className="rounded bg-muted px-1.5 py-0.5 tabular-nums text-foreground">
              {result.score.toFixed(4)}
            </span>
          </span>
        ) : null
      }
      flags={
        <>
          {knowledge &&
            (result.source_cited ? (
              <Flag icon={CheckCircle2}>URL cited</Flag>
            ) : (
              <Flag icon={CircleDashed}>URL not cited</Flag>
            ))}
          {knowledge && result.below_threshold && (
            <Flag icon={TrendingDown}>Below relevance threshold</Flag>
          )}
          {result.truncated && <Flag icon={Scissors}>truncated</Flag>}
        </>
      }
      preview={text}
    >
      <div className="flex flex-col gap-1">
        <ResultUrl url={result.url} />
        {knowledge && result.source_site && (
          <div className="font-mono text-[11px] text-muted-foreground">{result.source_site}</div>
        )}
        {text ? (
          <p className="mt-1 whitespace-pre-wrap break-words text-[12.5px] leading-relaxed">{text}</p>
        ) : (
          <p className="mt-1 text-[12px] text-muted-foreground">No text left within the size limit.</p>
        )}
      </div>
    </DocCard>
  );
}

export function RetrievalList({ retrieval }) {
  if (!retrieval) {
    return <p className="text-[12px] text-muted-foreground">No result detail in this response</p>;
  }
  if (!retrieval.results?.length) {
    return <p className="text-[12px] text-muted-foreground">No results returned by this call</p>;
  }
  return (
    <div className="flex flex-col gap-1.5" role="list" aria-label={`${retrieval.kind} results`}>
      {retrieval.results.map((result) => (
        <div role="listitem" key={`${result.rank}-${result.url}`}>
          <Result result={result} kind={retrieval.kind} />
        </div>
      ))}
    </div>
  );
}
