import typing
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from random import shuffle
from typing import Self, final

from apm import match, Many

if typing.TYPE_CHECKING:
    from bot.bot import Bot
from protocol.request import ReceivedMessageRequest


def callsign_oct(callsign: int) -> int:
    return int(f"{callsign:o}")


@dataclass
class CommandContext:
    req: ReceivedMessageRequest
    bot: Bot
    cleared_signals: list[int] = field(init=False)
    callsign_oct: int = field(init=False)

    def parse_from_prefixed(self):
        prefix_len = len(self.bot.prefix)
        if self.req.channel == self.bot.channel:
            self.cleared_signals = self.req.signals.copy()
        elif len(self.req.signals) >= prefix_len and self.req.signals[:prefix_len] == self.bot.prefix:
            self.cleared_signals = self.req.signals[prefix_len:]
        else:
            raise ValueError("No valid prefix")

        self.callsign_oct = callsign_oct(self.req.callsign)


@dataclass
class BotCommand(ABC):
    ctx: CommandContext

    @staticmethod
    def parse_command(ctx: CommandContext) -> BotCommand | None:
        try:
            ctx.parse_from_prefixed()
        except ValueError:
            return None

        for potential_cmd in ALL_COMMANDS:
            if cmd := potential_cmd._from_context(ctx):
                return cmd
        return None

    @classmethod
    @abstractmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        pass

    @abstractmethod
    def _get_unprefixed_reply(self) -> list[int]:
        pass

    @final
    def get_reply(self) -> list[int]:
        prefix = self._get_answer_prefix()
        reply = self._get_unprefixed_reply()
        return [*prefix, *reply]

    @final
    def _get_answer_prefix(self) -> list[int]:
        return [-65535, self.ctx.req.channel] if self.ctx.req.channel else []


class CommandHello(BotCommand):
    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([-244], [-244, -85]):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        return [self.ctx.req.transmit_number, -2, -86, self.ctx.callsign_oct, -244, -85]


class Command42(BotCommand):
    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([42],):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        return [42, -702]


class CommandMeow(BotCommand):
    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if all(map(lambda x: x in (-311, -310, -157519, -312, -256242, -122501), ctx.cleared_signals)):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        repeat = len(self.ctx.cleared_signals)
        if repeat > 20:
            repeat = 20
        answer = self.ctx.cleared_signals.copy()
        shuffle(answer)
        return answer[:repeat]


@dataclass
class CommandAskDefinition(BotCommand):
    word: int

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        # [word, -100, -124, *tail] if tail in ([], [-2], [-2, -2])
        pattern = [Many(ctx.callsign_oct, at_most=1) >> "callsign", Many(-86, at_most=1) >> "at", Many(at_least=1, at_most=1) >> "word", -100, -124, Many(-2, at_most=2)]
        if m := match(ctx.cleared_signals, pattern):
            word = m["word"][0]
            return cls(ctx=ctx, word=word)
        return None

    def _get_word_definition(self) -> list[int] | None:
        return self.ctx.bot.defs.definitions.get(self.word)

    def _get_unprefixed_reply(self) -> list[int]:
        definition = self._get_word_definition()
        if definition:
            return [self.ctx.req.transmit_number, -2, -2, *definition]
        else:
            return [self.ctx.req.transmit_number, -2, -2, -258, 42, -86, self.word, -100, -124, -2, -532]


class CommandAllDefinitions(BotCommand):
    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([-110, -42],):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        answer = [self.ctx.req.transmit_number, -2]

        ranges = self.ctx.bot.defs.get_all_ranges()
        compiled_ranges = self._compile_ranges_to_signals(ranges)
        answer.extend([-258, 42, -110, -42, -2, -23, -4, len(self.ctx.bot.defs.definitions), -2, -2, *compiled_ranges])

        answer.extend([-2, -2])

        abs_ranges = list(map(lambda x: (abs(x[0]), abs(x[1])), ranges))
        compiled_abs_ranges = self._compile_ranges_to_signals(abs_ranges)
        answer.extend([-258, 42, -110, -42, -2, -2, *compiled_abs_ranges])

        return answer

    @staticmethod
    def _compile_ranges_to_signals(ranges: list[tuple[int, int]]) -> list[int]:
        signals = []
        for range in ranges:

            if 5545 in range:
                continue

            if range[0] == range[1]:
                signals.extend([range[0], -3])
            else:
                signals.extend([-14, range[0], -25, range[1], -15, -3])
        signals.pop()  # remove last -3
        return signals


class CommandListOnlineCallsigns(BotCommand):
    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([-521, -130],):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        compiled_callsigns = self._compile_callsigns(self.ctx.bot.client.online_callsigns)
        return [self.ctx.req.transmit_number, -2, -110, -521, -130, -4, *compiled_callsigns]

    @staticmethod
    def _compile_callsigns(callsigns: list[int]):
        signals = []
        for callsign in callsigns:
            octed = callsign_oct(callsign)
            signals.extend([octed, -3])
        signals.pop()
        return signals


ALL_COMMANDS = BotCommand.__subclasses__()
