"""Conversation framing and the OpenGL dialogue overlay."""

import math
import os
from pathlib import Path

import numpy as np
import pygame
from OpenGL.GL import (
    GL_CULL_FACE, GL_DEPTH_TEST, GL_LINEAR, GL_RGBA, GL_RGBA8, GL_TEXTURE0,
    GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_TEXTURE_MIN_FILTER,
    GL_TRIANGLE_STRIP, GL_UNSIGNED_BYTE, glActiveTexture, glBindTexture,
    glBindVertexArray, glDisable, glDrawArrays, glEnable, glGenTextures,
    glGenVertexArrays, glTexImage2D, glTexParameteri, glUseProgram, glViewport,
)

from camera import look_at
from renderer import Program
from skills import skill_description


def conversation_view(player, npc):
    """Return the inverse viewing transform and its corresponding world-space eye."""
    axis = npc.pos - player.pos
    axis[1] = 0
    distance = math.hypot(axis[0], axis[2])
    if distance > 1e-6:
        axis /= distance
    else:
        axis = np.array([math.sin(player.heading), 0, math.cos(player.heading)])
    side = np.cross(axis, (0, 1, 0))
    center = (player.pos + npc.pos) * 0.5 + (0, 0.63, 0)
    reach = 3.0 + 0.58 * distance
    eye = center + reach * (0.94 * side - 0.34 * axis) + (0, 1.05, 0)
    return look_at(eye, center), eye


class DialoguePanel:
    HEIGHT = 142
    MARGIN = 24

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.program = Program(
            """#version 330 core
            out vec2 uv;
            void main() {
                vec2 p = vec2(gl_VertexID % 2, gl_VertexID / 2);
                uv = vec2(p.x, 1.0 - p.y);
                gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
            }""",
            """#version 330 core
            in vec2 uv;
            uniform sampler2D panel;
            out vec4 color;
            void main() {
                color = texture(panel, uv);
                if (color.a < 0.5) discard;
            }""",
        )
        self.vao = glGenVertexArrays(1)
        self.texture = glGenTextures(1)
        windows_font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "malgun.ttf"
        font = str(windows_font) if windows_font.is_file() else pygame.font.match_font(
            ["Noto Sans CJK KR", "Apple SD Gothic Neo", "NanumGothic"]
        )
        self.name_font = pygame.font.Font(font, 23)
        self.line_font = pygame.font.Font(font, 31)
        self.hint_font = pygame.font.Font(font, 18)
        self.item_font = pygame.font.Font(font, 24)
        self.buttons = []
        self._nearby_key = None

    def show_nearby(self, labels, reserved=()):
        key = (tuple(labels), tuple(reserved))
        if key == self._nearby_key:
            return
        self.buttons = []
        surface = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        occupied = [pygame.Rect(rect) for rect in reserved]
        for name, x, y, nearest, *extra in labels:
            text = self.name_font.render(name, True, (143, 219, 213))
            hint_text = extra[0] if extra else "[R] 대화 / 클릭" if nearest else "클릭으로 대화"
            hint = self.hint_font.render(hint_text, True,
                                         (245, 248, 250))
            box = pygame.Rect(0, 0, max(text.get_width(), hint.get_width()) + 24, 64)
            box.midbottom = (x, y)
            box.clamp_ip(surface.get_rect())
            if any(box.colliderect(rect) for rect in occupied):
                continue
            occupied.append(box)
            pygame.draw.rect(surface, (22, 31, 43), box, border_radius=6)
            surface.blit(text, text.get_rect(midtop=(box.centerx, box.top + 5)))
            surface.blit(hint, hint.get_rect(midtop=(box.centerx, box.top + 35)))
        self._upload(surface)
        self._nearby_key = key

    def action_at(self, x, y):
        """Buttons and mouse input both use top-left screen coordinates."""
        return next((action for rect, action in self.buttons if rect.collidepoint(x, y)), None)

    def _button(self, surface, rect, label, action, enabled=True):
        rect = pygame.Rect(rect)
        pygame.draw.rect(surface, (24, 103, 133) if enabled else (64, 77, 86), rect)
        pygame.draw.rect(surface, (12, 39, 52), rect, 2)
        text = self.hint_font.render(label, True, (245, 248, 250) if enabled else (160, 170, 177))
        surface.blit(text, text.get_rect(center=rect.center))
        if enabled:
            self.buttons.append((rect, action))

    def show(self, name, message, shop=None):
        self._nearby_key = None
        self.buttons = []
        surface = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        left = self.MARGIN
        top = self.height - self.MARGIN - self.HEIGHT
        panel = pygame.Rect(left, top, self.width - 2 * left, self.HEIGHT)
        pygame.draw.rect(surface, (22, 31, 43), panel)
        pygame.draw.rect(surface, (70, 92, 111), panel, 2)
        surface.blit(self.name_font.render(name, True, (143, 219, 213)), (left + 24, top + 15))
        surface.blit(self.line_font.render(message, True, (245, 248, 250)), (left + 24, top + 49))
        hint = self.hint_font.render("Esc로 닫기", True, (200, 208, 217))
        surface.blit(hint, (panel.right - hint.get_width() - 24, top + 108))

        if shop is None:
            self._button(surface, (panel.right - 190, top - 112, 190, 44), "상점 이용", "shop")
            self._button(surface, (panel.right - 190, top - 58, 190, 44), "관심 없어요", "close")
        else:
            box = pygame.Rect((self.width - 1000) // 2, 72, 1000, 400)
            pygame.draw.rect(surface, (25, 95, 121), box)
            pygame.draw.rect(surface, (12, 39, 52), box, 3)
            title = self.line_font.render(f"{name} · 상점", True, (245, 248, 250))
            surface.blit(title, title.get_rect(midtop=(box.centerx, box.top + 18)))
            balance = self.item_font.render(f"소지금: {shop.gold} G", True, (255, 224, 133))
            surface.blit(balance, (box.left + 32, box.top + 66))
            for index, item in enumerate(shop.items):
                y = box.top + 116 + index * 92
                level = shop.levels.get(item.id, 0)
                maxed = item.max_level > 1 and level >= item.max_level
                price = shop.price(item)
                item_label = f"{item.name}  ·  {price} G" if item.available else item.name
                description = item.description
                if item.max_level > 1:
                    item_label = f"{item.name}  Lv.{level}/{item.max_level}"
                    if not maxed:
                        item_label += f"  ·  {price} G"
                    description = skill_description(item.id, level)
                surface.blit(self.item_font.render(item_label, True,
                                                   (245, 248, 250)), (box.left + 32, y))
                surface.blit(self.hint_font.render(description, True, (205, 230, 238)),
                             (box.left + 32, y + 34))
                owned = maxed if item.max_level > 1 else item.id in shop.owned
                affordable = shop.gold >= price
                label = ("준비 중" if not item.available else "최대 강화" if maxed else "구매 완료" if owned
                         else ("강화" if item.max_level > 1 else "구매") if affordable else "잔액 부족")
                self._button(surface, (box.right - 150, y + 4, 118, 42), label,
                             f"buy:{item.id}", item.available and not owned and affordable)
                pygame.draw.line(surface, (199, 224, 233), (box.left + 32, y + 75),
                                 (box.right - 32, y + 75), 2)
            self._button(surface, (box.right - 182, box.bottom - 62, 150, 40), "뒤로", "back")

        self._upload(surface)

    def _upload(self, surface):
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.texture)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, *surface.get_size(), 0,
                     GL_RGBA, GL_UNSIGNED_BYTE, pygame.image.tobytes(surface, "RGBA"))
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)

    def draw(self):
        glViewport(0, 0, self.width, self.height)
        glDisable(GL_DEPTH_TEST)
        glDisable(GL_CULL_FACE)
        glUseProgram(self.program.id)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.texture)
        self.program.i("panel", 0)
        glBindVertexArray(self.vao)
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        glBindVertexArray(0)
        glEnable(GL_CULL_FACE)
        glEnable(GL_DEPTH_TEST)
        glViewport(0, 0, self.width, self.height)
