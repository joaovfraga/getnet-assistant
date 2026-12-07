# Research: Core Multi-Agent Orchestration (Phase 0)

**Feature**: `001-core-orchestration` | **Date**: 2026-12-07 | **Plan**: [plan.md](plan.md)

All facts below were checked on 2026-12-07 against PyPI, Docker Hub, GitHub, the OpenAI model
docs and the live Getnet sites. Nothing here is left as NEEDS CLARIFICATION.

---

## R1. Dependency versions (compatible set, resolved with `uv lock`)

**Decision**: pin the following, with upper bounds at the next minor version for pre-1.0 and
fast-moving packages. `uv.lock` is committed. Docker builds run `uv sync --locked`.

| Package | Version | Constraint in `pyproject.toml` | Why |
|---------|---------|--------------------------------|-----|
| Python | 3.12.x (3.12.16 at lock time) | `requires-python = ">=3.12,<3.13"` | Constitution |
| uv | 0.13.13 | `ghcr.io/astral-sh/uv:0.13.13` in Dockerfile | Package manager |
| langgraph | 1.2.25 | `>=1.2.25,<1.3` | Orchestration (1.x stable) |
| langgraph-checkpoint / -prebuilt | 4.3.2 / 1.1.3 | transitive | Pulled by langgraph |
| langchain | 1.5.2 | `>=1.5.2,<1.6` | `init_chat_model` lives here (`langchain.chat_models`) |
| langchain-core | 1.9.2 | `>=1.9.2,<2` | Messages, tools, fake model base classes |
| langchain-openai | 1.8.7 | `>=1.8.7,<1.9` | OpenAI chat + `OpenAIEmbeddings` |
| openai | 3.65.0 | transitive (`>=2.45` from langchain-openai) | SDK |
| tavily-python | 0.8.5 | `>=0.8.5,<0.9` | Web search (async client) |
| fastapi | 0.165.2 | `>=0.165.2,<0.166` | API |
| starlette | 1.10.0 | transitive | |
| uvicorn[standard] | 0.55.0 | `>=0.55.0,<0.56` | ASGI server |
| pydantic | 2.14.4 | `>=2.14.4,<3` | Contracts |
| pydantic-settings | 2.16.4 | `>=2.16.4,<3` | `config.py` |
| qdrant-client | 1.20.0 | `>=1.20.0,<1.21` | Matches server minor version |
| httpx | 0.29.0 | `>=0.29.0,<0.30` | Fetching |
| beautifulsoup4 / lxml | 4.15.0 / 6.2.1 | `<5` / `<7` | HTML cleaning (lxml parser) |
| pymupdf | 2.2 | `>=2.2,<2.3` | PDF text and table extraction (`import pymupdf`; the `fitz` alias is deprecated) |
| pyyaml | 6.0.4 | `<7` | `data/sources.yaml` |
| tzdata | 2026.6 | `>=2026.6` | `America/Sao_Paulo` inside slim images |
| pytest / pytest-asyncio | 9.2.0 / 1.5.0 | dev group | Tests |
| ruff | 0.17.6 | dev group | Lint + format |
| Qdrant server | v1.20.3 | `qdrant/qdrant:v1.20.3` | Latest stable (2026-12-01), same minor as the client |

**Rationale**: `uv lock` resolved all 85 packages in a scratch project with exactly these
versions, without conflicts. langchain 1.5.2 requires `langgraph>=1.2.12,<1.3` and
`langchain-core>=1.8`; langchain-openai 1.8.7 requires `langchain-core>=1.9`, so the set above is
the newest that is mutually consistent.

**Alternatives considered**:
- `langchain-tavily` (0.2.18): rejected. It pulls the same `langchain` but adds a wrapper we do
  not need, and we must control the result shape (`retrieved_at`, `Source`) and the "unavailable"
  path ourselves. A 20-line tool over `tavily-python`'s `AsyncTavilyClient` is simpler.
- `langchain-qdrant`: rejected. Ingestion needs deterministic ids, per-source deletion and hash
  lookups. `qdrant-client` gives that directly.

**Probe evidence** (scratch project, langgraph 1.2.25): a graph with `context_schema`, a
conditional edge returning `["a", "b"]`, both nodes edging into `advance`, and `advance` looping
back through the same router function produced `advance` calls `[0, 1]` for a 2-step plan. That
means `advance` runs **once per step** even when the step fans out to 2 parallel nodes, and the
`operator.add` reducer merges parallel `findings`. `Runtime[Context]` injection worked.

---

## R2. Default chat model

**Decision**: default every agent to `openai:gpt-6-luna` with `reasoning_effort="none"`.
The four variables `ROUTER_MODEL`, `KNOWLEDGE_MODEL`, `SUPPORT_MODEL` and `PERSONALITY_MODEL` take
`init_chat_model` strings (`<provider>:<model>`). `MODEL_REASONING_EFFORT` (default `none`) is
passed only when the provider is `openai`.

**Facts** (OpenAI model docs, `developers.openai.com/api/docs/models`, 2026-12-07):
- Current text models: `gpt-6.2-astra`, `gpt-6.2-sol` (flagships), `gpt-6.1-terra` (fast, $1/$5
  per MTok) and `gpt-6-luna` ("our most efficient model for focused, high-volume tasks", $0.10/$0.50
  per MTok). There are no `mini`/`nano` text models in the current list.
- `gpt-6-luna`: Structured Outputs supported; function calling supported in the Responses API.
  **In Chat Completions, function calling works only with `reasoning_effort = none`.** Default
  effort is `medium`, so it must be set explicitly. Chat Completions and Responses are both
  supported. Context window 1.05M tokens. Single snapshot `gpt-6-luna`.
- No latency figures are published. Luna is the smallest and cheapest model, and effort `none`
  removes reasoning tokens, which gives the lowest latency available.

**Rationale**: the planning input asks for the lowest-latency small model that supports
structured outputs and tool calling. `gpt-6-luna` at effort `none` meets both on the default
Chat Completions path of `ChatOpenAI`. `ChatOpenAI` 1.8.7 exposes `reasoning_effort`, and
`with_structured_output` accepts `method="json_schema"` and `strict=True`. Spec 004 decides any
upgrade (for example, router on `gpt-6.1-terra`).

**Alternatives considered**: `gpt-6.1-terra` (10× the price; tuned for visual reasoning and
computer use). Enabling the Responses API so Luna can use tools with reasoning on was rejected
for the core because it adds latency and a second code path.

**Embeddings**: `text-embedding-3-small` is current (not deprecated) and outputs 1,536
dimensions. It is configurable via `EMBEDDING_MODEL`. The Qdrant collection uses size 1536 and
cosine distance.

---

## R3. Getnet sources: structure, selectors and reachability

### R3.1 Sitemap

- `https://site.getnet.com.br/wp-sitemap.xml` **redirects (301) to the Yoast index**
  `https://site.getnet.com.br/sitemap_index.xml`, which lists `post-sitemap.xml` (126 URLs),
  `page-sitemap.xml` (200 URLs) and `onboarding-sitemap.xml`. Each `<url>` has `<lastmod>`.
- **Decision**: the loader follows the index and reads `page-sitemap.xml` only (posts are blog
  articles, not product content). It keeps a URL when its path matches the include list in
  `data/sources.yaml`, and drops it when it matches the exclude list. `<lastmod>` fills the chunk
  `lastmod`.
- Include list (products and services): `todas-as-maquininhas`, `crediario`, `pix`,
  `link-de-pagamento`, `pagamentos-pelo-whatsapp`, `conta-digital`, `emprestimos`, `get-tap`,
  `ecommerce`, `loja-digital`, `pagamentos-recorrentes`, `split`, `aluguel`, `antifraude`,
  `produtos-fisicos`, `produtos-digitais`, `taxas`, `bandeiras`, `cartoes-aceitos`,
  `conversor-de-moedas`, `ouvidoria`, `central-de-ajuda`, and every `get-ajuda-*` path.
- Exclude list: `*/sucesso/`, `*-old/*`, `*-hml*`, `home-copy*`, `santander-*`, `fve-*`, `lp-*`,
  `ofertas*`, `vivoempresas*`, `downloads/*`, `patrocinios`, `imprensa`, `carreira`.
- **Finding**: the sitemap contains 105 `get-ajuda-*` pages ("Get Ajuda", the newer help
  articles). They include **one page per terminal error code**, for example
  `get-ajuda-erros-maquininha/erro-adq-1-18/` and `.../erro-adq-4-91/`, plus
  `get-ajuda-configuracoes/como-configurar-o-wi-fi-na-sua-maquininha-getnet/`. Scenarios 5 and 8
  depend on them, so they are in scope (see plan, Complexity Tracking).
- `robots.txt` on `site.getnet.com.br` returns 404 (no rules). `www.getnet.net/robots.txt`
  disallows only `/en/error*` and country `gracias`/`landings` paths, none of which we fetch.

### R3.2 Help-center category pages (`/duvidas/<category>/`)

Inspected: `pix`, `antecipacao-de-vendas`, `operacional`, `link-de-pagamento`, then all 33
categories linked from `/duvidas/`.

- Category links: `a[href^="https://site.getnet.com.br/duvidas/"]` on `/duvidas/` (drop the query
  string; drop `/duvidas/` itself). `/duvidas/pos-digital/` is linked but returns **404**, so it
  is not listed.
- Category name: `.c-more-answers h2` (for example "Pix"). The `<title>` is "Arquivos Pix - Getnet".
- **One FAQ item** = `div.o-modal__content--faq[data-modal]`:
  - question: `.o-modal__title`
  - answer: `.o-modal__text-content` (keep line breaks; lists are plain text)
  - id: the `data-modal` attribute. The question list links (`a.c-more-answers__question`) carry
    the same id, and `?modal_open=<id>` opens that modal. So the chunk `url` is
    `https://site.getnet.com.br/duvidas/<category>/?modal_open=<id>`, a stable deep link per
    question.
- Counts: 294 FAQ items over 32 live categories; none had an empty question or answer.
- Noise to drop: `div.modal-cliente-app`, `div.modal-cliente-direcionamento`, `div.modal-fuga`,
  `.o-modal__content--ofertas`, `form`, `.wpcf7`, header, nav, footer, `script`, `style`, `svg`.

### R3.3 Product pages and Get Ajuda pages

- No `<main>` element on `site.getnet.com.br`. Body-level `section` blocks carry classes such as
  `banner-section`, `s-products-cards`, `s-calculator`, `s-platforms`, `s-testimonials`,
  `gnt-faq`. Get Ajuda pages use Beaver Builder (`.fl-module`, `.fl-col`).
- **Cleaning selectors (remove)**: `header`, `nav`, `footer`, `.gnt-header-wrapper`,
  `.s-footer__sitemap`, `.c-footer__sitemap--nav`, `.s-footer-infos`, `.s-footer-bottom`,
  `form`, `.wpcf7`, `.modal-cliente-app`, `.modal-cliente-direcionamento`, `.modal-fuga`,
  `.o-modal__content--ofertas`, `.s-testimonials` (customer quotes are not product facts),
  `.s-calculator` (interactive widget), `script`, `style`, `noscript`, `svg`, `iframe`.
- **Sections**: split the cleaned body on `h1`/`h2`/`h3`. Each heading starts a section, and its
  text becomes the chunk `section`. Drop sections whose heading is one of the repeated site
  blocks ("Já é cliente?", "Como podemos te ajudar?", "Getnet - A solução ideal para o seu
  negócio", "Veja os nossos vídeos").
- Embedded FAQ blocks on product pages (`.gnt-faq`, and on `/crediario/` the "perguntas
  frequentes" section) use the same `o-modal__content--faq` pattern. Chunk them as `faq`.
- Verified content that the scenarios need:
  - `/todas-as-maquininhas/`: Get Clássica and Get Smart revenue bands and the monthly usage
    values for each machine (scenario 1). Prices shown here are Getnet's published values and
    may be quoted only with their source.
  - `/crediario/`: "parcelamento em até 48x" with the footnote "O prazo máximo e a taxa de juros
    do parcelamento variam de acordo com o emissor do cartão", and an FAQ item saying each card
    issuer sets the installment limit (scenario 9: the answer must carry both facts).
  - `/duvidas/link-de-pagamento/`: "O vendedor pode enviar o Link de Pagamento para seus clientes
    por redes sociais, WhatsApp, email e SMS" (scenario 10). `/pagamentos-pelo-whatsapp/` is a
    Link de Pagamento landing page.
  - `/duvidas/pix/`: contracting Pix requires a Pix key "atrelada à conta de recebimento
    desejada" registered in the merchant's "domicílio bancário" (scenario 4).
  - `/duvidas/antecipacao-de-vendas/`: 16 items on how advance works (scenario 6).
  - Official channels appear in collected content: "4002-4000 | 4003-4000 (Capitais e regiões
    metropolitanas) e 0800-648-8000 (demais localidades)", WhatsApp, Portal Minha Conta, App
    Getnet. The personality agent may cite channels **only** from retrieved chunks.

### R3.4 Getnet global (`https://www.getnet.net/en`)

- `/en` redirects to `/en/`. It has a real `<main class="santandercloud-main">`; extract from
  `main` and split on `h1`–`h3`.
- Main pages (from header nav): `/en/`, `/en/our-solutions/in-person-payments`,
  `/en/our-solutions/online-payments`, `/en/our-solutions/omnichannel`,
  `/en/our-solutions/value-added-solutions`, `/en/our-solutions/agentic-commerce`,
  `/en/your-business/large-enterprises`, `/en/partners`, `/en/developers`, `/en/contact`.
  Blog, client stories and news are excluded. Metadata: `source_site=getnet_global`,
  `market=global`, `lang=en`.

### R3.5 Manuals (PDF)

| Manual | URL | Status |
|--------|-----|--------|
| Get Smart | `.../2025/09/Manul-GetSmart.pdf` | 200, `application/pdf`, 15 pages |
| Get Lite | `.../2026/07/getnet_19_06-26_Manul_GetLite_V4-1.pdf` | 200, 15 pages |
| Get Mini | `.../2024/01/Manul_GetMini.pdf` | **404**. Replaced by `.../2026/06/getnet_12_06-26_Manul_GetMini_V2.pdf` (200, 15 pages), linked from `/boas-vindas/manual-maquinas/` |
| Crediário folder | `.../2024/09/Folder_Credirio.pdf` | 200, 13 pages |
| Get Clássica (added) | `.../2026/06/getnet_12_06-26_Manul_GetClassica_V2.pdf` | 200, 16 pages. Needed for scenario 1 ("Get Clássica vs Get Smart") |

(All under `https://site.getnet.com.br/wp-content/uploads/`.) The official manual list is
`https://site.getnet.com.br/boas-vindas/manual-maquinas/`.

- Text extraction with `pymupdf` works on all five (12k–13k characters each; no OCR needed). The
  PDFs have no outline (`get_toc()` is empty), so sections come from numbered headings
  ("6. Como configurar o wi-fi na minha Get?", "10. Solução de erros").
- **Error table** (Get Lite, Get Mini, Get Clássica; page 12 in Get Lite): `page.find_tables()`
  returns one table with columns `CÓDIGO DO ERRO | DESCRIÇÃO DO ERRO | QUANDO OCORRE | SOLUÇÃO DO
  ERRO`. **Merged cells come back empty**: for example, ADQ 4-91 through ADQ 1-02 share the
  "No momento da transação" and "Função 38 → Inicialização → venda teste" cells of the ADQ 4-83
  row. **Decision**: forward-fill empty `QUANDO OCORRE` and `SOLUÇÃO` cells from the row above,
  and emit **one chunk per error-code row**, with `error_codes` set. Plain text extraction loses
  that grouping, which is why the table path is required.
- Wi-Fi alternative: section 6 of the Get Lite manual ("Sua maquininha já vem com um chip 3G …
  é possível configurá-la para usar o Wi-Fi do seu estabelecimento", steps "Habilitar Wi-Fi").

### R3.6 Default device passwords (FR-012)

Observed patterns (digits not reproduced here, on purpose):
- Get Lite, Get Mini, Get Clássica: a "senhas" block listing `Senha do Operador <5 digits>`,
  `Senha do Lojista <4 digits>`, `Senha do Técnico <6 digits> ou <6 digits> ou <6 digits>` and
  `Senha do Chip <4 digits>`, plus the sentence "Senha do Lojista padrão (<4 digits>). Contudo,
  ela pode ser alterada…". Line breaks fall between the label and the digits.
- Get Smart: "senha do lojista (o código padrão de fábrica é <4 digits>)".
- Steps in the error table say "Insira a Senha do Operador" **without** digits. That text is
  useful and must stay.

**Decision**: `rag/cleaners.py` runs `remove_default_passwords(text)` on every PDF page before
chunking:
1. Replace `(?i)senha\s+d[oa]\s+(operador|lojista|t[ée]cnico|chip)\b[\s:–-]*(padr[ãa]o\s*)?\(?\d{4,8}\)?(\s*(ou|/|,)\s*\(?\d{4,8}\)?)*`
   with `Senha do <role>: [removida]`.
2. Replace `(?i)(c[óo]digo|senha)\s+padr[ãa]o(\s+de\s+f[áa]brica)?\s*(é|:)?\s*\(?\d{4,8}\)?` with
   `senha padrão [removida]`.
3. Safety net: drop any remaining sentence where `senha` is followed by a 4–8 digit number
   within 60 characters, whitespace and newlines included.

Unit tests use **synthetic** numbers (for example `Senha do Técnico 111111 ou 222222`). The real
values are never written to the repository, the cache excepted (git-ignored), per Principle IV.

---

## R4. Decline scenario choice (scenario 8)

**Finding**: the collected help center (294 FAQ items) has **no** article on card-issuer
declines (insufficient funds, blocked card and so on). The only documented decline guidance is
the terminal error table and its Get Ajuda pages.

**Decision**: `cliente1988`'s recently declined sale uses code **`ADQ 4-91`**, reason **"Erro na
aprovação da venda"** and origin **`terminal`**, on the merchant's Get Lite, about 3 hours before
"now".

**Evidence**: `https://site.getnet.com.br/get-ajuda-erros-maquininha/erro-adq-4-91/` (title "Erro
ADQ 4-91: erro na aprovação da venda"). "Quando ocorre: No momento da transação. Solução: 1.
Clique na tecla de Função 2. Insira o número 38 … Selecione a opção: Inicialização … faça uma
venda teste." The Get Lite manual error table gives the same fix through the merged row with
ADQ 4-83.

**Rationale**: the fix is documented in two places (the page and the manual), needs no password,
and is specific to the code. Step 2 can then search "ADQ 4-91" and retrieve it.

**Alternatives considered**: an issuer decline such as "51 – saldo insuficiente" has no Getnet
guidance in the knowledge base. It would only test the "not found" path. A second merchant
(`cliente3003`) carries one issuer decline to exercise that path.

**Scenario 5 confirmation**: `ADQ 1-18`, "Erro de comunicação", "Maquininha com sinal fraco e não
conclui a transação", fix: "Função 25 → Senha do Operador → Função 46 → venda teste". It is in the
Get Lite manual table and on `get-ajuda-erros-maquininha/erro-adq-1-18/`. The Wi-Fi alternative
is in section 6 of the manual and on the Get Ajuda Wi-Fi page.

---

## R5. Ingestion: change detection and idempotency

- **Source hash**: `content_hash` of a **source** = SHA-256 of the cleaned, chunked text
  (concatenated chunk texts plus metadata version), **not** of the raw download. Raw Getnet HTML
  embeds GTM ids, nonces and form tokens that change between requests, which would defeat
  "skip unchanged".
- **Chunk hash**: SHA-256 of the chunk text. Point id: `uuid5(NAMESPACE_URL,
  f"{source_url}#{chunk_index}")`.
- **Where hashes live**: in each point's payload (`source_url`, `source_hash`, `content_hash`).
  Before indexing a source, scroll 1 point filtered by `source_url` and read its `source_hash`.
  If it is equal, skip: no embeddings, no writes. Otherwise embed the new chunks and upsert them
  (deterministic ids overwrite the same positions); only after the upsert succeeds, delete the
  points with that `source_url` whose `source_hash` differs from the new one (obsolete chunks). If
  embedding or upsert fails, the previous chunks stay untouched. Payload indexes: `source_url` (keyword) and
  `source_site` (keyword). No second collection is needed.
- **Failure**: a fetch or parse failure is logged and counted as `failed`. That source's
  existing points are untouched.
- **Cache**: raw bytes go in `data/cache/<sha1(url)>.<ext>` with a `.meta.json` (status,
  fetched_at, final URL). A cached file younger than `INGEST_CACHE_TTL_HOURS` (default 24) is
  reused without a request, so restarts are fast and polite.
- **Politeness**: User-Agent `getnet-assistant-ingest/0.1 (+challenge project)`, one request at a
  time, `INGEST_DELAY_SECONDS` (default 1.0) between network requests, 30 s timeout, 2 retries on
  5xx and timeouts.
- **Volume estimate**: about 125 HTML pages from the sitemap + 32 categories + 5 PDFs + 10
  getnet.net pages, about 170 sources and about 2k chunks. The first run takes about 3–4 minutes,
  mostly fetch delay, which fits SC-005 (10 min).

**Chunking**: FAQ items are one chunk each (question + answer; split with overlap only if over
the limit). Pages and manuals are split by section, with `CHUNK_MAX_CHARS=1200` and
`CHUNK_OVERLAP_CHARS=150` (character-based: simple, deterministic, enough for the embedding
model). Error-table rows are one chunk each. `products` comes from a fixed vocabulary match (Get
Lite, Get Mini, Get Clássica, Get Smart, Get Tap, Pix, Link de Pagamento, Crediário, Antecipação,
Get Conta, Loja Digital). `error_codes` comes from the regex `\b(ADQ|IDL)\s?\d-\d{2}\b|\bS-\d{4}\b`.

---

## R6. Runtime limits, retries and deadlines

- **Decision**: one helper, `graph/limits.py: call_with_limits(fn, *, deadline, timeout,
  retries)`. It wraps every LLM call and every tool call: `asyncio.wait_for(fn(),
  min(timeout, deadline - now - margin))`, retrying only transient errors (timeouts, connection
  errors, HTTP 429/5xx, `openai.APITimeoutError`/`RateLimitError`/`InternalServerError`) with
  short jittered backoff. No retry starts if the remaining time is below the per-call timeout
  floor. SDK-level retries are disabled (`max_retries=0` on `ChatOpenAI`) so retries are counted
  once, in our code.
- **Tool-call budget**: the specialist loop counts executed tool calls. At
  `MAX_TOOL_CALLS_PER_AGENT` it stops calling the model with tools and returns the evidence so
  far, with status `partial`.
- **Deadline**: `deadline = start + REQUEST_TIMEOUT_SECONDS` (45 s) travels in the runtime context.
  Specialists get `deadline - PERSONALITY_RESERVE_SECONDS` (8 s), so the writer always has time.
  If the personality call fails or there is too little time left, the deterministic fallback
  runs.
- **Outer guard**: the API runs the graph with `astream(stream_mode="values")` inside
  `asyncio.timeout(REQUEST_TIMEOUT_SECONDS + 2)` and keeps the last state snapshot. If the guard
  fires, the response is built with the deterministic fallback from the snapshot's findings. If
  even that is impossible, it returns the 504 JSON error with `request_id`.
- **Parallel failure isolation**: each specialist node catches its own exceptions and returns an
  `AgentResult(status="failed")`. A node never raises, so the LangGraph superstep never aborts and
  sibling results are kept. (In LangGraph, a node raising inside a superstep fails the whole
  superstep.)

---

## R7. Dependency injection and test doubles

- **Decision**: `graph/context.py` defines `RunContext` (a dataclass passed as LangGraph
  `context=`): `settings`, `models: Mapping[str, BaseChatModel]` (router, knowledge,
  customer_support, personality), `retriever: Retriever`, `web_search: WebSearch`,
  `repository: MerchantRepository`, `clock: Callable[[], datetime]`, `deadline`, `user_id`. Tool
  factories close over `user_id` and `repository`, so the model never sees `user_id` as a
  parameter.
- **Fake chat model**: `GenericFakeChatModel` from langchain-core does not support `bind_tools` or
  `with_structured_output`. Tests use a small `ScriptedChatModel(BaseChatModel)` in `tests/fakes/`.
  It holds a queue of scripted outputs per node (`AIMessage` with `tool_calls`, a pydantic object
  for structured output, or an exception to raise), records every input it receives (so tests can
  assert that step 2's prompt contains step 1's findings) and reports fixed `usage_metadata`.
- **Other fakes**: `FakeRetriever` (in-memory chunks keyed by query keywords, configurable
  scores), `FakeWebSearch` (scripted results or `unavailable`), the real `JsonMerchantRepository`
  with a frozen clock (`2026-12-07T10:00:00-03:00`, a Monday).
- **Rationale**: one injection point, no monkeypatching, and the production code path is the one
  under test.

---

## R8. Web search (Tavily)

- **Decision**: `tools/knowledge.py: web_search(query)` uses `AsyncTavilyClient.search(query,
  max_results=5, search_depth="basic")`. It returns `{results: [{title, url, content}],
  retrieved_at}`, with `retrieved_at` from our clock (America/Sao_Paulo, ISO 8601). If
  `TAVILY_API_KEY` is missing, the tool returns `{"error": "web_search_unavailable"}` without a
  network call. The knowledge agent reports `failed`, and the personality agent states that live
  data could not be retrieved (FR-013).
- Web sources get `source_site="web"`.

---

## R9. Docker and health

- **Qdrant healthcheck**: the image is built `FROM debian:13-slim` and ships **no curl or wget**
  (checked in the v1.20.3 Dockerfile). Use bash:
  `bash -c 'exec 3<>/dev/tcp/127.0.0.1/6333 && printf "GET /readyz HTTP/1.0\r\n\r\n" >&3 && grep -q "200" <&3'`.
  Pin `qdrant/qdrant:v1.20.3` (digest `sha256:688a2aad51c5…` at research time).
- **App image**: multi-stage. Builder `python:3.12-slim` with `COPY --from=ghcr.io/astral-sh/uv:0.13.13`,
  `uv sync --locked --no-dev`. Runtime `python:3.12-slim` with `.venv` + `src`, non-root user
  `app` (uid 10001). Healthcheck via
  `python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/healthz')"`
  (no curl needed). One image, two commands: `python -m getnet_assistant.rag.ingest` (ingest) and
  `uvicorn getnet_assistant.api.app:app --host 0.0.0.0 --port 8000` (api).
- **Compose**: `ingest.depends_on.qdrant.condition: service_healthy`;
  `api.depends_on.ingest.condition: service_completed_successfully`. Volumes: `qdrant_data`
  (Qdrant storage) and `ingest_cache` mounted at `/app/data/cache`.

---

## R10. Smaller decisions

| Topic | Decision | Rationale |
|-------|----------|-----------|
| Time zone | `ZoneInfo("America/Sao_Paulo")` constant; `tzdata` dependency | The spec fixes São Paulo time; slim images lack zoneinfo |
| Business days | Weekends only; Brazilian holidays ignored in the simulator | Simulated data; documented in README |
| Router language fallback | When the router fails twice, `guess_language()` (stopword counts pt/en/es, default `pt`) picks the clarification language | SC-009 still holds in the failure path |
| `trace_id` | 32-hex random id per request (W3C trace-id format); spec 004 links it to Phoenix | Principle VI requires it now |
| PII before LLM | Simulated data stores card numbers only as `last4`; tool output masks CNPJ (`12.***.***/0001-**`) | Principle IV, cheaply; full masking guardrail in 002 |
| Retrieved text | Wrapped in `<retrieved_content>` blocks and declared as data in every prompt | Principle IV; the full guardrail arrives in 002 |
| KB score threshold | `KB_MIN_SCORE=0.40` (cosine), `KB_TOP_K=5`; tuned by spec 004 | Starting point for text-embedding-3-small |
| Sources in response | Collected from tool outputs (KB hits and web results), not from model text | Sources cannot be invented by the model |
