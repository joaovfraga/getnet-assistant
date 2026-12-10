import { CheckCircle2, CircleDashed, Scissors, TrendingDown } from "lucide-react";
import { Badge } from "@/components/ui/badge";

// Search results of one call (US2). Every retrieved string is a React text node: no Markdown,
// no HTML, no links, no images, nothing loaded from a retrieved URL (FR-017, research R7).
function Flag({ icon: Icon, children }) {
  return (
    <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
      <Icon className="size-3" aria-hidden />
      {children}
    </span>
  );
}

function Result({ result, kind }) {
  const text = kind === "knowledge" ? result.text : result.snippet;
  return (
    <li className="rounded-md border border-border bg-background px-2.5 py-2">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="font-mono text-[10.5px] uppercase tracking-wider text-muted-foreground">
          #{result.rank}
        </span>
        <span className="min-w-0 break-words text-[12.5px] font-medium">
          {result.title || "(no title)"}
        </span>
        {kind === "knowledge" && typeof result.score === "number" && (
          <span className="ml-auto font-mono text-[11px] tabular-nums text-muted-foreground">
            score {result.score.toFixed(4)}
          </span>
        )}
      </div>
      <div className="mt-0.5 break-all font-mono text-[11px] text-muted-foreground">{result.url}</div>
      {result.section && (
        <div className="text-[11.5px] text-muted-foreground">Section: {result.section}</div>
      )}
      <div className="mt-1 flex flex-wrap gap-2">
        {kind === "knowledge" && result.source_site && <Badge>{result.source_site}</Badge>}
        {kind === "knowledge" &&
          (result.source_cited ? (
            <Flag icon={CheckCircle2}>Source cited in the answer</Flag>
          ) : (
            <Flag icon={CircleDashed}>Source not cited</Flag>
          ))}
        {kind === "knowledge" && result.below_threshold && (
          <Flag icon={TrendingDown}>Below relevance threshold</Flag>
        )}
        {result.truncated && (
          <Badge variant="outline">
            <Scissors className="size-3" aria-hidden />
            truncated
          </Badge>
        )}
      </div>
      {text && (
        <p className="mt-1.5 whitespace-pre-wrap break-words text-[12px] leading-relaxed">{text}</p>
      )}
    </li>
  );
}

export function RetrievalList({ retrieval }) {
  if (!retrieval) {
    return <p className="text-[12px] text-muted-foreground">No result detail in this response.</p>;
  }
  if (!retrieval.results?.length) {
    return <p className="text-[12px] text-muted-foreground">No results returned by this call.</p>;
  }
  return (
    <ol className="flex flex-col gap-1.5" aria-label={`${retrieval.kind} results`}>
      {retrieval.results.map((result) => (
        <Result key={`${result.rank}-${result.url}`} result={result} kind={retrieval.kind} />
      ))}
    </ol>
  );
}
