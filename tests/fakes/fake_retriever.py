"""In-memory knowledge base mirroring the real Getnet content found in research (§R3, §R4).

Passwords are never present here. Matching is by keyword (case-insensitive substring of the query).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from getnet_assistant.rag.retriever import KbHit

BR = "https://site.getnet.com.br"
UPLOADS = f"{BR}/wp-content/uploads"
MANUAL_GET_LITE = f"{UPLOADS}/2026/07/getnet_19_06-26_Manul_GetLite_V4-1.pdf"
MANUAL_GET_SMART = f"{UPLOADS}/2025/09/Manul-GetSmart.pdf"
MANUAL_GET_CLASSICA = f"{UPLOADS}/2026/06/getnet_12_06-26_Manul_GetClassica_V2.pdf"
PAGE_ADQ_1_18 = f"{BR}/get-ajuda-erros-maquininha/erro-adq-1-18/"
PAGE_ADQ_4_91 = f"{BR}/get-ajuda-erros-maquininha/erro-adq-4-91/"
PAGE_WIFI = f"{BR}/get-ajuda-configuracoes/como-configurar-o-wi-fi-na-sua-maquininha-getnet/"
PAGE_MACHINES = f"{BR}/todas-as-maquininhas/"
PAGE_CREDIARIO = f"{BR}/crediario/"
FAQ_PIX = f"{BR}/duvidas/pix/?modal_open=pix-conta-recebimento"
FAQ_LINK = f"{BR}/duvidas/link-de-pagamento/?modal_open=link-whatsapp"
FAQ_ADVANCE = f"{BR}/duvidas/antecipacao-de-vendas/?modal_open=como-funciona-antecipacao"
FAQ_CHANNELS = f"{BR}/duvidas/operacional/?modal_open=canais-de-atendimento"


@dataclass
class FakeChunk:
    hit: KbHit
    keywords: list[str]


def _chunk(keywords, score, **hit) -> FakeChunk:
    hit.setdefault("source_site", "getnet_br")
    return FakeChunk(hit=KbHit(score=score, **hit), keywords=[k.lower() for k in keywords])


def default_chunks() -> list[FakeChunk]:
    return [
        _chunk(
            ["adq 1-18", "1-18"],
            0.82,
            title="Manual Get Lite",
            url=MANUAL_GET_LITE,
            section="10. Solução de erros",
            doc_type="manual",
            text=(
                "Código do erro: ADQ 1-18. Descrição do erro: Erro de comunicação. Quando ocorre: "
                "Maquininha com sinal fraco e não conclui a transação. Solução do erro: Função 25 "
                "→ Senha do Operador → Função 46 → faça uma venda teste."
            ),
        ),
        _chunk(
            ["adq 1-18", "1-18"],
            0.78,
            title="Erro ADQ 1-18: erro de comunicação",
            url=PAGE_ADQ_1_18,
            section="Erro ADQ 1-18",
            doc_type="page",
            text=(
                "Erro ADQ 1-18: erro de comunicação. Quando ocorre: maquininha com sinal fraco. "
                "Solução: 1. Clique na tecla Função 2. Insira 25 e a Senha do Operador 3. Clique "
                "em Função e insira 46 4. Faça uma venda teste."
            ),
        ),
        _chunk(
            ["wi-fi", "wifi", "sinal fraco", "adq 1-18", "conexão", "conectar"],
            0.66,
            title="Manual Get Lite",
            url=MANUAL_GET_LITE,
            section="6. Como configurar o wi-fi na minha Get?",
            doc_type="manual",
            text=(
                "Sua maquininha já vem com um chip 3G, mas é possível configurá-la para usar o "
                "Wi-Fi do seu estabelecimento: Menu → Configurações → Habilitar Wi-Fi → escolha a "
                "rede e digite a senha da rede."
            ),
        ),
        _chunk(
            ["adq 4-91", "4-91", "aprovação da venda"],
            0.84,
            title="Erro ADQ 4-91: erro na aprovação da venda",
            url=PAGE_ADQ_4_91,
            section="Erro ADQ 4-91",
            doc_type="page",
            text=(
                "Erro ADQ 4-91: erro na aprovação da venda. Quando ocorre: No momento da "
                "transação. Solução: 1. Clique na tecla de Função 2. Insira o número 38 "
                "3. Selecione a opção: Inicialização 4. Após a inicialização, faça uma venda teste."
            ),
        ),
        _chunk(
            ["solução de problemas", "não conecta", "offline", "sem conexão", "não liga"],
            0.61,
            title="Como configurar o Wi-Fi na sua maquininha Getnet",
            url=PAGE_WIFI,
            section="Guia de solução de problemas de conexão",
            doc_type="page",
            text=(
                "Se a maquininha estiver sem conexão: confira se o roteador está ligado, "
                "aproxime a maquininha do roteador, reinicie a maquininha e reconfigure a rede "
                "Wi-Fi em Menu → Configurações → Wi-Fi."
            ),
        ),
        _chunk(
            ["crediário", "crediario", "parcelas", "parcelamento", "48x"],
            0.80,
            title="Crediário Getnet",
            url=PAGE_CREDIARIO,
            section="Crediário",
            doc_type="page",
            text=(
                "Ofereça parcelamento em até 48x para seus clientes. O prazo máximo e a taxa de "
                "juros do parcelamento variam de acordo com o emissor do cartão."
            ),
        ),
        _chunk(
            ["crediário", "crediario", "parcelas", "emissor"],
            0.72,
            title="Crediário Getnet",
            url=f"{PAGE_CREDIARIO}?modal_open=limite-parcelas",
            section="Perguntas frequentes",
            doc_type="faq",
            text=(
                "Qual o limite de parcelas? Cada emissor do cartão define o limite de parcelas "
                "disponível para o portador."
            ),
        ),
        _chunk(
            ["pix", "conta bancária", "domicílio", "chave pix"],
            0.79,
            title="Preciso de uma conta para receber via Pix?",
            url=FAQ_PIX,
            section="Pix",
            doc_type="faq",
            text=(
                "Para contratar o Pix é necessário ter uma chave Pix atrelada à conta de "
                "recebimento desejada, cadastrada no seu domicílio bancário."
            ),
        ),
        _chunk(
            ["link de pagamento", "whatsapp"],
            0.81,
            title="Posso enviar o Link de Pagamento pelo WhatsApp?",
            url=FAQ_LINK,
            section="Link de Pagamento",
            doc_type="faq",
            text=(
                "O vendedor pode enviar o Link de Pagamento para seus clientes por redes sociais, "
                "WhatsApp, email e SMS."
            ),
        ),
        _chunk(
            ["antecipação", "antecipacao", "antecipar"],
            0.77,
            title="Como funciona a antecipação de vendas?",
            url=FAQ_ADVANCE,
            section="Antecipação de vendas",
            doc_type="faq",
            text=(
                "A antecipação permite receber antes do prazo os valores das vendas parceladas ou "
                "a crédito. Você pode solicitar pelo App Getnet ou pelo Portal Minha Conta."
            ),
        ),
        _chunk(
            ["get clássica", "get classica", "clássica", "maquininhas"],
            0.74,
            title="Todas as maquininhas",
            url=PAGE_MACHINES,
            section="Get Clássica",
            doc_type="page",
            text=(
                "Get Clássica: maquininha com chip e Wi-Fi, impressora de comprovante e bateria "
                "de longa duração, indicada para faturamento acima de R$ 10 mil por mês."
            ),
        ),
        _chunk(
            ["get smart", "smart", "maquininhas"],
            0.75,
            title="Todas as maquininhas",
            url=PAGE_MACHINES,
            section="Get Smart",
            doc_type="page",
            text=(
                "Get Smart: maquininha Android com tela touch, chip 4G e Wi-Fi, impressora e "
                "aplicativos de gestão, indicada para faturamento acima de R$ 30 mil por mês."
            ),
        ),
        _chunk(
            ["get smart", "smart"],
            0.63,
            title="Manual Get Smart",
            url=MANUAL_GET_SMART,
            section="1. Conheça sua Get Smart",
            doc_type="manual",
            text="A Get Smart possui sistema Android, tela sensível ao toque e câmera.",
        ),
        _chunk(
            ["canais", "atendimento", "contato", "central"],
            0.70,
            title="Canais de atendimento",
            url=FAQ_CHANNELS,
            section="Operacional",
            doc_type="faq",
            text=(
                "Central de Relacionamento: 4002-4000 | 4003-4000 (Capitais e regiões "
                "metropolitanas) e 0800-648-8000 (demais localidades)."
            ),
        ),
    ]


@dataclass
class FakeRetriever:
    chunks: list[FakeChunk] = field(default_factory=default_chunks)
    unavailable: bool = False
    queries: list[dict] = field(default_factory=list)
    score_override: float | None = None

    @property
    def query_texts(self) -> list[str]:
        """Every query text received (outbound-query spy, spec 002 research R10)."""
        return [q["query"] for q in self.queries]

    def add(self, keywords: list[str], score: float, **hit) -> None:
        self.chunks.insert(0, _chunk(keywords, score, **hit))

    async def search(
        self, query: str, *, source_site: str | None = None, top_k: int | None = None
    ) -> list[KbHit]:
        self.queries.append({"query": query, "source_site": source_site})
        if self.unavailable:
            raise ConnectionError("qdrant unreachable (fake)")
        q = query.lower()
        hits = []
        for chunk in self.chunks:
            if source_site and chunk.hit.source_site != source_site:
                continue
            if any(k in q for k in chunk.keywords):
                hit = chunk.hit
                if self.score_override is not None:
                    hit = hit.model_copy(update={"score": self.score_override})
                hits.append(hit)
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: top_k or 5]
