"""In-memory reply messenger for tests without LINE SDK object graphs."""

from dataclasses import dataclass, field

from app.line.messaging import (
    ReplyRecipe,
    SendErrorCategory,
    SendResult,
)


@dataclass(frozen=True, slots=True)
class SentReply:
    """Record one reply accepted by the in-memory adapter."""

    reply_token: str
    recipe: ReplyRecipe


@dataclass(slots=True)
class InMemoryReplyMessenger:
    """Record recipes for tests without constructing LINE SDK object graphs."""

    failure_category: SendErrorCategory | None = None
    sent_replies: list[SentReply] = field(default_factory=list, init=False)

    def reply(self, reply_token: str | None, recipe: ReplyRecipe) -> SendResult:
        """Record a valid reply or return the configured failure."""
        if not reply_token:
            return SendResult.failed(SendErrorCategory.INVALID_REQUEST)
        if self.failure_category is not None:
            return SendResult.failed(self.failure_category)
        self.sent_replies.append(SentReply(reply_token=reply_token, recipe=recipe))
        return SendResult.sent()
