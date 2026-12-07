"""Pruebas offline del lector de PIN de Outlook (sin red).  python -m tests.test_outlook"""
from datetime import datetime, timedelta, timezone

from app import config
from app.core.outlook_graph import elegir_pin

AHORA = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)
RX = config.TECNOMEGA_PIN_REGEX


def _msg(addr, subject, body, hace_seg):
    t = (AHORA - timedelta(seconds=hace_seg)).isoformat().replace("+00:00", "Z")
    return {"from": {"emailAddress": {"address": addr}}, "subject": subject, "bodyPreview": body, "receivedDateTime": t}


def test_toma_el_pin_reciente_del_remitente():
    msgs = [_msg("otro@correo.com", "Promoción", "Tu código de descuento 999999", 5),
            _msg("noreply@tecnomegastore.ec", "Código de acceso", "Tu código de verificación es 482913", 60)]
    assert elegir_pin(msgs, "tecnomegastore.ec", RX, 600, AHORA) == "482913"


def test_ignora_pin_viejo():
    msgs = [_msg("noreply@tecnomegastore.ec", "Código", "Tu código es 123456", 3600)]
    assert elegir_pin(msgs, "tecnomegastore.ec", RX, 600, AHORA) is None


def test_sin_remitente_que_coincida():
    msgs = [_msg("x@y.com", "Código", "código 123456", 10)]
    assert elegir_pin(msgs, "tecnomegastore.ec", RX, 600, AHORA) is None


def test_reconoce_variantes_de_texto():
    for texto in ("PIN: 7788", "Su clave temporal es 55443", "codigo 112233"):
        assert elegir_pin([_msg("a@tecnomegastore.ec", "", texto, 1)], "tecnomegastore.ec", RX, 600, AHORA), texto


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)
