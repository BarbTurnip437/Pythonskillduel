import json
import os
import queue
import random
import socket
import sys
import threading
import time

os.system("")

DEFAULT_PORT = 5555
DEFAULT_CHAT_PORT = DEFAULT_PORT + 1

MAX_ROUNDS = 12
MAX_HP = 25
MAX_MP = 12
START_HP = 20
START_MP = 1
START_SKILLS = 4
MAX_SKILLS = 9

BOLD = "\033[1m"
DIM = "\033[90m"
BLACK = "\033[30m"
WHITE = "\033[97m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
RED = "\033[91m"
MAGENTA = "\033[95m"

BG_BLACK = "\033[40m"
BG_CYAN = "\033[46m"
BG_YELLOW = "\033[43m"
BG_WHITE = "\033[47m"

RESET = f"\033[0m{BG_BLACK}{WHITE}"

SKILLS = {
    "⚔️ 攻击": "造成等同于当前 MP 的伤害 (1~12点，不消耗MP)",
    "💥 重击": "造成当前 MP + 3 点伤害 (4~15点，高额终结技)",
    "⚡ 冲击": "无视当前 MP，直接造成固定 5 点伤害 (前期强势)",
    "📜 计划": "立即额外提升 3 点 MP (上限12，强化后续技能)",
    "💚 治疗": "回复 当前MP÷2 + 2 点 HP (2~8点，上限25)",
    "💣 爆破": "造成 当前MP÷2 点伤害(至少1点) 并回复等量 HP",
    "🌀 掠夺": "从对手处偷取最多 2 点 MP 化为己用 (此消彼长)",
    "🎁 补给": "随机抽取 2 个新技能加入技能栏 (不消耗出招次数)",
}
SKILL_NAMES = list(SKILLS.keys())


def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def clear_screen():
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")
        print(f"{BG_BLACK}{WHITE}\033[3J\033[2J\033[H", end="", flush=True)
    else:
        print(f"{BG_BLACK}{WHITE}" + ("\n" * 50), end="", flush=True)


def get_max_actions(round_num):
    return min(3, (round_num - 1) // 2 + 1)


def draw_skill():
    return random.choice(SKILL_NAMES)


def get_live_preview(skill_name, my_mp):
    if skill_name == "⚔️ 攻击":
        return f"→ {BOLD}{my_mp} 伤{RESET}"
    elif skill_name == "💥 重击":
        return f"→ {BOLD}{my_mp + 3} 伤{RESET}"
    elif skill_name == "⚡ 冲击":
        return f"→ {BOLD}5 伤{RESET}"
    elif skill_name == "📜 计划":
        gain = min(3, MAX_MP - my_mp)
        return f"→ {BOLD}+{gain} MP{RESET}"
    elif skill_name == "💚 治疗":
        heal = (my_mp // 2) + 2
        return f"→ {BOLD}+{heal} HP{RESET}"
    elif skill_name == "💣 爆破":
        val = max(1, my_mp // 2)
        return f"→ {BOLD}{val} 伤 / +{val} HP{RESET}"
    elif skill_name == "🌀 掠夺":
        return f"→ {BOLD}偷 2 MP{RESET}"
    elif skill_name == "🎁 补给":
        return f"→ {BOLD}+2 技能 (免费){RESET}"
    return ""


def build_header(round_num, active_player, p1_hp, p1_mp, p2_hp, p2_mp, p1_name="玩家 1", p2_name="玩家 2", actions_left=None, max_actions=None):
    turn_badge = (
        f"{BG_CYAN}{BLACK}{BOLD} {p1_name} {RESET}"
        if active_player == 0
        else f"{BG_YELLOW}{BLACK}{BOLD} {p2_name} {RESET}"
    )
    action_info = (
        f"  |  剩余出招: {BOLD}{actions_left}/{max_actions}{RESET}"
        if actions_left is not None
        else ""
    )
    lines = [
        f"{DIM}{'=' * 56}{RESET}",
        f"{BOLD}第 {round_num}/{MAX_ROUNDS} 回合{RESET}  |  当前行动: {turn_badge}{action_info}",
        f"{DIM}{'=' * 56}{RESET}",
        f"  {CYAN}{p1_name:<10}{RESET} HP: {BOLD}{p1_hp}{RESET}/{MAX_HP}   MP: {BOLD}{p1_mp}{RESET}/{MAX_MP}",
        f"  {YELLOW}{p2_name:<10}{RESET} HP: {BOLD}{p2_hp}{RESET}/{MAX_HP}   MP: {BOLD}{p2_mp}{RESET}/{MAX_MP}",
        f"{DIM}{'-' * 56}{RESET}",
    ]
    return "\n".join(lines)


def build_skill_slots(skills, my_mp):
    lines = [f"{BOLD}你的技能栏 ({len(skills)}/{MAX_SKILLS}):{RESET}"]
    if not skills:
        lines.append(f"  {DIM}(暂无技能){RESET}")
    else:
        for row_start in range(0, len(skills), 3):
            cells = [
                f"{BOLD}[{idx + 1}]{RESET} {skills[idx]}"
                for idx in range(row_start, min(row_start + 3, len(skills)))
            ]
            lines.append("  " + "    ".join(cells))

    unique_in_hand = list(dict.fromkeys(skills))
    if unique_in_hand:
        lines.append(f"{DIM}{'-' * 56}{RESET}")
        lines.append(f"{BOLD}手牌技能详情 {DIM}(括号内为当前 {my_mp} MP 下的实际效果){RESET}:")
        for sk in unique_in_hand:
            lines.append(f"  {sk}  {DIM}{SKILLS[sk]}{RESET} {get_live_preview(sk, my_mp)}")

    lines.append(f"{DIM}{'-' * 56}{RESET}")
    return "\n".join(lines)


def build_rules_block(mode_subtitle, p1_label="玩家 1", p2_label="玩家 2"):
    lines = [
        f"{DIM}{'=' * 56}{RESET}",
        f"{BOLD}              ⚔️  随 机 技 能 对 决  ⚔️{RESET}",
        f"{DIM}               {mode_subtitle}{RESET}",
        f"{DIM}{'=' * 56}{RESET}\n",
        f"{BOLD}初始状态 (双方相同){RESET}",
        f"  {CYAN}{p1_label:<12}{RESET} HP: {BOLD}{START_HP}{RESET}/{MAX_HP}   MP: {BOLD}{START_MP}{RESET}/{MAX_MP}   初始 {START_SKILLS} 技能",
        f"  {YELLOW}{p2_label:<12}{RESET} HP: {BOLD}{START_HP}{RESET}/{MAX_HP}   MP: {BOLD}{START_MP}{RESET}/{MAX_MP}   初始 {START_SKILLS} 技能\n",
        f"{BOLD}核心规则{RESET}",
        f"  1. {BOLD}随机先手:{RESET} 每局开始随机决定先攻方",
        f"  2. {BOLD}自动获取:{RESET} 首回合获得 {START_SKILLS} 个技能，每回合开始自动抽 1 个 (上限 {MAX_SKILLS} 个)",
        f"  3. {BOLD}回合连击:{RESET} 第 1–2 回合可用 {BOLD}1{RESET} 个技能，第 3–4 回合可用 {BOLD}2{RESET} 个，第 5+ 回合可用 {BOLD}3{RESET} 个",
        f"  4. {BOLD}联机聊天:{RESET} 轮到出招时输入 {MAGENTA}C{RESET} 进聊天；准备、等待与赛后界面直接打字回车即聊天",
        f"  5. {BOLD}投降与退出:{RESET} AI 与联机对战中输入 {RED}Q{RESET} 投降；非出招时客机输入 {RED}/quit{RESET} 返回主菜单\n",
        f"{BOLD}技能池详细说明{RESET}",
    ]
    for name, desc in SKILLS.items():
        lines.append(f"  {name}  {DIM}- {desc}{RESET}")
    lines.append(f"\n{DIM}{'-' * 56}{RESET}")
    return "\n".join(lines)


def build_end_screen(p1_hp, p1_mp, p2_hp, p2_mp, round_num, p1_name="玩家 1", p2_name="玩家 2", surrender_by=None):
    if surrender_by == 0:
        banner = f"                 {BG_YELLOW}{BLACK}{BOLD}   🏳️ {p1_name} 投降 · {p2_name} 获胜   {RESET}\n"
    elif surrender_by == 1:
        banner = f"                 {BG_CYAN}{BLACK}{BOLD}   🏳️ {p2_name} 投降 · {p1_name} 获胜   {RESET}\n"
    elif p1_hp == p2_hp:
        banner = f"                 {BG_WHITE}{BLACK}{BOLD}   🤝 势均力敌 · 平局   {RESET}\n"
    elif p1_hp > p2_hp:
        banner = f"                 {BG_CYAN}{BLACK}{BOLD}   🏆 {p1_name} 获得胜利   {RESET}\n"
    else:
        banner = f"                 {BG_YELLOW}{BLACK}{BOLD}   🏆 {p2_name} 获得胜利   {RESET}\n"

    lines = [
        f"{DIM}{'=' * 56}{RESET}",
        f"{BOLD}                   🏁  对 决 结 束  🏁{RESET}",
        f"{DIM}                   共进行 {round_num} / {MAX_ROUNDS} 回合{RESET}",
        f"{DIM}{'=' * 56}{RESET}\n",
        banner,
        f"{BOLD}最终战绩{RESET}",
        f"  {CYAN}{p1_name:<10}{RESET} 剩余 HP: {BOLD}{max(0, p1_hp)}{RESET}   剩余 MP: {BOLD}{p1_mp}{RESET}",
        f"  {YELLOW}{p2_name:<10}{RESET} 剩余 HP: {BOLD}{max(0, p2_hp)}{RESET}   剩余 MP: {BOLD}{p2_mp}{RESET}\n",
        f"{DIM}{'-' * 56}{RESET}",
    ]
    return "\n".join(lines)


def use_skill(skill_name, my_hp, my_mp, opp_hp, opp_mp, my_skills):
    if skill_name == "⚔️ 攻击":
        opp_hp -= my_mp
    elif skill_name == "💥 重击":
        opp_hp -= my_mp + 3
    elif skill_name == "⚡ 冲击":
        opp_hp -= 5
    elif skill_name == "📜 计划":
        my_mp += min(3, MAX_MP - my_mp)
    elif skill_name == "💚 治疗":
        heal = (my_mp // 2) + 2
        my_hp += min(heal, MAX_HP - my_hp)
    elif skill_name == "💣 爆破":
        dmg = max(1, my_mp // 2)
        opp_hp -= dmg
        my_hp += min(dmg, MAX_HP - my_hp)
    elif skill_name == "🌀 掠夺":
        stolen = min(2, opp_mp)
        opp_mp -= stolen
        my_mp += min(stolen, MAX_MP - my_mp)
    elif skill_name == "🎁 补给":
        for _ in range(2):
            if len(my_skills) >= MAX_SKILLS:
                break
            my_skills.append(draw_skill())
    return my_hp, my_mp, opp_hp, opp_mp


def simulate_action(skill_name, ai_hp, ai_mp, p_hp, p_mp):
    if skill_name == "⚔️ 攻击":
        p_hp -= ai_mp
    elif skill_name == "💥 重击":
        p_hp -= ai_mp + 3
    elif skill_name == "⚡ 冲击":
        p_hp -= 5
    elif skill_name == "📜 计划":
        ai_mp += min(3, MAX_MP - ai_mp)
    elif skill_name == "💚 治疗":
        ai_hp += min((ai_mp // 2) + 2, MAX_HP - ai_hp)
    elif skill_name == "💣 爆破":
        dmg = max(1, ai_mp // 2)
        p_hp -= dmg
        ai_hp += min(dmg, MAX_HP - ai_hp)
    elif skill_name == "🌀 掠夺":
        stolen = min(2, p_mp)
        p_mp -= stolen
        ai_mp += min(stolen, MAX_MP - ai_mp)
    return ai_hp, ai_mp, p_hp, p_mp


def evaluate_state(ai_hp, ai_mp, p_hp, p_mp, cards_spent, round_num, max_actions):
    if p_hp <= 0:
        return 10000.0 - cards_spent

    rounds_left = MAX_ROUNDS - round_num
    hp_weight = 3.2 if ai_hp <= 9 else (2.3 if ai_hp <= 15 else 1.6)
    opp_hp_weight = 2.6 if p_hp <= 10 else 2.0
    mp_weight = max(0.2, min(1.8, rounds_left * 0.25))

    card_cost = 3.8 if max_actions == 1 else (3.1 if max_actions == 2 else 2.5)
    if round_num >= MAX_ROUNDS - 1:
        card_cost = 0.5

    return (
        ai_hp * hp_weight
        - p_hp * opp_hp_weight
        + (ai_mp - p_mp * 0.7) * mp_weight
        - cards_spent * card_cost
    )


def ai_choose_next_skill(ai_skills, ai_hp, ai_mp, p_hp, p_mp, actions_left, round_num, max_actions):
    if not ai_skills or actions_left <= 0:
        return None

    if "🎁 补给" in ai_skills and len(ai_skills) <= MAX_SKILLS - 1:
        return ai_skills.index("🎁 补给")

    best_score = evaluate_state(ai_hp, ai_mp, p_hp, p_mp, 0, round_num, max_actions)
    best_first_idx = None

    def dfs(remaining_indices, cur_ai_hp, cur_ai_mp, cur_p_hp, cur_p_mp, acts, spent, first_idx):
        nonlocal best_score, best_first_idx
        if spent > 0:
            score = evaluate_state(cur_ai_hp, cur_ai_mp, cur_p_hp, cur_p_mp, spent, round_num, max_actions)
            if score > best_score:
                best_score = score
                best_first_idx = first_idx

        if acts == 0 or cur_p_hp <= 0:
            return

        seen_types = set()
        for idx in remaining_indices:
            sk = ai_skills[idx]
            if sk == "🎁 补给" or sk in seen_types:
                continue
            seen_types.add(sk)

            n_ai_hp, n_ai_mp, n_p_hp, n_p_mp = simulate_action(
                sk, cur_ai_hp, cur_ai_mp, cur_p_hp, cur_p_mp
            )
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
            )

    dfs(list(range(len(ai_skills))), ai_hp, ai_mp, p_hp, p_mp, actions_left, 0, None)
    return best_first_idx


def run_ai_mode():
    clear_screen()
    print(build_rules_block(f"最多 {MAX_ROUNDS} 回合 · 挑战智能 AI", "玩家 (你)", "🤖 AI 对手"))
    input(f"{BOLD}按 Enter 键开始对决...{RESET}")

    while True:
        p1_hp, p1_mp = START_HP, START_MP
        ai_hp, ai_mp = START_HP, START_MP
        p1_skills = random.choices(SKILL_NAMES, k=START_SKILLS)
        ai_skills = random.choices(SKILL_NAMES, k=START_SKILLS)

        first_player = random.choice([0, 1])
        player = first_player
        turns_played = 0
        surrender_by = None
        first_label = f"{CYAN}{BOLD}玩家 (你){RESET}" if first_player == 0 else f"{YELLOW}{BOLD}🤖 AI 对手{RESET}"

        while True:
            round_num = (turns_played // 2) + 1
            max_actions = get_max_actions(round_num)
            coin_banner = f"🎲 {BOLD}随机先手:{RESET} 本局由 {first_label} 先攻！\n{DIM}{'-' * 56}{RESET}" if turns_played == 0 else ""

            if player == 0:
                if len(p1_skills) < MAX_SKILLS:
                    drawn = draw_skill()
                    p1_skills.append(drawn)
                    draw_notice = f"✨ {BOLD}本回合获得:{RESET} {CYAN}{BOLD}{drawn}{RESET}"
                else:
                    draw_notice = f"{DIM}⚠️ 技能栏已满 ({MAX_SKILLS}/{MAX_SKILLS})，本回合未抽取新技能{RESET}"

                actions_left = max_actions
                first_prompt = True
                while actions_left > 0 and p1_skills and p1_hp > 0 and ai_hp > 0:
                    clear_screen()
                    print(build_header(round_num, 0, p1_hp, p1_mp, ai_hp, ai_mp, "玩家 (你)", "🤖 AI 对手", actions_left, max_actions))
                    if coin_banner:
                        print(coin_banner)
                    if first_prompt:
                        print(draw_notice)
                        print(f"{DIM}{'-' * 56}{RESET}")
                        first_prompt = False
                    print(build_skill_slots(p1_skills, p1_mp))

                    valid_choices = [str(i + 1) for i in range(len(p1_skills))]
                    sk_choice = input(
                        f"选择技能 {BOLD}[1-{len(p1_skills)}]{RESET}，{BOLD}[0]{RESET} 结束回合，{RED}{BOLD}[Q]{RESET} 投降: "
                    ).strip()
                    while sk_choice not in valid_choices and sk_choice.upper() not in ("0", "Q"):
                        sk_choice = input(f"{RED}输入无效，请选择 1-{len(p1_skills)}、0 结束回合或 Q 投降: {RESET}").strip()

                    if sk_choice.upper() == "Q":
                        surrender_by = 0
                        p1_hp = 0
                        break

                    if sk_choice == "0":
                        break

                    chosen_skill = p1_skills.pop(int(sk_choice) - 1)
                    p1_hp, p1_mp, ai_hp, ai_mp = use_skill(
                        chosen_skill, p1_hp, p1_mp, ai_hp, ai_mp, p1_skills
                    )
                    if chosen_skill != "🎁 补给":
                        actions_left -= 1

                if surrender_by is not None:
                    break

                p1_mp = min(MAX_MP, p1_mp + 1)
            else:
                if len(ai_skills) < MAX_SKILLS:
                    ai_skills.append(draw_skill())

                actions_left = max_actions
                clear_screen()
                print(build_header(round_num, 1, p1_hp, p1_mp, ai_hp, ai_mp, "玩家 (你)", "🤖 AI 对手", actions_left, max_actions))
                if coin_banner:
                    print(coin_banner)
                print(build_skill_slots(p1_skills, p1_mp))
                print(f"{YELLOW}🤖 AI 正在思考策略...{RESET}")
                time.sleep(0.9)

                while actions_left > 0 and ai_skills and p1_hp > 0 and ai_hp > 0:
                    chosen_idx = ai_choose_next_skill(
                        ai_skills, ai_hp, ai_mp, p1_hp, p1_mp, actions_left, round_num, max_actions
                    )
                    if chosen_idx is None:
                        break

                    chosen_skill = ai_skills.pop(chosen_idx)
                    ai_hp, ai_mp, p1_hp, p1_mp = use_skill(
                        chosen_skill, ai_hp, ai_mp, p1_hp, p1_mp, ai_skills
                    )
                    if chosen_skill != "🎁 补给":
                        actions_left -= 1

                    clear_screen()
                    print(build_header(round_num, 1, p1_hp, p1_mp, ai_hp, ai_mp, "玩家 (你)", "🤖 AI 对手", actions_left, max_actions))
                    print(build_skill_slots(p1_skills, p1_mp))
                    print(f"{YELLOW}🤖 AI 行动中...{RESET}")
                    time.sleep(0.75)

                ai_mp = min(MAX_MP, ai_mp + 1)

            turns_played += 1
            if p1_hp <= 0 or ai_hp <= 0 or turns_played >= MAX_ROUNDS * 2:
                break
            player = 1 - player

        clear_screen()
        print(build_end_screen(p1_hp, p1_mp, ai_hp, ai_mp, round_num, "玩家 (你)", "🤖 AI 对手", surrender_by=surrender_by))
        choice = input(f"输入 {BOLD}R{RESET} 再来一局，直接按 {BOLD}Enter{RESET} 返回主菜单: ").strip().lower()
        if choice != "r":
            break


def run_local_2p_mode():
    clear_screen()
    print(build_rules_block(f"最多 {MAX_ROUNDS} 回合 · 同屏双人对决"))
    input(f"{BOLD}按 Enter 键开始对决...{RESET}")

    while True:
        p1_hp, p1_mp = START_HP, START_MP
        p2_hp, p2_mp = START_HP, START_MP
        p1_skills = random.choices(SKILL_NAMES, k=START_SKILLS)
        p2_skills = random.choices(SKILL_NAMES, k=START_SKILLS)

        first_player = random.choice([0, 1])
        player = first_player
        turns_played = 0
        first_label = f"{CYAN}{BOLD}玩家 1{RESET}" if first_player == 0 else f"{YELLOW}{BOLD}玩家 2{RESET}"

        while True:
            round_num = (turns_played // 2) + 1
            turn_color = CYAN if player == 0 else YELLOW
            p_name = "玩家 1" if player == 0 else "玩家 2"
            my_skills = p1_skills if player == 0 else p2_skills
            max_actions = get_max_actions(round_num)

            clear_screen()
            print(build_header(round_num, player, p1_hp, p1_mp, p2_hp, p2_mp))
            if turns_played == 0:
                print(f"🎲 {BOLD}随机先手:{RESET} 本局由 {first_label} 先攻！")
                print(f"{DIM}{'-' * 56}{RESET}")
            input(f"请将屏幕交给 {turn_color}{BOLD}{p_name}{RESET}，准备好后按 {BOLD}Enter{RESET} 查看手牌...")

            if len(my_skills) < MAX_SKILLS:
                drawn = draw_skill()
                my_skills.append(drawn)
                draw_notice = f"✨ {BOLD}本回合获得:{RESET} {turn_color}{BOLD}{drawn}{RESET}"
            else:
                draw_notice = f"{DIM}⚠️ 技能栏已满 ({MAX_SKILLS}/{MAX_SKILLS})，本回合未抽取新技能{RESET}"

            actions_left = max_actions
            first_prompt = True
            while actions_left > 0 and my_skills and p1_hp > 0 and p2_hp > 0:
                my_mp = p1_mp if player == 0 else p2_mp
                clear_screen()
                print(build_header(round_num, player, p1_hp, p1_mp, p2_hp, p2_mp, actions_left=actions_left, max_actions=max_actions))
                if first_prompt:
                    print(draw_notice)
                    print(f"{DIM}{'-' * 56}{RESET}")
                    first_prompt = False
                print(build_skill_slots(my_skills, my_mp))

                valid_choices = [str(i + 1) for i in range(len(my_skills))]
                sk_choice = input(
                    f"选择要使用的技能 {BOLD}[1-{len(my_skills)}]{RESET}，或输入 {BOLD}[0]{RESET} 结束回合: "
                ).strip()
                while sk_choice not in valid_choices and sk_choice != "0":
                    sk_choice = input(f"{RED}输入无效，请选择 1-{len(my_skills)} 或 0 结束回合: {RESET}").strip()

                if sk_choice == "0":
                    break

                chosen_skill = my_skills.pop(int(sk_choice) - 1)
                if player == 0:
                    p1_hp, p1_mp, p2_hp, p2_mp = use_skill(
                        chosen_skill, p1_hp, p1_mp, p2_hp, p2_mp, p1_skills
                    )
                else:
                    p2_hp, p2_mp, p1_hp, p1_mp = use_skill(
                        chosen_skill, p2_hp, p2_mp, p1_hp, p1_mp, p2_skills
                    )

                if chosen_skill != "🎁 补给":
                    actions_left -= 1

            if player == 0:
                p1_mp = min(MAX_MP, p1_mp + 1)
            else:
                p2_mp = min(MAX_MP, p2_mp + 1)

            turns_played += 1
            if p1_hp <= 0 or p2_hp <= 0 or turns_played >= MAX_ROUNDS * 2:
                break
            player = 1 - player

        clear_screen()
        print(build_end_screen(p1_hp, p1_mp, p2_hp, p2_mp, round_num))
        choice = input(f"输入 {BOLD}R{RESET} 再来一局，直接按 {BOLD}Enter{RESET} 返回主菜单: ").strip().lower()
        if choice != "r":
            break


class RemoteClient:
    def __init__(self, conn):
        self.conn = conn
        self.rfile = conn.makefile("r", encoding="utf-8")
        self.msg_queue = queue.Queue()
        self.on_chat = None
        self.closed = threading.Event()
        threading.Thread(target=self._recv_loop, daemon=True).start()

    def _recv_loop(self):
        try:
            for line in self.rfile:
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except Exception:
                    continue
                t = msg.get("type")
                if t == "chat":
                    if self.on_chat:
                        try:
                            self.on_chat(str(msg.get("text", "")))
                        except Exception:
                            pass
                elif t == "surrender":
                    self.msg_queue.put("__SURRENDER__")
                elif t == "input":
                    self.msg_queue.put(str(msg.get("value", "")))
        except Exception:
            pass
        self.msg_queue.put(None)
        self.closed.set()

    def send_raw(self, obj):
        self.conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))

    def send_screen(self, screen_text, prompt=None):
        self.send_raw({"type": "screen", "screen": screen_text, "prompt": prompt})

    def send_chat(self, text):
        self.send_raw({"type": "chat", "text": text})

    def send_close(self, reason="房主已结束联机对局。"):
        try:
            self.send_raw({"type": "close", "reason": reason})
        except Exception:
            pass

    def ask(self, screen_text, prompt, on_chat=None, host_can_chat=False):
        if on_chat is not None:
            self.on_chat = on_chat
        self.send_screen(screen_text, prompt)
        if not host_can_chat:
            val = self.msg_queue.get()
        else:
            val = self._wait_with_host_chat()
        if val is None:
            raise ConnectionError("玩家 2 已断开连接。")
        return val

    def _wait_with_host_chat(self):
        try:
            import select as _sel
            has_select = True
        except Exception:
            has_select = False
        while True:
            try:
                v = self.msg_queue.get_nowait()
                return v
            except queue.Empty:
                pass
            if self.closed.is_set():
                return None
            if has_select:
                try:
                    r, _, _ = _sel.select([sys.stdin], [], [], 0.15)
                except Exception:
                    r = []
                if r:
                    try:
                        line = sys.stdin.readline().rstrip("\n")
                    except Exception:
                        line = ""
                    if line.strip().upper() == "Q":
                        return "__HOST_SURRENDER__"
                    if line.strip():
                        try:
                            self.send_chat(line)
                        except Exception:
                            pass
                        sys.stdout.write(f"\r\033[2K{MAGENTA}[聊天] 我: {line}{RESET}\n")
                        sys.stdout.flush()
                    continue
            else:
                time.sleep(0.15)


def prompt_port(default_port=DEFAULT_PORT):
    while True:
        raw = input(f"请输入端口号 {DIM}(直接回车使用默认){RESET}: ").strip()
        if not raw:
            return default_port
        if raw.isdigit() and 1 <= int(raw) <= 65535:
            return int(raw)
        print(f"{RED}端口号无效，请输入 1–65535 之间的数字。{RESET}")


def play_online_match(p2: RemoteClient):
    p1_hp, p1_mp = START_HP, START_MP
    p2_hp, p2_mp = START_HP, START_MP
    p1_skills = random.choices(SKILL_NAMES, k=START_SKILLS)
    p2_skills = random.choices(SKILL_NAMES, k=START_SKILLS)

    first_player = random.choice([0, 1])
    player = first_player
    turns_played = 0
    surrender_by = None
    first_label = f"{CYAN}{BOLD}玩家 1{RESET}" if first_player == 0 else f"{YELLOW}{BOLD}玩家 2{RESET}"

    def host_on_chat(text):
        sys.stdout.write(f"\r\033[2K{MAGENTA}[聊天] 玩家 2: {text}{RESET}\n")
        sys.stdout.flush()

    p2.on_chat = host_on_chat

    def host_input_with_chat(prompt_text, screen_text):
        while True:
            if p2.closed.is_set():
                raise ConnectionError("玩家 2 已断开连接。")
            try:
                queued = p2.msg_queue.get_nowait()
                if queued is None:
                    raise ConnectionError("玩家 2 已断开连接。")
                if queued == "__SURRENDER__":
                    return "__P2_SURRENDER__"
            except queue.Empty:
                pass

            val = input(prompt_text).strip()
            if val.upper() == "C":
                chat_text = input(f"{MAGENTA}聊天消息 (回车取消): {RESET}")
                if chat_text.strip():
                    p2.send_chat(chat_text)
                    print(f"{MAGENTA}[聊天] 我: {chat_text}{RESET}")
                clear_screen()
                print(screen_text)
                continue
            return val

    while True:
        round_num = (turns_played // 2) + 1
        turn_color = CYAN if player == 0 else YELLOW
        my_skills = p1_skills if player == 0 else p2_skills
        max_actions = get_max_actions(round_num)

        if len(my_skills) < MAX_SKILLS:
            drawn = draw_skill()
            my_skills.append(drawn)
            draw_notice = f"✨ {BOLD}本回合获得:{RESET} {turn_color}{BOLD}{drawn}{RESET}"
        else:
            draw_notice = f"{DIM}⚠️ 技能栏已满 ({MAX_SKILLS}/{MAX_SKILLS})，本回合未抽取新技能{RESET}"

        actions_left = max_actions
        first_prompt = True

        while actions_left > 0 and my_skills and p1_hp > 0 and p2_hp > 0 and surrender_by is None:
            coin_banner = f"🎲 {BOLD}随机先手:{RESET} 本局由 {first_label} 先攻！\n{DIM}{'-' * 56}{RESET}" if turns_played == 0 else ""

            if player == 0:
                p2_wait = build_header(round_num, 0, p1_hp, p1_mp, p2_hp, p2_mp, actions_left=actions_left, max_actions=max_actions)
                if coin_banner:
                    p2_wait += f"\n{coin_banner}"
                p2_wait += "\n" + build_skill_slots(p2_skills, p2_mp) + f"\n{CYAN}⏳ 正在等待玩家 1 出招...{RESET}"
                p2_wait += f"\n{DIM}(直接打字回车聊天；输入 Q 投降；输入 /quit 退出房间回主页){RESET}"
                p2.send_screen(p2_wait, None)

                p1_screen = build_header(round_num, 0, p1_hp, p1_mp, p2_hp, p2_mp, actions_left=actions_left, max_actions=max_actions)
                if coin_banner:
                    p1_screen += f"\n{coin_banner}"
                if first_prompt:
                    p1_screen += f"\n{draw_notice}\n{DIM}{'-' * 56}{RESET}"
                    first_prompt = False
                p1_screen += "\n" + build_skill_slots(p1_skills, p1_mp) + f"\n{DIM}输入 C 聊天  |  输入 Q 投降{RESET}"

                valid_choices = [str(i + 1) for i in range(len(p1_skills))]
                prompt = f"选择技能 {BOLD}[1-{len(p1_skills)}]{RESET}，{BOLD}[0]{RESET} 结束，{MAGENTA}[C]{RESET} 聊天，{RED}{BOLD}[Q]{RESET} 投降: "
                clear_screen()
                print(p1_screen)
                sk_choice = host_input_with_chat(prompt, p1_screen)
                while sk_choice not in valid_choices and sk_choice.upper() not in ("0", "Q") and sk_choice != "__P2_SURRENDER__":
                    clear_screen()
                    print(p1_screen)
                    sk_choice = host_input_with_chat(
                        f"{RED}输入无效，请选择 1-{len(p1_skills)}、0 结束、C 聊天或 Q 投降: {RESET}", p1_screen
                    )

                if sk_choice == "__P2_SURRENDER__":
                    surrender_by = 1
                    p2_hp = 0
                    break
                if sk_choice.upper() == "Q":
                    surrender_by = 0
                    p1_hp = 0
                    break
            else:
                p1_wait = build_header(round_num, 1, p1_hp, p1_mp, p2_hp, p2_mp, actions_left=actions_left, max_actions=max_actions)
                if coin_banner:
                    p1_wait += f"\n{coin_banner}"
                p1_wait += "\n" + build_skill_slots(p1_skills, p1_mp) + f"\n{YELLOW}⏳ 正在等待玩家 2 出招...{RESET}"
                p1_wait += f"\n{DIM}(直接打字回车聊天；输入 Q 投降；客机聊天会实时显示){RESET}"
                clear_screen()
                print(p1_wait)

                p2_screen = build_header(round_num, 1, p1_hp, p1_mp, p2_hp, p2_mp, actions_left=actions_left, max_actions=max_actions)
                if coin_banner:
                    p2_screen += f"\n{coin_banner}"
                if first_prompt:
                    p2_screen += f"\n{draw_notice}\n{DIM}{'-' * 56}{RESET}"
                    first_prompt = False
                p2_screen += "\n" + build_skill_slots(p2_skills, p2_mp) + f"\n{DIM}输入 C 聊天  |  输入 Q 投降{RESET}"

                valid_choices = [str(i + 1) for i in range(len(p2_skills))]
                prompt = f"选择技能 {BOLD}[1-{len(p2_skills)}]{RESET}，{BOLD}[0]{RESET} 结束，{MAGENTA}[C]{RESET} 聊天，{RED}{BOLD}[Q]{RESET} 投降: "
                sk_choice = p2.ask(p2_screen, prompt, on_chat=host_on_chat, host_can_chat=True)
                while sk_choice not in valid_choices and sk_choice.upper() not in ("0", "Q") and sk_choice not in ("__SURRENDER__", "__HOST_SURRENDER__"):
                    sk_choice = p2.ask(
                        p2_screen,
                        f"{RED}输入无效，请选择 1-{len(p2_skills)}、0 结束、C 聊天或 Q 投降: {RESET}",
                        on_chat=host_on_chat,
                        host_can_chat=True,
                    )

                if sk_choice == "__HOST_SURRENDER__":
                    surrender_by = 0
                    p1_hp = 0
                    break
                if sk_choice == "__SURRENDER__" or sk_choice.upper() == "Q":
                    surrender_by = 1
                    p2_hp = 0
                    break

            if sk_choice == "0":
                break

            chosen_skill = my_skills.pop(int(sk_choice) - 1)
            if player == 0:
                p1_hp, p1_mp, p2_hp, p2_mp = use_skill(
                    chosen_skill, p1_hp, p1_mp, p2_hp, p2_mp, p1_skills
                )
            else:
                p2_hp, p2_mp, p1_hp, p1_mp = use_skill(
                    chosen_skill, p2_hp, p2_mp, p1_hp, p1_mp, p2_skills
                )

            if chosen_skill != "🎁 补给":
                actions_left -= 1

        if surrender_by is not None:
            break

        if player == 0:
            p1_mp = min(MAX_MP, p1_mp + 1)
        else:
            p2_mp = min(MAX_MP, p2_mp + 1)

        turns_played += 1
        if p1_hp <= 0 or p2_hp <= 0 or turns_played >= MAX_ROUNDS * 2:
            break
        player = 1 - player

    end_screen = build_end_screen(p1_hp, p1_mp, p2_hp, p2_mp, round_num, surrender_by=surrender_by)
    p2.send_screen(
        end_screen + f"\n{CYAN}💬 赛后聊天室（打字回车聊天；输入 /quit 或 Q 退出房间回主页）{RESET}",
        None,
    )

    end_prompt = f"输入 {BOLD}R{RESET} 再来一局，直接打字回车聊天，或输入 {RED}{BOLD}Q{RESET} 关闭房间回主页: "

    def post_game_on_chat(text):
        sys.stdout.write(f"\r\033[2K{MAGENTA}[聊天] 玩家 2: {text}{RESET}\n")
        sys.stdout.write(end_prompt)
        sys.stdout.flush()

    p2.on_chat = post_game_on_chat

    clear_screen()
    print(end_screen)
    print(f"{CYAN}💬 已进入赛后聊天室（输入 R 开新局 / 输入 Q 关闭房间回主页 / 输入其他文字聊天）{RESET}\n")

    while True:
        if p2.closed.is_set():
            raise ConnectionError("玩家 2 已离开房间。")
        try:
            q_item = p2.msg_queue.get_nowait()
            if q_item is None:
                raise ConnectionError("玩家 2 已离开房间。")
        except queue.Empty:
            pass

        cmd = input(end_prompt).strip()
        if cmd.lower() == "r":
            return True
        if cmd.lower() == "q":
            return False
        if cmd:
            p2.send_chat(cmd)
            print(f"{MAGENTA}[聊天] 我: {cmd}{RESET}")


def run_host_mode():
    local_ip = get_local_ip()
    clear_screen()
    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}          ⚔️  随机技能对决 · 创建联机房间  ⚔️{RESET}")
    print(f"{DIM}{'=' * 56}{RESET}\n")
    print(f"  本机 IP: {CYAN}{BOLD}{local_ip}{RESET}")
    port = prompt_port(DEFAULT_PORT)

    clear_screen()
    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}          ⚔️  随机技能对决 · 等待玩家加入  ⚔️{RESET}")
    print(f"{DIM}{'=' * 56}{RESET}\n")
    print(f"  房间 IP 地址: {CYAN}{BOLD}{local_ip}{RESET}")
    print(f"  房间端口号:   {CYAN}{BOLD}{port}{RESET}\n")
    print(f"{DIM}请让玩家 2 选择 [4] 加入联机房间并输入上述 IP 与端口 (按 Ctrl+C 取消)...{RESET}")

    p2 = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("0.0.0.0", port))
            srv.listen(1)
            conn, addr = srv.accept()

            with conn:
                p2 = RemoteClient(conn)
                start_screen = build_rules_block(f"最多 {MAX_ROUNDS} 回合 · 联机对战", "玩家 1 (房主)", "玩家 2 (客机)")
                p2.send_screen(
                    start_screen + f"\n{CYAN}✅ 已连接至房主 ({addr[0]})，等待房主开始（可直接聊天，输入 /quit 退出）{RESET}",
                    None,
                )

                lobby_prompt = f"{BOLD}打字回车聊天，直接按 [Enter] 开始游戏，或输入 [Q] 关闭房间: {RESET}"

                def lobby_on_chat(text):
                    sys.stdout.write(f"\r\033[2K{MAGENTA}[聊天] 玩家 2: {text}{RESET}\n")
                    sys.stdout.write(lobby_prompt)
                    sys.stdout.flush()

                p2.on_chat = lobby_on_chat

                clear_screen()
                print(start_screen + f"\n{YELLOW}✅ 玩家 2 ({addr[0]}) 已加入房间！{RESET}")
                while True:
                    if p2.closed.is_set():
                        raise ConnectionError("玩家 2 已离开房间。")
                    msg = input(lobby_prompt)
                    if msg.strip().lower() == "q":
                        p2.send_close("房主已关闭联机房间。")
                        return
                    if msg.strip() == "":
                        break
                    p2.send_chat(msg.strip())
                    print(f"{MAGENTA}[聊天] 我: {msg.strip()}{RESET}")

                while True:
                    if not play_online_match(p2):
                        p2.send_close("房主已结束联机对局。")
                        break
    except (OSError, ConnectionError, KeyboardInterrupt) as e:
        if p2 is not None:
            p2.send_close("房主已关闭联机房间。")
        reason = e if isinstance(e, ConnectionError) else "已关闭联机房间。"
        print(f"\n{DIM}{reason}{RESET}")
        try:
            input(f"{DIM}按 Enter 返回主菜单...{RESET}")
        except Exception:
            pass


def run_join_mode():
    default_ip = get_local_ip()
    clear_screen()
    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}          ⚔️  随机技能对决 · 加入联机房间  ⚔️{RESET}")
    print(f"{DIM}{'=' * 56}{RESET}\n")
    server_ip = input(f"请输入房主 IP 地址 {DIM}(直接回车默认本机 {default_ip}){RESET}: ").strip()
    if not server_ip:
        server_ip = default_ip
    port = prompt_port(DEFAULT_PORT)
    print(f"\n{DIM}正在连接 {server_ip}:{port} ...{RESET}")

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.connect((server_ip, port))
            rfile = sock.makefile("r", encoding="utf-8")
            state = {"prompt": None, "running": True, "in_match": False}
            chat_history = []

            def send_obj(obj):
                try:
                    sock.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
                except Exception:
                    pass

            def recv_loop():
                try:
                    for line in rfile:
                        if not line:
                            break
                        try:
                            msg = json.loads(line)
                        except Exception:
                            continue
                        t = msg.get("type")
                        if t == "close":
                            reason = str(msg.get("reason", "房主已断开连接。"))
                            state["running"] = False
                            state["prompt"] = None
                            sys.stdout.write(f"\r\033[2K\n{YELLOW}{reason}{RESET}\n")
                            sys.stdout.write(f"{BOLD}按 Enter 键返回主菜单...{RESET}")
                            sys.stdout.flush()
                            return
                        elif t == "chat":
                            text = str(msg.get("text", ""))
                            chat_history.append(("房主", text))
                            sys.stdout.write(f"\r\033[2K{MAGENTA}[聊天] 房主: {text}{RESET}\n")
                            if state["prompt"]:
                                sys.stdout.write(state["prompt"])
                            else:
                                sys.stdout.write(f"{BOLD}> {RESET}")
                            sys.stdout.flush()
                        elif t == "screen":
                            screen_txt = msg.get("screen", "")
                            state["in_match"] = "当前行动:" in screen_txt
                            sys.stdout.write("\r\033[2K")
                            clear_screen()
                            print(screen_txt)
                            if chat_history:
                                print(f"{DIM}--- 最近聊天 ---{RESET}")
                                for s, txt in chat_history[-5:]:
                                    print(f"  {MAGENTA}{s}{RESET}: {txt}")
                                print(f"{DIM}{'-' * 56}{RESET}")
                            prompt = msg.get("prompt")
                            state["prompt"] = prompt
                            if prompt:
                                sys.stdout.write(prompt)
                            else:
                                if state["in_match"]:
                                    print(f"{DIM}(直接打字聊天；输入 Q 投降；输入 /quit 退出回主页){RESET}")
                                else:
                                    print(f"{DIM}(直接打字聊天；输入 /quit 或 Q 退出房间回主页){RESET}")
                                sys.stdout.write(f"{BOLD}> {RESET}")
                            sys.stdout.flush()
                except Exception:
                    pass
                if state["running"]:
                    state["running"] = False
                    state["prompt"] = None
                    sys.stdout.write(f"\r\033[2K\n{DIM}与房主的连接已断开。{RESET}\n")
                    sys.stdout.write(f"{BOLD}按 Enter 键返回主菜单...{RESET}")
                    sys.stdout.flush()

            threading.Thread(target=recv_loop, daemon=True).start()

            sys.stdout.write(f"{BOLD}> {RESET}")
            sys.stdout.flush()
            while state["running"]:
                try:
                    user_input = input()
                except (EOFError, KeyboardInterrupt):
                    break
                if not state["running"]:
                    break
                if state["prompt"] is not None:
                    if user_input.strip().lower() == "/quit":
                        break
                    if user_input.strip().upper() == "C":
                        try:
                            chat = input(f"{MAGENTA}[聊天] 发送内容 (回车取消): {RESET}")
                        except (EOFError, KeyboardInterrupt):
                            break
                        if not state["running"]:
                            break
                        if chat.strip():
                            send_obj({"type": "chat", "text": chat.strip()})
                            chat_history.append(("我", chat.strip()))
                        sys.stdout.write(state["prompt"])
                        sys.stdout.flush()
                    else:
                        state["prompt"] = None
                        send_obj({"type": "input", "value": user_input})
                else:
                    clean = user_input.strip()
                    if clean.lower() == "/quit" or (not state["in_match"] and clean.lower() == "q"):
                        break
                    if state["in_match"] and clean.upper() == "Q":
                        send_obj({"type": "surrender"})
                    elif clean:
                        send_obj({"type": "chat", "text": clean})
                        chat_history.append(("我", clean))
                        print(f"{MAGENTA}[我] {clean}{RESET}")
                    if state["running"]:
                        sys.stdout.write(f"{BOLD}> {RESET}")
                        sys.stdout.flush()
    except (OSError, KeyboardInterrupt) as e:
        print(f"\n{RED}连接已结束: {e}{RESET}")
        try:
            input(f"{DIM}按 Enter 返回主菜单...{RESET}")
        except Exception:
            pass


def chat_loop(sock, my_name):
    stop = threading.Event()
    rfile = sock.makefile("r", encoding="utf-8")

    def recv_thread():
        try:
            for line in rfile:
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except Exception:
                    continue
                print(f"\n{MAGENTA}[{msg.get('from', '对方')}] {msg.get('text', '')}{RESET}")
                print(f"{BOLD}我: {RESET}", end="", flush=True)
        except Exception:
            pass
        stop.set()

    t = threading.Thread(target=recv_thread, daemon=True)
    t.start()

    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}💬 聊天室已开启{RESET}  {DIM}(输入 /quit 退出){RESET}")
    print(f"{DIM}{'=' * 56}{RESET}")

    while not stop.is_set():
        try:
            text = input(f"{BOLD}我: {RESET}")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip() == "/quit":
            break
        if not text.strip():
            continue
        try:
            sock.sendall((json.dumps({"from": my_name, "text": text}, ensure_ascii=False) + "\n").encode("utf-8"))
        except Exception:
            break

    stop.set()
    print(f"{DIM}聊天结束。{RESET}")
    try:
        input(f"{DIM}按 Enter 返回聊天室菜单...{RESET}")
    except Exception:
        pass


def run_chat_host():
    local_ip = get_local_ip()
    clear_screen()
    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}          💬  创建聊天房间  💬{RESET}")
    print(f"{DIM}{'=' * 56}{RESET}\n")
    print(f"  本机 IP: {CYAN}{BOLD}{local_ip}{RESET}")
    port = prompt_port(DEFAULT_CHAT_PORT)

    clear_screen()
    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}          💬  等待对方加入聊天  💬{RESET}")
    print(f"{DIM}{'=' * 56}{RESET}\n")
    print(f"  聊天室 IP:   {CYAN}{BOLD}{local_ip}{RESET}")
    print(f"  聊天室端口: {CYAN}{BOLD}{port}{RESET}\n")
    print(f"{DIM}请让对方选择 [5] 聊天室 → [2] 加入聊天房间，输入上述 IP 与端口...{RESET}")

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("0.0.0.0", port))
            srv.listen(1)
            conn, addr = srv.accept()
            with conn:
                print(f"\n{YELLOW}✅ 对方已连接: {addr[0]}{RESET}")
                chat_loop(conn, "房主")
    except (OSError, KeyboardInterrupt) as e:
        print(f"\n{RED}聊天室已关闭: {e}{RESET}")
        input(f"{DIM}按 Enter 返回...{RESET}")


def run_chat_join():
    default_ip = get_local_ip()
    clear_screen()
    print(f"{DIM}{'=' * 56}{RESET}")
    print(f"{BOLD}          💬  加入聊天房间  💬{RESET}")
    print(f"{DIM}{'=' * 56}{RESET}\n")
    server_ip = input(f"请输入房主 IP {DIM}(直接回车默认本机 {default_ip}){RESET}: ").strip()
    if not server_ip:
        server_ip = default_ip
    port = prompt_port(DEFAULT_CHAT_PORT)
    print(f"\n{DIM}正在连接 {server_ip}:{port} ...{RESET}")

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.connect((server_ip, port))
            chat_loop(sock, "访客")
    except (OSError, KeyboardInterrupt) as e:
        print(f"{RED}连接失败: {e}{RESET}")
        input(f"{DIM}按 Enter 返回...{RESET}")


def run_chat_mode():
    while True:
        local_ip = get_local_ip()
        clear_screen()
        print(f"{DIM}{'=' * 56}{RESET}")
        print(f"{BOLD}          💬  独 立 聊 天 室  💬{RESET}")
        print(f"{DIM}                   本机 IP: {local_ip}{RESET}")
        print(f"{DIM}{'=' * 56}{RESET}\n")
        print(f"  {CYAN}{BOLD}[1]{RESET} 创建聊天房间 (作为房主等待加入)")
        print(f"  {YELLOW}{BOLD}[2]{RESET} 加入聊天房间 (输入 IP 与端口连接)")
        print(f"  {DIM}[0] 返回主菜单{RESET}\n")
        choice = input(f"请输入选项 {BOLD}[0-2]{RESET}: ").strip()
        if choice == "1":
            run_chat_host()
        elif choice == "2":
            run_chat_join()
        elif choice == "0":
            break


def main_menu():
    while True:
        local_ip = get_local_ip()
        clear_screen()
        print(f"{DIM}{'=' * 56}{RESET}")
        print(f"{BOLD}              ⚔️  随 机 技 能 对 决  ⚔️{RESET}")
        print(f"{DIM}                   本机 IP: {local_ip}{RESET}")
        print(f"{DIM}{'=' * 56}{RESET}\n")

        print(f"{BOLD}请选择游戏模式:{RESET}\n")
        print(f"  {CYAN}{BOLD}[1]{RESET} 单人模式 (挑战智能 AI)")
        print(f"  {YELLOW}{BOLD}[2]{RESET} 本地双人 (同屏轮流操作)")
        print(f"  {CYAN}{BOLD}[3]{RESET} 创建联机房间 (作为房主等待加入)")
        print(f"  {YELLOW}{BOLD}[4]{RESET} 加入联机房间 (输入 IP 与端口连接)")
        print(f"  {MAGENTA}{BOLD}[5]{RESET} 聊天室 (独立文字聊天)")
        print(f"  {DIM}[0] 退出游戏{RESET}\n")

        print(f"{DIM}{'-' * 56}{RESET}")
        choice = input(f"请输入选项 {BOLD}[0-5]{RESET}: ").strip()

        if choice == "1":
            run_ai_mode()
        elif choice == "2":
            run_local_2p_mode()
        elif choice == "3":
            run_host_mode()
        elif choice == "4":
            run_join_mode()
        elif choice == "5":
            run_chat_mode()
        elif choice == "0":
            break


if __name__ == "__main__":
    try:
        main_menu()
    finally:
        print("\033[0m", end="")