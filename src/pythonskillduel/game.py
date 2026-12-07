from __future__ import annotations

import os
import random
import sys
import time
from contextlib import contextmanager
from copy import deepcopy
from enum import StrEnum, auto
from typing import Any, Literal, TypedDict

from color import *
from player import Player
from skils import Deck, Skill


def clear_screen():
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")  # noqa: S605
        print(f"{BG_BLACK}{WHITE}\033[3J\033[2J\033[H", end="", flush=True)
    else:
        print(f"{BG_BLACK}{WHITE}" + ("\n" * 50), end="", flush=True)


def get_live_preview(skill: Skill, p: Player, opp: Player):
    p = deepcopy(p)
    opp = deepcopy(opp)
    p_before = deepcopy(p)
    opp_before = deepcopy(opp)
    (p >> opp).use_skill(skill)

    effects = []
    if opp_before.hp - opp.hp:
        effects.append(f"{opp_before.hp - opp.hp} 伤")
    if opp_before.mp - opp.mp:
        effects.append(f"对方扣除 {opp_before.mp - opp.mp} MP")
    if p.hp - p_before.hp:
        effects.append(f"{p.hp - p_before.hp:+} HP")
    if p.mp - p_before.mp:
        effects.append(f"{p.mp - p_before.mp:+} MP")
    if len(p.skills) - len(p_before.skills):
        effects.append(f"{len(p.skills) - len(p_before.skills):+} 技能")
    if len(opp_before.public_skill_slots) - len(opp.public_skill_slots):
        effects.append(f"窥 {len(opp_before.public_skill_slots) - len(opp.public_skill_slots)} 牌")

    if skill.cost < 0:
        cost_str = f" (加{-skill.cost}次数)"
    elif skill.cost == 0:
        cost_str = " (不耗次数)"
    elif skill.cost == 1:
        cost_str = ""
    else:
        cost_str = f" ({skill.cost}费)"

    return f"→ {BOLD}{' / '.join(effects) if effects else '无效果'}{cost_str}{RESET}"


class GamePhase(StrEnum):
    COMBAT = auto()
    ENDED = auto()
    LOBBY = auto()


class GameState:
    MAX_ROUNDS = 12

    def __init__(self, p1: Player | None = None, p2: Player | None = None):
        self.p1 = p1 if p1 is not None else Player("玩家 1")
        self.p2 = p2 if p2 is not None else Player("玩家 2")
        self.reset()

    def reset(self):
        self.first_player = random.choice([0, 1])
        self.active_player = self.first_player
        self.turns_played = 0
        self.actions_left = 1
        self.surrender_by = None
        self.last_draw = ""
        self.last_action_log = ""
        self.last_emote_banner = ""
        self.phase: GamePhase = GamePhase.COMBAT
        self.begin_turn(first=True)

    @property
    def round_num(self):
        return (self.turns_played // 2) + 1

    @staticmethod
    def _get_max_actions(round_num: int):
        return min((round_num - 1) // 2 + 1, 3)
        # return {
        #     1: 1,
        #     2: 1,
        #     3: 2,
        #     4: 2,
        # }.get(round_num, 3)

    @property
    def max_actions(self):
        return self._get_max_actions(self.round_num)

    @property
    def p(self):
        return self.p1 if self.active_player == 0 else self.p2

    @property
    def opp(self):
        return self.p2 if self.active_player == 0 else self.p1

    def evaluate_active_player(self) -> tuple[Player, Player]:
        return self.p, self.opp

    def begin_turn(self, first=False):
        p, _ = self.evaluate_active_player()
        self.actions_left = self.max_actions

        drawn = p.draw_skill()
        if drawn:
            self.last_draw = f"✨ 本回合获得: {drawn}"
        else:
            self.last_draw = f"⚠️ 技能栏已满 ({len(p.skills)}/{p.MAX_SKILLS})，未抽取新技能"

        if first:
            first_name = self.p1.name if self.first_player == 0 else self.p2.name
            self.last_action_log = f"🎲 随机先手: 本局由 {first_name} 先攻！"

    def apply_skill(self, skill_idx: int):
        p, opp = self.evaluate_active_player()

        chosen = p.pop_skill(skill_idx)
        (p >> opp).use_skill(chosen)
        self.actions_left -= chosen.cost
        self.last_action_log = f"⚡ {p.name} 使用了 {chosen}"

        if not (p.alive and opp.alive):
            self.phase = GamePhase.ENDED
        elif self.actions_left <= 0 or not p.skills:
            self.end_turn()

    def end_turn(self):
        p, opp = self.evaluate_active_player()

        p.mp += 1
        self.turns_played += 1
        if not (p.alive and opp.alive) or self.turns_played >= self.MAX_ROUNDS * 2:
            self.phase = GamePhase.ENDED
            return
        self.active_player ^= 1  # = not self.active_player
        self.begin_turn(first=False)

    def surrender(self, player_idx):
        self.surrender_by = player_idx
        p = self.p1 if player_idx == 0 else self.p2
        p.hp = 0
        self.phase = GamePhase.ENDED

    def to_snapshot(self, viewer_role, *, spectators_count=0, pending_swap=None, queue_len=0) -> GameSnapshot:
        return {
            "self": deepcopy(self),
            "viewer_role": viewer_role,
            "spectators_count": spectators_count,
            "pending_swap": pending_swap,
            "queue_len": queue_len,
        }


class GameSnapshot(TypedDict):
    self: GameState
    viewer_role: Literal[0, 1, 2]  # 几个魔法常量 作用未知
    spectators_count: int
    pending_swap: Any | None  # 代码看不懂，我也不知道这里应该是什么数据类型
    queue_len: int


class BaseGame:
    def __init__(self, game: GameState | None = None) -> None:
        self.game = game if game is not None else GameState()
        self.show_intel = False

    @staticmethod
    def _build_raw_header(gamestate: GameState, extra_tag="") -> str:
        turn_badge = (
            f"{BG_CYAN}{BLACK}{BOLD} {gamestate.p1.name} {RESET}"
            if gamestate.active_player == 0
            else f"{BG_YELLOW}{BLACK}{BOLD} {gamestate.p2.name} {RESET}"
        )
        action_info = (
            f"  |  剩余出招: {BOLD}{gamestate.actions_left}/{gamestate.max_actions}{RESET}"
            if gamestate.actions_left is not None
            else ""
        )
        lines = [
            f"{DIM}{'=' * 52}{RESET}",
            f"{BOLD}第 {gamestate.round_num}/{gamestate.MAX_ROUNDS} 回合{RESET}"
            + f"  |  当前行动: {turn_badge}{action_info}{extra_tag}",
            f"{DIM}{'=' * 52}{RESET}",
            f"  {CYAN}{gamestate.p1.name:<12}{RESET}"
            + f" HP: {BOLD}{gamestate.p1.hp}{RESET}/{gamestate.p1.MAX_HP}"
            + f"   MP: {BOLD}{gamestate.p1.mp}{RESET}/{gamestate.p1.MAX_MP}",
            f"  {YELLOW}{gamestate.p2.name:<12}{RESET}"
            + f" HP: {BOLD}{gamestate.p2.hp}{RESET}/{gamestate.p2.MAX_HP}"
            + f"   MP: {BOLD}{gamestate.p2.mp}{RESET}/{gamestate.p2.MAX_MP}",
            f"{DIM}{'-' * 52}{RESET}",
        ]
        return "\n".join(lines)

    def build_header(self, extra_tag="") -> str:
        return self._build_raw_header(self.game, extra_tag)

    @staticmethod
    def _build_raw_skill_display(p: Player, *, indexed=False) -> list[str]:
        if not p.skills:
            return [f"  {DIM}(暂无技能){RESET}"]

        return [
            (
                "  "
                + "    ".join(
                    f"{DIM}{f'{idx + 1}' if indexed else '•'}{RESET} {p.skills[idx].name}"
                    f"{f'{MAGENTA}[明]{RESET}' if (idx < len(p.public_skill_slots) and p.public_skill_slots[idx]) else ''}"
                    for idx in range(row_start, min(row_start + 3, len(p.skills)))
                )
            )
            for row_start in range(0, len(p.skills), 3)
        ]

    @classmethod
    def build_skill_slots(cls, p: Player, title="你的技能栏") -> str:
        lines = [f"{BOLD}{title} ({len(p.skills)}/{p.MAX_SKILLS}):{RESET}"]
        lines.extend(cls._build_raw_skill_display(p))
        lines.append(f"{DIM}{'-' * 52}{RESET}")
        return "\n".join(lines)

    @classmethod
    def build_skill_slots_interactive(cls, p: Player, opp: Player, title="你的技能栏") -> str:
        lines = [f"{BOLD}{title} ({len(p.skills)}/{p.MAX_SKILLS}):{RESET}"]
        lines.extend(cls._build_raw_skill_display(p, indexed=True))

        unique_in_hand = list(dict.fromkeys(p.skills))
        if unique_in_hand:
            lines.append(f"{DIM}{'-' * 52}{RESET}")
            lines.append(f"{BOLD}手牌效果 {DIM}(当前 {p.mp} MP){RESET}:")
            lines.extend(f"  {sk.name}  {DIM}{sk.description}{RESET} {get_live_preview(sk, p, opp)}" for sk in unique_in_hand)

        lines.append(f"{DIM}{'-' * 52}{RESET}")
        return "\n".join(lines)

    @staticmethod
    def build_opp_intel_view(opp: Player, p: Player):
        total = len(opp.skills)
        revealed = [sk for sk, k in zip(opp.skills, opp.public_skill_slots) if k]
        hidden_cnt = total - len(revealed)
        lines = [
            f"{BOLD}🔍 敌方情报 — {opp.name} (手牌 {total}/{opp.MAX_SKILLS}，已探明 {len(revealed)} 张):{RESET}",
            f"{DIM}{'-' * 52}{RESET}",
        ]
        if total == 0:
            lines.append(f"  {DIM}(敌方当前无手牌){RESET}")
        else:
            if revealed:
                lines.append(f"  {MAGENTA}已探明技能:{RESET}")
                lines.extend(
                    f"    • {BOLD}{sk.name}{RESET}  {DIM}{sk.description}{RESET} {get_live_preview(sk, opp, p)}"
                    for sk in revealed
                )
            else:
                lines.append(f"  {DIM}(尚未探明任何敌方技能，可使用 👁️ 侦察 获取情报){RESET}")
            if hidden_cnt > 0:
                lines.append(f"  {DIM}未知暗牌: 🎴 × {hidden_cnt} 张{RESET}")
        lines.append(f"{DIM}{'-' * 52}{RESET}")
        lines.append(f"{BOLD}按 [I] 或直接按 [Enter] 返回己方手牌视图{RESET}")
        return "\n".join(lines)

    @staticmethod
    def build_rules_block(mode_subtitle):
        lines = [
            f"{DIM}{'=' * 48}{RESET}",
            f"{BOLD}          ⚔️  随 机 技 能 对 决  ⚔️{RESET}",
            f"{DIM}           {mode_subtitle}{RESET}",
            f"{DIM}{'=' * 48}{RESET}",
            f"  初始: {BOLD}{Player.START_HP}{RESET} HP / {BOLD}{Player.START_MP}{RESET} MP"
            + f" / {BOLD}{Player.START_SKILLS}{RESET} 技能 (上限 {Player.MAX_SKILLS})",
            f"  出招: 第 1–3 回合 {BOLD}1{RESET} 次，第 4+ 回合 {BOLD}2{RESET} 次",
            f"  指令: {CYAN}I{RESET} 敌方情报 | {YELLOW}E{RESET} 战术表情 | {MAGENTA}C{RESET} 聊天 | {RED}Q{RESET} 投降",
            f"  联机: {GREEN}/join{RESET} 申请上场 | {GREEN}/y{RESET} 同意 | {GREEN}/spec{RESET} 观战\n",
            f"{BOLD}技能一览{RESET}",
        ]

        lines.extend(f"  {skill.name}  {DIM}{skill.description}{RESET}" for skill in Skill.all)
        lines.append(f"{DIM}{'-' * 48}{RESET}")
        return "\n".join(lines)

    @staticmethod
    def _build_raw_end_screen(gamestate: GameState, surrender_by=None) -> str:
        if surrender_by == 0:
            banner = f"             {BG_YELLOW}{BLACK}{BOLD}   🏳️ {gamestate.p1.name} 投降 · {gamestate.p2.name} 获胜   {RESET}\n"  # noqa: E501 # fmt: skip
        elif surrender_by == 1:
            banner = f"             {BG_CYAN}{BLACK}{BOLD}   🏳️ {gamestate.p2.name} 投降 · {gamestate.p1.name} 获胜   {RESET}\n"
        elif gamestate.p1.hp == gamestate.p2.hp:
            banner = f"             {BG_WHITE}{BLACK}{BOLD}   🤝 势均力敌 · 平局   {RESET}\n"
        elif gamestate.p1.hp > gamestate.p2.hp:
            banner = f"             {BG_CYAN}{BLACK}{BOLD}   🏆 {gamestate.p1.name} 获得胜利   {RESET}\n"
        else:
            banner = f"             {BG_YELLOW}{BLACK}{BOLD}   🏆 {gamestate.p2.name} 获得胜利   {RESET}\n"

        lines = [
            f"{DIM}{'=' * 52}{RESET}",
            f"{BOLD}                 🏁  对 决 结 束  🏁{RESET}",
            f"{DIM}                 共进行 {gamestate.round_num} / {gamestate.MAX_ROUNDS} 回合{RESET}",
            f"{DIM}{'=' * 52}{RESET}\n",
            banner,
            f"{BOLD}最终战绩{RESET}",
            f"  {CYAN}{gamestate.p1.name:<12}{RESET}"
            + f" 剩余 HP: {BOLD}{max(0, gamestate.p1.hp)}{RESET}   剩余 MP: {BOLD}{gamestate.p1.mp}{RESET}",
            f"  {YELLOW}{gamestate.p2.name:<12}{RESET}"
            + f" 剩余 HP: {BOLD}{max(0, gamestate.p2.hp)}{RESET}   剩余 MP: {BOLD}{gamestate.p2.mp}{RESET}\n",
            f"{DIM}{'-' * 52}{RESET}",
        ]
        return "\n".join(lines)

    def build_end_screen(self, surrender_by=None):
        return self._build_raw_end_screen(self.game, surrender_by)

    @classmethod
    def build_snapshot(cls, snap: GameSnapshot, chat_history=None, show_intel=False):
        gamestate = snap["self"]
        phase = gamestate.phase
        role = snap["viewer_role"]
        spec_cnt = snap.get("spectators_count", 0)
        spec_tag = f"  |  👁️ 观战: {BOLD}{spec_cnt}{RESET}" if spec_cnt > 0 else ""
        q_cnt = snap.get("queue_len", 0)
        q_tag = f" (排队 {q_cnt} 人)" if q_cnt > 1 else ""

        if phase == "lobby":
            lines = [
                cls.build_rules_block(f"最多 {gamestate.MAX_ROUNDS} 回合 · 联机对战室"),
                # , gamestate.p1.name, gamestate.p2.name),
                f"  对战席: {CYAN}{BOLD}{gamestate.p1.name}{RESET}  VS  {YELLOW}{BOLD}{gamestate.p2.name}{RESET}{spec_tag}",
            ]
            if gamestate.last_emote_banner:
                lines.append(f"  {BG_YELLOW}{BLACK}{BOLD} {gamestate.last_emote_banner} {RESET}")
            if snap.get("pending_swap"):
                lines.append(f"  {GREEN}{BOLD}🔔 {snap['pending_swap']} 申请加入对战席！{q_tag}{RESET}")
            if chat_history:
                lines.append(f"{DIM}--- 房间聊天 ---{RESET}")
                for s, txt in chat_history[-6:]:
                    lines.append(f"  {MAGENTA}{s}{RESET}: {txt}")
            lines.append(f"{DIM}{'-' * 52}{RESET}")
            return "\n".join(lines)

        if phase == "ended":
            lines = [
                cls._build_raw_end_screen(
                    gamestate,
                    gamestate.surrender_by,
                ),
                f"  对战席: {CYAN}{BOLD}{gamestate.p1.name}{RESET}  VS  {YELLOW}{BOLD}{gamestate.p2.name}{RESET}{spec_tag}",
            ]
            if snap.get("last_emote_banner"):
                lines.append(f"  {BG_YELLOW}{BLACK}{BOLD} {gamestate.last_emote_banner} {RESET}")
            if snap.get("pending_swap"):
                lines.append(f"  {GREEN}{BOLD}🔔 {snap['pending_swap']} 申请替换上场！{q_tag}{RESET}")
            if chat_history:
                lines.append(f"{DIM}--- 赛后聊天 ---{RESET}")
                for s, txt in chat_history[-6:]:
                    lines.append(f"  {MAGENTA}{s}{RESET}: {txt}")
            lines.append(f"{DIM}{'-' * 52}{RESET}")
            return "\n".join(lines)

        active = gamestate.active_player
        lines = [
            cls._build_raw_header(
                gamestate,
                extra_tag=spec_tag,
            )
        ]
        if gamestate.last_emote_banner:
            lines.append(f"{BG_YELLOW}{BLACK}{BOLD} {gamestate.last_emote_banner} {RESET}")
        if gamestate.last_action_log:
            lines.append(f"{BOLD}{gamestate.last_action_log}{RESET}")
        if gamestate.last_draw and role == active:
            lines.append(f"{CYAN}{BOLD}{gamestate.last_draw}{RESET}")
        if snap.get("pending_swap"):
            lines.append(f"{GREEN}{BOLD}🔔 {snap['pending_swap']} 申请下局替换上场！{q_tag}{RESET}")
        lines.append(f"{DIM}{'-' * 52}{RESET}")

        if role != 2:
            if show_intel:
                lines.append(cls.build_opp_intel_view(gamestate.p2, gamestate.p1))
            else:
                known_cnt = sum(1 for k in gamestate.opp.public_skill_slots if k)
                lines.append(
                    cls.build_skill_slots_interactive(gamestate.p, gamestate.opp)
                    if active == 0
                    else cls.build_skill_slots(gamestate.p)
                )
                lines.append(f"{DIM}敌方情报: 已探明 {known_cnt}/{len(gamestate.opp.skills)} 张 (按 [I] 切换查看){RESET}")
        else:
            lines.extend((
                cls.build_skill_slots_interactive(gamestate.p1, gamestate.p2, f"{gamestate.p1.name} 的技能栏"),
                cls.build_skill_slots_interactive(gamestate.p2, gamestate.p1, f"{gamestate.p2.name} 的技能栏"),
            ))

        if chat_history:
            lines.append(f"{DIM}--- 最近聊天 ---{RESET}")
            for s, txt in chat_history[-4:]:
                lines.append(f"  {MAGENTA}{s}{RESET}: {txt}")
            lines.append(f"{DIM}{'-' * 52}{RESET}")
        return "\n".join(lines)

    def main(self):
        raise NotImplementedError

    @contextmanager
    def main_loop(self):
        while True:
            self.game.reset()
            self.show_intel = False

            self.game_loop()

            yield

            choice = input(f"输入 {BOLD}R{RESET} 再来一局，直接按 {BOLD}Enter{RESET} 返回主菜单: ").strip().lower()
            if choice != "r":
                break

    def game_loop(self):
        while self.game.phase == GamePhase.COMBAT:
            if self.game.active_player == 0:
                self.p1_turn()
            else:
                self.p2_turn()

    def p1_turn(self):
        raise NotImplementedError

    def p2_turn(self):
        raise NotImplementedError


class GameAI(BaseGame):
    def __init__(self, game: GameState | None = None) -> None:
        super().__init__(
            game
            if game is not None
            else GameState(
                Player("玩家 (你)"),
                Player("🤖 AI 对手"),
            )
        )

    def _render_ai(self, emote_cat: str | None = None):
        clear_screen()
        print(render_snapshot(self.game.to_snapshot(0), show_intel=self.show_intel))
        if emote_cat is not None:
            print(build_emote_menu(emote_cat))

    @staticmethod
    def _ai_choose_next_skill(ai: Player, opp: Player, game: GameState, unknown_opp_cnt=0) -> None | int:
        if not ai.skills or game.actions_left <= 0:
            return None

        best_score = evaluate_state(ai.hp, ai.mp, opp.hp, opp.mp, 0, game.round_num, game.max_actions)
        best_first_idx = None
        has_lethal = False

        # 不敢动
        def dfs(remaining_indices, cur_ai_hp, cur_ai_mp, cur_p_hp, cur_p_mp, acts, spent, first_idx, intel_gain):
            nonlocal best_score, best_first_idx, has_lethal
            if spent > 0:
                if cur_p_hp <= 0:
                    has_lethal = True
                score = evaluate_state(
                    cur_ai_hp, cur_ai_mp, cur_p_hp, cur_p_mp, spent, game.round_num, game.max_actions, intel_gain
                )
                if score > best_score:
                    best_score = score
                    best_first_idx = first_idx

            if acts == 0 or cur_p_hp <= 0:
                return

            seen_types = set()
            for idx in remaining_indices:
                sk = ai.skills[idx]
                if sk in (Deck.supply, Deck.spy):
                    continue
                seen_types.add(sk)

                n_ai_hp, n_ai_mp, n_p_hp, n_p_mp = simulate_action(sk, cur_ai_hp, cur_ai_mp, cur_p_hp, cur_p_mp)
                next_rem = [i for i in remaining_indices if i != idx]
                dfs(
                    next_rem,
                    n_ai_hp,
                    n_ai_mp,
                    n_p_hp,
                    n_p_mp,
                    acts - 1,
                    spent + 1,
                    idx if first_idx is None else first_idx,
                    intel_gain,
                )

        dfs(list(range(len(ai.skills))), ai.hp, ai.mp, opp.hp, opp.mp, game.actions_left, 0, None, 0.0)
        if not has_lethal:
            if Deck.spy in ai.skills and (opp.hp <= 2 or unknown_opp_cnt > 0):
                return ai.skills.index(Deck.spy)
            if Deck.supply in ai.skills and len(ai.skills) <= ai.MAX_SKILLS - 2:
                return ai.skills.index(Deck.supply)
        return best_first_idx

    def main(self):
        clear_screen()
        print(self.build_rules_block(f"最多 {self.game.MAX_ROUNDS} 回合 · 挑战智能 AI"))
        input(f"{BOLD}按 Enter 开始...{RESET}")

        with self.main_loop():
            self._render_ai()

    def p1_turn(self):
        self._render_ai()
        if self.show_intel:
            cmd = input().strip()
            if cmd.upper() in ("I", ""):
                self.show_intel = False
            return

        valid = [str(i + 1) for i in range(len(self.game.p1.skills))]
        sk_choice = input(
            f"技能 {BOLD}[1-{len(self.game.p1.skills)}]{RESET}，"
            f"{BOLD}[0]{RESET} 结束，{CYAN}[I]{RESET} 情报，{YELLOW}[E]{RESET} 表情，{RED}[Q]{RESET} 投降: "
        ).strip()
        while sk_choice not in valid and sk_choice.upper() not in ("0", "Q", "I", "E"):
            sk_choice = input(f"{RED}无效输入，请选择 1-{len(self.game.p1.skills)}、0、I、E 或 Q: {RESET}").strip()

        if sk_choice.upper() == "I":
            self.show_intel = True
        elif sk_choice.upper() == "E":
            chosen_emote = pick_emote_local(self._render_ai)
            if chosen_emote:
                self.game.last_emote_banner = f"{self.game.p1.name}: “{chosen_emote}”"
                if random.random() < 0.7:
                    ai_reply = random.choice(list(EMOTE_MAP.values()))
                    self.game.last_emote_banner += f"   |   {self.game.p2.name}: “{ai_reply}”"
        elif sk_choice.upper() == "Q":
            self.game.surrender(0)
        elif sk_choice == "0":
            self.game.end_turn()
        else:
            self.game.apply_skill(int(sk_choice) - 1)

    def p2_turn(self):
        self.show_intel = False
        self._render_ai()
        print(f"{YELLOW}🤖 AI 正在思考策略...{RESET}")
        time.sleep(0.85)
        unk = sum(1 for k in self.game.p1.public_skill_slots if not k)
        idx = self._ai_choose_next_skill(
            self.game.p2,
            self.game.p1,
            self.game,
            unknown_opp_cnt=unk,
        )
        if idx is None:
            self.game.end_turn()
        else:
            self.game.apply_skill(idx)
            if random.random() < 0.25:
                self.game.last_emote_banner = f"{self.game.p2.name}: “{random.choice(list(EMOTE_MAP.values()))}”"
            self._render_ai()
            print(f"{YELLOW}🤖 AI 行动中...{RESET}")
            time.sleep(0.7)


class GameLocal(BaseGame): ...


class GameLAN(BaseGame): ...
