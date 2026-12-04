"""Conversation history source for the Concierge.

Loads prior visitor/Concierge/specialist turns so tour criteria can be
extracted from both the current message and earlier turns in the same
conversation.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Protocol

from sqlalchemy import text

from app.specialists.tour_planner import ConversationMessage


class ConversationRepository(Protocol):
    """Source of prior conversation messages for a given conversation_id."""

    async def list_messages(
        self, *, conversation_id: str, limit: int = 50
    ) -> tuple[ConversationMessage, ...]:
        """Return prior messages in chronological order (oldest first)."""

    async def append_message(
        self, *, conversation_id: str, message: ConversationMessage
    ) -> None:
        """Persist one message to the conversation history."""


class InMemoryConversationRepository:
    """Explicit test/demo adapter; production uses a PostgreSQL-backed reader."""

    def __init__(self, messages: dict[str, list[ConversationMessage]] | None = None) -> None:
        self._messages: dict[str, list[ConversationMessage]] = dict(messages or {})

    async def list_messages(
        self, *, conversation_id: str, limit: int = 50
    ) -> tuple[ConversationMessage, ...]:
        messages = self._messages.get(conversation_id, [])
        return tuple(messages[-limit:])

    async def append_message(
        self, *, conversation_id: str, message: ConversationMessage
    ) -> None:
        self._messages.setdefault(conversation_id, []).append(message)


class PostgresConversationRepository:
    """Load ephemeral conversation messages from the 24-hour sessions store."""

    def __init__(self, session: Any) -> None:
        self._session = session

    async def list_messages(
        self, *, conversation_id: str, limit: int = 50
    ) -> tuple[ConversationMessage, ...]:
        session_key = self._session_key(conversation_id)
        result = await self._session.execute(
            text("""
                SELECT state->'conversation' AS messages
                FROM sessions
                WHERE id_hash = :session_key
                  AND expires_at > now()
            """),
            {"session_key": session_key},
        )
        row = result.mappings().first()
        if row is None or not row["messages"]:
            return ()
        messages = row["messages"][-limit:]
        return tuple(ConversationMessage(**message) for message in messages)

    async def append_message(
        self, *, conversation_id: str, message: ConversationMessage
    ) -> None:
        session_key = self._session_key(conversation_id)
        serialized = json.dumps(
            {"role": message.role, "content": message.content, "specialist": message.specialist}
        )
        await self._session.execute(
            text("""
                INSERT INTO sessions (id_hash, state, expires_at)
                VALUES (
                    :session_key,
                    jsonb_build_object('conversation', jsonb_build_array(CAST(:message AS jsonb))),
                    now() + interval '24 hours'
                )
                ON CONFLICT (id_hash) DO UPDATE
                SET state = jsonb_set(
                    sessions.state,
                    '{conversation}',
                    (
                        SELECT COALESCE(jsonb_agg(item ORDER BY ordinal), '[]'::jsonb)
                        FROM (
                            SELECT item, ordinal
                            FROM jsonb_array_elements(
                                COALESCE(sessions.state->'conversation', '[]'::jsonb)
                                || jsonb_build_array(CAST(:message AS jsonb))
                            ) WITH ORDINALITY AS entries(item, ordinal)
                            ORDER BY ordinal DESC
                            LIMIT 20
                        ) AS last_messages
                    )
                ),
                expires_at = now() + interval '24 hours',
                updated_at = now()
            """),
            {
                "session_key": session_key,
                "message": serialized,
            },
        )
        await self._session.commit()

    @staticmethod
    def _session_key(conversation_id: str) -> str:
        """Hash the client conversation ID before using it as a session key."""
        return hashlib.sha256(conversation_id.encode("utf-8")).hexdigest()
