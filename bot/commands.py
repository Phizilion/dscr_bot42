# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import typing
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from random import shuffle
from typing import Self, final, ClassVar

from apm import match, Many
from bot.transmits import Definition, GameTx

if typing.TYPE_CHECKING:
    from bot.bot import Bot
from dscr_client.request import ReceivedMessageRequest


def callsign_oct(callsign: int) -> int:
    return int(f"{callsign:o}")


@dataclass
class CommandContext:
    req: ReceivedMessageRequest
    bot: Bot
    cleared_signals: list[int | float] = field(init=False, default_factory=list)
    callsign_oct: int = field(init=False)

    def __post_init__(self):
        self.callsign_oct = callsign_oct(self.req.callsign)

    def parse_from_prefixed(self):
        is_command = False

        if self.req.channel == self.bot.channel:
            self.cleared_signals = self.req.signals_num_with_prefix_zeros.copy()
            is_command = True

        # prefix check and removal
        for prefix in self.bot.prefixes:
            prefix_len = len(prefix)
            if len(self.req.signals_num_with_prefix_zeros) >= prefix_len and self.req.signals_num_with_prefix_zeros[:prefix_len] == prefix:
                self.cleared_signals = self.req.signals_num_with_prefix_zeros[prefix_len:]
                is_command = True
                break

        if not is_command:
            raise ValueError("No valid channel or prefix")

@dataclass
class BotCommand(ABC):
    ctx: CommandContext
    help_signals: ClassVar[list[int]] = []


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


class CommandHelp(BotCommand):
    help_signals = [-110, -80]

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([], [-328], [-80], [-110, -80]):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        answer = [self.ctx.req.transmit_number, -2, -258, 42, -110, -80, -2, -2]
        for command in ALL_COMMANDS:
            if command.help_signals:
                answer.extend([*command.help_signals, -2, -2])

        return answer


class CommandHello(BotCommand):
    help_signals = [-244]

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([-244], [-244, -85]):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        return [self.ctx.req.transmit_number, -2, -86, self.ctx.callsign_oct, -244, -85]


class Command42(BotCommand):
    help_signals = [42]

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([42],):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        return [42, -702]


class CommandMeow(BotCommand):
    help_signals = [-311, -77, -310, -77, -25]

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if all(map(lambda x: x in (-311, -310, -157519, -312, -256242, -122501), ctx.cleared_signals)):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        repeat = len(self.ctx.cleared_signals)
        if repeat > 20:
            repeat = 20
        answer = list(map(int, self.ctx.cleared_signals.copy()))
        shuffle(answer)
        return answer[:repeat]


@dataclass
class CommandAskDefinition(BotCommand):
    help_signals = [-14, -42, -15, -100, -124]
    word: int

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        # [word, -100, -124, *tail] if tail in ([], [-2], [-2, -2])
        pattern = [Many(ctx.callsign_oct, at_most=1) >> "callsign", Many(-86, at_most=1) >> "at", Many(at_least=1, at_most=1) >> "word", -100, -124, Many(-2, at_most=2)]
        if m := match(ctx.cleared_signals, pattern):
            word = m["word"][0]
            return cls(ctx=ctx, word=word)
        return None

    def _get_word_definition_signals(self) -> list[int] | None:
        tx: Definition | None = self.ctx.bot.defs.get(self.word)
        if tx is not None and tx.signals:
            return tx.signals
        else:
            return None

    def _get_unprefixed_reply(self) -> list[int]:
        definition = self._get_word_definition_signals()
        if definition:
            return [self.ctx.req.transmit_number, -2, -2, *definition]
        else:
            return [self.ctx.req.transmit_number, -2, -2, -258, 42, -86, self.word, -100, -124, -2, -532]


class CommandAllDefinitions(BotCommand):
    help_signals = [-110, -42]


    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        if ctx.cleared_signals in ([-110, -42],):
            return cls(ctx)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        answer = [self.ctx.req.transmit_number, -2]

        ranges = self.ctx.bot.defs.get_all_keys_ranges(reverse=True)
        compiled_ranges = self._compile_ranges_to_signals(ranges, reverse_every_range=True)
        answer.extend([-258, 42, -110, -42, -2, -23, -4, len(self.ctx.bot.defs), -2, -2, *compiled_ranges])

        answer.extend([-2, -2])

        abs_ranges = list(map(lambda x: (abs(x[0]), abs(x[1])), ranges))
        compiled_abs_ranges = self._compile_ranges_to_signals(abs_ranges, reverse_every_range=True)
        answer.extend([-258, 42, -110, -42, -2, -2, *compiled_abs_ranges])

        return answer

    @staticmethod
    def _compile_ranges_to_signals(ranges: list[tuple[int, int]], reverse_every_range: bool = False) -> list[int]:
        signals = []
        for range in ranges:
            if 5545 in range:
                continue

            if reverse_every_range:
                range = tuple(reversed(range))

            if range[0] == range[1]:
                signals.extend([range[0], -3])
            elif abs(range[0] - range[1]) == 1:
                signals.extend([range[0], -3, range[1], -3])
            else:
                signals.extend([-14, range[0], -25, range[1], -15, -3])
        signals.pop()  # remove last -3
        return signals


class CommandListOnlineCallsigns(BotCommand):
    help_signals = [-521, -130]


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

@dataclass
class CommandGameTransmit(BotCommand):
    help_signals = [-44, -43, -14, -43, -260, -15]

    tx_num: int

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        pattern = [-44, -43, Many(at_most=1) >> "tx_num"]
        if ctx.bot.game_txs and (m := match(ctx.cleared_signals, pattern)):
            tx_num = m["tx_num"][0]
            return cls(ctx=ctx, tx_num=int(tx_num))
        return None

    def _get_tx(self) -> GameTx | None:
        if self.ctx.bot.game_txs:
            return self.ctx.bot.game_txs.get(self.tx_num, None)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        answer = [self.ctx.req.transmit_number, -2]
        tx = self._get_tx()
        if not tx:
            return [*answer, -124, -44, 0, -43]

        tx_answers_compiled = self._compile_tx_answers(tx.answers)
        answer.extend([-44, 0, -43, self.tx_num, -412, -100, *tx_answers_compiled, -2, -2])
        answer.extend([-44, 0, -43, self.tx_num, -2, -2, *tx.signals])
        return answer

    @staticmethod
    def _compile_tx_answers(answers: list[list[int]]) -> list[int]:
        compiled = []
        for answer in answers:
            compiled.extend([-14, *answer, -15, -77])
        compiled.pop()

        return compiled

@dataclass
class CommandGameTransmitWordInfo(BotCommand):
    help_signals = [-44, -42, -14, -42, -15]
    word: int

    @classmethod
    def _from_context(cls, ctx: CommandContext) -> Self | None:
        pattern = [-44, -42, Many(at_most=1) >> "word"]
        if ctx.bot.game_txs and (m := match(ctx.cleared_signals, pattern)):
            word = m["word"][0]
            return cls(ctx=ctx, word=int(word))
        return None

    def _get_word_txs_index(self) -> list[tuple[int, int]] | None:
        if self.ctx.bot.game_txs:
            return self.ctx.bot.game_txs.get_all_word_txs_ranges(self.word, reverse=False)
        return None

    def _get_unprefixed_reply(self) -> list[int]:
        answer = [self.ctx.req.transmit_number, -2]
        try:
            ranges = self._get_word_txs_index()
            assert ranges
        except KeyError, AssertionError:
            return [*answer, -124, -44, 0, -42]

        ranges_compiled = CommandAllDefinitions._compile_ranges_to_signals(ranges)  # todo: move method to function, maybe as util
        answer.extend([-44, 0, -2, -42, self.word, -169, -43, -14, *ranges_compiled, -15, -2, -2])
        return answer


ALL_COMMANDS = BotCommand.__subclasses__()
