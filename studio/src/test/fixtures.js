// A full 0.5.0 chat response (include_retrieval: true) used by the Studio tests.
export function fullResponse(overrides = {}) {
  return {
    request_id: "6f1c2a8e-0000-4000-8000-000000000001",
    trace_id: "0123456789abcdef0123456789abcdef",
    answer: "Sua maquininha está com sinal fraco.\n\nFontes:\n- Erro ADQ 1-18",
    language: "pt",
    answer_origin: "model",
    decision: {
      action: "execute",
      intent: "terminal_troubleshooting",
      reason: "terminal error and manual",
      steps: [["knowledge", "customer_support"], ["escalation"]],
      tasks: [
        { agent: "knowledge", task: "Explain ADQ 1-18.", required: true },
        { agent: "customer_support", task: "Read terminal status.", required: true },
        { agent: "escalation", task: "Open a handoff.", required: false },
      ],
      missing_information: null,
      other_merchant: "none",
      handoff_intent: "explicit_request",
    },
    agents: [
      {
        agent: "knowledge",
        step: 1,
        status: "success",
        latency_ms: 812,
        usage: { input_tokens: 100, output_tokens: 40, total_tokens: 140 },
        tool_calls: [
          {
            name: "search_knowledge_base",
            arguments: { query: "erro ADQ 1-18" },
            status: "ok",
            latency_ms: 120,
            attempts: 1,
            retrieval: {
              kind: "knowledge",
              results: [
                {
                  rank: 1,
                  score: 0.82,
                  title: "Manual Get Lite",
                  url: "https://site.getnet.com.br/manual.pdf",
                  source_site: "getnet_br",
                  section: "10. Solução de erros",
                  text: "Código do erro: ADQ 1-18.",
                  below_threshold: false,
                  source_cited: true,
                  truncated: false,
                },
                {
                  rank: 2,
                  score: 0.31,
                  url: "https://site.getnet.com.br/other/",
                  source_site: "getnet_br",
                  text: "<script>alert('x')</script><b>bold</b> [link](https://evil.example)",
                  below_threshold: true,
                  source_cited: false,
                  truncated: true,
                },
              ],
            },
          },
          {
            name: "web_search",
            arguments: { query: "x" },
            status: "unavailable",
            latency_ms: 5,
            attempts: 2,
            retrieval: { kind: "web", results: [] },
          },
        ],
        sources: [
          { title: "Manual Get Lite", url: "https://site.getnet.com.br/manual.pdf", source_site: "getnet_br" },
        ],
      },
      {
        agent: "customer_support",
        step: 1,
        status: "success",
        latency_ms: 640,
        usage: { input_tokens: 80, output_tokens: 20, total_tokens: 100 },
        tool_calls: [
          {
            name: "get_terminal_status",
            arguments: { terminal_id: "T1988-01" },
            status: "ok",
            latency_ms: 3,
            attempts: 1,
          },
        ],
        sources: [],
      },
      {
        agent: "escalation",
        step: 2,
        status: "partial",
        latency_ms: 300,
        usage: null,
        tool_calls: [],
        sources: [],
      },
    ],
    sources: [
      { title: "Manual Get Lite", url: "https://site.getnet.com.br/manual.pdf", source_site: "getnet_br" },
    ],
    guardrails: [{ kind: "personal_data", action: "mask", where: "message", count: 1 }],
    handoff: { protocol: "HD-000123", status: "open", created: true },
    latency_ms: 2450,
    timings: { router_ms: 400, personality_ms: 600 },
    usage: { input_tokens: 300, output_tokens: 90, total_tokens: 390 },
    retrieval_findings: [{ kind: "secret", action: "removal", count: 1 }],
    ...overrides,
  };
}

// --- Checkpoint 2 review: shapes of real turns (a)–(g) ------------------------------------------

const BR = "https://site.getnet.com.br";
const usage = (input, output) => ({
  input_tokens: input,
  output_tokens: output,
  total_tokens: input + output,
});

function base(overrides) {
  return {
    request_id: "0b9f7c1e-1111-4222-8333-444455556666",
    trace_id: "fedcba9876543210fedcba9876543210",
    language: "pt",
    answer_origin: "model",
    agents: [],
    sources: [],
    guardrails: [],
    handoff: null,
    retrieval_findings: [],
    ...overrides,
  };
}

function hits(prefix, count, { cited = [] } = {}) {
  return Array.from({ length: count }, (_, i) => ({
    rank: i + 1,
    score: Number((0.8 - i * 0.05).toFixed(4)),
    title: `${prefix} ${i + 1}`,
    url: `${BR}/${prefix.toLowerCase()}-${i + 1}/`,
    source_site: "getnet_br",
    ...(i === 0 ? { section: "Solução de erros" } : {}), // omitted when absent, as the API does
    text: `Trecho ${i + 1} sobre ${prefix}.`,
    below_threshold: i === count - 1,
    source_cited: cited.includes(i + 1),
    truncated: false,
  }));
}

const search = (query, results, latency = 591) => ({
  name: "search_knowledge_base",
  arguments: { query },
  status: "ok",
  latency_ms: latency,
  attempts: 1,
  retrieval: { kind: "knowledge", results },
});

/** (a) sequential: customer_support (get_terminal_status, empty arguments) then knowledge. */
export const sequentialTurn = () =>
  base({
    answer: `Sua Get Lite está com sinal fraco.\n\nFontes:\n- Erro ADQ 1-18: ${BR}/manual-1/`,
    decision: {
      action: "execute",
      intent: "terminal_troubleshooting",
      reason: "terminal status first, then the manual",
      steps: [["customer_support"], ["knowledge"]],
      tasks: [
        { agent: "customer_support", task: "Read the terminal status.", required: true },
        { agent: "knowledge", task: "Explain error ADQ 1-18.", required: false },
      ],
      missing_information: null,
      other_merchant: "none",
      handoff_intent: "none",
    },
    agents: [
      {
        agent: "customer_support",
        step: 1,
        status: "success",
        latency_ms: 2210,
        usage: usage(1500, 80),
        tool_calls: [
          { name: "get_terminal_status", arguments: {}, status: "ok", latency_ms: 1, attempts: 1 },
        ],
        sources: [],
      },
      {
        agent: "knowledge",
        step: 2,
        status: "success",
        latency_ms: 9800,
        usage: usage(9000, 300),
        tool_calls: [
          search("erro ADQ 1-18", hits("Manual", 5, { cited: [1] })),
          search("sinal fraco maquininha", hits("Wifi", 5), 402),
        ],
        sources: [{ title: "Erro ADQ 1-18", url: `${BR}/manual-1/`, source_site: "getnet_br" }],
      },
    ],
    sources: [{ title: "Erro ADQ 1-18", url: `${BR}/manual-1/`, source_site: "getnet_br" }],
    latency_ms: 17400,
    timings: { router_ms: 412, personality_ms: 3100 },
    usage: usage(12345, 678),
  });

/** (b) parallel knowledge + customer_support (response order: customer_support first). */
export const parallelTurn = () =>
  base({
    answer: "Seu plano é D+1 no débito. A antecipação pode ser pedida no app.",
    decision: {
      action: "execute",
      intent: "receivables_and_advance",
      reason: "plan from data, advance from the knowledge base",
      steps: [["knowledge", "customer_support"]],
      tasks: [
        { agent: "knowledge", task: "Explain advance.", required: true },
        { agent: "customer_support", task: "Read the receivables plan.", required: true },
      ],
      missing_information: null,
      other_merchant: "none",
      handoff_intent: "none",
    },
    agents: [
      {
        agent: "customer_support",
        step: 1,
        status: "success",
        latency_ms: 1800,
        usage: usage(1200, 60),
        tool_calls: [
          {
            name: "get_receivables_schedule",
            arguments: { start_date: "2026-12-07", end_date: "2026-12-14" },
            status: "ok",
            latency_ms: 2,
            attempts: 1,
          },
        ],
        sources: [],
      },
      {
        agent: "knowledge",
        step: 1,
        status: "partial",
        latency_ms: 2600,
        usage: null,
        tool_calls: [
          search("antecipação de vendas", hits("Antecipacao", 1)),
          {
            name: "web_search",
            arguments: { query: "taxa selic hoje" },
            status: "unavailable",
            latency_ms: 5,
            attempts: 2,
            retrieval: { kind: "web", results: [] },
          },
        ],
        sources: [],
      },
    ],
    latency_ms: 6100,
    timings: { router_ms: 500, personality_ms: 2400 },
    usage: usage(4000, 400),
    retrieval_findings: [
      { kind: "personal_data", action: "mask", count: 2 },
      { kind: "secret", action: "removal", count: 1 },
    ],
  });

/** (c) clarify with a personal_data mask finding in the message and no agents. */
export const clarifyTurn = () =>
  base({
    answer: "Qual maquininha apresenta o problema?",
    decision: {
      action: "clarify",
      intent: "unknown",
      reason: "the message does not say which terminal",
      steps: [],
      tasks: [],
      missing_information: "which terminal has the problem",
      other_merchant: "none",
      handoff_intent: "none",
    },
    guardrails: [{ kind: "personal_data", action: "mask", where: "message", count: 1 }],
    latency_ms: 2100,
    timings: { router_ms: 900, personality_ms: 1100 },
    usage: usage(2000, 50),
  });

/** (d) decline other_merchant: fixed text, personality_ms 0, a notice finding. */
export const declineTurn = () =>
  base({
    answer: "Não posso compartilhar dados de outro estabelecimento.",
    answer_origin: "fallback",
    decision: {
      action: "decline",
      intent: "other_merchant_data",
      reason: "the message only asks for another merchant's data",
      steps: [],
      tasks: [],
      missing_information: null,
      other_merchant: "data_request",
      handoff_intent: "none",
    },
    guardrails: [{ kind: "other_merchant", action: "notice", where: "answer", count: 1 }],
    latency_ms: 900,
    timings: { router_ms: 850, personality_ms: 0 },
    usage: usage(1800, 40),
  });

function escalation(toolName, args, handoff, handoffIntent) {
  return base({
    answer: `Protocolo ${handoff.protocol}.`,
    decision: {
      action: "execute",
      intent: "handoff",
      reason: "the merchant asked for a person",
      steps: [["escalation"]],
      tasks: [{ agent: "escalation", task: "Handle the handoff.", required: true }],
      missing_information: null,
      other_merchant: "none",
      handoff_intent: handoffIntent,
    },
    agents: [
      {
        agent: "escalation",
        step: 1,
        status: "success",
        latency_ms: 1500,
        usage: usage(900, 40),
        tool_calls: [{ name: toolName, arguments: args, status: "ok", latency_ms: 3, attempts: 1 }],
        sources: [],
      },
    ],
    handoff,
    latency_ms: 4200,
    timings: { router_ms: 600, personality_ms: 1900 },
    usage: usage(3000, 120),
  });
}

/** (e) escalation create_handoff: a handoff created. */
export const handoffCreatedTurn = () =>
  escalation(
    "create_handoff",
    { summary: "Merchant asked to talk to a person about terminal T1988-01." },
    { protocol: "HD-000001", status: "open", created: true },
    "explicit_request",
  );

/** (f) escalation get_open_handoff: a handoff retrieved. */
export const handoffFoundTurn = () =>
  escalation(
    "get_open_handoff",
    {},
    { protocol: "HD-000002", status: "open", created: false },
    "status",
  );

/** (g) a 200 fallback: the planned step-2 agent has no report; personality_ms null. */
export const fallbackTurn = () =>
  base({
    answer: "Não consegui concluir a consulta agora.",
    answer_origin: "fallback",
    decision: {
      action: "execute",
      intent: "terminal_troubleshooting",
      reason: "status then manual",
      steps: [["customer_support"], ["knowledge"]],
      tasks: [
        { agent: "customer_support", task: "Read the terminal status.", required: true },
        { agent: "knowledge", task: "Explain the error.", required: true },
      ],
      missing_information: null,
      other_merchant: "none",
      handoff_intent: "none",
    },
    agents: [
      {
        agent: "customer_support",
        step: 1,
        status: "failed",
        latency_ms: 5000,
        usage: null,
        tool_calls: [
          { name: "get_terminal_status", arguments: { terminal_id: "T1988-01" }, status: "timeout", latency_ms: null },
        ],
        sources: [],
      },
    ],
    latency_ms: 45000,
    timings: { router_ms: 700, personality_ms: null },
    usage: usage(800, 0),
  });
