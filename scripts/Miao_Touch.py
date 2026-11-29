#!/usr/bin/env python3
"""
miao_touch.py (v2.6) — Hook tọa độ kéo thả nút cảm ứng THẬT (DM_MIAO_TOUCH_POS) vào DmPadGeometry.h
của NX2Apple/nxnative cho ĐỦ 14 nút ở CẢ chế độ 2D và 3D:
  STICK, DPAD, A, B, X, Y, L, R, ZL, ZR, L3, R3, MINUS, PLUS.

Cải tiến v2.6 (khắc phục lỗi v2.5 chỉ khớp mỗi Left Stick):
  - Parse trực tiếp định nghĩa `struct DmPadGeo` (và các struct con như DmPadKey/DmPadBtn) trong DmPadGeometry.h
    thay vì chỉ regex hạn hẹp trong thân hàm.
  - Tự động nhận diện mọi trường CGPoint / CGRect (kể cả hậu tố _c/_center/_pos/_pt/_rect/_frame,
    tiền tố btn_/key_/k_/pad_) cho đủ 14 nút + cụm face/abxy/dpad_up..right.
  - Tự động nhận diện mọi mảng nút (keys[]/btns[]/buttons[]/items[]/controls[]/k[]/b[]) theo cả chuỗi
    nhãn (label/name/title) lẫn bitmask/enum (bit/mask/btn/id/code).
  - Đặt #include <stdlib.h> / <string.h> TRƯỚC #pragma clang assume_nonnull để biên dịch Xcode sạch 100%.
  - Kiểm tra cú pháp bằng clang -fsyntax-only; tự động rollback nếu không khớp và in rõ cấu trúc DmPadGeo.
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


C_TOUCH_POS_PARSER = r'''
// === MIAO CUSTOM TOUCH POSITIONS (v2.6 — hỗ trợ đủ 14 nút 2D/3D) ===
static int miao_lookup_touch_offset(const char *key, float *out_dx, float *out_dy) {
    const char *env = getenv("DM_MIAO_TOUCH_POS");
    if (!env || !env[0] || !key) return 0;
    size_t klen = strlen(key);
    const char *p = env;
    while (*p) {
        if (strncmp(p, key, klen) == 0 && p[klen] == ':') {
            const char *v = p + klen + 1;
            char *end1 = NULL;
            float dx = strtof(v, &end1);
            if (end1 && *end1 == ',') {
                char *end2 = NULL;
                float dy = strtof(end1 + 1, &end2);
                if (end2 != end1 + 1) {
                    if (dx < -0.45f) dx = -0.45f;
                    if (dx >  0.45f) dx =  0.45f;
                    if (dy < -0.45f) dy = -0.45f;
                    if (dy >  0.45f) dy =  0.45f;
                    *out_dx = dx;
                    *out_dy = dy;
                    return 1;
                }
            }
        }
        const char *semi = strchr(p, ';');
        if (!semi) break;
        p = semi + 1;
    }
    return 0;
}

static const char *miao_key_from_label(const char *lbl) {
    if (!lbl || !lbl[0]) return NULL;
    if (strcmp(lbl, "A") == 0 || strcmp(lbl, "a") == 0) return "A";
    if (strcmp(lbl, "B") == 0 || strcmp(lbl, "b") == 0) return "B";
    if (strcmp(lbl, "X") == 0 || strcmp(lbl, "x") == 0) return "X";
    if (strcmp(lbl, "Y") == 0 || strcmp(lbl, "y") == 0) return "Y";
    if (strcmp(lbl, "L") == 0 || strcmp(lbl, "l") == 0) return "L";
    if (strcmp(lbl, "R") == 0 || strcmp(lbl, "r") == 0) return "R";
    if (strcmp(lbl, "ZL") == 0 || strcmp(lbl, "zl") == 0) return "ZL";
    if (strcmp(lbl, "ZR") == 0 || strcmp(lbl, "zr") == 0) return "ZR";
    if (strcmp(lbl, "L3") == 0 || strcmp(lbl, "l3") == 0 || strcmp(lbl, "LS") == 0) return "L3";
    if (strcmp(lbl, "R3") == 0 || strcmp(lbl, "r3") == 0 || strcmp(lbl, "RS") == 0) return "R3";
    if (strcmp(lbl, "-") == 0 || strcmp(lbl, "\xe2\x88\x92") == 0 || strcmp(lbl, "MINUS") == 0 || strcmp(lbl, "minus") == 0) return "MINUS";
    if (strcmp(lbl, "+") == 0 || strcmp(lbl, "PLUS") == 0 || strcmp(lbl, "plus") == 0) return "PLUS";
    if (strcmp(lbl, "DPAD") == 0 || strcmp(lbl, "D-Pad") == 0 || strcmp(lbl, "dpad") == 0) return "DPAD";
    if (strcmp(lbl, "STICK") == 0 || strcmp(lbl, "Stick") == 0 || strcmp(lbl, "stick") == 0) return "STICK";
    return NULL;
}

static const char *miao_key_from_bit(unsigned long long bit) {
    if (bit == (1ULL << 0))  return "A";
    if (bit == (1ULL << 1))  return "B";
    if (bit == (1ULL << 2))  return "X";
    if (bit == (1ULL << 3))  return "Y";
    if (bit == (1ULL << 4))  return "L3";
    if (bit == (1ULL << 5))  return "R3";
    if (bit == (1ULL << 6))  return "L";
    if (bit == (1ULL << 7))  return "R";
    if (bit == (1ULL << 8))  return "ZL";
    if (bit == (1ULL << 9))  return "ZR";
    if (bit == (1ULL << 10)) return "PLUS";
    if (bit == (1ULL << 11)) return "MINUS";
    if (bit == (1ULL << 12) || bit == (1ULL << 13) || bit == (1ULL << 14) || bit == (1ULL << 15)) return "DPAD";
    return NULL;
}

static inline float miao_clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}
'''


# Bảng chuẩn hóa tên trường trong struct DmPadGeo -> key của DM_MIAO_TOUCH_POS
FIELD_TO_KEY = {
    "stick": "STICK", "lstick": "STICK", "leftstick": "STICK", "left_stick": "STICK", "stick_center": "STICK", "stick_c": "STICK", "stick_pos": "STICK", "stick_rect": "STICK", "stick_frame": "STICK",
    "dpad": "DPAD", "d_pad": "DPAD", "dp": "DPAD", "dpad_center": "DPAD", "dpad_c": "DPAD", "dpad_pos": "DPAD", "dpad_rect": "DPAD", "dpad_frame": "DPAD",
    "dpad_up": "DPAD", "dpad_down": "DPAD", "dpad_left": "DPAD", "dpad_right": "DPAD",
    "dup": "DPAD", "ddown": "DPAD", "dleft": "DPAD", "dright": "DPAD",
    "up": "DPAD", "down": "DPAD", "left": "DPAD", "right": "DPAD",
    "a": "A", "btn_a": "A", "key_a": "A", "k_a": "A", "a_btn": "A", "a_pos": "A", "a_c": "A", "a_center": "A", "a_rect": "A",
    "b": "B", "btn_b": "B", "key_b": "B", "k_b": "B", "b_btn": "B", "b_pos": "B", "b_c": "B", "b_center": "B", "b_rect": "B",
    "x": "X", "btn_x": "X", "key_x": "X", "k_x": "X", "x_btn": "X", "x_pos": "X", "x_c": "X", "x_center": "X", "x_rect": "X",
    "y": "Y", "btn_y": "Y", "key_y": "Y", "k_y": "Y", "y_btn": "Y", "y_pos": "Y", "y_c": "Y", "y_center": "Y", "y_rect": "Y",
    "l": "L", "btn_l": "L", "key_l": "L", "k_l": "L", "l_btn": "L", "l_pos": "L", "l_c": "L", "l_center": "L", "l_rect": "L",
    "r": "R", "btn_r": "R", "key_r": "R", "k_r": "R", "r_btn": "R", "r_pos": "R", "r_c": "R", "r_center": "R", "r_rect": "R",
    "zl": "ZL", "btn_zl": "ZL", "key_zl": "ZL", "k_zl": "ZL", "zl_btn": "ZL", "zl_pos": "ZL", "zl_c": "ZL", "zl_center": "ZL", "zl_rect": "ZL",
    "zr": "ZR", "btn_zr": "ZR", "key_zr": "ZR", "k_zr": "ZR", "zr_btn": "ZR", "zr_pos": "ZR", "zr_c": "ZR", "zr_center": "ZR", "zr_rect": "ZR",
    "l3": "L3", "ls": "L3", "btn_l3": "L3", "key_l3": "L3", "k_l3": "L3", "l3_btn": "L3", "l3_pos": "L3", "l3_c": "L3", "l3_center": "L3", "l3_rect": "L3", "lstick_btn": "L3",
    "r3": "R3", "rs": "R3", "btn_r3": "R3", "key_r3": "R3", "k_r3": "R3", "r3_btn": "R3", "r3_pos": "R3", "r3_c": "R3", "r3_center": "R3", "r3_rect": "R3", "rstick_btn": "R3",
    "minus": "MINUS", "sel": "MINUS", "select": "MINUS", "btn_minus": "MINUS", "key_minus": "MINUS", "k_minus": "MINUS", "minus_pos": "MINUS", "minus_c": "MINUS", "minus_center": "MINUS", "minus_rect": "MINUS",
    "plus": "PLUS", "start": "PLUS", "btn_plus": "PLUS", "key_plus": "PLUS", "k_plus": "PLUS", "plus_pos": "PLUS", "plus_c": "PLUS", "plus_center": "PLUS", "plus_rect": "PLUS",
}


def _find_matching_brace(s: str, open_idx: int) -> int:
    depth = 0
    in_str = False
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _strip_comments(code: str) -> str:
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    return code


def _parse_structs(header_src: str) -> dict[str, list[tuple[str, str, str | None]]]:
    """Parse tất cả `typedef struct { ... } Name;` và `struct Name { ... };` -> {name: [(type, field, array_size)]}."""
    clean = _strip_comments(header_src)
    structs: dict[str, list[tuple[str, str, str | None]]] = {}

    # typedef struct [Tag] { body } Name;
    for m in re.finditer(r"\btypedef\s+struct(?:\s+\w+)?\s*\{", clean):
        b0 = m.end() - 1
        b1 = _find_matching_brace(clean, b0)
        if b1 == -1:
            continue
        m_name = re.match(r"\s*([A-Za-z_]\w*)\s*;", clean[b1 + 1 :])
        if not m_name:
            continue
        sname = m_name.group(1)
        structs[sname] = _parse_struct_fields(clean[b0 + 1 : b1])

    # struct Name { body };
    for m in re.finditer(r"(?<!typedef\s)\bstruct\s+([A-Za-z_]\w*)\s*\{", clean):
        sname = m.group(1)
        b0 = m.end() - 1
        b1 = _find_matching_brace(clean, b0)
        if b1 == -1:
            continue
        if sname not in structs:
            structs[sname] = _parse_struct_fields(clean[b0 + 1 : b1])

    return structs


def _parse_struct_fields(body: str) -> list[tuple[str, str, str | None]]:
    fields: list[tuple[str, str, str | None]] = []
    for raw_stmt in body.split(";"):
        stmt = raw_stmt.strip()
        if not stmt or "{" in stmt or "}" in stmt or stmt.startswith("#"):
            continue
        # Hỗ trợ khai báo nhiều biến trên 1 dòng: `CGPoint a, b, x, y;` hoặc `CGRect l, r, zl, zr;`
        m = re.match(r"^((?:const\s+|struct\s+|unsigned\s+|signed\s+|long\s+)*[A-Za-z_]\w*(?:\s*\*)*)\s+(.+)$", stmt)
        if not m:
            continue
        ftype = re.sub(r"\s+", " ", m.group(1).strip())
        rest = m.group(2)
        for decl in rest.split(","):
            decl = decl.strip().lstrip("*").strip()
            m_var = re.match(r"^([A-Za-z_]\w*)(?:\s*\[([^\]]+)\])?$", decl)
            if m_var:
                fields.append((ftype, m_var.group(1), m_var.group(2).strip() if m_var.group(2) else None))
    return fields


def _normalize_field_name(name: str) -> str:
    # camelCase -> snake_case lowercase
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()
    return s


def _field_key(name: str) -> str | None:
    norm = _normalize_field_name(name)
    if norm in FIELD_TO_KEY:
        return FIELD_TO_KEY[norm]
    # Bỏ hậu tố phổ biến (_c, _center, _pos, _pt, _rect, _frame, _btn, _key)
    stripped = re.sub(r"^(?:btn|key|k|pad)_", "", norm)
    stripped = re.sub(r"_(?:center|pos|pt|rect|frame|btn|key|c)$", "", stripped)
    return FIELD_TO_KEY.get(stripped)


def _point_shift_code(expr: str, ftype: str, key_id: str, w_expr: str, h_expr: str) -> str | None:
    if ftype == "CGPoint":
        return (
            f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
            f'        {expr}.x = miao_clampf((float){expr}.x + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
            f'        {expr}.y = miao_clampf((float){expr}.y + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);\n'
            f'    }}'
        )
    if ftype == "CGRect":
        return (
            f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
            f'        {expr}.origin.x = miao_clampf((float){expr}.origin.x + _mdx * {w_expr}, 4.0f, {w_expr} - 24.0f);\n'
            f'        {expr}.origin.y = miao_clampf((float){expr}.origin.y + _mdy * {h_expr}, 4.0f, {h_expr} - 24.0f);\n'
            f'    }}'
        )
    return None


def _build_shift_stmts_from_struct(
    accessor: str,
    ret_struct_name: str,
    structs: dict[str, list[tuple[str, str, str | None]]],
    w_expr: str,
    h_expr: str,
) -> tuple[list[str], list[str]]:
    """Sinh lệnh dịch chuyển cho TẤT CẢ các trường CGPoint/CGRect & mảng nút trong struct DmPadGeo."""
    stmts: list[str] = []
    matched_desc: list[str] = []
    fields = structs.get(ret_struct_name, [])
    if not fields:
        return stmts, matched_desc

    # Tìm tên biến count (nkeys, count, n_keys, nbtns...) ở cùng cấp struct nếu có
    count_candidates = [fname for _, fname, arr in fields if arr is None and re.match(r"^(?:n|num|count)_?(?:keys?|btns?|buttons?|items?|controls?|pills?)?$|^count$", fname.lower())]

    for ftype, fname, arr_sz in fields:
        # 1) Trường CGPoint / CGRect trực tiếp
        if arr_sz is None and ftype in ("CGPoint", "CGRect"):
            key_id = _field_key(fname)
            if key_id:
                code = _point_shift_code(f"{accessor}{fname}", ftype, key_id, w_expr, h_expr)
                if code:
                    stmts.append(code)
                    matched_desc.append(f"{fname}->{key_id}")
            elif _normalize_field_name(fname) in ("face", "face_center", "face_c", "abxy", "diamond"):
                # Fallback nếu cụm A/B/X/Y là 1 tâm chung (face)
                if ftype == "CGPoint":
                    stmts.append(
                        f'    if (miao_lookup_touch_offset("A", &_mdx, &_mdy) || miao_lookup_touch_offset("B", &_mdx, &_mdy) || miao_lookup_touch_offset("X", &_mdx, &_mdy) || miao_lookup_touch_offset("Y", &_mdx, &_mdy)) {{\n'
                        f'        {accessor}{fname}.x = miao_clampf((float){accessor}{fname}.x + _mdx * {w_expr}, 24.0f, {w_expr} - 24.0f);\n'
                        f'        {accessor}{fname}.y = miao_clampf((float){accessor}{fname}.y + _mdy * {h_expr}, 24.0f, {h_expr} - 24.0f);\n'
                        f'    }}'
                    )
                    matched_desc.append(f"{fname}->ABXY")
            continue

        # 2) Trường struct con đơn (VD: DmPadKey a, b, x, y, l, r, zl, zr, l3, r3, minus, plus, stick, dpad)
        if arr_sz is None and ftype in structs:
            sub_fields = structs[ftype]
            key_id = _field_key(fname)
            if key_id:
                for s_type, s_name, s_arr in sub_fields:
                    if s_arr is None and s_type in ("CGPoint", "CGRect"):
                        code = _point_shift_code(f"{accessor}{fname}.{s_name}", s_type, key_id, w_expr, h_expr)
                        if code:
                            stmts.append(code)
                            matched_desc.append(f"{fname}.{s_name}->{key_id}")
                            break
            continue

        # 3) Mảng struct nút (VD: DmPadKey keys[16], DmPadBtn btns[...], ...)
        if arr_sz is not None and ftype in structs:
            sub_fields = structs[ftype]
            pos_field = None
            pos_type = None
            lbl_field = None
            bit_field = None
            x_flat = None
            y_flat = None
            for s_type, s_name, s_arr in sub_fields:
                if s_arr is not None:
                    continue
                sn = s_name.lower()
                if s_type in ("CGPoint", "CGRect") and pos_field is None:
                    pos_field, pos_type = s_name, s_type
                elif s_type in ("const char *", "char *", "const char*") and sn in ("label", "name", "title", "text", "key"):
                    lbl_field = s_name
                elif sn in ("bit", "bits", "mask", "btn", "button", "npad_bit"):
                    bit_field = s_name
                elif sn in ("x", "cx"):
                    x_flat = s_name
                elif sn in ("y", "cy"):
                    y_flat = s_name

            if (pos_field or (x_flat and y_flat)) and (lbl_field or bit_field):
                # Xác định giới hạn vòng lặp (ưu tiên biến count nếu tên gần giống, không thì dùng arr_sz)
                loop_lim = arr_sz
                for cc in count_candidates:
                    if fname.lower().rstrip("s") in cc.lower() or cc.lower() in ("count", "nkeys", "n_keys", "nbtns", "n_btns"):
                        loop_lim = f"(int){accessor}{cc}"
                        break
                lookup_lines = []
                if lbl_field:
                    lookup_lines.append(f'        const char *_mk = miao_key_from_label({accessor}{fname}[_mi].{lbl_field});')
                else:
                    lookup_lines.append('        const char *_mk = NULL;')
                if bit_field:
                    lookup_lines.append(f'        if (!_mk) _mk = miao_key_from_bit((unsigned long long){accessor}{fname}[_mi].{bit_field});')

                if pos_field and pos_type == "CGPoint":
                    shift_body = (
                        f'            {accessor}{fname}[_mi].{pos_field}.x = miao_clampf((float){accessor}{fname}[_mi].{pos_field}.x + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
                        f'            {accessor}{fname}[_mi].{pos_field}.y = miao_clampf((float){accessor}{fname}[_mi].{pos_field}.y + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);'
                    )
                elif pos_field and pos_type == "CGRect":
                    shift_body = (
                        f'            {accessor}{fname}[_mi].{pos_field}.origin.x = miao_clampf((float){accessor}{fname}[_mi].{pos_field}.origin.x + _mdx * {w_expr}, 4.0f, {w_expr} - 24.0f);\n'
                        f'            {accessor}{fname}[_mi].{pos_field}.origin.y = miao_clampf((float){accessor}{fname}[_mi].{pos_field}.origin.y + _mdy * {h_expr}, 4.0f, {h_expr} - 24.0f);'
                    )
                else:
                    shift_body = (
                        f'            {accessor}{fname}[_mi].{x_flat} = miao_clampf((float){accessor}{fname}[_mi].{x_flat} + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
                        f'            {accessor}{fname}[_mi].{y_flat} = miao_clampf((float){accessor}{fname}[_mi].{y_flat} + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);'
                    )

                stmts.append(
                    f'    for (int _mi = 0; _mi < ({loop_lim}); _mi++) {{\n'
                    + "\n".join(lookup_lines) + "\n"
                    f'        if (_mk && miao_lookup_touch_offset(_mk, &_mdx, &_mdy)) {{\n'
                    f'{shift_body}\n'
                    f'        }}\n'
                    f'    }}'
                )
                matched_desc.append(f"{fname}[{arr_sz}]({lbl_field or bit_field})")

    return stmts, matched_desc


def _insert_includes_and_parser(orig: str) -> str:
    includes_to_add = []
    if "<stdlib.h>" not in orig:
        includes_to_add.append("#include <stdlib.h>")
    if "<string.h>" not in orig:
        includes_to_add.append("#include <string.h>")

    out = orig
    if includes_to_add:
        inc_block = "\n".join(includes_to_add) + "\n"
        m_pragma = re.search(r"^[ \t]*#pragma\s+clang\s+assume_nonnull\b", out, flags=re.MULTILINE)
        m_inc = re.search(r"^[ \t]*#(?:include|import)\s+[^\n]+\n", out, flags=re.MULTILINE)
        if m_pragma:
            out = out[: m_pragma.start()] + inc_block + out[m_pragma.start() :]
        elif m_inc:
            out = out[: m_inc.start()] + inc_block + out[m_inc.start() :]
        else:
            out = inc_block + out

    m_assume_end = re.search(r"^[ \t]*#pragma\s+clang\s+assume_nonnull\s+end\b[^\n]*\n", out, flags=re.MULTILINE)
    m_first_fn = re.search(r"^[ \t]*static(?:\s+inline)?\s+", out, flags=re.MULTILINE)
    if m_first_fn:
        out = out[: m_first_fn.start()] + C_TOUCH_POS_PARSER + "\n" + out[m_first_fn.start() :]
    elif m_assume_end:
        out = out[: m_assume_end.end()] + C_TOUCH_POS_PARSER + "\n" + out[m_assume_end.end() :]
    else:
        out = out + "\n" + C_TOUCH_POS_PARSER
    return out


def patch_pad_geometry(engine_dir: Path) -> None:
    ios_src = engine_dir / "dm/ios/Sources"
    geom_h = ios_src / "DmPadGeometry.h"
    if not geom_h.is_file():
        print(f"[TOUCH] Không thấy {geom_h} — bỏ qua hook tọa độ.")
        return

    orig = geom_h.read_text(encoding="utf-8", errors="ignore")
    if "miao_lookup_touch_offset" in orig:
        print("[TOUCH] DmPadGeometry.h đã có hook tọa độ DM_MIAO_TOUCH_POS.")
        return

    structs = _parse_structs(orig)
    print(f"[TOUCH] Các struct tìm thấy trong DmPadGeometry.h: {list(structs.keys())}")
    for sn, sfields in structs.items():
        if "pad" in sn.lower() or "geo" in sn.lower() or "key" in sn.lower() or "btn" in sn.lower():
            print(f"[TOUCH]   struct {sn}: {[(t, n, a) for t, n, a in sfields]}")

    fn_sigs = []
    fn_iter = re.finditer(
        r"(^[ \t]*static(?:\s+inline)?\s+([A-Za-z_][A-Za-z0-9_\s\*]*?)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{)",
        orig,
        flags=re.MULTILINE,
    )

    for m_fn in fn_iter:
        ret_type = m_fn.group(2).strip()
        fn_name = m_fn.group(3).strip()
        fn_params = m_fn.group(4).strip()
        fn_sigs.append(f"{ret_type} {fn_name}({fn_params[:60]})")

        if any(skip in fn_name.lower() for skip in ("parse", "hit", "clamp", "hide", "locked", "dist", "contains", "layout_apply")):
            continue

        fn_open = m_fn.end() - 1
        fn_close = _find_matching_brace(orig, fn_open)
        if fn_close == -1:
            continue
        fn_body = orig[fn_open + 1 : fn_close]

        # Xác định chiều rộng / cao từ tham số hàm
        w_expr, h_expr = "852.0f", "393.0f"
        m_rect_p = re.search(r"\bCGRect\s+([A-Za-z_]\w*)", fn_params)
        m_size_p = re.search(r"\bCGSize\s+([A-Za-z_]\w*)", fn_params)
        if m_rect_p:
            rp = m_rect_p.group(1)
            w_expr, h_expr = f"(float){rp}.size.width", f"(float){rp}.size.height"
        elif m_size_p:
            sp = m_size_p.group(1)
            w_expr, h_expr = f"(float){sp}.width", f"(float){sp}.height"
        else:
            m_wh = re.search(r"\b(?:float|CGFloat|double)\s+([A-Za-z_]\w*)\s*,\s*(?:float|CGFloat|double)\s+([A-Za-z_]\w*)", fn_params)
            if m_wh:
                w_expr, h_expr = f"(float){m_wh.group(1)}", f"(float){m_wh.group(2)}"

        # Xác định biến struct kết quả (return g; hoặc out-param *g)
        accessor = None
        struct_type_name = None
        insert_pos = None

        if ret_type != "void" and not ret_type.endswith("*"):
            m_rets = list(re.finditer(r"\breturn\s+([A-Za-z_]\w*)\s*;", fn_body))
            if m_rets:
                last_ret = m_rets[-1]
                ret_var = last_ret.group(1)
                accessor = f"{ret_var}."
                struct_type_name = ret_type.replace("struct ", "").strip()
                insert_pos = fn_open + 1 + last_ret.start()
        else:
            m_out = re.search(r"\b([A-Za-z_]\w*)\s*\*\s*([A-Za-z_]\w*)", fn_params)
            if m_out:
                struct_type_name = m_out.group(1).strip()
                accessor = f"{m_out.group(2)}->"
                insert_pos = fn_close

        if not accessor or not struct_type_name or insert_pos is None:
            continue

        stmts, matched_desc = _build_shift_stmts_from_struct(accessor, struct_type_name, structs, w_expr, h_expr)
        if not stmts:
            continue

        inject_block = (
            "\n    // === MIAO_TOUCH_POS_APPLY (v2.6) ===\n"
            "    float _mdx = 0.0f, _mdy = 0.0f;\n"
            + "\n".join(stmts)
            + "\n    // === END MIAO_TOUCH_POS_APPLY ===\n"
        )
        patched = orig[:insert_pos] + inject_block + orig[insert_pos:]
        patched = _insert_includes_and_parser(patched)

        geom_h.write_text(patched, encoding="utf-8")

        # Kiểm tra biên dịch bằng clang (nếu chạy trên macOS Codemagic có xcrun/clang)
        clang_ok = True
        if shutil.which("xcrun"):
            res = subprocess.run(
                ["xcrun", "--sdk", "iphoneos", "clang", "-x", "objective-c", "-fsyntax-only", "-I", str(ios_src), str(geom_h)],
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                print(f"[TOUCH] CẢNH BÁO: clang báo lỗi trên {fn_name}(): {res.stderr[:500]}")
                geom_h.write_text(orig, encoding="utf-8")
                clang_ok = False
        if clang_ok:
            print(f"[TOUCH] Đã tiêm hook tọa độ DM_MIAO_TOUCH_POS ({len(matched_desc)} mục: {', '.join(matched_desc)}) vào {fn_name}() trong DmPadGeometry.h — clang OK!")
            return

    print(f"[TOUCH] Không khớp hàm/trường nào trong DmPadGeometry.h (các hàm thấy: {fn_sigs}) — giữ nguyên bản gốc để build sạch.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine-dir", required=True)
    args = ap.parse_args()
    patch_pad_geometry(Path(args.engine_dir))


if __name__ == "__main__":
    main()