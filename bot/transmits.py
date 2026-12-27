# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
from dataclasses import dataclass, field
from typing import Iterable


def get_all_ranges(iterable: Iterable[int], reverse: bool = False) -> list[tuple[int, int]]:
    starts = sorted((n for n in iterable if n - 1 not in iterable), reverse=reverse)
    ends = sorted((n for n in iterable if n + 1 not in iterable), reverse=reverse)

    return list(zip(starts, ends))


@dataclass
class Tx:
    signals: list[int]

@dataclass
class Definition(Tx):
    words: list[int]
    # todo: hidden

@dataclass
class GameTx(Tx):
    number: int
    answers: list[list[int]]


@dataclass()
class TxDict[K: int, V: Tx](dict[K, V]):
    word_to_txs_index: dict[int, list[int]] = field(init=False, default_factory=dict)

    @staticmethod
    def _get_file_json(filename: str) -> dict:
        with open(filename, "r") as f:
            file_content = f.read()
        return json.loads(file_content)

    def _create_word_to_txs_index(self):
        for i, tx in self.items():
            tx_words = set(tx.signals)
            for word in tx_words:
                if word_txs := self.word_to_txs_index.get(word):
                    word_txs.append(i)
                else:
                    self.word_to_txs_index[word] = [i]

    # todo: just return data , not ranges ? let call side get ranges
    def get_all_keys_ranges(self, reverse: bool = False) -> list[tuple[int, int]]:
        return get_all_ranges(self.keys(), reverse=reverse)

    def get_all_word_txs_ranges(self, word, reverse: bool = False) -> list[tuple[int, int]]:
        return get_all_ranges(self.word_to_txs_index[word], reverse=reverse)


class GameTxDict(TxDict[int, GameTx]):
    def parse_from_custom_json(self, filename: str):
        def_dict_raw = self._get_file_json(filename)
        self._read_from_custom_json(def_dict_raw)
        self._create_word_to_txs_index()

    def _read_from_custom_json(self, data: dict):
        for key, value in data.items():
            key = int(key)
            signals = value["transmit"]
            answers = [value["answer"], *value["alternative_answers"]]

            self[key] = GameTx(signals=signals, answers=answers, number=key)


@dataclass
class DefinitionDict(TxDict[int, Definition]):

    def export_from_custom_file(self, filename: str) -> None:
        def_dict_raw = self._get_file_json(filename)
        self._read_from_custom_json(def_dict_raw)

    def _read_from_custom_json(self, data: dict):
        for key, value in data.items():
            value = self._convert_custom_def_to_signals(value)
            self[int(key)] = Definition(signals=value, words=self._parse_definition_header(value)) # todo: make it same object if content is same

    @staticmethod
    def _convert_custom_def_to_signals(defi) -> list[int]:
        if isinstance(defi, str):
            defi2 = list(map(lambda x: int(x.removeprefix("|")), defi.split()))
        elif isinstance(defi, list):
            defi2 = list(map(lambda x: int(x), defi))
        else:
            raise ValueError("Unknown definition format")
        return defi2


    def export_from_asterclient_library(self, filename: str, library_directory: str) -> None:
        aster_lib_json = self._get_file_json(filename)
        self._read_from_asterclient_json(aster_lib_json, library_directory)


    def _read_from_asterclient_json(self, data: dict, library_directory: str) -> None:
        defs_directory = data["root"]["folder"][library_directory]["trx"]
        for trx in defs_directory.values():
            trx = list(map(int, trx))
            defined_words = self._parse_definition_header(trx)
            for defined_word in defined_words:
                self[defined_word] = Definition(signals=trx, words=defined_words)
    
    @staticmethod
    def _parse_definition_header(trx: list[int]) -> list[int]:
        defined_words = []
        for idx, signal in enumerate(trx):
            if signal >= 0:  # non word in header, skip trx
                defined_words = []
                break

            if signal not in (-2, -3) and trx[idx + 1] in (-2, -3):  # current signal is not separator and next signal is
                defined_words.append(signal)
            elif signal in (-2, -3) and trx[idx + 1] not in (-2, -3):  # current signal is separator. ok, continue
                continue
            elif signal in (-2, -3) and trx[idx + 1] in (-2, -3):  # double separator, header ended
                break
            else:  # unknown situations, probably wrong format
                defined_words = []
                break
        return defined_words

