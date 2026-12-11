from fastapi import APIRouter, HTTPException, Query

router = APIRouter()


@router.post("/build")
def build_ticket(mode: str = Query(default="VALUE")):
    normalized_mode = mode.upper()
    if normalized_mode not in {"CONSERVATIVE", "VALUE", "AGGRESSIVE"}:
        raise HTTPException(status_code=422, detail="Unsupported ticket mode")
    raise HTTPException(status_code=503, detail="Ticket construction is disabled: there are no verified, calibrated candidate selections. The system will not fabricate a ticket.")
