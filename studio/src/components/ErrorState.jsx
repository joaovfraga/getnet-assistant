import { AlertTriangle, Clock, Plug, ServerCrash } from "lucide-react";

const STATES = {
  unreachable: {
    icon: Plug,
    title: "API unreachable",
    hint: "The API did not answer. Check that it is running, then send again.",
  },
  validation: {
    icon: AlertTriangle,
    title: "Request rejected (422)",
    hint: "The API did not accept the request.",
  },
  internal: {
    icon: ServerCrash,
    title: "Internal error (500)",
    hint: "The API failed while handling the request. You can send again.",
  },
  timeout: {
    icon: Clock,
    title: "Request timed out (504)",
    hint: "The API reached its deadline with no answer. You can send again.",
  },
};

// One distinct, text-first state per failure (FR-019, FR-006a): announced by assistive
// technology through role="alert"; never conveyed by color alone.
export function ErrorState({ outcome }) {
  const state = STATES[outcome.type] ?? STATES.unreachable;
  const Icon = state.icon;
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 px-3.5 py-2.5 text-[13px]"
    >
      <Icon className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="font-medium">{state.title}</div>
        <div className="text-muted-foreground">{outcome.message || state.hint}</div>
        {outcome.details?.length > 0 && (
          <ul className="mt-1 list-disc pl-4">
            {outcome.details.map((d, i) => (
              <li key={i}>
                <span className="font-mono">{d.field}</span>: {d.message}
              </li>
            ))}
          </ul>
        )}
        {outcome.requestId && (
          <div className="mt-1 font-mono text-[11px] text-muted-foreground">
            request_id {outcome.requestId}
          </div>
        )}
      </div>
    </div>
  );
}
