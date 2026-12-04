"""Shop catalog and session-local purchases, independent of rendering."""

from dataclasses import dataclass
from skills import MAX_SKILL_LEVEL


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    description: str
    price: int
    available: bool = True
    max_level: int = 1


ITEMS = (
    Item("shoes", "가벼운 운동화", "걷기 / 달리기 속도 25% 증가", 50),
    Item("ball", "공 던지기 장갑", "공을 던지는 전방 속도 40% 증가", 80),
)

SKILL_ITEMS = (
    Item("dash_upgrade", "돌진 강화", "돌진 거리 / 피해 증가", 100, max_level=MAX_SKILL_LEVEL),
    Item("dog_bash_upgrade", "강아지 몸통박치기 강화",
         "인식 사거리 / 피해 증가", 100, max_level=MAX_SKILL_LEVEL),
)


class Shop:
    def __init__(self, gold=200, items=ITEMS):
        self.gold = gold
        self.items = tuple(items)
        self.owned = set()
        self.levels = {}

    def price(self, item):
        return item.price * (self.levels.get(item.id, 0) + 1) if item.max_level > 1 else item.price

    def purchase(self, item_id, player):
        item = next((item for item in self.items if item.id == item_id), None)
        if item is None:
            return "판매하지 않는 상품이에요."
        if not item.available:
            return "스킬 구현 후 구매할 수 있어요."
        level = self.levels.get(item.id, 0)
        if item.max_level > 1 and level >= item.max_level:
            return "최대 강화 단계예요."
        if item.max_level == 1 and item.id in self.owned:
            return "이미 구매한 상품이에요."
        price = self.price(item)
        if self.gold < price:
            return "소지금이 부족해요."
        if item.max_level > 1:
            self.levels[item.id] = level + 1
            player.skill_levels[item.id] = level + 1
        elif item.id == "shoes":
            player.WALK *= 1.25
            player.SPRINT *= 1.25
        elif item.id == "ball":
            speed, height = player.THROW_SPEED
            player.THROW_SPEED = (speed * 1.4, height)
        self.gold -= price
        self.owned.add(item.id)
        if item.max_level > 1:
            return f"{item.name} {level + 1}/{item.max_level}단계 완료!"
        return f"{item.name} 구매 완료! 효과가 적용됐어요."
