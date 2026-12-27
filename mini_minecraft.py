r"""A small, dependency-free 2D block sandbox inspired by Minecraft.

Run with: python .\mini_minecraft\mini_minecraft.py

Controls: A/D or arrow keys to move, W/Up/Space to jump while moving,
left-click to mine, right-click to place, and 1-5 to choose a block.
"""

from __future__ import annotations

import json
import math
import random
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox
from typing import cast


BLOCK_SIZE = 32
WORLD_WIDTH = 160
WORLD_HEIGHT = 24
SCREEN_WIDTH = 1000
SCREEN_HEIGHT = 680
HUD_HEIGHT = 92
UPDATE_MS = 8
RENDER_INTERVAL = 1 / 60
COLLISION_EPSILON = 0.001

BLOCK_COLORS = {
    "grass": "#69ad45",
    "dirt": "#93603d",
    "stone": "#85898c",
    "wood": "#9b6638",
    "leaves": "#3e8b4e",
    "sand": "#d9c17a",
}

HOTBAR = ("dirt", "stone", "wood", "leaves", "sand")
SAVE_VERSION = 1


@dataclass
class SaveData:
    blocks: dict[tuple[int, int], str]
    surface: list[int]
    inventory: dict[str, int]
    player_x: float
    player_y: float
    selected: int


def _read_save(path: Path) -> SaveData | None:
    try:
        raw_data: object = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None

    if not isinstance(raw_data, dict):
        raise ValueError("File lưu không đúng định dạng.")
    raw = cast(dict[str, object], raw_data)
    if type(raw.get("version")) is not int:
        raise ValueError("File lưu không đúng định dạng.")
    if raw["version"] != SAVE_VERSION:
        raise ValueError(f"Phiên bản file lưu không được hỗ trợ: {raw['version']}.")

    surface = raw.get("surface")
    if not isinstance(surface, list):
        raise ValueError("Dữ liệu địa hình trong file lưu không hợp lệ.")
    surface_values = cast(list[object], surface)
    if len(surface_values) != WORLD_WIDTH or any(
        type(height) is not int or not 0 <= height < WORLD_HEIGHT
        for height in surface_values
    ):
        raise ValueError("Dữ liệu địa hình trong file lưu không hợp lệ.")
    validated_surface = cast(list[int], surface_values)

    raw_blocks = raw.get("blocks")
    if not isinstance(raw_blocks, list):
        raise ValueError("Danh sách khối trong file lưu không hợp lệ.")
    block_values = cast(list[object], raw_blocks)
    blocks: dict[tuple[int, int], str] = {}
    for cell in block_values:
        if not isinstance(cell, list):
            raise ValueError("Có khối không hợp lệ trong file lưu.")
        cell_values = cast(list[object], cell)
        if (
            len(cell_values) != 3
            or type(cell_values[0]) is not int
            or type(cell_values[1]) is not int
            or not isinstance(cell_values[2], str)
        ):
            raise ValueError("Có khối không hợp lệ trong file lưu.")
        x = cell_values[0]
        y = cell_values[1]
        block = cell_values[2]
        if not (0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT):
            raise ValueError("Tọa độ khối trong file lưu nằm ngoài thế giới.")
        if block not in BLOCK_COLORS or (x, y) in blocks:
            raise ValueError("Loại khối hoặc tọa độ khối trong file lưu không hợp lệ.")
        blocks[(x, y)] = block

    inventory = raw.get("inventory")
    if not isinstance(inventory, dict):
        raise ValueError("Túi đồ trong file lưu không hợp lệ.")
    inventory_values = cast(dict[str, object], inventory)
    if set(inventory_values) != set(HOTBAR) or any(
        type(count) is not int or count < 0 for count in inventory_values.values()
    ):
        raise ValueError("Túi đồ trong file lưu không hợp lệ.")
    validated_inventory = {
        block: cast(int, inventory_values[block]) for block in HOTBAR
    }

    player = raw.get("player")
    if not isinstance(player, dict):
        raise ValueError("Vị trí người chơi trong file lưu không hợp lệ.")
    player_values = cast(dict[str, object], player)
    raw_player_x = player_values.get("x")
    raw_player_y = player_values.get("y")
    if (
        not isinstance(raw_player_x, (int, float))
        or isinstance(raw_player_x, bool)
        or not isinstance(raw_player_y, (int, float))
        or isinstance(raw_player_y, bool)
    ):
        raise ValueError("Vị trí người chơi trong file lưu không hợp lệ.")
    try:
        player_x = float(raw_player_x)
        player_y = float(raw_player_y)
    except OverflowError as error:
        raise ValueError("Vị trí người chơi trong file lưu không hợp lệ.") from error
    if (
        not math.isfinite(player_x)
        or not 12 <= player_x <= WORLD_WIDTH * BLOCK_SIZE - 12
        or not math.isfinite(player_y)
        or not 0 <= player_y <= WORLD_HEIGHT * BLOCK_SIZE
    ):
        raise ValueError("Vị trí người chơi trong file lưu nằm ngoài thế giới.")

    selected = raw.get("selected")
    if type(selected) is not int or not 0 <= selected < len(HOTBAR):
        raise ValueError("Ô vật liệu đang chọn trong file lưu không hợp lệ.")

    return SaveData(
        blocks=blocks,
        surface=validated_surface,
        inventory=validated_inventory,
        player_x=player_x,
        player_y=player_y,
        selected=selected,
    )


def _write_save(path: Path, save: SaveData) -> None:
    data: dict[str, object] = {
        "version": SAVE_VERSION,
        "blocks": [[x, y, block] for (x, y), block in sorted(save.blocks.items())],
        "surface": save.surface,
        "inventory": save.inventory,
        "player": {"x": save.player_x, "y": save.player_y},
        "selected": save.selected,
    }
    temporary_path = path.with_name(f"{path.name}.tmp")
    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary_path.replace(path)


class World:
    """A tile map with a gently rolling surface and a few trees."""

    def __init__(self, seed: int = 17) -> None:
        self.blocks: dict[tuple[int, int], str] = {}
        self.surface: list[int] = []
        self.inventory = {
            "dirt": 24,
            "stone": 12,
            "wood": 8,
            "leaves": 0,
            "sand": 12,
        }
        rng = random.Random(seed)
        height = 13
        for x in range(WORLD_WIDTH):
            if x % 4 == 0:
                height += rng.choice((-1, 0, 0, 1))
            height = max(9, min(16, height))
            self.surface.append(height)
            for y in range(height, WORLD_HEIGHT):
                if y == height:
                    block = "grass"
                elif y < height + 4:
                    block = "dirt"
                else:
                    block = "stone"
                self.blocks[(x, y)] = block

        for x in range(5, WORLD_WIDTH - 5):
            if rng.random() < 0.055 and all(
                (x + offset, self.surface[x + offset] - 1) not in self.blocks
                for offset in (-1, 0, 1)
            ):
                self._add_tree(x)

    def _add_tree(self, x: int) -> None:
        ground_y = self.surface[x]
        trunk_height = 3
        for y in range(ground_y - trunk_height, ground_y):
            self.blocks[(x, y)] = "wood"
        crown_y = ground_y - trunk_height
        for dx, dy in (
            (0, -2),
            (-1, -1),
            (0, -1),
            (1, -1),
            (-1, 0),
            (0, 0),
            (1, 0),
        ):
            self.blocks[(x + dx, crown_y + dy)] = "leaves"

    def get(self, x: int, y: int) -> str | None:
        return self.blocks.get((x, y))

    def is_solid(self, x: int, y: int) -> bool:
        return self.get(x, y) is not None

    def mine(self, x: int, y: int) -> str | None:
        block = self.blocks.pop((x, y), None)
        if block is not None:
            collected = "dirt" if block == "grass" else block
            self.inventory[collected] = self.inventory.get(collected, 0) + 1
        return block

    def place(self, x: int, y: int, block: str) -> bool:
        if (x, y) in self.blocks or block not in self.inventory:
            return False
        if self.inventory[block] <= 0 or not (0 <= x < WORLD_WIDTH):
            return False
        if not (0 <= y < WORLD_HEIGHT):
            return False
        self.blocks[(x, y)] = block
        self.inventory[block] -= 1
        return True


class BlockSandbox:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Block Sandbox")
        self.root.resizable(False, False)
        self.canvas = tk.Canvas(
            root,
            width=SCREEN_WIDTH,
            height=SCREEN_HEIGHT,
            background="#85c9f1",
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.pack()

        self.world = World()
        self.player_x = 8 * BLOCK_SIZE + BLOCK_SIZE / 2
        self.player_y = self.world.surface[8] * BLOCK_SIZE - 2
        self.selected = 0
        self.save_path = Path(__file__).with_name("world.json")
        self.save_disabled_reason: str | None = None
        try:
            saved = _read_save(self.save_path)
        except (OSError, ValueError) as error:
            saved = None
            self.save_disabled_reason = str(error)
            messagebox.showerror(
                "Không thể tải dữ liệu",
                f"File lưu không đọc được nên game dùng thế giới mới. "
                f"File cũ được giữ nguyên và sẽ không bị ghi đè.\n\n{error}",
                parent=self.root,
            )
        if saved is not None:
            self.world.blocks = saved.blocks
            self.world.surface = saved.surface
            self.world.inventory = saved.inventory
            self.player_x = saved.player_x
            self.player_y = saved.player_y
            self.selected = saved.selected
        self.velocity_y = 0.0
        self.grounded = False
        self.keys: set[str] = set()
        self.jump_requested = False
        self.jump_buffer = 0.0
        self.coyote_time = 0.0
        self.camera_x = 0.0
        self.last_update = time.perf_counter()
        self.last_render = self.last_update - RENDER_INTERVAL
        self.rendered_camera_tile: int | None = None
        self.world_dirty = True

        self.canvas.bind("<KeyPress>", self._key_down)
        self.canvas.bind("<KeyRelease>", self._key_up)
        self.canvas.bind("<Control-s>", self._save_shortcut)
        self.root.bind("<Escape>", self._handle_escape)
        self.canvas.bind("<Button-1>", self._mine_at_mouse)
        self.canvas.bind("<Button-3>", self._place_at_mouse)
        self.canvas.bind("<Button-2>", self._place_at_mouse)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.canvas.focus_set()
        self._tick()

    def _save_game(self) -> bool:
        if self.save_disabled_reason is not None:
            return False
        save = SaveData(
            blocks=self.world.blocks,
            surface=self.world.surface,
            inventory=self.world.inventory,
            player_x=self.player_x,
            player_y=self.player_y,
            selected=self.selected,
        )
        try:
            _write_save(self.save_path, save)
        except OSError as error:
            messagebox.showerror(
                "Không thể lưu game",
                f"Không thể ghi file {self.save_path}:\n{error}",
                parent=self.root,
            )
            return False
        return True

    def _save_shortcut(self, event: tk.Event) -> str:
        if event.keysym.lower() != "s":
            return "break"
        if self._save_game():
            messagebox.showinfo(
                "Đã lưu game",
                f"Dữ liệu đã được lưu vào:\n{self.save_path}",
                parent=self.root,
            )
        elif self.save_disabled_reason is not None:
            messagebox.showerror(
                "Không thể lưu game",
                "File lưu cũ không hợp lệ nên được giữ nguyên để tránh mất dữ liệu.",
                parent=self.root,
            )
        return "break"

    def _handle_escape(self, event: tk.Event) -> str:
        if event.keysym == "Escape":
            self._on_close()
        return "break"

    def _on_close(self) -> None:
        if not messagebox.askyesno(
            "Thoát game?",
            "Bạn có chắc muốn thoát không? Tiến trình sẽ được lưu.",
            parent=self.root,
        ):
            return
        if self._save_game():
            self.root.destroy()
            return
        if messagebox.askyesno(
            "Thoát khi chưa lưu?",
            "Không thể lưu tiến trình. Bạn vẫn muốn thoát?",
            parent=self.root,
        ):
            self.root.destroy()

    def _key_down(self, event: tk.Event) -> None:
        key = event.keysym.lower()
        if key in ("w", "up", "space") and key not in self.keys:
            self.jump_requested = True
        self.keys.add(key)
        if key in ("1", "2", "3", "4", "5"):
            self.selected = int(key) - 1

    def _key_up(self, event: tk.Event) -> None:
        self.keys.discard(event.keysym.lower())

    def _player_rect(self) -> tuple[float, float, float, float]:
        return (
            self.player_x - 10,
            self.player_y - 40,
            self.player_x + 10,
            self.player_y,
        )

    def _overlaps_solid(self) -> bool:
        left, top, right, bottom = self._player_rect()
        for tx in range(math.floor(left / BLOCK_SIZE), math.floor((right - 1) / BLOCK_SIZE) + 1):
            for ty in range(
                math.floor(top / BLOCK_SIZE),
                math.floor((bottom - COLLISION_EPSILON) / BLOCK_SIZE) + 1,
            ):
                if self.world.is_solid(tx, ty):
                    return True
        return False

    def _move_player(self, dt: float) -> None:
        speed = 205
        direction = int("d" in self.keys or "right" in self.keys) - int(
            "a" in self.keys or "left" in self.keys
        )
        self.player_x += direction * speed * dt
        if self._overlaps_solid():
            self.player_x -= direction * speed * dt
        self.player_x = max(12, min(WORLD_WIDTH * BLOCK_SIZE - 12, self.player_x))

        jump_held = bool(self.keys & {"w", "up", "space"})
        if self.jump_requested or jump_held:
            self.jump_buffer = 0.12
        else:
            self.jump_buffer = max(0.0, self.jump_buffer - dt)
        if self.grounded:
            self.coyote_time = 0.10
        else:
            self.coyote_time = max(0.0, self.coyote_time - dt)

        if self.jump_buffer > 0 and self.coyote_time > 0:
            self.velocity_y = -510
            self.grounded = False
            self.jump_buffer = 0.0
            self.coyote_time = 0.0
        self.jump_requested = False

        previous_y = self.player_y
        self.velocity_y = min(850, self.velocity_y + 1450 * dt)
        self.player_y += self.velocity_y * dt
        self.grounded = False
        if self._overlaps_solid():
            if self.velocity_y >= 0:
                self.player_y = (
                    math.floor((self.player_y - COLLISION_EPSILON) / BLOCK_SIZE)
                    * BLOCK_SIZE
                )
                self.grounded = True
            else:
                self.player_y = (
                    math.floor((self.player_y - 40) / BLOCK_SIZE) + 1
                ) * BLOCK_SIZE + 40
            self.velocity_y = 0
            if previous_y == self.player_y:
                self.grounded = self.velocity_y == 0

        self.player_y = min(WORLD_HEIGHT * BLOCK_SIZE - 42, self.player_y)

    def _tile_at(self, mouse_x: int, mouse_y: int) -> tuple[int, int]:
        world_x = mouse_x + self.camera_x
        return int(world_x // BLOCK_SIZE), int(mouse_y // BLOCK_SIZE)

    def _in_reach(self, x: int, y: int) -> bool:
        player_tile_x = self.player_x / BLOCK_SIZE
        player_tile_y = self.player_y / BLOCK_SIZE
        return math.hypot(x + 0.5 - player_tile_x, y + 0.5 - player_tile_y) <= 6

    def _mine_at_mouse(self, event: tk.Event) -> None:
        x, y = self._tile_at(event.x, event.y)
        if self._in_reach(x, y):
            if self.world.mine(x, y) is not None:
                self.world_dirty = True

    def _place_at_mouse(self, event: tk.Event) -> None:
        x, y = self._tile_at(event.x, event.y)
        if not self._in_reach(x, y):
            return
        block = HOTBAR[self.selected]
        candidates = ((x, y), (x, y - 1), (x - 1, y), (x + 1, y), (x, y + 1))
        for tx, ty in candidates:
            if self.world.get(tx, ty) is not None:
                continue
            left, top, right, bottom = self._player_rect()
            block_left = tx * BLOCK_SIZE
            block_top = ty * BLOCK_SIZE
            if (
                right > block_left
                and left < block_left + BLOCK_SIZE
                and bottom > block_top
                and top < block_top + BLOCK_SIZE
            ):
                continue
            if self.world.place(tx, ty, block):
                self.world_dirty = True
                break

    def _draw_background(self) -> None:
        self.canvas.delete("background")
        self.canvas.create_rectangle(
            0,
            0,
            SCREEN_WIDTH,
            SCREEN_HEIGHT - HUD_HEIGHT,
            fill="#85c9f1",
            outline="",
            tags=("background",),
        )
        self.canvas.create_oval(
            740, 56, 812, 128, fill="#ffe38a", outline="", tags=("background",)
        )
        for cloud_x, cloud_y in ((140, 88), (440, 145), (880, 205)):
            shift = (cloud_x - self.camera_x * 0.18) % (SCREEN_WIDTH + 180) - 90
            self.canvas.create_oval(
                shift,
                cloud_y,
                shift + 72,
                cloud_y + 25,
                fill="#eaf7ff",
                outline="",
                tags=("background",),
            )
            self.canvas.create_oval(
                shift + 20,
                cloud_y - 13,
                shift + 56,
                cloud_y + 22,
                fill="#eaf7ff",
                outline="",
                tags=("background",),
            )
        self.canvas.tag_lower("background")

    def _draw_world(self) -> None:
        self.canvas.delete("world")
        first_x = max(0, int(self.camera_x // BLOCK_SIZE) - 1)
        last_x = min(
            WORLD_WIDTH,
            int((self.camera_x + SCREEN_WIDTH) // BLOCK_SIZE) + 2,
        )
        for x in range(first_x, last_x):
            for y in range(WORLD_HEIGHT):
                block = self.world.get(x, y)
                if block is None:
                    continue
                left = x * BLOCK_SIZE - self.camera_x
                top = y * BLOCK_SIZE
                color = BLOCK_COLORS[block]
                self.canvas.create_rectangle(
                    left,
                    top,
                    left + BLOCK_SIZE,
                    top + BLOCK_SIZE,
                    fill=color,
                    outline="#000000",
                    width=1,
                    tags=("world",),
                )
                if block == "grass":
                    self.canvas.create_rectangle(
                        left,
                        top,
                        left + BLOCK_SIZE,
                        top + 6,
                        fill="#87cf58",
                        outline="",
                        tags=("world",),
                    )
                elif block == "stone":
                    self.canvas.create_line(
                        left + 6,
                        top + 21,
                        left + 14,
                        top + 16,
                        fill="#aeb2b4",
                        width=2,
                        tags=("world",),
                    )
                    self.canvas.create_line(
                        left + 20,
                        top + 8,
                        left + 26,
                        top + 12,
                        fill="#707578",
                        width=2,
                        tags=("world",),
                    )
                elif block == "wood":
                    self.canvas.create_line(
                        left + 10,
                        top,
                        left + 10,
                        top + BLOCK_SIZE,
                        fill="#704628",
                        width=2,
                        tags=("world",),
                    )
                    self.canvas.create_line(
                        left + 23,
                        top,
                        left + 23,
                        top + BLOCK_SIZE,
                        fill="#ba8750",
                        width=2,
                        tags=("world",),
                    )
                elif block == "leaves":
                    self.canvas.create_oval(
                        left + 5,
                        top + 5,
                        left + 12,
                        top + 12,
                        fill="#60a65e",
                        outline="",
                        tags=("world",),
                    )

    def _draw_player(self) -> None:
        self.canvas.delete("player")
        x = self.player_x - self.camera_x
        y = self.player_y
        self.canvas.create_oval(
            x - 11,
            y - 42,
            x + 11,
            y - 20,
            fill="#f3c59a",
            outline="#503f37",
            width=2,
            tags=("player",),
        )
        self.canvas.create_rectangle(
            x - 12,
            y - 21,
            x + 12,
            y - 3,
            fill="#427bd1",
            outline="#263e6b",
            width=2,
            tags=("player",),
        )
        self.canvas.create_line(
            x - 7, y - 2, x - 9, y, fill="#303541", width=4, tags=("player",)
        )
        self.canvas.create_line(
            x + 7, y - 2, x + 9, y, fill="#303541", width=4, tags=("player",)
        )
        self.canvas.create_oval(
            x - 5, y - 35, x - 2, y - 32, fill="#352b28", outline="", tags=("player",)
        )
        self.canvas.create_oval(
            x + 3, y - 35, x + 6, y - 32, fill="#352b28", outline="", tags=("player",)
        )

    def _draw_hud(self) -> None:
        self.canvas.delete("hud")
        top = SCREEN_HEIGHT - HUD_HEIGHT
        self.canvas.create_rectangle(
            0, top, SCREEN_WIDTH, SCREEN_HEIGHT, fill="#202933", outline="", tags=("hud",)
        )
        self.canvas.create_text(
            18,
            top + 17,
            text="BLOCK SANDBOX",
            anchor="w",
            fill="#f4f6f7",
            font=("Segoe UI", 13, "bold"),
            tags=("hud",),
        )
        self.canvas.create_text(
            18,
            top + 44,
            text="A/D di chuyển   W / Space nhảy (giữ để nhảy liên tục)   Chuột trái đào   Chuột phải đặt",
            anchor="w",
            fill="#c6d0d9",
            font=("Segoe UI", 10),
            tags=("hud",),
        )
        for index, block in enumerate(HOTBAR):
            x = 585 + index * 75
            y = top + 13
            selected = index == self.selected
            self.canvas.create_rectangle(
                x,
                y,
                x + 60,
                y + 60,
                fill="#495564" if selected else "#303b47",
                outline="#ffd45c" if selected else "#687582",
                width=3 if selected else 1,
                tags=("hud",),
            )
            self.canvas.create_rectangle(
                x + 16,
                y + 8,
                x + 44,
                y + 36,
                fill=BLOCK_COLORS[block],
                outline="#13191f",
                tags=("hud",),
            )
            self.canvas.create_text(
                x + 30,
                y + 48,
                text=f"{index + 1}  {self.world.inventory[block]}",
                fill="white",
                font=("Segoe UI", 9, "bold"),
                tags=("hud",),
            )
        self.canvas.create_text(
            18,
            top + 70,
            text="Đào khối để nhặt; chọn ô 1-5 để xây. Ctrl+S lưu; tự lưu khi thoát.",
            anchor="w",
            fill="#91a2b2",
            font=("Segoe UI", 9),
            tags=("hud",),
        )

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(now - self.last_update, 0.05)
        self.last_update = now
        self._move_player(dt)
        target_camera = self.player_x - SCREEN_WIDTH * 0.42
        max_camera = WORLD_WIDTH * BLOCK_SIZE - SCREEN_WIDTH
        new_camera_x = max(0, min(max_camera, target_camera))
        camera_delta = self.camera_x - new_camera_x
        self.camera_x = new_camera_x
        camera_tile = int(self.camera_x // BLOCK_SIZE)
        if self.world_dirty or camera_tile != self.rendered_camera_tile:
            self._draw_world()
            self.world_dirty = False
            self.rendered_camera_tile = camera_tile
            self.canvas.tag_raise("player")
            self.canvas.tag_raise("hud")
        elif camera_delta:
            self.canvas.tk.call(self.canvas, "move", "world", camera_delta, 0)

        if now - self.last_render >= RENDER_INTERVAL:
            self._draw_background()
            self._draw_player()
            self._draw_hud()
            self.last_render = now
        self.root.after(UPDATE_MS, self._tick)


def main() -> None:
    root = tk.Tk()
    BlockSandbox(root)
    root.mainloop()


if __name__ == "__main__":
    main()
