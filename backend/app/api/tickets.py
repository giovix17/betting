from fastapi import APIRouter, Query

router = APIRouter()


@router.post("/build")
def build_ticket(mode: str = Query(default="VALUE")):
    normalized_mode = mode.upper()
    if normalized_mode not in {"CONSERVATIVE", "VALUE", "AGGRESSIVE"}:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Unsupported ticket mode")

    # The consumer-facing ticket calculator is intentionally manual. Returning a
    # structured capability state avoids disguising a deliberate safety gate as
    # an HTTP server outage, while never fabricating unvalidated selections.
    return {
        "status": "disabled",
        "mode": normalized_mode,
        "selections": [],
        "ticket_created": False,
        "reason_code": "NO_VERIFIED_CALIBRATED_CANDIDATES",
        "message": (
            "La generazione automatica è sospesa: non sono disponibili selezioni "
            "verificate con probabilità calibrate. Usa il Calcolatore per inserire "
            "manualmente quote osservate; non vengono suggerite giocate."
        ),
    }
