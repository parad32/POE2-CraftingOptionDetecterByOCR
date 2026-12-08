import threading

from poe2macro.batch_engine import BatchEngine, BatchParams, BatchStop
from poe2macro.macro_engine import RunResult, StopReason

POINTS = {
    "bench_open": (500, 10),
    "bench_slot": (500, 300),
    "chaos": (800, 600),
    "bag": (900, 700),
    "stash_open": (50, 10),
}
CELLS = [(110, 210), (110, 260), (110, 310)]


class Fake:
    def __init__(self, crafts: list[int], lit_before: list[bool] | None = None, craft_reason=StopReason.DETECTED):
        self.events: list[str] = []
        self.pos = (0, 0)
        self.crafts = list(crafts)  # 아이템별 감지까지 필요한 클릭 수
        self.lit_before = list(lit_before or [])
        self.craft_reason = craft_reason
        self.on_click = None
        self.shift = False

    # 입력
    def move_to(self, x, y):
        self.pos = (x, y)

    def left_click(self):
        self.events.append(f"L{self.pos}")
        if self.on_click:
            self.on_click()

    def right_click(self):
        self.events.append(f"R{self.pos}{'+S' if self.shift else ''}")

    def shift_down(self):
        self.shift = True

    def shift_up(self):
        self.shift = False

    def cursor(self):
        return self.pos

    def lit_now(self):
        return self.lit_before.pop(0) if self.lit_before else False

    def craft(self, max_clicks, stop, on_clicks):
        need = self.crafts.pop(0)
        if need > max_clicks:
            self.events.append(f"craft{max_clicks}@{self.pos}")
            return RunResult(StopReason.MAX_CLICKS, max_clicks, None)
        self.events.append(f"craft{need}@{self.pos}")
        on_clicks(need)
        return RunResult(self.craft_reason, need, None)


def params(**kw):
    base = dict(cells=CELLS[:2], points=POINTS, chaos_limit=100, step_delay_s=0, hover_s=0)
    base.update(kw)
    return BatchParams(**base)


def run(fake, p, stop=None):
    eng = BatchEngine(fake, fake.cursor, fake.lit_now, fake.craft)
    return eng.run(p, stop or threading.Event())


def test_full_cycle_order():
    f = Fake([3, 5])
    r = run(f, params())
    assert r.reason is BatchStop.DONE
    assert (r.items_done, r.chaos_used) == (2, 8)
    first = f.events[:10]
    assert first == [
        f"L{CELLS[0]}",               # 1) 보관함에서 집기
        f"L{POINTS['bench_open']}",   # 2) 제작대 열기
        f"L{POINTS['bench_slot']}",   # 3) 제작대에 놓기
        f"R{POINTS['chaos']}+S",      # 4) Shift + 카오스 우클릭
        f"craft3@{POINTS['bench_slot']}",
        f"L{POINTS['bench_slot']}",   # 5) 제작대에서 집기
        f"L{POINTS['bag']}",          #    소지품에 놓기
        f"L{POINTS['stash_open']}",   # 6) 인벤토리 열기
        f"L{POINTS['bag']}",          # 7) 소지품에서 집기
        f"L{CELLS[0]}",               #    원래 칸에 놓기
    ]
    assert f.events[10] == f"L{CELLS[1]}"
    assert f.shift is False


def test_already_lit_skips_chaos():
    f = Fake([4], lit_before=[True, False])
    r = run(f, params())
    assert r.reason is BatchStop.DONE
    assert r.skipped == 1 and r.chaos_used == 4
    assert not any(e.startswith("R") for e in f.events[:8])
    assert sum(e.startswith("R") for e in f.events) == 1


def test_chaos_limit_accumulates_and_stops_on_bench():
    f = Fake([6, 6])
    r = run(f, params(chaos_limit=10))
    assert r.reason is BatchStop.CHAOS_LIMIT
    assert r.items_done == 1 and r.chaos_used == 10
    # 두 번째 아이템은 남은 한도(4)로 제작하고 제작대에 둔 채 정지
    assert f.events[-1] == f"craft4@{POINTS['bench_slot']}"
    assert f.shift is False


def test_limit_reached_exactly_stops_before_next_item():
    f = Fake([5, 1])
    r = run(f, params(chaos_limit=5))
    assert r.reason is BatchStop.CHAOS_LIMIT
    assert r.items_done == 1
    assert f.events[-1] == f"L{CELLS[0]}"  # 다음 아이템은 꺼내지 않음


def test_user_stop_mid_steps_releases_shift():
    f = Fake([3, 3])
    stop = threading.Event()
    clicks = {"n": 0}

    def on_click():
        clicks["n"] += 1
        if clicks["n"] == 2:
            stop.set()

    f.on_click = on_click
    r = run(f, params(), stop)
    assert r.reason is BatchStop.USER
    assert len(f.events) == 2
    assert f.shift is False


def test_craft_user_stop_propagates():
    f = Fake([3], craft_reason=StopReason.USER)
    r = run(f, params())
    assert r.reason is BatchStop.USER
    assert r.items_done == 0


def test_mouse_moved_between_steps():
    f = Fake([3])
    orig = f.move_to

    def move_then_drift(x, y):
        orig(x, y)

    f.move_to = move_then_drift
    real_click = f.left_click

    def click_and_drift():
        real_click()
        f.pos = (f.pos[0] + 300, f.pos[1])  # 사용자가 마우스를 크게 움직임

    f.left_click = click_and_drift
    r = run(f, params())
    assert r.reason is BatchStop.MOUSE_MOVED
    assert len(f.events) == 1


def test_item_success_callback_skips_already_lit():
    f = Fake([2, 2], lit_before=[False, True, False])
    hits = []
    eng = BatchEngine(f, f.cursor, f.lit_now, f.craft)
    r = eng.run(params(cells=CELLS), threading.Event(), None, lambda i, t: hits.append((i, t)))
    assert r.reason is BatchStop.DONE and r.skipped == 1
    assert hits == [(1, 3), (3, 3)]  # 2번은 처음부터 옵션이 있어 제외
