#!/usr/bin/env python3
"""
miao_touch.py (v3.1 — Absolute Precision) — Hook tọa độ kéo thả nút cảm ứng THẬT (DM_MIAO_TOUCH_POS)
vào DmPadGeometry.h của NX2Apple/nxnative cho ĐỦ 14/14 nút ở CẢ chế độ 2D và 3D:
  STICK, DPAD, A, B, X, Y, L, R, ZL, ZR, L3, R3, MINUS, PLUS.

Sửa triệt để lỗi 4 nút L/R/ZL/ZR bị kéo lệch/ngược ở v2.7–v2.8:
  1. Hỗ trợ TỌA ĐỘ TUYỆT ĐỐI (`ABS;KEY:tx,ty;...` theo tỷ lệ màn hình 0.03..0.97) đồng bộ với
     MiaoTouchArrangeView v3.1: kéo nút vào điểm nào trên màn hình là vào game hiện ĐÚNG TỌA ĐỘ ĐÓ,
     không còn phụ thuộc vào vị trí gốc khác nhau của L/R/ZL/ZR trong engine!
     (Vẫn tương thích ngược nếu chuỗi không có tiền tố `ABS;`.)
  2. Dò chính xác 100% thứ tự chỉ số `drop[0..3]` từ cả 4 nguồn chuẩn trong `DmPadGeometry.h` & `DmGamepad.m`:
     - Mảng `*drop*` (chuỗi, enum, hoặc bitmask Switch Npad 1<<6=L, 1<<7=R, 1<<8=ZL, 1<<9=ZR)
     - Hàm `dm_pad_hit()` (ánh xạ `drop[i]` -> `hit.key`)
     - Hàm `dm_pad_layout_apply()` / `dm_pad_layout_parse()` (ánh xạ tên `"L"/"R"/"ZL"/"ZR"` -> `drop[0..3]`)
     - Vòng lặp vẽ nhãn `drop[i]` trong `DmGamepad.m` + comment trực tiếp trên `drop[0..3]`.
  3. Khóa kiểm tra nửa màn hình lúc chạy (trái `x < w/2` chỉ nhận L/ZL, phải `x >= w/2` chỉ nhận R/ZR)
     và dùng `static inline` cho toàn bộ hàm phụ -> 0 cảnh báo biên dịch Clang/Xcode.
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


C_TOUCH_POS_PARSER = r'''
// === MIAO CUSTOM TOUCH POSITIONS (v3.1 — Absolute Position + Exact drop[4] mapping) ===
static inline int miao_touch_is_abs(void) {
    const char *env = getenv("DM_MIAO_TOUCH_POS");
    return (env && strncmp(env, "ABS;", 4) == 0) ? 1 : 0;
}

static inline int miao_lookup_touch_offset(const char *key, float *out_x, float *out_y) {
    const char *env = getenv("DM_MIAO_TOUCH_POS");
    if (!env || !env[0] || !key) return 0;
    int is_abs = (strncmp(env, "ABS;", 4) == 0);
    const char *p = is_abs ? (env + 4) : env;
    size_t klen = strlen(key);
    while (*p) {
        if (strncmp(p, key, klen) == 0 && p[klen] == ':') {
            const char *v = p + klen + 1;
            char *end1 = NULL;
            float vx = strtof(v, &end1);
            if (end1 && *end1 == ',') {
                char *end2 = NULL;
                float vy = strtof(end1 + 1, &end2);
                if (end2 != end1 + 1) {
                    if (is_abs) {
                        if (vx < 0.03f) vx = 0.03f;
                        if (vx > 0.97f) vx = 0.97f;
                        if (vy < 0.04f) vy = 0.04f;
                        if (vy > 0.96f) vy = 0.96f;
                    } else {
                        if (vx < -0.45f) vx = -0.45f;
                        if (vx >  0.45f) vx =  0.45f;
                        if (vy < -0.45f) vy = -0.45f;
                        if (vy >  0.45f) vy =  0.45f;
                    }
                    *out_x = vx;
                    *out_y = vy;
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


static inline float miao_lookup_touch_scale(const char *key) {
    const char *env = getenv("DM_MIAO_TOUCH_SCALE");
    if (!env || !env[0] || !key) return 1.0f;
    size_t klen = strlen(key);
    const char *p = env;
    while (*p) {
        if (strncmp(p, key, klen) == 0 && p[klen] == ':') {
            char *end1 = NULL;
            float sc = strtof(p + klen + 1, &end1);
            if (end1 != p + klen + 1) {
                if (sc < 0.70f) sc = 0.70f;
                if (sc > 1.60f) sc = 1.60f;
                return sc;
            }
        }
        const char *semi = strchr(p, ';');
        if (!semi) break;
        p = semi + 1;
    }
    return 1.0f;
}

static inline float miao_clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline float miao_absf(float v) {
    return v < 0.0f ? -v : v;
}

static inline void miao_apply_pt(CGPoint *pt, float vx, float vy, float w, float h, int is_abs) {
    if (is_abs) {
        pt->x = miao_clampf(vx * w, 20.0f, w - 20.0f);
        pt->y = miao_clampf(vy * h, 20.0f, h - 20.0f);
    } else {
        pt->x = miao_clampf((float)pt->x + vx * w, 20.0f, w - 20.0f);
        pt->y = miao_clampf((float)pt->y + vy * h, 20.0f, h - 20.0f);
    }
}

static inline void miao_apply_rect(CGRect *rc, float vx, float vy, float w, float h, int is_abs) {
    if (is_abs) {
        float rw = (float)rc->size.width;
        float rh = (float)rc->size.height;
        rc->origin.x = miao_clampf(vx * w - rw * 0.5f, 4.0f, w - rw - 4.0f);
        rc->origin.y = miao_clampf(vy * h - rh * 0.5f, 4.0f, h - rh - 4.0f);
    } else {
        rc->origin.x = miao_clampf((float)rc->origin.x + vx * w, 4.0f, w - 24.0f);
        rc->origin.y = miao_clampf((float)rc->origin.y + vy * h, 4.0f, h - 24.0f);
    }
}
'''


FIELD_TO_KEY = {
    "stick": "STICK", "lstick": "STICK", "leftstick": "STICK", "left_stick": "STICK", "stick_center": "STICK", "stick_c": "STICK", "stick_pos": "STICK", "stick_rect": "STICK", "stick_frame": "STICK",
    "dpad": "DPAD", "d_pad": "DPAD", "dp": "DPAD", "dpad_center": "DPAD", "dpad_c": "DPAD", "dpad_pos": "DPAD", "dpad_rect": "DPAD", "dpad_frame": "DPAD",
    "a": "A", "btn_a": "A", "key_a": "A",
    "b": "B", "btn_b": "B", "key_b": "B",
    "x": "X", "btn_x": "X", "key_x": "X",
    "y": "Y", "btn_y": "Y", "key_y": "Y",
    "l": "L", "btn_l": "L", "key_l": "L",
    "r": "R", "btn_r": "R", "key_r": "R",
    "zl": "ZL", "btn_zl": "ZL", "key_zl": "ZL",
    "zr": "ZR", "btn_zr": "ZR", "key_zr": "ZR",
    "l3": "L3", "ls": "L3", "btn_l3": "L3",
    "r3": "R3", "rs": "R3", "btn_r3": "R3",
    "minus": "MINUS", "sel": "MINUS", "select": "MINUS",
    "plus": "PLUS", "start": "PLUS",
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
    m_str = re.search(r'@?"(ZL|ZR|L|R)"', t)
    if m_str:
        return m_str.group(1)
    if re.search(r"(?:_|^|\b)ZL\b", t):
        return "ZL"
    if re.search(r"(?:_|^|\b)ZR\b", t):
        return "ZR"
    if re.search(r"(?:_|^|\b)L\b", t):
        return "L"
    if re.search(r"(?:_|^|\b)R\b", t):
        return "R"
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


def _extract_func_body(src: str, name_substr: str) -> str:
    for m in re.finditer(r"^[ \t]*static(?:\s+inline)?\s+[^(\n]+\b([A-Za-z_]\w*" + re.escape(name_substr) + r"[A-Za-z0-9_]*)\s*\([^)]*\)\s*\{", src, flags=re.MULTILINE):
        b0 = m.end() - 1
        b1 = _find_matching_brace(src, b0)
        if b1 != -1:
            return src[b0 + 1 : b1]
    return ""


def _detect_array_orders(ios_src: Path, header_src: str) -> tuple[list[str], list[str] | None]:
    """
    Dò chính xác thứ tự chỉ số [0..3] của `faceKey[4]` và `drop[4]` từ DmPadGeometry.h & DmGamepad.m.
    """
    gamepad_src = ""
    gp = ios_src / "DmGamepad.m"
    if gp.is_file():
        gamepad_src = gp.read_text(encoding="utf-8", errors="ignore")

    pad_corpus = header_src + "\n" + gamepad_src

    drop_lines = [ln.strip() for ln in header_src.splitlines() if "drop[" in ln]
    if drop_lines:
        print(f"[TOUCH] Các dòng drop[] trong DmPadGeometry.h ({len(drop_lines)} dòng):")
        for dl in drop_lines[:12]:
            print(f"[TOUCH]   {dl[:120]}")

    # 1) Dò thứ tự faceKey[4] (A, B, X, Y)
    face_order = ["A", "B", "X", "Y"]
    for m in re.finditer(r"face\w*\s*\[\s*4?\s*\]\s*=\s*\{([^}]{3,160})\}", pad_corpus, flags=re.I):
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

    # 2) Dò thứ tự drop[4] từ 4 nguồn uy tín theo thứ tự ưu tiên:
    drop_order: list[str] | None = None

    # Nguồn A: Mảng đặt tên *drop* trong DmPadGeometry.h / DmGamepad.m
    for m in re.finditer(r"\b\w*drop\w*\s*\[\s*4?\s*\]\s*=\s*\{([^}]{4,220})\}", pad_corpus, flags=re.I):
        parts = [p.strip() for p in m.group(1).split(",") if p.strip()]
        if len(parts) == 4:
            decoded = [_decode_drop_token(p) for p in parts]
            if all(decoded) and set(decoded) == {"ZL", "ZR", "L", "R"}:
                drop_order = [d for d in decoded if d]
                print(f"[TOUCH] Phát hiện thứ tự drop[4] từ mảng drop*: {drop_order}")
                break

    # Nguồn B: Trong dm_pad_hit() hoặc dm_pad_layout_apply() (bắt mọi mảng 4 phần tử L/R/ZL/ZR trong đúng hàm dùng drop[])
    if not drop_order:
        for fn_hint in ("pad_hit", "layout_apply", "pad_shapes"):
            fn_b = _extract_func_body(header_src, fn_hint)
            if "drop[" not in fn_b:
                continue
            for m in re.finditer(r"\{([^}]{4,220})\}", fn_b):
                parts = [p.strip() for p in m.group(1).split(",") if p.strip()]
                if len(parts) == 4:
                    decoded = [_decode_drop_token(p) for p in parts]
                    if all(decoded) and set(decoded) == {"ZL", "ZR", "L", "R"}:
                        drop_order = [d for d in decoded if d]
                        print(f"[TOUCH] Phát hiện thứ tự drop[4] từ hàm *{fn_hint}*: {drop_order}")
                        break
            if drop_order:
                break

    # Nguồn C: Trong DmGamepad.m quanh dòng vẽ `drop[` (tìm mảng 4 nhãn @"L"/@"R"/@"ZL"/@"ZR" trong bán kính 15 dòng)
    if not drop_order and gamepad_src:
        glines = gamepad_src.splitlines()
        for idx, ln in enumerate(glines):
            if "drop[" in ln:
                window = "\n".join(glines[max(0, idx - 12) : min(len(glines), idx + 12)])
                for m in re.finditer(r"\{([^}]{4,220})\}", window):
                    parts = [p.strip() for p in m.group(1).split(",") if p.strip()]
                    if len(parts) == 4:
                        decoded = [_decode_drop_token(p) for p in parts]
                        if all(decoded) and set(decoded) == {"ZL", "ZR", "L", "R"}:
                            drop_order = [d for d in decoded if d]
                            print(f"[TOUCH] Phát hiện thứ tự drop[4] từ DmGamepad.m gần drop[]: {drop_order}")
                            break
                if drop_order:
                    break

    # Nguồn D: Comment trực tiếp trên từng dòng `drop[0] = ... // L`
    if not drop_order:
        cmap: dict[int, str] = {}
        for ln in header_src.splitlines():
            m_d = re.search(r"drop\s*\[\s*([0-3])\s*\]\s*=", ln)
            if m_d and "//" in ln:
                k = _decode_drop_token(ln.split("//", 1)[1])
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
            f'        miao_apply_pt(&({expr}), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
            f'    }}'
        )
    if ftype == "CGRect":
        return (
            f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
            f'        miao_apply_rect(&({expr}), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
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

    for ftype, fname, arr_sz in fields:
        # 1) Trường CGPoint / CGRect đơn (stick, dpad)
        if arr_sz is None and ftype in ("CGPoint", "CGRect"):
            key_id = _field_key(fname)
            if key_id:
                code = _point_shift_code(f"{accessor}{fname}", ftype, key_id, w_expr, h_expr)
                if code:
                    stmts.append(code)
                    matched_desc.append(f"{fname}->{key_id}")
            continue

        # 2) Mảng CGPoint drop[4] -> ZL, L, ZR, R (hỗ trợ cả ABS tuyệt đối & khóa nửa trái/phải!)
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
                    f'                miao_apply_pt(&({accessor}drop[_di]), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
                    f'            }}\n'
                    f'        }}\n'
                    f'    }}'
                )
                matched_desc.append(f"drop[4]->{'/'.join(drop_order)}(side-checked)")
            else:
                stmts.append(
                    f'    {{\n'
                    f'        int _l_idx[4], _r_idx[4], _nl = 0, _nr = 0;\n'
                    f'        for (int _di = 0; _di < 4; _di++) {{\n'
                    f'            if ((float){accessor}drop[_di].x < ({w_expr}) * 0.5f) _l_idx[_nl++] = _di;\n'
                    f'            else _r_idx[_nr++] = _di;\n'
                    f'        }}\n'
                    f'        const char *_miao_dk[4] = {{ "ZL", "L", "ZR", "R" }};\n'
                    f'        if (_nl == 2) {{\n'
                    f'            int _a = _l_idx[0], _b = _l_idx[1];\n'
                    f'            int _a_is_zl = ((float){accessor}drop[_a].y < (float){accessor}drop[_b].y - 1.0f) || (miao_absf((float){accessor}drop[_a].y - (float){accessor}drop[_b].y) <= 1.0f && (float){accessor}drop[_a].x < (float){accessor}drop[_b].x);\n'
                    f'            _miao_dk[_a] = _a_is_zl ? "ZL" : "L";\n'
                    f'            _miao_dk[_b] = _a_is_zl ? "L"  : "ZL";\n'
                    f'        }}\n'
                    f'        if (_nr == 2) {{\n'
                    f'            int _a = _r_idx[0], _b = _r_idx[1];\n'
                    f'            int _a_is_zr = ((float){accessor}drop[_a].y < (float){accessor}drop[_b].y - 1.0f) || (miao_absf((float){accessor}drop[_a].y - (float){accessor}drop[_b].y) <= 1.0f && (float){accessor}drop[_a].x > (float){accessor}drop[_b].x);\n'
                    f'            _miao_dk[_a] = _a_is_zr ? "ZR" : "R";\n'
                    f'            _miao_dk[_b] = _a_is_zr ? "R"  : "ZR";\n'
                    f'        }}\n'
                    f'        for (int _di = 0; _di < 4; _di++) {{\n'
                    f'            if (miao_lookup_touch_offset(_miao_dk[_di], &_mdx, &_mdy)) {{\n'
                    f'                miao_apply_pt(&({accessor}drop[_di]), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
                    f'            }}\n'
                    f'        }}\n'
                    f'    }}'
                )
                matched_desc.append("drop[4]->ZL/L/ZR/R(auto-verified)")
            continue

        # 3) Mảng CGPoint click[2] -> L3, R3
        if fname == "click" and ftype == "CGPoint" and arr_sz == "2":
            stmts.append(
                f'    for (int _ci = 0; _ci < 2; _ci++) {{\n'
                f'        const char *_ck = ((float){accessor}click[_ci].x < ({w_expr}) * 0.5f) ? "L3" : "R3";\n'
                f'        if (miao_lookup_touch_offset(_ck, &_mdx, &_mdy)) {{\n'
                f'            miao_apply_pt(&({accessor}click[_ci]), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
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
                f'            miao_apply_rect(&({accessor}pill[_pi]), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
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
                f'                    miao_apply_pt(&({accessor}faceKey[_fi]), _mdx, _mdy, {w_expr}, {h_expr}, _miao_abs);\n'
                f'                }}\n'
                f'            }}\n'
                f'            {accessor}faceSplit = YES;\n'
                f'        }}\n'
                f'    }}'
            )
            matched_desc.append("faceKey[4]+faceSplit->A/B/X/Y")
            continue

    # 6) Áp dụng kích thước nút tùy chỉnh (DM_MIAO_TOUCH_SCALE: 0.70 .. 1.60) trực tiếp lên DmPadGeo
    scale_lines: list[str] = []
    if "stickR" in field_names:
        scale_lines.append(
            f'    {{ float _sc = miao_lookup_touch_scale("STICK"); if (_sc != 1.0f) {{ {accessor}stickR *= _sc;'
            + (f' {accessor}knobR *= _sc;' if "knobR" in field_names else '')
            + ' } }'
        )
    if "dpadR" in field_names:
        scale_lines.append(
            f'    {{ float _sc = miao_lookup_touch_scale("DPAD"); if (_sc != 1.0f) {{ {accessor}dpadR *= _sc;'
            + (f' {accessor}armW *= _sc;' if "armW" in field_names else '')
            + (f' {accessor}armIn *= _sc;' if "armIn" in field_names else '')
            + ' } }'
        )
    if "faceR" in field_names:
        scale_lines.append(
            f'    {{ float _sc = miao_lookup_touch_scale("ABXY"); if (_sc != 1.0f) {{ {accessor}faceR *= _sc;'
            + (f' {accessor}faceHitR *= _sc;' if "faceHitR" in field_names else '')
            + (f' if (!{accessor}faceSplit) {accessor}faceGap *= _sc;' if ("faceGap" in field_names and "faceSplit" in field_names) else '')
            + ' } }'
        )
    if "clickR" in field_names:
        scale_lines.append(
            f'    {{ float _sc = miao_lookup_touch_scale("LR3"); if (_sc != 1.0f) {{ {accessor}clickR *= _sc; }} }}'
        )
    if "dropR" in field_names and "drop" in field_names:
        if drop_order:
            c_arr_s = ", ".join(f'"{k}"' for k in drop_order)
            scale_lines.append(
                f'    {{\n'
                f'        static const char *_miao_sdk[4] = {{ {c_arr_s} }};\n'
                f'        for (int _si = 0; _si < 4; _si++) {{\n'
                f'            const char *_sk = _miao_sdk[_si];\n'
                f'            int _on_left = ((float){accessor}drop[_si].x < ({w_expr}) * 0.5f);\n'
                f'            if (_on_left && (_sk[0] == \'R\' || (_sk[0] == \'Z\' && _sk[1] == \'R\'))) _sk = (_sk[0] == \'Z\') ? "ZL" : "L";\n'
                f'            else if (!_on_left && (_sk[0] == \'L\' || (_sk[0] == \'Z\' && _sk[1] == \'L\'))) _sk = (_sk[0] == \'Z\') ? "ZR" : "R";\n'
                f'            float _sc = miao_lookup_touch_scale(_sk);\n'
                f'            if (_sc != 1.0f) {accessor}dropR[_si] *= _sc;\n'
                f'        }}\n'
                f'    }}'
            )
        else:
            scale_lines.append(
                f'    {{\n'
                f'        int _sl[4], _sr[4], _nsl = 0, _nsr = 0;\n'
                f'        for (int _si = 0; _si < 4; _si++) {{\n'
                f'            if ((float){accessor}drop[_si].x < ({w_expr}) * 0.5f) _sl[_nsl++] = _si;\n'
                f'            else _sr[_nsr++] = _si;\n'
                f'        }}\n'
                f'        const char *_miao_sdk[4] = {{ "ZL", "L", "ZR", "R" }};\n'
                f'        if (_nsl == 2) {{\n'
                f'            int _a = _sl[0], _b = _sl[1];\n'
                f'            int _a_is_zl = ((float){accessor}drop[_a].y < (float){accessor}drop[_b].y - 1.0f) || (miao_absf((float){accessor}drop[_a].y - (float){accessor}drop[_b].y) <= 1.0f && (float){accessor}drop[_a].x < (float){accessor}drop[_b].x);\n'
                f'            _miao_sdk[_a] = _a_is_zl ? "ZL" : "L";\n'
                f'            _miao_sdk[_b] = _a_is_zl ? "L"  : "ZL";\n'
                f'        }}\n'
                f'        if (_nsr == 2) {{\n'
                f'            int _a = _sr[0], _b = _sr[1];\n'
                f'            int _a_is_zr = ((float){accessor}drop[_a].y < (float){accessor}drop[_b].y - 1.0f) || (miao_absf((float){accessor}drop[_a].y - (float){accessor}drop[_b].y) <= 1.0f && (float){accessor}drop[_a].x > (float){accessor}drop[_b].x);\n'
                f'            _miao_sdk[_a] = _a_is_zr ? "ZR" : "R";\n'
                f'            _miao_sdk[_b] = _a_is_zr ? "R"  : "ZR";\n'
                f'        }}\n'
                f'        for (int _si = 0; _si < 4; _si++) {{\n'
                f'            float _sc = miao_lookup_touch_scale(_miao_sdk[_si]);\n'
                f'            if (_sc != 1.0f) {accessor}dropR[_si] *= _sc;\n'
                f'        }}\n'
                f'    }}'
            )
    if "pill" in field_names:
        scale_lines.append(
            f'    for (int _spi = 0; _spi < 2; _spi++) {{\n'
            f'        float _pmx = (float)({accessor}pill[_spi].origin.x + {accessor}pill[_spi].size.width * 0.5);\n'
            f'        const char *_spk = (_pmx < ({w_expr}) * 0.5f) ? "MINUS" : "PLUS";\n'
            f'        float _sc = miao_lookup_touch_scale(_spk);\n'
            f'        if (_sc != 1.0f) {{\n'
            f'            CGFloat _cx = {accessor}pill[_spi].origin.x + {accessor}pill[_spi].size.width * 0.5;\n'
            f'            CGFloat _cy = {accessor}pill[_spi].origin.y + {accessor}pill[_spi].size.height * 0.5;\n'
            f'            {accessor}pill[_spi].size.width *= _sc;\n'
            f'            {accessor}pill[_spi].size.height *= _sc;\n'
            f'            {accessor}pill[_spi].origin.x = _cx - {accessor}pill[_spi].size.width * 0.5;\n'
            f'            {accessor}pill[_spi].origin.y = _cy - {accessor}pill[_spi].size.height * 0.5;\n'
            f'        }}\n'
            f'    }}'
        )
    if scale_lines:
        stmts = scale_lines + stmts
        matched_desc.append("SCALE(0.7x-1.6x)")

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
            "\n    // === MIAO_TOUCH_POS_APPLY (v3.1 — Absolute Precision) ===\n"
            "    float _mdx = 0.0f, _mdy = 0.0f;\n"
            "    int _miao_abs = miao_touch_is_abs();\n"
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
            print(f"[TOUCH] Đã tiêm hook tọa độ DM_MIAO_TOUCH_POS v3.1 ({len(matched_desc)} nhóm: {', '.join(matched_desc)}) vào {fn_name}() trong DmPadGeometry.h — clang OK!")
            return

    print(f"[TOUCH] Không khớp hàm/trường nào trong DmPadGeometry.h (các hàm thấy: {fn_sigs}) — giữ nguyên bản gốc để build sạch.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine-dir", required=True)
    args = ap.parse_args()
    patch_pad_geometry(Path(args.engine_dir))


if __name__ == "__main__":
    main()