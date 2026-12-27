# Mini Minecraft

Trò chơi sandbox khối 2D nhỏ lấy cảm hứng từ Minecraft — viết bằng Python thuần, chỉ dùng thư viện Tkinter có sẵn, không cần cài gì thêm.

## Cách chơi

```powershell
python mini_minecraft.py
```

## Điều khiển

| Phím | Hành động |
|---|---|
| A / D hoặc ← / → | Di chuyển |
| W / ↑ / Space | Nhảy |
| Chuột trái | Đào khối |
| Chuột phải | Đặt khối |
| 1 – 5 | Chọn khối (đất, đá, gỗ, lá, cát) |

## Ghi chú

- Thế giới được tự động lưu vào file `world.json` nằm cạnh file game.
- Nếu chưa có `world.json` (hoặc file bị lỗi), game sẽ tự tạo một thế giới mới.
- Các loại khối: cỏ, đất, đá, gỗ, lá cây, cát.