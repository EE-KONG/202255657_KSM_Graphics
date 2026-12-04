"""P3 Starter: walk around a Kenney town with a dog and throwable balls.

Controls
  W A S D        move (relative to the camera)      Shift   sprint
  F              throw the ball                     Q       dash
  E              dog body bash (nearest enemy within range)
  R              interact with the nearest NPC / central statue
  H              take 25 damage (HP testing)
  Left click     select an object / walk to a spot on the ground or on the minimap
  Left drag      turn the camera                    Wheel   zoom
  B              show colliders                     F12     screenshot
  M              mute sound
  Esc            close dialogue / quit
"""
import json
import math
import os
import subprocess
import time

import OpenGL
OpenGL.ERROR_CHECKING = False   # PyOpenGL checks glGetError after every call; off = about 2x faster.
                                # Turn it back on (True) while debugging a GL error.
import numpy as np
import pygame
from OpenGL.GL import GL_RGB, GL_UNSIGNED_BYTE, glReadPixels

from actors import Dog, Player, heading_of
from camera import FollowCamera
from dialogue import DialoguePanel, conversation_view
from hud import StatusPanel
from minimap import RANGE, Minimap
from minimap import SIZE as MAP_SIZE
from physics import Ball, mouse_ray, ray_aabb, ray_ground
from renderer import Renderer
from scene import Instance, Scene, SphereModel
from sound import Sound
from shop import ITEMS, SKILL_ITEMS, Shop
from skills import Combat
from encounter import Encounter, Mob, RoadNavigation
from loot import GoldLoot

W, H = 1280, 720
NPC_DIALOGUES = {
    "character-female-b": {
        "name": "SANG_IN_1",
        "message": "어서 오세요, 무엇을 도와드릴까요?",
        "items": ITEMS,
    },
    "character-female-c": {
        "name": "SANG_IN_2",
        "message": "돌진과 강아지 몸통박치기를 강화해 드려요.",
        "items": SKILL_ITEMS,
    },
}
NPC_INTERACTION_DISTANCE = 5.0
CLICK_PIXELS = 5        # a press that moves less than this is a click, not a camera drag


def setup_window():
    pygame.init()
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_FLAGS, pygame.GL_CONTEXT_FORWARD_COMPATIBLE_FLAG)  # macOS
    pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLEBUFFERS, 1)
    pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, 4)
    flags = pygame.OPENGL | pygame.DOUBLEBUF
    if os.environ.get("CG_SHOT") or os.environ.get("CG_REC"):
        flags |= pygame.HIDDEN
    pygame.display.set_mode((W, H), flags, vsync=1)


def read_frame():
    return glReadPixels(0, 0, W, H, GL_RGB, GL_UNSIGNED_BYTE)


def screenshot(path):
    img = pygame.image.frombytes(read_frame(), (W, H), "RGB", True)   # GL rows start at the bottom
    pygame.image.save(img, path)
    print("saved", path)


def collider_boxes(colliders):
    """Colliders as 3D boxes, for drawing."""
    boxes = []
    for c in colliders:
        h = c[3]
        if c[0] == "box":
            boxes.append((np.array([c[1][0], 0, c[1][1]]), np.array([c[2][0], h, c[2][1]])))
        else:
            (x, z), r = c[1], c[2]
            boxes.append((np.array([x - r, 0, z - r]), np.array([x + r, h, z + r])))
    return boxes


class Game:
    def __init__(self):
        self.scene = scene = Scene()
        self.renderer = Renderer(W, H)
        self.renderer.set_environment(scene.sun)
        d = scene.data
        self.player = Player(scene.make(d["player"]), scene.colliders)
        self.dog = Dog(scene.make(d["dog"]), d["dog"].get("home", d["dog"]["pos"]),
                       d["dog"].get("wanderRadius", 4.0), scene.colliders)
        self.ball_model = SphereModel(Ball.RADIUS, (0.85, 0.08, 0.06))
        self.balls = []
        self.gold_model = SphereModel(0.22, (1.0, 0.7, 0.03))
        self.loot = GoldLoot(self.make_gold_drop)
        self.conversation = None
        self.shops = {name: Shop(items=dialogue["items"])
                      for name, dialogue in NPC_DIALOGUES.items()}
        self.shop_open = False
        self.enemies = []
        self.statue = next((inst for inst in scene.props if inst.name == "statue_obelisk"), None)
        self.encounter = Encounter(RoadNavigation(scene.props, scene.colliders), self.enemies, self.spawn_mob)
        self.combat = Combat(self.player, self.dog, self.enemies, scene.colliders,
                             [inst for inst in scene.props if inst.name in NPC_DIALOGUES],
                             on_defeat=self.on_enemy_defeated)
        # observers: the player waves back when greeted
        self.dog.on_greet.append(self.on_dog_greet)
        # sound effects are observers too: they react to the same events
        self.sound = snd = Sound()
        self.player.on_step.append(lambda pl: snd.play("step_" + scene.surface(pl.pos), pl.pos))
        self.player.on_throw.append(lambda pl: snd.play("throw", pl.pos + (0, 1.2, 0)))
        self.dog.on_bark.append(lambda dg: snd.play("bark", dg.pos + (0, 0.5, 0)))

        self.everything = ([scene.ground] + scene.props + [self.player.inst, self.dog.inst]
                           + [enemy.inst for enemy in self.enemies])
        for inst in self.everything:
            self.renderer.upload(inst.model)
        self.renderer.upload(self.ball_model)
        self.renderer.upload(self.gold_model)
        self.pickable = scene.props + [self.dog.inst] + [enemy.inst for enemy in self.enemies]
        self.npc_animators = [
            inst.animator for inst in scene.props
            if inst.name in NPC_DIALOGUES and inst.animator is not None
        ]
        for animator in self.npc_animators:
            animator.play("idle")

        self.cam = FollowCamera(yaw=math.radians(d.get("camera", {}).get("yaw", 0)))
        self.cam.target = self.player.pos + (0, 1.4, 0)
        self.selected = None        # picked Instance
        self.walk_target = None     # click-to-move goal on the ground
        self.stuck = 0.0
        self.show_boxes = False
        self.minimap = Minimap(W, H)
        self.dialogue_panel = DialoguePanel(W, H)
        self.status_panel = StatusPanel(W, H)

    @property
    def game_over(self):
        return self.player.hp <= 0

    def refresh_status(self):
        self.status_panel.show_status(self.player.hp, self.player.MAX_HP,
                                      self.player.ammo, self.player.MAX_AMMO,
                                      self.player.ammo_recharge_remaining,
                                      tuple(self.player.skill_levels.values()),
                                      self.combat.dashing, self.combat.target is not None,
                                      self.encounter.status,
                                      (self.combat.dash_cooldown, self.combat.dog_cooldown),
                                      self.shops["character-female-c"].gold, self.loot.notice)

    def make_gold_drop(self, position):
        inst = Instance(self.gold_model, position)
        self.everything.append(inst)
        return inst

    def spawn_mob(self, position, boss, index):
        inst = self.scene.make({"model": "mini-characters/character-knight.glb", "pos": position,
                                "scale": 1.7 if boss else 1.0})
        mob = Mob(inst, boss, seed=index)
        if not boss:
            mob.name = f"잡몹 {index + 1}"
        self.renderer.upload(inst.model)
        self.everything.append(inst)
        self.pickable.append(inst)
        return mob

    def reset_encounter(self):
        removed = set(self.encounter.reset())
        self.loot.claimed.clear()
        self.everything[:] = [inst for inst in self.everything if inst not in removed]
        self.pickable[:] = [inst for inst in self.pickable if inst not in removed]
        if self.selected in removed:
            self.selected = None

    def start_encounter(self):
        if (self.game_over or self.conversation is not None or self.statue is None
                or self.encounter.active
                or np.linalg.norm((self.statue.pos - self.player.pos)[[0, 2]]) > NPC_INTERACTION_DISTANCE):
            return False
        self.combat.cancel()
        self.reset_encounter()
        self.walk_target = None
        return self.encounter.start(self.player)

    def on_enemy_defeated(self, enemy):
        self.loot.drop(enemy)

    def cast_skill(self, key):
        if self.game_over or self.conversation is not None:
            return False
        used = self.combat.cast_dash() if key == "q" else self.combat.cast_dog()
        if used:
            self.walk_target = None
        return used

    def take_damage(self, amount):
        self.player.take_damage(amount)
        if self.game_over:
            self.combat.cancel()
            self.close_conversation()
            self.walk_target = None
        self.refresh_status()

    def restart(self):
        if not self.game_over:
            return
        spawn = self.scene.data["player"]
        self.player.revive(spawn["pos"], math.radians(spawn.get("rotY", 0)))
        self.combat.cancel()
        self.combat.reset_cooldowns()
        self.reset_encounter()
        self.close_conversation()
        self.walk_target = None
        self.stuck = 0.0
        self.cam.target = self.player.pos + (0, 1.4, 0)
        self.refresh_status()

    def on_dog_greet(self, dog):
        if not self.game_over and self.conversation is None and not self.combat.dashing:
            self.player.wave(toward=dog.pos.copy())

    def nearby_npcs(self):
        """Return interactable merchants, nearest first, using ground distance."""
        candidates = []
        for npc in self.scene.props:
            if npc.name in NPC_DIALOGUES:
                delta = npc.pos - self.player.pos
                distance = float(np.hypot(delta[0], delta[2]))
                if distance <= NPC_INTERACTION_DISTANCE:
                    candidates.append((distance, npc))
        return [npc for _, npc in sorted(candidates, key=lambda pair: pair[0])]

    def interact(self):
        if not self.game_over and self.conversation is None:
            nearby = self.nearby_interactables()
            if nearby:
                self.selected = nearby[0]
                if nearby[0] is self.statue:
                    self.start_encounter()
                else:
                    self.start_conversation(nearby[0])
                self.sound.play("select")

    def nearby_interactables(self):
        nearby = self.nearby_npcs()
        if self.statue is not None and np.linalg.norm((self.statue.pos - self.player.pos)[[0, 2]]) <= NPC_INTERACTION_DISTANCE:
            nearby.append(self.statue)
        return sorted(nearby, key=lambda inst: np.linalg.norm((inst.pos - self.player.pos)[[0, 2]]))

    @property
    def shop(self):
        return self.shops[self.conversation.name]

    def start_conversation(self, npc):
        delta = npc.pos - self.player.pos
        if (self.game_over or self.conversation is not None or npc.name not in NPC_DIALOGUES
                or np.hypot(delta[0], delta[2]) > NPC_INTERACTION_DISTANCE):
            return
        direction = npc.pos - self.player.pos
        if np.hypot(direction[0], direction[2]) > 1e-6:
            self.player.inst.heading = heading_of(direction)
        npc.heading = self.player.inst.heading + math.pi
        self.player.look_at = None
        self.player.emote = 0.0
        self.walk_target = None
        self.combat.cancel()
        self.conversation = npc
        self.shop_open = False
        self.refresh_dialogue()

    def refresh_dialogue(self, message=None):
        dialogue = NPC_DIALOGUES[self.conversation.name]
        self.dialogue_panel.show(dialogue["name"], message or dialogue["message"],
                                 self.shop if self.shop_open else None)

    def close_conversation(self):
        self.conversation = None
        self.shop_open = False
        self.selected = None

    # -- input -------------------------------------------------------------
    def click(self, mx, my):
        """Pick the nearest object under the mouse; if it is the ground, walk there."""
        if self.game_over:
            self.refresh_status()
            if self.status_panel.action_at(mx, my) == "restart":
                self.restart()
            return
        if self.conversation is not None:
            action = self.dialogue_panel.action_at(mx, my)
            if action == "close":
                self.close_conversation()
            elif action == "shop":
                self.shop_open = True
                self.refresh_dialogue()
            elif action == "back":
                self.shop_open = False
                self.refresh_dialogue()
            elif action is not None and action.startswith("buy:") and self.shop_open:
                self.refresh_dialogue(self.shop.purchase(action[4:], self.player))
            if action is not None:
                self.sound.play("select")
            return
        if self.minimap.contains(mx, my):             # a click on the minimap: walk there
            self.walk_target = self.minimap.to_world(mx, my)
            self.stuck = 0.0
            self.sound.play("move")
            return
        o, d = mouse_ray(mx, my, W, H, self.cam.view(), self.cam.proj(W / H))
        best, best_t = None, math.inf
        for inst in self.pickable:
            t = ray_aabb(o, d, *inst.aabb())
            if t is not None and t < best_t:
                best, best_t = inst, t
        tg = ray_ground(o, d)
        if tg is not None and tg < best_t:
            self.walk_target = o + d * tg
            self.walk_target[1] = 0.0
            self.stuck = 0.0
            self.selected = None
            self.sound.play("move")
        else:
            is_npc = best is not None and best.name in NPC_DIALOGUES
            is_statue = best is not None and best is self.statue
            if is_npc or is_statue:
                delta = best.pos - self.player.pos
                distance = np.hypot(delta[0], delta[2])
                if distance > NPC_INTERACTION_DISTANCE:
                    self.selected = None
                    return
            self.selected = best
            self.sound.play("select")
            if is_npc:
                self.start_conversation(best)
            elif is_statue:
                self.start_encounter()
            elif best is not None:
                print("selected", best.name)

    def throw(self, direction=None):
        if not self.game_over and self.conversation is None:
            if self.player.throw_cooldown > 1e-9:
                return
            if not self.player.consume_ammo():
                return
            self.player.throw_cooldown = self.player.THROW_COOLDOWN
            ball = Ball(Instance(self.ball_model))
            ball.on_hit.append(lambda b, kind, v: self.sound.play(
                "bounce" if kind == "ground" else "wall", b.pos, min(1.0, v / 5.0)))
            self.balls.append(ball)
            self.everything.append(ball.inst)
            self.player.throw(ball, self.cam.forward_xz() if direction is None else direction)
            self.dog.ball_thrown(ball, self.player.pos)
            return ball

    def move_input(self, keys):
        if self.game_over or self.conversation is not None:
            return np.zeros(3)
        fwd = self.cam.forward_xz()
        right = np.array([-fwd[2], 0, fwd[0]])
        move = (fwd * (keys[pygame.K_w] - keys[pygame.K_s])
                + right * (keys[pygame.K_d] - keys[pygame.K_a])).astype(float)
        if np.linalg.norm(move) > 0:
            self.walk_target = None                   # keys override click-to-move
        elif self.walk_target is not None:
            move = self.walk_target - self.player.pos
            move[1] = 0
            if np.linalg.norm(move) < 0.2:
                self.walk_target = None
                move[:] = 0
        n = np.linalg.norm(move)
        return move / n if n > 0 else move

    # -- frame -------------------------------------------------------------
    def update(self, dt, move, sprint):
        if self.game_over:
            self.combat.cancel()
            self.close_conversation()
            self.walk_target = None
            return
        self.player.recharge_ammo(dt)
        self.player.update_throw_cooldown(dt)
        self.combat.update_cooldowns(dt)
        before = self.player.pos.copy()
        self.player.colliders = list(self.scene.colliders) + [
            ("circle", enemy.pos[[0, 2]], enemy.RADIUS, 2.0)
            for enemy in self.enemies if enemy.hp > 0]
        if self.conversation is not None or not self.combat.update_player(dt):
            self.player.update(dt, move, sprint)
        if self.walk_target is not None:              # blocked by a wall for a while: give up
            moved = np.linalg.norm((self.player.pos - before)[[0, 2]])
            self.stuck = self.stuck + dt if moved < 0.3 * Player.WALK * dt else 0.0
            if self.stuck > 0.6:
                self.walk_target = None
        for animator in self.npc_animators:
            animator.update(dt)
        if self.conversation is not None or not self.combat.update_dog(dt):
            self.dog.update(dt, self.player.pos)
        if self.conversation is None:
            self.encounter.update(dt, self.player, self.take_damage)
        targets = [(enemy, *enemy.inst.aabb()) for enemy in self.enemies if enemy.hp > 0]
        for ball in self.balls:
            ball.update(dt, self.scene.colliders, targets, self.combat._damage)
        for enemy in self.enemies:
            shown = enemy.inst in self.everything
            if enemy.hp <= 0 and shown:
                self.everything.remove(enemy.inst)
                self.pickable.remove(enemy.inst)
                if self.selected is enemy.inst:
                    self.selected = None
            elif enemy.hp > 0 and not shown:
                self.everything.append(enemy.inst)
                self.pickable.append(enemy.inst)
        expired = {ball.inst for ball in self.balls if ball.expired}
        if expired:
            self.balls[:] = [ball for ball in self.balls if not ball.expired]
            self.everything[:] = [inst for inst in self.everything if inst not in expired]
            if self.dog.ball is not None and self.dog.ball.inst in expired:
                self.dog.ball = None
                self.dog.set_state("FOLLOW")
        picked, gold = self.loot.update(dt, self.player)
        if gold:
            self.shops["character-female-c"].gold += gold
            removed = set(picked)
            self.everything[:] = [inst for inst in self.everything if inst not in removed]
            self.sound.play("select")
        self.cam.follow(self.player.pos, dt)
        # third-person games put the ears on the character and turn them with the camera
        f = self.cam.forward_xz()
        self.sound.listener(self.player.pos + (0, 1.4, 0), np.array([-f[2], 0.0, f[0]]))

    def draw(self):
        proj = self.cam.proj(W / H)
        if self.conversation is None:
            view, eye = self.cam.view(), self.cam.eye
            selected = self.selected
        else:
            view, eye = conversation_view(self.player.inst, self.conversation)
            selected = None
        self.renderer.render(self.everything, view, proj, eye, self.player.pos, selected)
        if self.show_boxes:
            self.renderer.draw_boxes(collider_boxes(self.scene.colliders), view, proj, (1.0, 0.25, 0.2))
        if self.walk_target is not None:
            p = self.walk_target
            self.renderer.draw_boxes([(p - (0.25, 0, 0.25), p + (0.25, 0.05, 0.25))], view, proj, (0.2, 1.0, 0.4))
        self.minimap.draw(self)
        self.refresh_status()
        if not self.game_over and self.conversation is None:
            self.status_panel.draw()
        if self.conversation is not None:
            self.dialogue_panel.draw()
        elif not self.game_over:
            labels = []
            targets = []
            for index, inst in enumerate(self.nearby_interactables()):
                if inst is self.statue:
                    hint = "전투 진행 중" if self.encounter.active else "[R] 전투 시작 / 클릭" if index == 0 else "클릭으로 전투 시작"
                    targets.append((inst, "중앙 석상", index == 0, hint))
                else:
                    targets.append((inst, NPC_DIALOGUES[inst.name]["name"], index == 0, None))
            targets += [(enemy.inst, enemy.name, False, f"HP {enemy.hp} / {enemy.max_hp}")
                        for enemy in sorted(self.enemies, key=lambda e: np.linalg.norm(e.pos - self.player.pos))
                        if enemy.hp > 0 and np.linalg.norm(enemy.pos - self.player.pos) <= (24 if enemy.boss else 12)]
            targets += [(inst, f"{inst.gold_amount} G", False, "가까이 가면 획득") for inst in self.loot.drops
                        if np.linalg.norm(inst.pos - self.player.pos) <= 10]
            for npc, name, nearest, hint in targets:
                _, hi = npc.aabb()
                point = np.array([npc.pos[0], hi[1] + 0.3, npc.pos[2], 1.0])
                clip = proj @ view @ point
                if clip[3] <= 0:
                    continue
                ndc = clip[:3] / clip[3]
                if np.all(np.abs(ndc) <= 1):
                    x, y = (ndc[0] + 1) * W / 2, (1 - ndc[1]) * H / 2
                    label = (name, int(x), int(y), nearest)
                    labels.append(label if hint is None else (*label, hint))
            if labels:
                self.dialogue_panel.show_nearby(labels, reserved=(
                    (24, 24, 320, 308), (self.minimap.left, self.minimap.top, MAP_SIZE, MAP_SIZE)))
                self.dialogue_panel.draw()
        if self.game_over:
            self.status_panel.draw()


class Demo:
    """CG_DEMO=demo.json plays timed actions (used to record the demo video):
    {"t": 0, "walk": [x, z]}  {"t": 5, "throw": [x, z]}  {"t": 9, "click": [x, y, z]}
    {"t": 12, "cam": [yaw_deg, pitch, dist]}  {"t": 20, "boxes": true}  {"t": 30, "end": true}
    {"t": 25, "mapclick": [x, z]} clicks the minimap where that ground point is drawn"""

    def __init__(self, path, game):
        with open(path, encoding="utf-8") as f:
            self.events = sorted(json.load(f), key=lambda e: e["t"])
        self.game = game
        self.cam_goal = None
        self.done = False

    def step(self, t, dt):
        g = self.game
        while self.events and self.events[0]["t"] <= t:
            e = self.events.pop(0)
            if "walk" in e:
                g.walk_target = np.array([e["walk"][0], 0.0, e["walk"][1]])
                g.stuck = 0.0
            if "throw" in e:
                g.throw(np.array([e["throw"][0], 0.0, e["throw"][1]]))
            if "click" in e:                           # click where a world point appears on screen
                c = g.cam.proj(W / H) @ g.cam.view() @ np.array([*e["click"], 1.0])
                g.click((c[0] / c[3] + 1) / 2 * W, (1 - c[1] / c[3]) / 2 * H)
            if "mapclick" in e:
                m = g.minimap
                x, z = e["mapclick"]
                c = g.player.pos
                u = (x - c[0] + RANGE) / (2 * RANGE)
                v = (z - c[2] + RANGE) / (2 * RANGE)
                g.click(m.left + u * MAP_SIZE, m.top + v * MAP_SIZE)
            if "cam" in e:
                y, p, r = e["cam"]
                self.cam_goal = (math.radians(y), p, r)
                if e.get("cut"):
                    g.cam.yaw, g.cam.pitch, g.cam.dist = self.cam_goal
            if "boxes" in e:
                g.show_boxes = e["boxes"]
            if e.get("deselect"):
                g.selected = None
            if e.get("end"):
                self.done = True
        if self.cam_goal:                              # ease the camera toward the goal
            k = 1 - math.exp(-2.5 * dt)
            c = g.cam
            c.yaw += ((self.cam_goal[0] - c.yaw + math.pi) % (2 * math.pi) - math.pi) * k
            c.pitch += (self.cam_goal[1] - c.pitch) * k
            c.dist += (self.cam_goal[2] - c.dist) * k


def main():
    setup_window()
    game = Game()
    cam = game.cam
    if os.environ.get("CG_CAM"):
        y, p, r = (float(v) for v in os.environ["CG_CAM"].split(","))
        cam.yaw, cam.pitch, cam.dist = math.radians(y), p, r
    demo = Demo(os.environ["CG_DEMO"], game) if os.environ.get("CG_DEMO") else None
    shot = os.environ.get("CG_SHOT")
    shot_sec = float(os.environ.get("CG_SHOT_SEC", "1.0"))
    rec = None
    if os.environ.get("CG_REC"):           # pipe frames to ffmpeg (30 fps H.264)
        rec = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                "-s", f"{W}x{H}", "-r", "30", "-i", "-", "-vf", "vflip",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21",
                                "-movflags", "+faststart", os.environ["CG_REC"]],
                               stdin=subprocess.PIPE)
    fixed_step = bool(shot or rec)
    if rec:
        game.sound.log = []                 # record sound events, mixed into the video afterwards

    clock = pygame.time.Clock()
    sim_t, fps_t, frame = 0.0, 0.0, 0
    press, dragged = None, 0
    print(__doc__)
    running = True
    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        if fixed_step:
            dt = 1 / 60                     # fixed step so test shots and videos are repeatable
        sim_t += dt
        game.sound.time = sim_t
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                if game.conversation is None:
                    running = False
                else:
                    game.close_conversation()
            elif e.type == pygame.KEYDOWN:
                if game.game_over:
                    continue
                if e.key == pygame.K_b:
                    game.show_boxes = not game.show_boxes
                elif e.key == pygame.K_f and game.conversation is None:
                    game.throw()
                elif e.key == pygame.K_q:
                    game.cast_skill("q")
                elif e.key == pygame.K_e:
                    game.cast_skill("e")
                elif e.key == pygame.K_r:
                    game.interact()
                elif e.key == pygame.K_h:
                    game.take_damage(25)
                elif e.key == pygame.K_m:
                    game.sound.toggle_mute()
                elif e.key == pygame.K_F12:
                    screenshot(f"shot_{time.strftime('%H%M%S')}.png")
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                press, dragged = e.pos, 0
            elif e.type == pygame.MOUSEMOTION and e.buttons[0]:
                dragged += abs(e.rel[0]) + abs(e.rel[1])
                if dragged >= CLICK_PIXELS and game.conversation is None and not game.game_over:
                    cam.rotate(*e.rel)
            elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                if press is not None and dragged < CLICK_PIXELS:
                    game.click(*e.pos)
                press = None
            elif e.type == pygame.MOUSEWHEEL and game.conversation is None and not game.game_over:
                cam.zoom(e.y)

        keys = pygame.key.get_pressed()
        if demo:
            demo.step(sim_t, dt)
            running = running and not demo.done
        game.update(dt, game.move_input(keys), keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        game.draw()

        if rec and frame % 2 == 0:
            rec.stdin.write(read_frame())
        frame += 1
        if shot and sim_t >= shot_sec:
            screenshot(shot)
            print("dog state:", game.dog.state, "dog pos:", np.round(game.dog.pos, 2))
            running = False
        pygame.display.flip()

        fps_t += dt
        if fps_t > 0.5:
            fps_t = 0
            sel = f"  |  selected: {game.selected.name}" if game.selected else ""
            pygame.display.set_caption(f"P3 Starter  |  {clock.get_fps():.0f} fps  |  dog: {game.dog.state}{sel}")
    if rec:
        rec.stdin.close()
        rec.wait()
        # mix the logged sound events and put them into the video
        wav = os.environ["CG_REC"] + ".wav"
        game.sound.write_mix(wav, sim_t)
        tmp = os.environ["CG_REC"] + ".tmp.mp4"
        os.replace(os.environ["CG_REC"], tmp)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-i", wav, "-c:v", "copy",
                        "-af", "loudnorm=I=-20:TP=-1.5:LRA=11", "-ar", "44100", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
                        os.environ["CG_REC"]], check=True)
        os.remove(tmp)
    pygame.quit()


if __name__ == "__main__":
    main()
