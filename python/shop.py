"""Shop catalog and session-local purchases, independent of rendering."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    description: str
    price: int


ITEMS = (
    Item("shoes", "가벼운 운동화", "걷기 / 달리기 속도 25% 증가", 50),
    Item("ball", "공 던지기 장갑", "공을 던지는 전방 속도 40% 증가", 80),
)


class Shop:
    def __init__(self, gold=200, items=ITEMS):
        self.gold = gold
        self.items = tuple(items)
        self.owned = set()

    def purchase(self, item_id, player):
        item = next((item for item in self.items if item.id == item_id), None)
        if item is None:
            return "판매하지 않는 상품이에요."
        if item.id in self.owned:
            return "이미 구매한 상품이에요."
        if self.gold < item.price:
            return "소지금이 부족해요."
        if item.id == "shoes":
            player.WALK *= 1.25
            player.SPRINT *= 1.25
        elif item.id == "ball":
            speed, height = player.THROW_SPEED
            player.THROW_SPEED = (speed * 1.4, height)
        self.gold -= item.price
        self.owned.add(item.id)
        return f"{item.name} 구매 완료! 효과가 적용됐어요."
