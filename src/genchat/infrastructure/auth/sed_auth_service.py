# src/genchat/infrastructure/auth/sed_auth_service.py

import base64
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

logger = logging.getLogger(__name__)


class SedAuthError(Exception):
    """Ошибка аутентификации или обновления токена в СЭД."""

    def __init__(self, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(slots=True)
class SedUserProfile:
    """Нормализованный профиль сотрудника из ответа СЭД (объект me)."""

    id: str
    login: str
    first_name: str
    last_name: str
    middle_name: str = ""
    email: str = ""
    department_id: str = ""
    department_name: str = ""
    post_name: str = ""
    org_id: str = ""
    roles: list[str] = field(default_factory=list)
    subordinate_departments: list[str] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        parts = [self.last_name, self.first_name, self.middle_name]
        return " ".join(p.strip() for p in parts if p and p.strip()) or self.login

    @property
    def display_name(self) -> str:
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}".strip()
        return self.full_name

    @property
    def initials(self) -> str:
        letters = [
            p[0].upper() for p in (self.last_name, self.first_name) if p and p.strip()
        ]
        return "".join(letters) or self.login[:2].upper()


@dataclass(slots=True)
class SedAuthSession:
    """Серверная сессия пользователя СЭД (BFF)."""

    session_id: str
    access_token: str
    refresh_token: str
    profile: SedUserProfile
    updated_at: float = field(default_factory=time.time)


def _decode_jwt_exp(token: str) -> int | None:
    """Извлекает поле exp из JWT payload без проверки криптоподписи (проверяет сервер СЭД)."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        raw = base64.urlsafe_b64decode(payload_b64 + padding)
        data = json.loads(raw.decode("utf-8"))
        exp = data.get("exp")
        return int(exp) if isinstance(exp, int | float) else None
    except ValueError, TypeError, json.JSONDecodeError:
        return None


def _parse_me_profile(me: dict[str, Any], fallback_login: str = "") -> SedUserProfile:
    post_obj = me.get("post") if isinstance(me.get("post"), dict) else {}
    post_name = str(post_obj.get("postName") or me.get("fullPostName") or "")

    return SedUserProfile(
        id=str(me.get("id") or fallback_login),
        login=str(me.get("login") or fallback_login),
        first_name=str(me.get("firstName") or ""),
        last_name=str(me.get("lastName") or ""),
        middle_name=str(me.get("middleName") or ""),
        email=str(me.get("email") or ""),
        department_id=str(me.get("departmentId") or ""),
        department_name=str(me.get("departmentName") or ""),
        post_name=post_name,
        org_id=str(me.get("orgId") or ""),
        roles=[str(r) for r in (me.get("roles") or [])],
        subordinate_departments=[
            str(d) for d in (me.get("subordinatesDepartments") or [])
        ],
    )


class SedAuthService:
    """BFF-сервис аутентификации СЭД (/auth/basic и /auth/refresh-token)."""

    def __init__(self, *, sed_base_url: str, storage_dir: Path) -> None:
        self._base_url = sed_base_url.rstrip("/")
        self._state_file = storage_dir.resolve() / ".sed_sessions.json"
        self._sessions: dict[str, SedAuthSession] = {}
        self._load_state()

    def _load_state(self) -> None:
        if not self._state_file.is_file():
            return
        try:
            raw = json.loads(self._state_file.read_text(encoding="utf-8"))
            for sid, item in raw.items():
                prof_data = item.get("profile", {})
                profile = SedUserProfile(**prof_data)
                self._sessions[sid] = SedAuthSession(
                    session_id=sid,
                    access_token=item["access_token"],
                    refresh_token=item["refresh_token"],
                    profile=profile,
                    updated_at=float(item.get("updated_at", time.time())),
                )
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            logger.warning("Не удалось восстановить кэш сессий СЭД: %s", exc)

    def _save_state(self) -> None:
        try:
            self._state_file.parent.mkdir(parents=True, exist_ok=True)
            serialized = {
                sid: {
                    "access_token": sess.access_token,
                    "refresh_token": sess.refresh_token,
                    "profile": asdict(sess.profile),
                    "updated_at": sess.updated_at,
                }
                for sid, sess in self._sessions.items()
            }
            self._state_file.write_text(
                json.dumps(serialized, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("Не удалось сохранить кэш сессий СЭД: %s", exc)

    async def login_basic(self, *, login: str, password: str) -> SedAuthSession:
        """Выполняет вход через POST {SED_BASE_URL}/auth/basic."""
        url = f"{self._base_url}/auth/basic"
        try:
            async with httpx.AsyncClient(timeout=15.0, verify=False) as client:
                response = await client.post(
                    url,
                    json={"login": login.strip(), "password": password},
                    headers={"Content-Type": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise SedAuthError(
                f"Сервер СЭД ({self._base_url}) недоступен: {exc}",
                status_code=502,
            ) from exc

        if response.status_code in (401, 403):
            raise SedAuthError("Неверный логин или пароль СЭД.", status_code=401)
        if not response.is_success:
            raise SedAuthError(
                f"Ошибка авторизации СЭД (HTTP {response.status_code}).",
                status_code=502,
            )

        data = response.json()
        access_token = str(data.get("token") or "")
        refresh_token = str(data.get("refreshToken") or "")
        me_raw = data.get("me") if isinstance(data.get("me"), dict) else {}

        if not access_token:
            raise SedAuthError("СЭД не вернула токен доступа.", status_code=502)

        profile = _parse_me_profile(me_raw, fallback_login=login.strip())
        session_id = str(uuid4())
        session = SedAuthSession(
            session_id=session_id,
            access_token=access_token,
            refresh_token=refresh_token,
            profile=profile,
        )
        self._sessions[session_id] = session
        self._save_state()
        return session

    async def get_valid_session(self, session_id: str | None) -> SedAuthSession | None:
        """Возвращает активную сессию, при протухании токена обновляет через /auth/refresh-token."""
        if not session_id:
            return None
        session = self._sessions.get(session_id)
        if session is None:
            return None

        exp = _decode_jwt_exp(session.access_token)
        # Если до истечения токена меньше 30 секунд — обновляем через refresh-token
        if exp is not None and exp <= int(time.time()) + 30:
            refreshed = await self._refresh_session(session)
            if refreshed is None:
                self._sessions.pop(session_id, None)
                self._save_state()
                return None
            return refreshed

        return session

    async def _refresh_session(self, session: SedAuthSession) -> SedAuthSession | None:
        if not session.refresh_token:
            return None

        url = f"{self._base_url}/auth/refresh-token"
        try:
            async with httpx.AsyncClient(timeout=15.0, verify=False) as client:
                response = await client.post(
                    url,
                    json={"refreshToken": session.refresh_token},
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {session.refresh_token}",
                    },
                )
            if not response.is_success:
                logger.info("Refresh token СЭД истёк (HTTP %s)", response.status_code)
                return None

            data = response.json()
            new_token = str(data.get("token") or "")
            new_refresh = str(data.get("refreshToken") or session.refresh_token)
            if not new_token:
                return None

            session.access_token = new_token
            session.refresh_token = new_refresh
            if isinstance(data.get("me"), dict):
                session.profile = _parse_me_profile(
                    data["me"], fallback_login=session.profile.login
                )
            session.updated_at = time.time()
            self._save_state()
            return session
        except httpx.HTTPError as exc:
            logger.warning("Ошибка при обновлении refresh-token СЭД: %s", exc)
            return None

    def logout(self, session_id: str | None) -> None:
        if session_id and session_id in self._sessions:
            self._sessions.pop(session_id, None)
            self._save_state()
