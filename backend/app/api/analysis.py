from fastapi import APIRouter

router = APIRouter()


@router.get("/value-scanner")
def value_scanner():
    """Fail closed: no opportunity is emitted without verified inputs and a fitted model."""
    return {
        "items": [],
        "status": "DATA_PIPELINE_NOT_READY",
        "message": "Value scanning is disabled until real bookmaker odds, verified team data, market mapping and calibrated model probabilities are available.",
    }
