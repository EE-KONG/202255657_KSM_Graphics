"""Health bar and modal game-over overlay."""

import pygame

from dialogue import DialoguePanel


class StatusPanel(DialoguePanel):
    def __init__(self, width, height):
        super().__init__(width, height)
        self._status_key = None

    def show_status(self, hp, max_hp):
        key = (hp, max_hp)
        if key == self._status_key:
            return
        self.buttons = []
        surface = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        pygame.draw.rect(surface, (22, 31, 43), (24, 24, 300, 88), border_radius=8)
        text = self.name_font.render(f"HP  {hp:g} / {max_hp:g}", True, (245, 248, 250))
        surface.blit(text, (40, 34))
        pygame.draw.rect(surface, (65, 43, 51), (40, 76, 268, 18), border_radius=4)
        fill = int(268 * max(0, min(1, hp / max_hp)))
        if fill:
            pygame.draw.rect(surface, (220, 73, 89), (40, 76, fill, 18), border_radius=4)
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
