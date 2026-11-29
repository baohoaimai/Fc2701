#!/usr/bin/env python3
"""
miao_color.py — Tiêm bộ lọc chỉnh màu sân cỏ (DM_MIAO_COLOR, credit: miaomiaochinhmau)
vào present fragment shader Metal trong engine nxnative/NX2Apple:
  - 0 = Mặc định (Gốc)
  - 1 = Cỏ tươi sống động (tăng độ bão hòa + tươi màu cỏ + tương phản nhẹ)
  - 2 = Điện ảnh (tương phản ấm kiểu truyền hình bóng đá)

Tự động quét cả file .metal và host_msl.py; nếu không khớp chữ ký an toàn sẽ bỏ qua sạch
để tuyệt đối không làm lỗi biên dịch Metal.
"""

import argparse
import re
from pathlib import Path


MSL_COLOR_HELPER = r"""
// === MIAO COLOR FILTER (miaomiaochinhmau) ===
static inline float4 miao_apply_color_filter(float4 c, uint mode) {
    if (mode == 0u) return c;
    float3 rgb = c.rgb;
    float luma = dot(rgb, float3(0.2126f, 0.7152f, 0.0722f));
    if (mode == 1u) {
        // Cỏ tươi sống động
        rgb = mix(float3(luma), rgb, 1.24f);
        rgb = (rgb - 0.5f) * 1.07f + 0.5f;
        rgb.g *= 1.045f;
    } else if (mode == 2u) {
        // Điện ảnh
        rgb = mix(float3(luma), rgb, 1.12f);
        rgb = (rgb - 0.5f) * 1.13f + 0.495f;
        rgb.r *= 1.035f;
        rgb.b *= 0.965f;
    }
    return float4(clamp(rgb, 0.0f, 1.0f), c.a);
}
"""


def patch_color_shader(engine_dir: Path) -> None:
    gfx_root = engine_dir / "dm/gfx"
    if not gfx_root.is_dir():
        print(f"[COLOR] Không tìm thấy {gfx_root} — bỏ qua.")
        return

    # 1) Tìm file .metal hoặc .py chứa fragment present shader (mở rộng mẫu khớp cho NX2Apple)
    candidates = list(gfx_root.rglob("*.metal")) + list(gfx_root.rglob("host_msl*.py"))
    patched_any = False

    for f in candidates:
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "miao_apply_color_filter" in src:
            print(f"[COLOR] {f.name} đã có bộ lọc màu miaomiaochinhmau.")
            return

        # Tìm hàm fragment present trả về float4 từ tex.sample(...)
        m = re.search(
            r"(fragment\s+float4\s+\w*present\w*\s*\([^)]*\)\s*\{)([\s\S]{0,1200}?)(return\s+([^;\n]+);)",
            src,
            flags=re.IGNORECASE,
        )
        if not m:
            continue

        ret_expr = m.group(4).strip()
        # Chỉ tiêm khi biểu thức return là float4 / sample an toàn
        if "sample" not in ret_expr and "color" not in ret_expr and "c" != ret_expr:
            continue

        # Thêm function_constant(299) để host/shader có thể chuyển chế độ mà không phá buffer layout
        fc_decl = "constant uint miao_color_mode [[function_constant(299)]];\n"
        new_ret = f"return miao_apply_color_filter({ret_expr}, is_function_constant_defined(miao_color_mode) ? miao_color_mode : 0u);"
        new_block = m.group(1) + m.group(2) + new_ret
        updated = src[: m.start()] + fc_decl + MSL_COLOR_HELPER + "\n" + new_block + src[m.end() :]
        f.write_text(updated, encoding="utf-8")
        print(f"[COLOR] Đã tiêm bộ lọc màu miaomiaochinhmau vào {f.relative_to(engine_dir)}!")
        patched_any = True
        break

    if not patched_any:
        print("[COLOR] Không khớp chữ ký present fragment shader an toàn — bỏ qua để tránh lỗi biên dịch Metal.")


def main():
    ap = argparse.ArgumentParser(description="Tiêm bộ lọc màu miaomiaochinhmau vào Metal present shader")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_color_shader(args.engine_dir.resolve())


if __name__ == "__main__":
    main()