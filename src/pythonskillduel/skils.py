import random
from dataclasses import KW_ONLY, dataclass
from functools import total_ordering
from typing import TYPE_CHECKING, Callable, ClassVar, Iterable, Self, TypeAlias

if TYPE_CHECKING:
    # 仅在类型检查时导入否则会循环导入
    from player import PlayerGroup

    _SkillEffect: TypeAlias = Callable[[PlayerGroup]]


@dataclass
@total_ordering  # 为了使all可以排序以消除set带来的不确定性
class Skill:
    """请注意effect是in place操作，会直接改变你传入的对象引用"""

    name: str
    description: str
    effect: _SkillEffect | None = None

    _: KW_ONLY  # 其他属性：
    cost: int = 0

    all: ClassVar[set[Self]] = set()

    def register(self):
        self.all.add(self)

    def __str__(self) -> str:
        return f"{self.name} ({self.description})"

    def __hash__(self) -> int:
        return id(self)  # hash((self.name, self.description))

    def __eq__(self, value: object) -> bool:
        if isinstance(value, Skill):
            return (self.name, self.description) == (value.name, value.description)
        return NotImplemented

    def __lt__(self, other):
        if isinstance(other, Skill):
            return (self.name, self.description) < (other.name, other.description)
        return NotImplemented

    def __call__(self, effect: _SkillEffect) -> Self:
        """提供装饰器注册方式以方便类型注解，会隐式注册到`Skill.all`"""
        self.effect = effect
        if effect.__doc__ is not None:
            self.description = effect.__doc__

        self.register()
        return self


def chose_skill(*, exclude: Iterable[Skill] | None = None) -> Skill:
    return random.choice(list(Skill.all - set(exclude if exclude is not None else [])))


class Deck:
    @staticmethod
    @Skill("⚔️ 攻击", "造成等同于当前 MP 的伤害")
    def attack(playergroup: PlayerGroup):
        (~playergroup).hp -= (+playergroup).mp

    @staticmethod
    @Skill("💥 重击", "造成 MP+3 伤害 (消耗 2 MP)")
    def smack(playergroup: PlayerGroup):
        (~playergroup).hp -= (+playergroup).mp + 3
        (+playergroup).mp -= 2

    @staticmethod
    @Skill("⚡ 冲击", "固定造成 5 点伤害")
    def charge(playergroup: PlayerGroup):
        (~playergroup).hp -= 5

    @staticmethod
    @Skill("📜 计划", "MP +3 (上限 12)")
    def plan(playergroup: PlayerGroup):
        (+playergroup).mp += 3

    @staticmethod
    @Skill("💚 治疗", "回复 MP÷2+2 点 HP")
    def heal(playergroup: PlayerGroup):
        heal = ((+playergroup).mp // 2) + 2
        (+playergroup).hp += heal

    @staticmethod
    @Skill("💣 爆破", "造成 MP÷2 伤害并等量回血")
    def explode(playergroup: PlayerGroup):
        dmg = max(1, (+playergroup).mp // 2)
        (+playergroup).hp += dmg
        (~playergroup).hp -= dmg

    @staticmethod
    @Skill("🌀 掠夺", "偷取对手 1 点 MP")
    def steal(playergroup: PlayerGroup):
        target = ~playergroup
        stolen = min(1, target.mp)
        target.mp -= stolen
        (+playergroup).mp += stolen

    @staticmethod
    @Skill("🎁 补给", "随机抽 2 个其他技能 (不耗次数)", cost=0)
    def supply(playergroup: PlayerGroup):
        (+playergroup).draw_skill(2)

    @staticmethod
    @Skill("👁️ 侦察", "造成 2 伤并窥破对手 2 张手牌 (不耗次数)", cost=0)
    def spy(playergroup: PlayerGroup):
        target = ~playergroup
        target.hp -= 2
        hidden_skill_indices = [index for index, slot in enumerate(target.public_skill_slots) if not slot]
        reveal_cnt = min(2, len(hidden_skill_indices))
        for idx in random.sample(hidden_skill_indices, reveal_cnt):
            target.public_skill_slots[idx] = True


if __name__ == "__main__":
    print(*Skill.all, sep="\n")
    print()
    print(Deck.attack in Skill.all)
    print()
    print(
        chose_skill(
            exclude=[
                Deck.attack,
                Deck.charge,
                Deck.explode,
                Deck.heal,
                Deck.plan,
                Deck.smack,
                Deck.spy,
                Deck.steal,
            ]
        )
    )
