from __future__ import annotations

from copy import deepcopy
from typing import Optional
from skils import Skill, chose_skill


class Player:
    MAX_HP = 25
    MAX_MP = 12
    START_HP = 20
    START_MP = 1
    START_SKILLS = 4
    MAX_SKILLS = 9

    def __init__(
        self,
        name: str = "Dummy",
        *,
        hp: int = START_HP,
        mp: int = START_MP,
        skills: Optional[list[Skill]] = None,
    ) -> None:
        self.name = name
        self.hp = hp
        self.mp = mp
        if skills is None:
            self.skills = chose_skill(self.START_SKILLS)
        else:
            self.skills = skills

    @property
    def hp(self) -> int:
        return self._hp

    @hp.setter
    def hp(self, value: int):
        self._hp = min(value, self.MAX_HP)

    @property
    def mp(self) -> int:
        return self._mp

    @mp.setter
    def mp(self, value: int):
        self._mp = min(value, self.MAX_MP)

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def __str__(self) -> str:
        return f"{self.name}({self.hp}, {self.mp})[{len(self.skills)}]"

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r}, {self.hp}, {self.mp}, {self.skills})"

    def draw_skill(self, count: int = 1):
        for _ in range(count):
            if len(self.skills) >= self.MAX_SKILLS:
                break
            self.skills.extend(chose_skill())

    def use_skill(self, skill: Skill, other: Player):
        other = deepcopy(other)  # 使其成为一个纯函数
        if skill.effect is not None:
            skill.effect(self, other)
        return other


if __name__ == "__main__":
    p1 = Player("p1")
    p2 = Player("p2")
    print(p1)
    print(p2)
    print()
    while p1.skills:
        print(p1.skills[-1])
        p2 = p1.use_skill(p1.skills.pop(), p2)
        print(p1)
        print(p2)
    print()
    p2.hp += 100
    p2.mp += 100
    print(p2)
