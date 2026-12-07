import pytest

from getnet_assistant.graph.router import fallback_decision, guess_language


@pytest.mark.parametrize(
    "message,expected",
    [
        ("Quando o dinheiro das vendas de ontem vai cair na minha conta?", "pt"),
        ("Minha maquininha não conecta, o que eu faço?", "pt"),
        ("When will the money from yesterday's sales be deposited?", "en"),
        ("My card machine won't connect to the internet, what should I do?", "en"),
        ("¿En cuántas cuotas puedo dividir una venta con el crediário?", "es"),
        ("¿Cuándo recibo el dinero de mis ventas de ayer?", "es"),
        ("", "pt"),
        ("   ", "pt"),
        ("???", "pt"),
        ("12345", "pt"),
    ],
)
def test_guess_language(message, expected):
    assert guess_language(message) == expected


def test_fallback_decision_uses_guessed_language():
    decision = fallback_decision("Can you help me with my account?")
    assert decision.action == "clarify"
    assert decision.language == "en"
    assert decision.reason == "router_output_invalid"
    assert decision.plan is None
