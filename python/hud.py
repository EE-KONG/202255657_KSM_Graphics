"""Health bar and modal game-over overlay."""

import math

import pygame

from dialogue import DialoguePanel


class StatusPanel(DialoguePanel):
    def __init__(self, width, height):
        super().__init__(width, height)
        self._status_key = None

    def show_status(self, hp, max_hp, ammo, max_ammo, recharge_remaining,
                    skill_levels=(0, 0), dashing=False, dog_attacking=False, encounter_text="",
                    cooldowns=(0., 0.), gold=200, loot_notice=""):
        seconds = max(0, math.ceil(recharge_remaining - 1e-9))
        cooldown_seconds = tuple(max(0, math.ceil(value - 1e-9)) for value in cooldowns)
        key = (hp, max_hp, ammo, max_ammo, seconds, skill_levels, dashing, dog_attacking,
               encounter_text, cooldown_seconds, gold, loot_notice)
        if key == self._status_key:
            return
        self.buttons = []
        surface = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        pygame.draw.rect(surface, (22, 31, 43), (24, 24, 320, 308), border_radius=8)
        text = self.name_font.render(f"HP  {hp:g} / {max_hp:g}", True, (245, 248, 250))
        surface.blit(text, (40, 34))
        pygame.draw.rect(surface, (65, 43, 51), (40, 76, 268, 18), border_radius=4)
        fill = int(268 * max(0, min(1, hp / max_hp)))
        if fill:
            pygame.draw.rect(surface, (220, 73, 89), (40, 76, fill, 18), border_radius=4)
        ammo_text = self.name_font.render(f"공  {ammo} / {max_ammo}", True,
                                          (255, 210, 122) if ammo == 0 else (143, 219, 213))
        surface.blit(ammo_text, (40, 103))
        hint = "충전 완료" if ammo >= max_ammo else f"최대 충전까지 {seconds}초"
        surface.blit(self.hint_font.render(hint, True, (200, 208, 217)), (40, 139))
        for index, (name, active) in enumerate((("[Q] 돌진", dashing), ("[E] 몸통박치기", dog_attacking))):
            status = f"{cooldown_seconds[index]}초" if cooldown_seconds[index] else "사용 중" if active else "준비"
            text = f"{name} Lv.{skill_levels[index]} · {status}"
            surface.blit(self.hint_font.render(text, True, (143, 219, 213)), (40, 173 + index * 27))
        surface.blit(self.hint_font.render(encounter_text, True, (255, 210, 122)), (40, 237))
        surface.blit(self.name_font.render(f"강화 골드  {gold} G", True, (255, 210, 122)), (40, 263))
        surface.blit(self.hint_font.render(loot_notice, True, (255, 230, 151)), (40, 298))
        if hp <= 0:
            box = pygame.Rect(0, 0, 520, 270)
            box.center = (self.width // 2, self.height // 2)
            pygame.draw.rect(surface, (22, 31, 43), box, border_radius=12)
            pygame.draw.rect(surface, (220, 73, 89), box, 3, border_radius=12)
            title = self.line_font.render("GAME OVER", True, (255, 127, 139))
            surface.blit(title, title.get_rect(midtop=(box.centerx, box.top + 42)))
            hint = self.name_font.render("체력이 모두 소진됐어.", True, (220, 228, 235))
            surface.blit(hint, hint.get_rect(midtop=(box.centerx, box.top + 103)))
            self._button(surface, (box.centerx - 110, box.top + 174, 220, 52),
                         "다시 시작", "restart")
        self._upload(surface)
        self._status_key = key
