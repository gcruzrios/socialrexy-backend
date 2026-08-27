from app.services.content_safety import run_safety_checks


def test_claims_filter_flags_regulated_language():
    result = run_safety_checks(
        caption="Este tratamiento es garantizado y es el mejor de Costa Rica.",
        hook=None,
        prohibited_vocabulary=[],
        recent_captions=[],
    )
    assert result.has_flags
    assert any(flag.startswith("claims_filter:") for flag in result.flags)


def test_prohibited_vocabulary_from_brand_profile():
    result = run_safety_checks(
        caption="Compra ya nuestro producto exclusivo.",
        hook=None,
        prohibited_vocabulary=["exclusivo"],
        recent_captions=[],
    )
    assert "prohibited_vocabulary:exclusivo" in result.flags


def test_near_duplicate_detection():
    caption = "Descubre nuestro paquete de fin de semana en el hotel boutique de Guanacaste."
    result = run_safety_checks(
        caption=caption,
        hook=None,
        prohibited_vocabulary=[],
        recent_captions=[caption],
    )
    assert "near_duplicate" in result.flags


def test_clean_caption_has_no_flags():
    result = run_safety_checks(
        caption="Vive una experiencia única frente al mar este fin de semana.",
        hook="Escápate a Guanacaste",
        prohibited_vocabulary=["descuento agresivo"],
        recent_captions=["Otra publicación completamente distinta sobre otro tema."],
    )
    assert not result.has_flags
