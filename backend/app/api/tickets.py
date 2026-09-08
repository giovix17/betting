from fastapi import APIRouter, Depends
from app.betting.ticket_builder import build_smart_ticket

router = APIRouter()

@router.post("/build")
def build_ticket(mode: str = "VALUE"):
    # Fetch current top opportunities from DB
    opportunities = []  # would query predictions table
    ticket = build_smart_ticket(opportunities, mode)
    return ticket