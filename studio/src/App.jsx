import { useState } from "react";
import { Shell } from "@/components/Shell";
import { Playground } from "@/pages/Playground";
import { MERCHANTS } from "@/lib/customers";
import { SessionProvider } from "@/state/session";

const FIRST_CUSTOMER = { kind: "merchant", id: MERCHANTS[0]?.id ?? "cliente1988" };

// One React tree, no router: switching tabs keeps the session state (plan, Constraints).
export default function App() {
  const [tab, setTab] = useState("playground");

  return (
    <SessionProvider initialCustomer={FIRST_CUSTOMER}>
      <Shell tab={tab} onTab={setTab}>
        {tab === "playground" && <Playground />}
      </Shell>
    </SessionProvider>
  );
}
