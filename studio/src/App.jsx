import { useState } from "react";
import { MerchantPanel, SessionPanel } from "@/components/MerchantPanel";
import { Shell } from "@/components/Shell";
import { Evals } from "@/pages/Evals";
import { Playground } from "@/pages/Playground";
import { Scenarios } from "@/pages/Scenarios";
import { MERCHANTS } from "@/lib/customers";
import { SessionProvider } from "@/state/session";

const FIRST_CUSTOMER = { kind: "merchant", id: MERCHANTS[0]?.id ?? "cliente1988" };

// One React tree, no router: switching tabs keeps the session state (plan, Constraints).
export default function App() {
  const [tab, setTab] = useState("playground");

  return (
    <SessionProvider initialCustomer={FIRST_CUSTOMER}>
      <Shell
        tab={tab}
        onTab={setTab}
        controls={
          tab === "playground" ? (
            <>
              <MerchantPanel />
              <SessionPanel />
            </>
          ) : null
        }
      >
        {tab === "playground" && <Playground />}
        {tab === "scenarios" && <Scenarios onOpenPlayground={() => setTab("playground")} />}
        {tab === "evals" && <Evals />}
      </Shell>
    </SessionProvider>
  );
}
