import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";

export function Elapsed({ label }) {
  const [ms, setMs] = useState(0);
  const start = useRef(performance.now());

  useEffect(() => {
    start.current = performance.now();
    const id = setInterval(() => setMs(performance.now() - start.current), 100);
    return () => clearInterval(id);
  }, []);

  return (
    <span className="inline-flex items-center gap-2 font-mono text-[12px] tabular-nums text-muted-foreground">
      <Loader2 className="size-3.5 animate-spin" />
      {label ? `${label} ` : ""}
      {(ms / 1000).toFixed(1)}s
    </span>
  );
}
