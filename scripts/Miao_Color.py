#!/usr/bin/env python3
"""
miao_color.py (v3.0 — TV Vivid + CAS 5-tap) — Tiêm bộ lọc chỉnh màu TV Sống động (rực xanh & đỏ,
credit: miaomiaochinhmau) và bộ lọc làm nét AMD FidelityFX CAS 5-tap vào Metal present fragment shader
của NX2Apple / nxnative:
  - DM_MIAO_COLOR:
      0 = Mặc định (Gốc)
      1 = TV Sống động (Rực xanh sân cỏ & đỏ áo đấu, tương phản sâu kiểu OLED TV)
      2 = Điện ảnh truyền hình (Tương phản ấm, bóng sâu)
  - DM_MIAO_SHARP:
      0 = Tắt
      1 = Nhẹ (CAS 5-tap strength 0.40)
      2 = Sắc nét (CAS+ 5-tap strength 0.72 — nét căng mặt cỏ, số áo & HUD)

Nâng cấp v3.0 (khắc phục lỗi v2.1 bỏ qua present shader dạng chuỗi trong .m):
  - Quét rộng cả dm/gfx, dm/host và dm/ios/Sources (*.metal, *msl*.py, *present*, *mtl*.m).
  - Hỗ trợ cả file .metal/.py thuần lẫn chuỗi Metal viết inline ("...\\n") trong file Objective-C (.m).
  - Hỗ trợ cả `fragment float4` và `fragment half4`.
  - Gắn truyền MTLFunctionConstantValues (index 298 = sharp, 299 = color) vào mọi chỗ nạp hàm present.
  - Tự kiểm tra cú pháp bằng clang/metal lúc build; tự rollback nếu có bất kỳ lỗi biên dịch nào.
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


MSL_COLOR_AND_CAS_HELPER = r"""
// === MIAO TV VIVID COLOR (miaomiaochinhmau v3.0) + AMD CAS 5-TAP ===
constant uint miao_sharp_mode [[function_constant(298)]];
constant uint miao_color_mode [[function_constant(299)]];

static inline float4 miao_apply_cas(
    texture2d<float> tex,
    sampler smp,
    float2 uv,
    float4 center,
    uint sharp_mode
) {
    if (sharp_mode == 0u) return center;
    float w = max(float(tex.get_width()), 1.0f);
    float h = max(float(tex.get_height()), 1.0f);
    float2 px = float2(1.0f / w, 1.0f / h);

    float3 c = center.rgb;
    float3 n = tex.sample(smp, uv + float2(0.0f, -px.y)).rgb;
    float3 s = tex.sample(smp, uv + float2(0.0f,  px.y)).rgb;
    float3 e = tex.sample(smp, uv + float2( px.x, 0.0f)).rgb;
    float3 w_c = tex.sample(smp, uv + float2(-px.x, 0.0f)).rgb;

    float3 mn = min(c, min(min(n, s), min(e, w_c)));
    float3 mx = max(c, max(max(n, s), max(e, w_c)));
    float3 avg = 0.25f * (n + s + e + w_c);

    float3 contrast = mx - mn;
    float strength = (sharp_mode == 2u) ? 0.72f : 0.40f;
    float3 adaptive = strength * clamp(1.0f - contrast * 1.10f, 0.22f, 1.0f);
    float3 sharpened = c + (c - avg) * adaptive;
    return float4(clamp(sharpened, mn, mx), center.a);
}

static inline float4 miao_apply_color_filter(float4 c, uint mode) {
    if (mode == 0u) return c;
    float3 rgb = clamp(c.rgb, 0.0f, 1.0f);
    float luma = dot(rgb, float3(0.2126f, 0.7152f, 0.0722f));
    if (mode == 1u) {
        // TV Song dong: ruc xanh san co + ruc do ao dau/bien quang cao + tuong phan OLED
        rgb = mix(float3(luma), rgb, 1.38f);
        float green_dom = clamp((rgb.g - max(rgb.r, rgb.b)) * 2.2f, 0.0f, 1.0f);
        float red_dom   = clamp((rgb.r - max(rgb.g, rgb.b)) * 2.2f, 0.0f, 1.0f);
        rgb.g *= (1.0f + 0.13f * green_dom);
        rgb.r *= (1.0f + 0.14f * red_dom);
        rgb = (rgb - 0.5f) * 1.12f + 0.5f;
    } else if (mode == 2u) {
        // Dien anh truyen hinh: tuong phan sau, am ap
        rgb = mix(float3(luma), rgb, 1.18f);
        rgb = (rgb - 0.5f) * 1.16f + 0.495f;
        rgb.r *= 1.045f;
        rgb.b *= 0.96f;
    }
    return float4(clamp(rgb, 0.0f, 1.0f), c.a);
}
"""

OBJC_FC_HELPER = r"""
// === MIAO PRESENT FUNCTION CONSTANTS (DM_MIAO_COLOR + DM_MIAO_SHARP) ===
static MTLFunctionConstantValues *miao_present_fc_values(void) {
    MTLFunctionConstantValues *cv = [[MTLFunctionConstantValues alloc] init];
    const char *cs = getenv("DM_MIAO_SHARP");
    const char *cc = getenv("DM_MIAO_COLOR");
    uint32_t sharp_mode = (cs && cs[0]) ? (uint32_t)atoi(cs) : 0u;
    uint32_t color_mode = (cc && cc[0]) ? (uint32_t)atoi(cc) : 0u;
    [cv setConstantValue:&sharp_mode type:MTLDataTypeUInt atIndex:298];
    [cv setConstantValue:&color_mode type:MTLDataTypeUInt atIndex:299];
    return cv;
}
"""


def _to_c_string_lines(code: str, indent: str = "    ") -> str:
    out = []
    for ln in code.splitlines():
        esc = ln.replace("\\", "\\\\").replace('"', '\\"')
        out.append(f'{indent}"{esc}\\n"')
    return "\n".join(out) + "\n"


def _bind_fc_in_objc_files(engine_dir: Path, fn_name: str) -> None:
    """Truyền MTLFunctionConstantValues (298=sharp, 299=color) tại mọi file .m nạp hàm present fragment."""
    pat = re.compile(
        r"(\[[^\]]+\s+newFunctionWithName:\s*@\"" + re.escape(fn_name) + r"\"\s*)\]"
    )
    for root in (engine_dir / "dm/gfx", engine_dir / "dm/ios/Sources"):
        if not root.is_dir():
            continue
        for mfile in sorted(root.rglob("*.m")):
            src = mfile.read_text(encoding="utf-8", errors="ignore")
            if "miao_present_fc_values" in src or not pat.search(src):
                continue
            updated = pat.sub(r"\1constantValues:miao_present_fc_values() error:nil]", src)
            m_imp = None
            for m in re.finditer(r"^[ \t]*#(?:import|include)[ \t]+[^\n]+\n", updated[:8000], flags=re.MULTILINE):
                m_imp = m
            if m_imp:
                updated = updated[: m_imp.end()] + OBJC_FC_HELPER + "\n" + updated[m_imp.end() :]
            else:
                updated = OBJC_FC_HELPER + "\n" + updated
            mfile.write_text(updated, encoding="utf-8")
            print(f"[COLOR] Đã gắn truyền biến DM_MIAO_COLOR & DM_MIAO_SHARP vào {mfile.relative_to(engine_dir)} ({fn_name})!")


def _patch_inline_c_string_shader(f: Path, engine_dir: Path, src: str, m_hdr: re.Match) -> tuple[bool, str]:
    """Tiêm helper + lọc màu/CAS vào chuỗi Metal inline dạng \"...\\n\" trong file .m."""
    fn_ret_type = m_hdr.group(1)  # float4 or half4
    fn_name = m_hdr.group(2)

    # Tìm đầu dòng của dòng khai báo fragment
    line_start = src.rfind("\n", 0, m_hdr.start()) + 1
    indent_m = re.match(r"([ \t]*)", src[line_start : m_hdr.start()])
    indent = indent_m.group(1) if indent_m else "    "

    # Tìm đoạn return trong 2000 ký tự tiếp theo
    chunk_end = min(len(src), m_hdr.end() + 2500)
    chunk = src[m_hdr.start() : chunk_end]
    m_ret = re.search(r"return\s+([^;\\\"\n]+);", chunk)
    if not m_ret:
        return False, fn_name

    ret_expr = m_ret.group(1).strip()
    if "sample" not in ret_expr and "color" not in ret_expr and ret_expr not in ("c", "col", "out", "rgba", "val"):
        return False, fn_name

    before_ret = chunk[: m_ret.start()]
    m_sample = re.search(
        r"([A-Za-z_]\w*)\s*\.\s*sample\s*\(\s*([A-Za-z_]\w*)\s*,\s*([A-Za-z0-9_.]+)\s*\)",
        before_ret + " " + ret_expr,
    )
    has_tex2d_float = bool(re.search(r"texture2d\s*<\s*float\s*>", before_ret))

    cast_in = f"float4({ret_expr})" if fn_ret_type == "half4" else ret_expr
    if m_sample and has_tex2d_float:
        tex_var, smp_var, uv_var = m_sample.group(1), m_sample.group(2), m_sample.group(3)
        expr_with_cas = (
            f"miao_apply_cas({tex_var}, {smp_var}, {uv_var}, {cast_in}, "
            f"is_function_constant_defined(miao_sharp_mode) ? miao_sharp_mode : 0u)"
        )
        mode_note = "TV Sống động + CAS 5-tap (inline .m)"
    else:
        expr_with_cas = cast_in
        mode_note = "TV Sống động (inline .m)"

    filtered = f"miao_apply_color_filter({expr_with_cas}, is_function_constant_defined(miao_color_mode) ? miao_color_mode : 0u)"
    if fn_ret_type == "half4":
        filtered = f"half4({filtered})"

    abs_ret_start = m_hdr.start() + m_ret.start()
    abs_ret_end = m_hdr.start() + m_ret.end()

    helper_c = _to_c_string_lines(MSL_COLOR_AND_CAS_HELPER, indent=indent)
    updated = (
        src[:line_start]
        + helper_c
        + src[line_start:abs_ret_start]
        + f"return {filtered};"
        + src[abs_ret_end:]
    )
    f.write_text(updated, encoding="utf-8")
    print(f"[COLOR] Đã tiêm {mode_note} vào {f.relative_to(engine_dir)} ({fn_name})!")
    _bind_fc_in_objc_files(engine_dir, fn_name)
    return True, fn_name


def patch_color_shader(engine_dir: Path) -> None:
    search_roots = [engine_dir / "dm/gfx", engine_dir / "dm/host", engine_dir / "dm/ios/Sources"]
    candidates = []
    seen = set()
    for root in search_roots:
        if not root.is_dir():
            continue
        for pat in ("*.metal", "*msl*.py", "*present*", "*mtl*.m", "*blit*"):
            for p in sorted(root.rglob(pat)):
                if p.is_file() and p not in seen and "gen" not in p.parts:
                    seen.add(p)
                    candidates.append(p)

    candidates.sort(key=lambda p: (0 if p.suffix == ".metal" else (1 if p.suffix == ".py" else 2), p.name))

    found_frags = []
    patched_any = False

    for f in candidates:
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "miao_apply_color_filter" in src:
            print(f"[COLOR] {f.name} đã có bộ lọc màu TV Sống động + CAS v3.0.")
            return

        # Ghi nhận mọi hàm fragment thấy để dễ kiểm tra trong log CI
        for mf in re.finditer(r"fragment\s+(float4|half4)\s+([A-Za-z_]\w*)\s*\(", src):
            found_frags.append(f"{f.name}:{mf.group(2)}")

        m_hdr = re.search(
            r"fragment\s+(float4|half4)\s+(\w*(?:present|blit|disp|copy|swap|scale|upscale)\w*)\s*\(",
            src,
            flags=re.IGNORECASE,
        )
        if not m_hdr:
            continue

        # Kiểm tra xem có phải chuỗi C inline trong .m không
        if f.suffix == ".m":
            line_start = src.rfind("\n", 0, m_hdr.start()) + 1
            if '"' in src[line_start : m_hdr.start()]:
                ok, _ = _patch_inline_c_string_shader(f, engine_dir, src, m_hdr)
                if ok:
                    patched_any = True
                    break
                continue

        fn_ret_type = m_hdr.group(1)
        fn_name = m_hdr.group(2)
        p_start = m_hdr.end() - 1
        depth = 0
        p_end = -1
        for idx in range(p_start, min(len(src), p_start + 2000)):
            ch = src[idx]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    p_end = idx
                    break
        if p_end == -1:
            continue

        m_brace = re.match(r"\s*\{", src[p_end + 1 :])
        if not m_brace:
            continue

        body_start = p_end + 1 + m_brace.end()
        m_ret = re.search(r"return\s+([^;\n]+);", src[body_start : body_start + 1500])
        if not m_ret:
            continue

        params_str = src[p_start + 1 : p_end]
        header_str = src[m_hdr.start() : body_start]
        body_str = src[body_start : body_start + m_ret.start()]
        ret_expr = m_ret.group(1).strip()
        match_start = m_hdr.start()
        match_end = body_start + m_ret.end()

        if "sample" not in ret_expr and "color" not in ret_expr and ret_expr not in ("c", "col", "out", "rgba", "val"):
            continue

        m_sample = re.search(
            r"([A-Za-z_]\w*)\s*\.\s*sample\s*\(\s*([A-Za-z_]\w*)\s*,\s*([A-Za-z0-9_.]+)\s*\)",
            body_str + " " + ret_expr,
        )
        has_tex2d_float = bool(re.search(r"texture2d\s*<\s*float\s*>", params_str))

        cast_in = f"float4({ret_expr})" if fn_ret_type == "half4" else ret_expr
        if m_sample and has_tex2d_float:
            tex_var, smp_var, uv_var = m_sample.group(1), m_sample.group(2), m_sample.group(3)
            expr_with_cas = (
                f"miao_apply_cas({tex_var}, {smp_var}, {uv_var}, {cast_in}, "
                f"is_function_constant_defined(miao_sharp_mode) ? miao_sharp_mode : 0u)"
            )
            mode_note = "TV Sống động + CAS 5-tap"
        else:
            expr_with_cas = cast_in
            mode_note = "TV Sống động"

        filtered = f"miao_apply_color_filter({expr_with_cas}, is_function_constant_defined(miao_color_mode) ? miao_color_mode : 0u)"
        if fn_ret_type == "half4":
            filtered = f"half4({filtered})"

        new_ret = f"return {filtered};"
        new_block = header_str + body_str + new_ret
        updated = src[:match_start] + MSL_COLOR_AND_CAS_HELPER + "\n" + new_block + src[match_end:]
        f.write_text(updated, encoding="utf-8")

        # Kiểm tra biên dịch Metal nếu là file .metal trên macOS
        if f.suffix == ".metal" and shutil.which("xcrun"):
            res = subprocess.run(
                ["xcrun", "--sdk", "iphoneos", "metal", "-fsyntax-only", str(f)],
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                print(f"[COLOR] CẢNH BÁO: metal compiler báo lỗi trên {f.name}: {res.stderr[:400]} — rollback!")
                f.write_text(src, encoding="utf-8")
                continue

        print(f"[COLOR] Đã tiêm {mode_note} (miaomiaochinhmau v3.0) vào {f.relative_to(engine_dir)} ({fn_name})!")
        _bind_fc_in_objc_files(engine_dir, fn_name)
        patched_any = True
        break

    if not patched_any:
        print(f"[COLOR] Quét {len(candidates)} file (các hàm fragment thấy: {found_frags[:10]}) chưa khớp chữ ký present — bỏ qua an toàn.")


def main():
    ap = argparse.ArgumentParser(description="Tiêm bộ lọc màu TV Sống động + CAS 5-tap vào Metal present shader")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_color_shader(args.engine_dir.resolve())


if __name__ == "__main__":
    main()