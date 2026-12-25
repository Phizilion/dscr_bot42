# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
from dataclasses import dataclass, field


@dataclass
class DefinitionDictionary:
    definitions: dict[int, list[int]] = field(default_factory=dict)

    @classmethod
    def from_file(cls, filename: str) -> DefinitionDictionary:
        obj = cls()
        def_dict_raw = cls.get_file_json(filename)

        for key, value in def_dict_raw.items():
            value = cls._convert_definition_to_int_list(value)
            obj.definitions[int(key)] = value
        return obj

    @staticmethod
    def get_file_json(filename: str):
        with open(filename, "r") as f:
            file_content = f.read()
        return json.loads(file_content)

    @staticmethod
    def _convert_definition_to_int_list(defi):
        if isinstance(defi, str):
            defi2 = list(map(lambda x: int(x.removeprefix("|")), defi.split()))
        elif isinstance(defi, list):
            defi2 = list(map(lambda x: int(x), defi))
        else:
            raise ValueError("Unknown definition format")
        return defi2


    def get_all_ranges(self) -> list[tuple[int, int]]:
        words = self.definitions

        starts = sorted((n for n in words if n - 1 not in words), reverse=True)
        ends = sorted((n for n in words if n + 1 not in words), reverse=True)

        return list(zip(ends, starts))
