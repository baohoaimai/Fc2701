#!/usr/bin/env python3
"""
miao_touch.py (v2.8) — Hook tọa độ kéo thả nút cảm ứng THẬT (DM_MIAO_TOUCH_POS) vào DmPadGeometry.h
của NX2Apple/nxnative cho ĐỦ 14/14 nút ở CẢ chế độ 2D và 3D:
  STICK, DPAD, A, B, X, Y, L, R, ZL, ZR, L3, R3, MINUS, PLUS.

Sửa lỗi v2.8 (khắc phục lỗi ZL/ZR bị ngược ở v2.7):
  - Không quét mù mọi mảng {"L","R","ZL","ZR"} trong các file khác (dễ bắt nhầm mảng mapping khác thứ tự với drop[4]).
  - Chỉ đọc đúng mảng/enum/bitmask/comment gắn trực tiếp với `drop` trong `DmPadGeometry.h` và các file `*Pad*` / `*Touch*`.
  - Hỗ trợ nhận diện cả bitmask Switch Npad (1<<6=L, 1<<7=R, 1<<8=ZL, 1<<9=ZR hoặc 0x40/0x80/0x100/0x200),
    tên enum (..._L, ..._R, ..._ZL, ..._ZR), và nhãn chuỗi đặt cạnh tên biến chứa `drop`.
  - Luôn khóa kiểm tra nửa màn hình lúc chạy (trái `x < w/2` CHỈ nhận ZL/L, phải `x >= w/2` CHỈ nhận ZR/R)
    để không bao giờ có chuyện đảo ngược trái-phải ZL <-> ZR!
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


C_TOUCH_POS_PARSER = r'''
// === MIAO CUSTOM TOUCH POSITIONS (v2.8 — hỗ trợ đủ 14/14 nút 2D/3D, fix chuẩn thứ tự drop[4]) ===
static inline int miao_lookup_touch_offset(const char *key, float *out_dx, float *out_dy) {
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

static inline const char *miao_key_from_label(const char *lbl) {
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

static inline const char *miao_key_from_bit(unsigned long long bit) {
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

static inline float miao_absf(float v) {
    return v < 0.0f ? -v : v;
}
'''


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
    clean = _strip_comments(header_src)
    structs: dict[str, list[tuple[str, str, str | None]]] = {}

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
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()


def _field_key(name: str) -> str | None:
    norm = _normalize_field_name(name)
    if norm in FIELD_TO_KEY:
        return FIELD_TO_KEY[norm]
    stripped = re.sub(r"^(?:btn|key|k|pad)_", "", norm)
    stripped = re.sub(r"_(?:center|pos|pt|rect|frame|btn|key|c)$", "", stripped)
    return FIELD_TO_KEY.get(stripped)


def _decode_drop_token(tok: str) -> str | None:
    t = tok.strip()
    m_str = re.search(r'"(ZL|ZR|L|R)"', t)
    if m_str:
        return m_str.group(1)
    # Enum/macro kết thúc bằng _ZL, _ZR, _L, _R hoặc hậu tố ZL/ZR
    if re.search(r"(?:_|^|\b)ZL\b", t):
        return "ZL"
    if re.search(r"(?:_|^|\b)ZR\b", t):
        return "ZR"
    if re.search(r"(?:_|^|\b)L\b", t):
        return "L"
    if re.search(r"(?:_|^|\b)R\b", t):
        return "R"
    # Switch Npad bitmask (1<<6=L, 1<<7=R, 1<<8=ZL, 1<<9=ZR)
    m_sh = re.search(r"1U*(?:LL)?\s*<<\s*(\d+)", t)
    if m_sh:
        return {6: "L", 7: "R", 8: "ZL", 9: "ZR"}.get(int(m_sh.group(1)))
    if t in ("0x40", "64", "6"):
        return "L"
    if t in ("0x80", "128", "7"):
        return "R"
    if t in ("0x100", "256", "8"):
        return "ZL"
    if t in ("0x200", "512", "9"):
        return "ZR"
    return None


def _detect_array_orders(ios_src: Path, header_src: str) -> tuple[list[str], list[str] | None]:
    """
    Dò chính xác thứ tự chỉ số [0..3] của `faceKey[4]` và `drop[4]` CHỈ từ các khai báo gắn trực tiếp
    với `face` / `drop` trong DmPadGeometry.h và các file *Pad*/*Touch* (tránh bắt nhầm mảng khác!).
    """
    pad_files = [header_src]
    for p in sorted(ios_src.glob("*.[hm]*")):
        if p.name == "DmPadGeometry.h":
            continue
        if any(tok in p.name.lower() for tok in ("pad", "touch")):
            pad_files.append(p.read_text(encoding="utf-8", errors="ignore"))
    corpus = "\n".join(pad_files)

    # In tóm tắt các dòng nhắc tới drop[ trong DmPadGeometry.h để dễ kiểm chứng trong log CI
    drop_lines = [ln.strip() for ln in header_src.splitlines() if "drop[" in ln]
    if drop_lines:
        print(f"[TOUCH] Các dòng drop[] trong DmPadGeometry.h ({len(drop_lines)} dòng):")
        for dl in drop_lines[:10]:
            print(f"[TOUCH]   {dl[:120]}")

    # 1) Dò thứ tự faceKey[4] (A, B, X, Y)
    face_order = ["A", "B", "X", "Y"]
    for m in re.finditer(r"face\w*\s*\[\s*4?\s*\]\s*=\s*\{([^}]{3,160})\}", corpus, flags=re.I):
        items = re.findall(r'@?"([ABXY])"', m.group(1))
        if len(items) == 4 and set(items) == {"A", "B", "X", "Y"}:
            face_order = items
            print(f"[TOUCH] Phát hiện thứ tự faceKey[4] từ biến face*: {face_order}")
            break
    else:
        dir_map: dict[int, str] = {}
        for idx in range(4):
            pat = re.search(rf"faceKey\s*\[\s*{idx}\s*\]\s*=\s*CGPointMake\s*\(([^,]+),([^)]+)\)", header_src)
            if pat:
                ex, ey = pat.group(1), pat.group(2)
                if "+" in ex and "faceGap" in ex:
                    dir_map[idx] = "A"
                elif "-" in ex and "faceGap" in ex:
                    dir_map[idx] = "Y"
                elif "+" in ey and "faceGap" in ey:
                    dir_map[idx] = "B"
                elif "-" in ey and "faceGap" in ey:
                    dir_map[idx] = "X"
        if len(dir_map) == 4 and set(dir_map.values()) == {"A", "B", "X", "Y"}:
            face_order = [dir_map[0], dir_map[1], dir_map[2], dir_map[3]]
            print(f"[TOUCH] Phát hiện thứ tự faceKey[4] theo faceGap: {face_order}")

    # 2) Dò thứ tự drop[4] (ZL, L, ZR, R) — CHỈ nhận biến có tên chứa `drop` hoặc comment trực tiếp trên `drop[0..3]`
    drop_order: list[str] | None = None
    for m in re.finditer(r"\b\w*drop\w*\s*\[\s*4?\s*\]\s*=\s*\{([^}]{4,220})\}", corpus, flags=re.I):
        parts = [p.strip() for p in m.group(1).split(",") if p.strip()]
        if len(parts) == 4:
            decoded = [_decode_drop_token(p) for p in parts]
            if all(decoded) and set(decoded) == {"ZL", "ZR", "L", "R"}:
                drop_order = [d for d in decoded if d]
                print(f"[TOUCH] Phát hiện thứ tự drop[4] từ biến drop*: {drop_order}")
                break

    if not drop_order:
        # Thử đọc comment trên từng dòng `drop[0] = ... // L` trong DmPadGeometry.h
        cmap: dict[int, str] = {}
        for ln in header_src.splitlines():
            m_d = re.search(r"drop\s*\[\s*([0-3])\s*\]\s*=", ln)
            if m_d and "//" in ln:
                cmt = ln.split("//", 1)[1]
                k = _decode_drop_token(cmt)
                if k:
                    cmap[int(m_d.group(1))] = k
        if len(cmap) == 4 and set(cmap.values()) == {"ZL", "ZR", "L", "R"}:
            drop_order = [cmap[0], cmap[1], cmap[2], cmap[3]]
            print(f"[TOUCH] Phát hiện thứ tự drop[4] từ comment DmPadGeometry.h: {drop_order}")

    return face_order, drop_order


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
    face_order: list[str],
    drop_order: list[str] | None,
) -> tuple[list[str], list[str]]:
    stmts: list[str] = []
    matched_desc: list[str] = []
    fields = structs.get(ret_struct_name, [])
    if not fields:
        return stmts, matched_desc

    field_names = {fname for _, fname, _ in fields}
    has_face_split = "faceKey" in field_names and "faceSplit" in field_names and "face" in field_names and "faceGap" in field_names
    count_candidates = [
        fname
        for _, fname, arr in fields
        if arr is None and re.match(r"^(?:n|num|count)_?(?:keys?|btns?|buttons?|items?|controls?|pills?)?$|^count$", fname.lower())
    ]

    for ftype, fname, arr_sz in fields:
        # 1) Trường CGPoint / CGRect đơn (stick, dpad, ...)
        if arr_sz is None and ftype in ("CGPoint", "CGRect"):
            key_id = _field_key(fname)
            if key_id:
                code = _point_shift_code(f"{accessor}{fname}", ftype, key_id, w_expr, h_expr)
                if code:
                    stmts.append(code)
                    matched_desc.append(f"{fname}->{key_id}")
            elif _normalize_field_name(fname) in ("face", "face_center", "face_c", "abxy", "diamond") and not has_face_split:
                if ftype == "CGPoint":
                    stmts.append(
                        f'    if (miao_lookup_touch_offset("A", &_mdx, &_mdy) || miao_lookup_touch_offset("B", &_mdx, &_mdy) || miao_lookup_touch_offset("X", &_mdx, &_mdy) || miao_lookup_touch_offset("Y", &_mdx, &_mdy)) {{\n'
                        f'        {accessor}{fname}.x = miao_clampf((float){accessor}{fname}.x + _mdx * {w_expr}, 24.0f, {w_expr} - 24.0f);\n'
                        f'        {accessor}{fname}.y = miao_clampf((float){accessor}{fname}.y + _mdy * {h_expr}, 24.0f, {h_expr} - 24.0f);\n'
                        f'    }}'
                    )
                    matched_desc.append(f"{fname}->ABXY")
            continue

        # 2) Mảng CGPoint drop[4] -> ZL, L, ZR, R (có bảo vệ trái/phải tuyệt đối!)
        if fname == "drop" and ftype == "CGPoint" and arr_sz == "4":
            if drop_order:
                c_arr = ", ".join(f'"{k}"' for k in drop_order)
                stmts.append(
                    f'    {{\n'
                    f'        static const char *_miao_dk[4] = {{ {c_arr} }};\n'
                    f'        for (int _di = 0; _di < 4; _di++) {{\n'
                    f'            const char *_dk = _miao_dk[_di];\n'
                    f'            int _on_left = ((float){accessor}drop[_di].x < ({w_expr}) * 0.5f);\n'
                    f'            if (_on_left && (_dk[0] == \'R\' || (_dk[0] == \'Z\' && _dk[1] == \'R\'))) _dk = (_dk[0] == \'Z\') ? "ZL" : "L";\n'
                    f'            else if (!_on_left && (_dk[0] == \'L\' || (_dk[0] == \'Z\' && _dk[1] == \'L\'))) _dk = (_dk[0] == \'Z\') ? "ZR" : "R";\n'
                    f'            if (miao_lookup_touch_offset(_dk, &_mdx, &_mdy)) {{\n'
                    f'                {accessor}drop[_di].x = miao_clampf((float){accessor}drop[_di].x + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
                    f'                {accessor}drop[_di].y = miao_clampf((float){accessor}drop[_di].y + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);\n'
                    f'            }}\n'
                    f'        }}\n'
                    f'    }}'
                )
                matched_desc.append(f"drop[4]->{'/'.join(drop_order)}(side-checked)")
            else:
                # Fallback hình học thực: trái x < w/2 CHỈ nhận L/ZL, phải x >= w/2 CHỈ nhận R/ZR.
                # Trên NX2Apple: L nằm trên/ngoài, ZL nằm dưới/trong (và R trên/ngoài, ZR dưới/trong).
                stmts.append(
                    f'    {{\n'
                    f'        int _l_idx[4], _r_idx[4], _nl = 0, _nr = 0;\n'
                    f'        for (int _di = 0; _di < 4; _di++) {{\n'
                    f'            if ((float){accessor}drop[_di].x < ({w_expr}) * 0.5f) _l_idx[_nl++] = _di;\n'
                    f'            else _r_idx[_nr++] = _di;\n'
                    f'        }}\n'
                    f'        const char *_miao_dk[4] = {{ "L", "ZL", "R", "ZR" }};\n'
                    f'        if (_nl == 2) {{\n'
                    f'            int _a = _l_idx[0], _b = _l_idx[1];\n'
                    f'            int _a_is_l = ((float){accessor}drop[_a].y < (float){accessor}drop[_b].y - 1.0f) || (miao_absf((float){accessor}drop[_a].y - (float){accessor}drop[_b].y) <= 1.0f && (float){accessor}drop[_a].x < (float){accessor}drop[_b].x);\n'
                    f'            _miao_dk[_a] = _a_is_l ? "L"  : "ZL";\n'
                    f'            _miao_dk[_b] = _a_is_l ? "ZL" : "L";\n'
                    f'        }}\n'
                    f'        if (_nr == 2) {{\n'
                    f'            int _a = _r_idx[0], _b = _r_idx[1];\n'
                    f'            int _a_is_r = ((float){accessor}drop[_a].y < (float){accessor}drop[_b].y - 1.0f) || (miao_absf((float){accessor}drop[_a].y - (float){accessor}drop[_b].y) <= 1.0f && (float){accessor}drop[_a].x > (float){accessor}drop[_b].x);\n'
                    f'            _miao_dk[_a] = _a_is_r ? "R"  : "ZR";\n'
                    f'            _miao_dk[_b] = _a_is_r ? "ZR" : "R";\n'
                    f'        }}\n'
                    f'        for (int _di = 0; _di < 4; _di++) {{\n'
                    f'            if (miao_lookup_touch_offset(_miao_dk[_di], &_mdx, &_mdy)) {{\n'
                    f'                {accessor}drop[_di].x = miao_clampf((float){accessor}drop[_di].x + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
                    f'                {accessor}drop[_di].y = miao_clampf((float){accessor}drop[_di].y + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);\n'
                    f'            }}\n'
                    f'        }}\n'
                    f'    }}'
                )
                matched_desc.append("drop[4]->L/ZL/R/ZR(auto-safe)")
            continue

        # 3) Mảng CGPoint click[2] -> L3, R3
        if fname == "click" and ftype == "CGPoint" and arr_sz == "2":
            stmts.append(
                f'    for (int _ci = 0; _ci < 2; _ci++) {{\n'
                f'        const char *_ck = ((float){accessor}click[_ci].x < ({w_expr}) * 0.5f) ? "L3" : "R3";\n'
                f'        if (miao_lookup_touch_offset(_ck, &_mdx, &_mdy)) {{\n'
                f'            {accessor}click[_ci].x = miao_clampf((float){accessor}click[_ci].x + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
                f'            {accessor}click[_ci].y = miao_clampf((float){accessor}click[_ci].y + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);\n'
                f'        }}\n'
                f'    }}'
            )
            matched_desc.append("click[2]->L3/R3")
            continue

        # 4) Mảng CGRect pill[2] -> MINUS, PLUS
        if fname == "pill" and ftype == "CGRect" and arr_sz == "2":
            stmts.append(
                f'    for (int _pi = 0; _pi < 2; _pi++) {{\n'
                f'        float _pmx = (float)({accessor}pill[_pi].origin.x + {accessor}pill[_pi].size.width * 0.5);\n'
                f'        const char *_pk = (_pmx < ({w_expr}) * 0.5f) ? "MINUS" : "PLUS";\n'
                f'        if (miao_lookup_touch_offset(_pk, &_mdx, &_mdy)) {{\n'
                f'            {accessor}pill[_pi].origin.x = miao_clampf((float){accessor}pill[_pi].origin.x + _mdx * {w_expr}, 4.0f, {w_expr} - 24.0f);\n'
                f'            {accessor}pill[_pi].origin.y = miao_clampf((float){accessor}pill[_pi].origin.y + _mdy * {h_expr}, 4.0f, {h_expr} - 24.0f);\n'
                f'        }}\n'
                f'    }}'
            )
            matched_desc.append("pill[2]->MINUS/PLUS")
            continue

        # 5) Mảng CGPoint faceKey[4] + BOOL faceSplit -> A, B, X, Y tách rời
        if fname == "faceKey" and ftype == "CGPoint" and arr_sz == "4" and has_face_split:
            c_face = ", ".join(f'"{k}"' for k in face_order)
            stmts.append(
                f'    {{\n'
                f'        float _fax = 0, _fay = 0, _fbx = 0, _fby = 0, _fxx = 0, _fxy = 0, _fyx = 0, _fyy = 0;\n'
                f'        int _ha = miao_lookup_touch_offset("A", &_fax, &_fay);\n'
                f'        int _hb = miao_lookup_touch_offset("B", &_fbx, &_fby);\n'
                f'        int _hx = miao_lookup_touch_offset("X", &_fxx, &_fxy);\n'
                f'        int _hy = miao_lookup_touch_offset("Y", &_fyx, &_fyy);\n'
                f'        if (_ha || _hb || _hx || _hy) {{\n'
                f'            static const char *_miao_fk[4] = {{ {c_face} }};\n'
                f'            int _fk_ready = (({accessor}faceKey[0].x != 0 || {accessor}faceKey[0].y != 0) && ({accessor}faceKey[1].x != 0 || {accessor}faceKey[1].y != 0));\n'
                f'            if (!_fk_ready) {{\n'
                f'                for (int _fi = 0; _fi < 4; _fi++) {{\n'
                f'                    const char *_k = _miao_fk[_fi];\n'
                f'                    CGFloat _ox = 0, _oy = 0;\n'
                f'                    if (_k[0] == \'A\') _ox = {accessor}faceGap;\n'
                f'                    else if (_k[0] == \'Y\') _ox = -{accessor}faceGap;\n'
                f'                    else if (_k[0] == \'B\') _oy = {accessor}faceGap;\n'
                f'                    else if (_k[0] == \'X\') _oy = -{accessor}faceGap;\n'
                f'                    {accessor}faceKey[_fi].x = {accessor}face.x + _ox;\n'
                f'                    {accessor}faceKey[_fi].y = {accessor}face.y + _oy;\n'
                f'                }}\n'
                f'            }}\n'
                f'            for (int _fi = 0; _fi < 4; _fi++) {{\n'
                f'                const char *_k = _miao_fk[_fi];\n'
                f'                if (_fk_ready) {{\n'
                f'                    float _rx = (float)({accessor}faceKey[_fi].x - {accessor}face.x);\n'
                f'                    float _ry = (float)({accessor}faceKey[_fi].y - {accessor}face.y);\n'
                f'                    if (miao_absf(_rx) >= miao_absf(_ry)) _k = (_rx >= 0.0f) ? "A" : "Y";\n'
                f'                    else _k = (_ry >= 0.0f) ? "B" : "X";\n'
                f'                }}\n'
                f'                if (miao_lookup_touch_offset(_k, &_mdx, &_mdy)) {{\n'
                f'                    {accessor}faceKey[_fi].x = miao_clampf((float){accessor}faceKey[_fi].x + _mdx * {w_expr}, 20.0f, {w_expr} - 20.0f);\n'
                f'                    {accessor}faceKey[_fi].y = miao_clampf((float){accessor}faceKey[_fi].y + _mdy * {h_expr}, 20.0f, {h_expr} - 20.0f);\n'
                f'                }}\n'
                f'            }}\n'
                f'            {accessor}faceSplit = YES;\n'
                f'        }}\n'
                f'    }}'
            )
            matched_desc.append("faceKey[4]+faceSplit->A/B/X/Y")
            continue

        # 6) Fallback struct con đơn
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

        # 7) Fallback mảng struct nút
        if arr_sz is not None and ftype in structs:
            sub_fields = structs[ftype]
            pos_field = pos_type = lbl_field = bit_field = x_flat = y_flat = None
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
    face_order, drop_order = _detect_array_orders(ios_src, orig)
    print(f"[TOUCH] Các struct tìm thấy trong DmPadGeometry.h: {list(structs.keys())}")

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

        stmts, matched_desc = _build_shift_stmts_from_struct(
            accessor, struct_type_name, structs, w_expr, h_expr, face_order, drop_order
        )
        if not stmts:
            continue

        inject_block = (
            "\n    // === MIAO_TOUCH_POS_APPLY (v2.8) ===\n"
            "    float _mdx = 0.0f, _mdy = 0.0f;\n"
            + "\n".join(stmts)
            + "\n    // === END MIAO_TOUCH_POS_APPLY ===\n"
        )
        patched = orig[:insert_pos] + inject_block + orig[insert_pos:]
        patched = _insert_includes_and_parser(patched)

        geom_h.write_text(patched, encoding="utf-8")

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
            print(f"[TOUCH] Đã tiêm hook tọa độ DM_MIAO_TOUCH_POS v2.8 ({len(matched_desc)} nhóm: {', '.join(matched_desc)}) vào {fn_name}() trong DmPadGeometry.h — clang OK!")
            return

    print(f"[TOUCH] Không khớp hàm/trường nào trong DmPadGeometry.h (các hàm thấy: {fn_sigs}) — giữ nguyên bản gốc để build sạch.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine-dir", required=True)
    args = ap.parse_args()
    patch_pad_geometry(Path(args.engine_dir))


if __name__ == "__main__":
    main()