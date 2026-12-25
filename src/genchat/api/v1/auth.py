# src/genchat/api/v1/auth.py

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status

from genchat.api.dependencies import SettingsDep, get_sed_auth_service
from genchat.api.schemas import (
    AuthStateResponse,
    SedLoginRequest,
    SedUserProfileResponse,
)
from genchat.infrastructure.auth import SedAuthError, SedAuthService, SedUserProfile

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_profile_dto(profile: SedUserProfile) -> SedUserProfileResponse:
    return SedUserProfileResponse(
        id=profile.id,
        login=profile.login,
        full_name=profile.full_name,
        display_name=profile.display_name,
        initials=profile.initials,
        email=profile.email,
        department_id=profile.department_id,
        department_name=profile.department_name,
        post_name=profile.post_name,
        org_id=profile.org_id,
    )


@router.get(
    "/me",
    response_model=AuthStateResponse,
    summary="Проверить текущую сессию пользователя (Гость или сотрудник СЭД)",
)
async def get_auth_me(
    settings: SettingsDep,
    auth_service: Annotated[SedAuthService, Depends(get_sed_auth_service)],
    session_cookie: Annotated[str | None, Cookie(alias="genchat_session")] = None,
) -> AuthStateResponse:
    session = await auth_service.get_valid_session(session_cookie)
    if session is None:
        return AuthStateResponse(
            authenticated=False,
            user=None,
            sed_base_url=settings.sed_base_url,
        )

    return AuthStateResponse(
        authenticated=True,
        user=_to_profile_dto(session.profile),
        sed_base_url=settings.sed_base_url,
    )


@router.post(
    "/login",
    response_model=AuthStateResponse,
    summary="Авторизоваться через СЭД (/auth/basic) и установить HttpOnly cookie",
)
async def login_sed(
    payload: SedLoginRequest,
    response: Response,
    settings: SettingsDep,
    auth_service: Annotated[SedAuthService, Depends(get_sed_auth_service)],
) -> AuthStateResponse:
    try:
        session = await auth_service.login_basic(
            login=payload.login,
            password=payload.password,
        )
    except SedAuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    response.set_cookie(
        key=settings.auth_cookie_name,
        value=session.session_id,
        httponly=True,
        samesite="lax",
        max_age=settings.auth_session_ttl_sec,
        path="/",
    )

    return AuthStateResponse(
        authenticated=True,
        user=_to_profile_dto(session.profile),
        sed_base_url=settings.sed_base_url,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Выйти из аккаунта СЭД и очистить cookie сессии",
)
async def logout_sed(
    response: Response,
    settings: SettingsDep,
    auth_service: Annotated[SedAuthService, Depends(get_sed_auth_service)],
    session_cookie: Annotated[str | None, Cookie(alias="genchat_session")] = None,
) -> None:
    auth_service.logout(session_cookie)
    response.delete_cookie(key=settings.auth_cookie_name, path="/")
