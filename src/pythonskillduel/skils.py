import random
from dataclasses import field, dataclass
from typing import TYPE_CHECKING, Callable, ClassVar, Self, TypeAlias

if TYPE_CHECKING:
    # 仅在类型检查时导入否则会循环导入
    from player import Player

    _SelfPlayer: TypeAlias = Player
    _OtherPlayer: TypeAlias = Player
    _PlayerGroup: TypeAlias = tuple[_SelfPlayer, _OtherPlayer]
    _SkillEffect: TypeAlias = Callable[[_SelfPlayer, _OtherPlayer], _PlayerGroup]


@dataclass(order=True)  # 为了使all可以排序以消除set带来的不确定性
class Skill:
    """请注意effect是非纯函数，会直接改变你传入的对象引用"""

    name: str
    description: str
    effect: _SkillEffect | None = field(default=None, compare=False)

    all: ClassVar[set[Self]] = set()

    def register(self):
        self.all.add(self)

    def __str__(self) -> str:
        return f"{self.name} ({self.description})"

    def __hash__(self) -> int:
        return id(self)

    def __call__(self, effect: _SkillEffect) -> Self:
        """提供装饰器注册方式以方便类型注解，会隐式注册到`Skill.all`"""
        self.effect = effect
        if effect.__doc__ is not None:
            self.description = effect.__doc__

        self.register()
        return self


class Deck:
    @staticmethod
    @Skill("⚔️ 攻击", "造成等同于当前 MP 的伤害 (1~12点，不消耗MP)")
    def attack(self: Player, other: Player):
        other.hp -= self.mp
        return self, other

    @staticmethod
    @Skill("💥 重击", "造成当前 MP + 3 点伤害 (4~15点，高额终结技)")
    def smack(self: Player, other: Player):
        other.hp -= self.mp + 3
        return self, other

    @staticmethod
    @Skill("⚡ 冲击", "无视当前 MP，直接造成固定 5 点伤害 (前期强势)")
    def charge(self: Player, other: Player):
        other.hp -= 5
        return self, other

    @staticmethod
    @Skill("📜 计划", "立即额外提升 3 点 MP (上限12，强化后续技能)")
    def plan(self: Player, other: Player):
        self.mp += 3
        return self, other

    @staticmethod
    @Skill("💚 治疗", "回复 当前MP÷2 + 2 点 HP (2~8点，上限25)")
    def heal(self: Player, other: Player):
        heal = (self.mp // 2) + 2
        self.hp += heal
        return self, other

    @staticmethod
    @Skill("💣 爆破", "造成 当前MP÷2 点伤害(至少1点) 并回复等量 HP")
    def explode(self: Player, other: Player):
        dmg = max(1, self.mp // 2)
        other.hp -= dmg
        self.hp += dmg
        return self, other

    @staticmethod
    @Skill("🌀 掠夺", "从对手处偷取最多 2 点 MP 化为己用 (此消彼长)")
    def steal(self: Player, other: Player):
        stolen = min(other.mp, 2)
        other.mp -= stolen
        self.mp += stolen
        return self, other

    @staticmethod
    @Skill("🎁 补给", "随机抽取 2 个新技能加入技能栏 (不消耗出招次数)")
    def supply(self: Player, other: Player):
        self.draw_skill(2)
        return self, other


def chose_skill(count: int = 1) -> list[Skill]:
    return random.choices(list(Skill.all), k=count)


if __name__ == "__main__":
    print(*Skill.all, sep="\n")
    print()
    print(Deck.attack in Skill.all)
