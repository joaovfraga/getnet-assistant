import { useRef, useState } from "react";
import { ArrowUp, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export function Composer({
  onSubmit,
  busy,
  disabled = false,
  placeholder = "Ask the agent…",
  sendLabel = "Send",
}) {
  const [text, setText] = useState("");
  const ref = useRef(null);

  function grow() {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }

  function submit() {
    const t = text.trim();
    if (!t || busy || disabled) return;
    onSubmit(t);
    setText("");
    requestAnimationFrame(() => {
      if (ref.current) ref.current.style.height = "auto";
    });
  }

  return (
    <div className="flex items-end gap-2 rounded-xl border border-input bg-muted p-2 shadow-sm focus-within:ring-2 focus-within:ring-ring">
      <Textarea
        ref={ref}
        value={text}
        placeholder={placeholder}
        rows={1}
        aria-label="Message"
        className="border-0 bg-transparent px-2 py-1.5 focus-visible:ring-0 focus-visible:ring-offset-0"
        onChange={(e) => {
          setText(e.target.value);
          grow();
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <Button
        size="icon"
        variant="brand"
        onClick={submit}
        disabled={busy || disabled || !text.trim()}
        aria-label={sendLabel}
        title={sendLabel}
      >
        {busy ? <Loader2 className="animate-spin" /> : <ArrowUp />}
      </Button>
    </div>
  );
}
