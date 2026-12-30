from api.v2.schemas import Session
from api.v2.session import current_session
from fastapi import APIRouter, Depends

router = APIRouter(tags=["Session"])


@router.get("/session", response_model=Session, summary="The signed-in user's roles, functions and ids")
async def get_session(session: Session = Depends(current_session)) -> Session:
    return session
