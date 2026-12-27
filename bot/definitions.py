# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
from dataclasses import dataclass, field


@dataclass
class Tx:
    signals: list[int]

@dataclass
class Definition(Tx):
    words: list[int]
    # todo: hidden

@dataclass
class GameTx(Tx):
    answers: list[list[int]]


class TxDict[K, V: Tx](dict[K, V]):
    pass

class GameTxDict(TxDict[int, GameTx]):
    pass


@dataclass
class DefinitionDict(TxDict[int, Definition]):

    def export_from_custom_file(self, filename: str) -> None:
        def_dict_raw = self._get_file_json(filename)
        self._read_from_custom_json(def_dict_raw)

    def _read_from_custom_json(self, data: dict):
        for key, value in data.items():
            value = self._convert_custom_def_to_signals(value)
            self[int(key)] = Definition(signals=value, words=self._parse_definition_header(value))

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

    @staticmethod
    def _get_file_json(filename: str) -> dict:
        with open(filename, "r") as f:
            file_content = f.read()
        return json.loads(file_content)


    def get_all_ranges(self) -> list[tuple[int, int]]:
        starts = sorted((n for n in self if n - 1 not in self), reverse=True)
        ends = sorted((n for n in self if n + 1 not in self), reverse=True)

        return list(zip(ends, starts))
