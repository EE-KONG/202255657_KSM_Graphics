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
            void main() { color = texture(panel, uv); }""",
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

    def show(self, name, message):
        surface = pygame.Surface((self.width - 2 * self.MARGIN, self.HEIGHT))
        surface.fill((22, 31, 43))
        pygame.draw.rect(surface, (70, 92, 111), surface.get_rect(), 2)
        surface.blit(self.name_font.render(name, True, (143, 219, 213)), (24, 15))
        surface.blit(self.line_font.render(message, True, (245, 248, 250)), (24, 49))
        hint = self.hint_font.render("클릭 / Esc로 닫기", True, (200, 208, 217))
        surface.blit(hint, (surface.get_width() - hint.get_width() - 24, 103))

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.texture)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, *surface.get_size(), 0,
                     GL_RGBA, GL_UNSIGNED_BYTE, pygame.image.tobytes(surface, "RGBA"))
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)

    def draw(self):
        glViewport(self.MARGIN, self.MARGIN, self.width - 2 * self.MARGIN, self.HEIGHT)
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
