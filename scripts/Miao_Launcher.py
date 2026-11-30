#!/usr/bin/env python3
"""
miao_launcher.py (v2.3 — Final) cho EA SPORTS FC 27 iOS:
  1. Ảnh nền Launcher phủ kín 100% (duyệt trong suốt cả UISplitViewController / UINavigationController
     của Launcher) và TỰ GỠ SẠCH khi bấm Chơi ngay vào game (2 viền màn hình game đen tuyền).
  2. Sửa dứt điểm lỗi "Tùy chỉnh thủ công" bị khóa "Set by an env file": khi chọn Preset = 0,
     tự động XÓA sạch 6 biến Preset khỏi Documents/env.txt.
  3. Sửa dứt điểm lỗi "Mapping tay cầm" bị tự đóng lần bấm đầu: mở bằng UIWindow độc lập thay vì
     .sheet bên trong List.
  4. Bổ sung trình "Kéo thả nút cảm ứng" (MiaoTouchArrangeView) toàn màn hình ngay trong Launcher:
     kéo thả tự do 10 cụm nút (ZL, L, Stick, D-Pad, ZR, R, X, Y, A, B), lưu vào DM_MIAO_TOUCH_POS
     trong Documents/env.txt để hook C trong DmPadGeometry.h (miao_touch.py) áp dụng trực tiếp cho
     cả vẽ nút lẫn vùng bấm cảm ứng thật trong game!
  5. Giữ nguyên cổng Email Supabase (tự lưu email mới + Xóa Email + 10 phút ngầm khóa cứng bằng
     UIWindow toàn màn hình) và Preset an toàn không gây đen màn 3D.
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


VAR_VI = {
    "DM_NVN_TEX_MIP_SKIP": (
        "0=Gốc (Sắc nét),1=Giảm 1 bậc,2=Thấp",
        "0",
        "Chất lượng vân bề mặt (Texture)",
        "Giữ Gốc (0) trên FC 27 để tránh lỗi đen sân cỏ 3D.",
    ),
    "DM_FPS_TARGET": (
        "30=30 fps (Mát máy),60=60 fps (Mượt)",
        None,
        "Giới hạn khung hình (FPS)",
        "30 fps giúp máy 6 GB RAM mát và ổn định; 60 fps cho máy chip mạnh.",
    ),
    "DM_OPMODE": (
        "0=Cầm tay (720p),1=Docked (1080p)",
        None,
        "Chế độ độ phân giải",
        "720p nhẹ máy; 1080p sắc nét hơn cho iPhone 16 Pro / iPad chip M.",
    ),
    "DM_PRESENT_UPSCALE": (
        "metalfx=MetalFX (Khuyên dùng),off=Tiêu chuẩn (Không khuyên dùng A16)",
        "metalfx",
        "Nâng độ phân giải (Upscale)",
        "Luôn giữ MetalFX để hình sắc nét và tránh lỗi màn hình đen trên chip A16.",
    ),
    "DM_NVN_ANISO": (
        "0=Tắt (Nhẹ máy),16=Aniso 16x (Cỏ nét)",
        "16",
        "Lọc mặt cỏ (Aniso 16x)",
        "Giúp mặt cỏ và vạch vôi nhìn chéo sắc nét hơn.",
    ),
    "DM_SHOW_FPS": (
        None,
        None,
        "Hiện bộ đếm FPS",
        "Hiển thị số khung hình/giây ở góc màn hình.",
    ),
    "DM_PSO_MTL4": (
        None,
        None,
        "Đường ống Metal 4 (PSO)",
        "Tăng tốc biên dịch shader trên iOS mới (giữ mặc định cho ổn định).",
    ),
    "DM_GUEST_FILE": (
        None,
        None,
        "Tối ưu bộ nhớ tệp game",
        "Giảm áp lực RAM trên thiết bị 6 GB.",
    ),
    "DM_PRESENT_SNAP": (
        None,
        None,
        "Đệm khung hình (Frame Buffering)",
        "Giảm chờ GPU giữa các khung hình.",
    ),
    "DM_THERMAL_CAP": (
        None,
        None,
        "Tự hạ FPS khi nóng máy",
        "Tự động giữ 30 fps khi máy nóng để tránh văng game.",
    ),
    "DM_AUDIO": (
        None,
        None,
        "Âm thanh trò chơi",
        "Bật hoặc tắt âm thanh Core Audio.",
    ),
    "DM_AUDIO_MIX": (
        None,
        None,
        "Trộn âm thanh nền",
        "Cho phép nghe nhạc/Discord song song khi đang chơi.",
    ),
    "DM_RUMBLE": (
        None,
        None,
        "Rung tay cầm / Haptic",
        "Bật phản hồi rung khi sút bóng hoặc va chạm.",
    ),
    "DM_ROTATION": (
        None,
        None,
        "Xoay màn hình",
        "Tự động xoay ngang hoặc cố định hướng màn hình.",
    ),
    "DM_LANG": (
        None,
        None,
        "Ngôn ngữ dữ liệu game",
        "Giữ en-GB để khớp gói Việt hóa 1.8d.310c.",
    ),
    "DM_NVN_PREFETCH": (
        None,
        None,
        "Tải trước thư viện shader",
        "Giảm giật cục lúc chuyển cảnh trong trận.",
    ),
    "DM_FPS_HOLD": (
        None,
        None,
        "Giữ nhịp khung hình (FPS Hold)",
        "Giữ nhịp hiển thị đều, hạn chế giật hình.",
    ),
    "DM_METAL_HUD": (
        None,
        None,
        "Bảng thông số hiệu năng (HUD)",
        "Hiển thị thông số FPS/GPU/RAM của Apple Metal HUD.",
    ),
}


def find_matching_brace(s: str, open_idx: int) -> int:
    depth = 0
    in_str = False
    in_line_comment = False
    in_block_comment = False
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        nxt = s[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == '"':
            in_str = True
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def patch_settings_tsv(engine_dir: Path) -> None:
    tsv = engine_dir / "dm/games/settings.tsv"
    if not tsv.is_file():
        print(f"[LAUNCHER] Cảnh báo: không tìm thấy {tsv}")
        return

    lines = tsv.read_text(encoding="utf-8").splitlines()
    out = []
    seen = set()
    valid_sections = []

    for ln in lines:
        if not ln.strip() or ln.lstrip().startswith("#"):
            out.append(ln)
            continue
        parts = ln.split("\t")
        var = parts[0].strip()
        seen.add(var)

        if len(parts) >= 8:
            sec = parts[5].strip()
            if sec and sec not in valid_sections:
                valid_sections.append(sec)

            if var == "DM_NVN_ANISO":
                parts[4] = "gfxapi:nvn"

            if var in VAR_VI:
                choices_vi, default_vi, title_vi, desc_vi = VAR_VI[var]
                if choices_vi is not None:
                    parts[2] = choices_vi
                if default_vi is not None:
                    parts[3] = default_vi
                parts[6] = title_vi
                parts[7] = desc_vi

            out.append("\t".join(parts))
        else:
            out.append(ln)

    game_sec = next(
        (s for s in valid_sections if s.lower() in ("game", "display", "graphics", "video")),
        valid_sections[0] if valid_sections else "game",
    )
    ctrl_sec = next(
        (s for s in valid_sections if s.lower() in ("controls", "controller", "input", "touch")),
        game_sec,
    )

    if "DM_NVN_ANISO" not in seen:
        out.append(
            f"DM_NVN_ANISO\tchoice\t0=Tắt (Nhẹ máy),16=Aniso 16x (Cỏ nét)\t16\tgfxapi:nvn\t{game_sec}\t"
            f"Lọc mặt cỏ (Aniso 16x)\tGiúp mặt cỏ và vạch vôi nhìn chéo sắc nét hơn.\tlevel=basic"
        )
    if "DM_MIAO_COLOR" not in seen:
        out.append(
            f"DM_MIAO_COLOR\tchoice\t0=Mặc định (Gốc),1=TV OLED Sống động (Rực xanh & đỏ),2=Điện ảnh truyền hình\t0\talways\t{game_sec}\t"
            f"Chỉnh màu\tmiaomiaochinhmau\tlevel=basic"
        )
    if "DM_MIAO_SHARP" not in seen:
        out.append(
            f"DM_MIAO_SHARP\tchoice\t0=Tắt (An toàn),1=Nhẹ,2=Sắc nét (CAS+)\t0\talways\t{game_sec}\t"
            f"Lọc làm nét (CAS)\tLàm nét mặt cỏ và số áo (mặc định Tắt để ưu tiên ổn định tuyệt đối).\tlevel=basic"
        )
    if "DM_MIAO_VN_BUTTONS" not in seen:
        out.append(
            f"DM_MIAO_VN_BUTTONS\ttoggle\t-\t1\tplatform:ios\t{ctrl_sec}\t"
            f"Nhãn nút đá bóng tiếng Việt\tĐổi A/B/X/Y/ZR sang Sút, Chuyền, Chọc, Tạt, Chạy.\tlevel=basic"
        )

    tsv.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"[LAUNCHER] Đã Việt hóa {tsv} (giữ nguyên section gốc {valid_sections}).")


def patch_main_m_presets(engine_dir: Path) -> None:
    main_m = engine_dir / "dm/ios/Sources/main.m"
    if not main_m.is_file():
        return
    src = main_m.read_text(encoding="utf-8")
    if "MIAO_PRESET_HOOK" in src:
        return

    hook_lines = [
        "// MIAO_PRESET_HOOK (v2.7 — mặc định 1080p + DM_NO_BC_ASTC=0 + DM_NVN_CUT=24/BUSY=0, fix triệt để đen 3D & GPU Hang trên A15/A16)",
        "setenv(\"DM_NO_BC_ASTC\", \"0\", 0);",
        "setenv(\"DM_OPMODE\", \"1\", 0);",
        "setenv(\"DM_NVN_CUT\", \"24\", 0);",
        "setenv(\"DM_NVN_CUT_BUSY\", \"0\", 0);",
        "const char *_miao_p = getenv(\"DM_MIAO_PRESET\");",
        "if (_miao_p && strcmp(_miao_p, \"1\") == 0) {",
        "    setenv(\"DM_OPMODE\", \"1\", 1);",
        "    setenv(\"DM_FPS_TARGET\", \"30\", 1);",
        "    setenv(\"DM_PRESENT_UPSCALE\", \"off\", 1);",
        "    setenv(\"DM_NVN_ANISO\", \"0\", 1);",
        "    setenv(\"DM_GUEST_FILE\", \"1\", 1);",
        "    setenv(\"DM_NO_BC_ASTC\", \"0\", 1);",
        "    setenv(\"DM_NVN_CUT\", \"24\", 1);",
        "    setenv(\"DM_NVN_CUT_BUSY\", \"0\", 1);",
        "} else if (_miao_p && strcmp(_miao_p, \"2\") == 0) {",
        "    setenv(\"DM_OPMODE\", \"1\", 1);",
        "    setenv(\"DM_FPS_TARGET\", \"60\", 1);",
        "    setenv(\"DM_PRESENT_UPSCALE\", \"metalfx\", 1);",
        "    setenv(\"DM_NVN_ANISO\", \"0\", 1);",
        "    setenv(\"DM_NO_BC_ASTC\", \"0\", 1);",
        "    setenv(\"DM_NVN_CUT\", \"24\", 1);",
        "    setenv(\"DM_NVN_CUT_BUSY\", \"0\", 1);",
        "} else if (_miao_p && strcmp(_miao_p, \"3\") == 0) {",
        "    setenv(\"DM_OPMODE\", \"1\", 1);",
        "    setenv(\"DM_FPS_TARGET\", \"60\", 1);",
        "    setenv(\"DM_PRESENT_UPSCALE\", \"metalfx\", 1);",
        "    setenv(\"DM_NVN_ANISO\", \"16\", 1);",
        "    setenv(\"DM_MIAO_COLOR\", \"1\", 1);",
        "    setenv(\"DM_MIAO_SHARP\", \"2\", 1);",
        "    setenv(\"DM_NO_BC_ASTC\", \"0\", 1);",
        "    setenv(\"DM_NVN_CUT\", \"24\", 1);",
        "    setenv(\"DM_NVN_CUT_BUSY\", \"0\", 1);",
        "}",
        "const char *_miao_c = getenv(\"DM_MIAO_COLOR\");",
        "const char *_miao_s = getenv(\"DM_MIAO_SHARP\");",
        "if ((_miao_c && strcmp(_miao_c, \"0\") != 0) || (_miao_s && strcmp(_miao_s, \"0\") != 0)) {",
        "    setenv(\"DM_FX_DIRECT\", \"0\", 1);",
        "}",
    ]

    m_def = re.search(
        r"^[ \t]*(?:static[ \t]+)?(?:void[ \t]*\*[ \t]*|int[ \t]+|void[ \t]+)(?:boot_thread|dm_main|dm_run_game)\s*\([^;{}]*\)\s*\{",
        src,
        flags=re.MULTILINE,
    )
    if m_def:
        body = "\n" + "\n".join("    " + ln for ln in hook_lines) + "\n"
        main_m.write_text(src[: m_def.end()] + body + src[m_def.end() :], encoding="utf-8")
        print(f"[LAUNCHER] Đã thêm xử lý Preset an toàn v2.3 vào đầu thân hàm trong {main_m}.")
        return

    m_call = re.search(
        r"^([ \t]+)(?:[A-Za-z_][A-Za-z0-9_]*[ \t]*=[ \t]*)?(?:dm_main|nnosInitialize)\s*\(",
        src,
        flags=re.MULTILINE,
    )
    if m_call:
        indent = m_call.group(1)
        body = "\n".join(indent + ln for ln in hook_lines) + "\n"
        main_m.write_text(src[: m_call.start()] + body + src[m_call.start() :], encoding="utf-8")
        print(f"[LAUNCHER] Đã thêm xử lý Preset an toàn v2.3 trước lời gọi hàm trong {main_m}.")
        return

    print(f"[LAUNCHER] Không thấy vị trí thân hàm an toàn trong {main_m} — bỏ qua.")


SWIFT_MIAO_V23 = r'''
// ============================================================================
// === MIAO GLASS LAUNCHER v2.3 — REAL BG + ENV CLEANUP + TOUCH ARRANGE + PAD
// ============================================================================
import Security

private let kMiaoDiscordURL = URL(string: "https://discord.com/users/893716299014873088")!

private func miaoDismissKeyboard() {
    UIApplication.shared.sendAction(
        #selector(UIResponder.resignFirstResponder),
        to: nil,
        from: nil,
        for: nil
    )
}

private func miaoMergeIntoEnvTxt(_ updates: [String: String], removeKeys: Set<String> = []) {
    guard let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else { return }
    let envURL = docs.appendingPathComponent("env.txt")
    var lines: [String] = []
    if let raw = try? String(contentsOf: envURL, encoding: .utf8) {
        lines = raw.components(separatedBy: .newlines)
    }
    var seen = Set<String>()
    var out: [String] = []
    for ln in lines {
        let trimmed = ln.trimmingCharacters(in: .whitespaces)
        if trimmed.isEmpty || trimmed.hasPrefix("#") {
            if !trimmed.isEmpty { out.append(ln) }
            continue
        }
        if let eq = trimmed.firstIndex(of: "=") {
            let k = String(trimmed[..<eq]).trimmingCharacters(in: .whitespaces)
            if removeKeys.contains(k) { continue }
            if let newVal = updates[k] {
                out.append("\(k)=\(newVal)")
                seen.insert(k)
                continue
            }
        }
        out.append(ln)
    }
    for (k, v) in updates where !seen.contains(k) {
        out.append("\(k)=\(v)")
    }
    if out.isEmpty {
        try? FileManager.default.removeItem(at: envURL)
    } else {
        try? (out.joined(separator: "\n") + "\n").write(to: envURL, atomically: true, encoding: .utf8)
    }
}

// MARK: - Trình mở cửa sổ nổi độc lập (UIWindow) — không bao giờ bị SwiftUI List reset đóng nhầm!
private final class MiaoToolWindowPresenter {
    static let shared = MiaoToolWindowPresenter()
    private var toolWindow: UIWindow?

    func present<V: View>(_ rootView: V) {
        DispatchQueue.main.async {
            self.toolWindow?.isHidden = true
            self.toolWindow?.rootViewController = nil
            self.toolWindow = nil
            guard let scene = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene })
                .first(where: { $0.activationState == .foregroundActive })
                ?? UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else {
                return
            }
            let win = UIWindow(windowScene: scene)
            win.windowLevel = .alert + 5
            win.backgroundColor = .clear
            let host = UIHostingController(rootView: rootView)
            host.view.backgroundColor = .clear
            win.rootViewController = host
            win.makeKeyAndVisible()
            self.toolWindow = win
        }
    }

    func dismiss() {
        DispatchQueue.main.async {
            self.toolWindow?.isHidden = true
            self.toolWindow?.rootViewController = nil
            self.toolWindow = nil
        }
    }
}

// MARK: - Keychain bền vững
private enum MiaoKeychain {
    private static let service = "vn.miaomiaocutene.fc27.license"

    static func read(_ key: String) -> String? {
        let q: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        var item: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &item) == errSecSuccess,
              let data = item as? Data,
              let str = String(data: data, encoding: .utf8) else { return nil }
        return str
    }

    static func write(_ value: String, for key: String) {
        let data = Data(value.utf8)
        let q: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
        ]
        let attrs: [String: Any] = [
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]
        if SecItemUpdate(q as CFDictionary, attrs as CFDictionary) == errSecItemNotFound {
            var add = q
            add[kSecValueData as String] = data
            add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            SecItemAdd(add as CFDictionary, nil)
        }
    }

    static func delete(_ key: String) {
        let q: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
        ]
        SecItemDelete(q as CFDictionary)
    }

    static func deviceID() -> String {
        if let existing = read("device_id"), !existing.isEmpty { return existing }
        let fresh = UIDevice.current.identifierForVendor?.uuidString ?? UUID().uuidString
        write(fresh, for: "device_id")
        return fresh
    }
}

// MARK: - Preset cấu hình nhanh (tự XÓA sạch khỏi env.txt khi chọn 0 = Tùy chỉnh thủ công!)
private final class MiaoPresetState: ObservableObject {
    static let shared = MiaoPresetState()
    private let key = "DM_MIAO_PRESET"
    private static let managedKeys: Set<String> = [
        "DM_MIAO_PRESET",
        "DM_OPMODE",
        "DM_FPS_TARGET",
        "DM_PRESENT_UPSCALE",
        "DM_NVN_ANISO",
        "DM_GUEST_FILE",
        "DM_MIAO_COLOR",
        "DM_MIAO_SHARP",
    ]

    @Published var preset: Int {
        didSet {
            UserDefaults.standard.set(String(preset), forKey: key)
            applyPresetToEnv(preset)
        }
    }

    var isLocked: Bool { preset != 0 }

    var summaryText: String {
        switch preset {
        case 1: return "1080p · 30 fps · Aniso Tắt · Mát máy A15/A16 (đang khóa mục đồ họa)"
        case 2: return "1080p · 60 fps · MetalFX · Mượt & Nét (đang khóa mục đồ họa)"
        case 3: return "1080p · 60 fps · MetalFX · Aniso 16x · TV Sống động + CAS+ (15 Pro+)"
        default: return "Tự do chỉnh từng thông số bên dưới (khuyên giữ 1080p Docked)"
        }
    }

    private init() {
        setenv("DM_NO_BC_ASTC", "0", 0)
        setenv("DM_OPMODE", "1", 0)
        setenv("DM_NVN_CUT", "24", 0)
        setenv("DM_NVN_CUT_BUSY", "0", 0)
        if let saved = UserDefaults.standard.string(forKey: key), let v = Int(saved) {
            self.preset = v
        } else {
            self.preset = 0
        }
        applyPresetToEnv(self.preset)
    }

    private func applyPresetToEnv(_ mode: Int) {
        if mode == 0 {
            // XÓA sạch toàn bộ biến Preset khỏi env.txt & môi trường để hết khóa "Set by an env file",
            // nhưng vẫn giữ DM_NVN_CUT=24 & DM_NVN_CUT_BUSY=0 để chống GPU Hang trên A15/A16!
            for k in Self.managedKeys {
                unsetenv(k)
            }
            miaoMergeIntoEnvTxt([
                "DM_NVN_CUT": "24",
                "DM_NVN_CUT_BUSY": "0",
            ], removeKeys: Self.managedKeys)
            setenv("DM_NO_BC_ASTC", "0", 0)
            setenv("DM_OPMODE", "1", 0)
            setenv("DM_NVN_CUT", "24", 0)
            setenv("DM_NVN_CUT_BUSY", "0", 0)
            return
        }

        let updates: [String: String]
        switch mode {
        case 1:
            updates = [
                "DM_MIAO_PRESET": "1",
                "DM_OPMODE": "1",
                "DM_FPS_TARGET": "30",
                "DM_PRESENT_UPSCALE": "off",
                "DM_NVN_ANISO": "0",
                "DM_GUEST_FILE": "1",
                "DM_NO_BC_ASTC": "0",
                "DM_NVN_CUT": "24",
                "DM_NVN_CUT_BUSY": "0",
            ]
        case 2:
            updates = [
                "DM_MIAO_PRESET": "2",
                "DM_OPMODE": "1",
                "DM_FPS_TARGET": "60",
                "DM_PRESENT_UPSCALE": "metalfx",
                "DM_NVN_ANISO": "0",
                "DM_NO_BC_ASTC": "0",
                "DM_NVN_CUT": "24",
                "DM_NVN_CUT_BUSY": "0",
            ]
        case 3:
            updates = [
                "DM_MIAO_PRESET": "3",
                "DM_OPMODE": "1",
                "DM_FPS_TARGET": "60",
                "DM_PRESENT_UPSCALE": "metalfx",
                "DM_NVN_ANISO": "16",
                "DM_MIAO_COLOR": "1",
                "DM_MIAO_SHARP": "2",
                "DM_NO_BC_ASTC": "0",
                "DM_NVN_CUT": "24",
                "DM_NVN_CUT_BUSY": "0",
            ]
        default:
            return
        }

        for (k, v) in updates {
            setenv(k, v, 1)
            UserDefaults.standard.set(v, forKey: k)
        }
        miaoMergeIntoEnvTxt(updates)
    }
}

// MARK: - Mapping tay cầm vật lý (DM_PAD_MAP)
private final class MiaoPadMapState: ObservableObject {
    static let shared = MiaoPadMapState()
    static let buttons = ["A", "B", "X", "Y", "L", "R", "ZL", "ZR"]
    private let udKey = "miao_pad_map_dict_v1"

    @Published var mapping: [String: String] = [:] {
        didSet { persistAndExport() }
    }

    private init() {
        if let saved = UserDefaults.standard.dictionary(forKey: udKey) as? [String: String] {
            self.mapping = saved
        }
        persistAndExport()
    }

    var isSwapAB: Bool { mapping["A"] == "B" && mapping["B"] == "A" }

    func toggleSwapAB() {
        var next = mapping
        if isSwapAB {
            next.removeValue(forKey: "A")
            next.removeValue(forKey: "B")
        } else {
            next["A"] = "B"
            next["B"] = "A"
        }
        mapping = next
    }

    func target(for btn: String) -> String { mapping[btn] ?? btn }

    func setTarget(_ target: String, for btn: String) {
        var next = mapping
        if target == btn { next.removeValue(forKey: btn) }
        else { next[btn] = target }
        mapping = next
    }

    func resetAll() { mapping = [:] }

    var activeSummary: String {
        let pairs = Self.buttons.compactMap { b -> String? in
            guard let t = mapping[b], t != b else { return nil }
            return "\(b)→\(t)"
        }
        return pairs.isEmpty ? "Mặc định" : pairs.joined(separator: ", ")
    }

    private func persistAndExport() {
        UserDefaults.standard.set(mapping, forKey: udKey)
        let pairs = Self.buttons.compactMap { b -> String? in
            guard let t = mapping[b], t != b else { return nil }
            return "\(b)=\(t)"
        }
        if pairs.isEmpty {
            unsetenv("DM_PAD_MAP")
            UserDefaults.standard.removeObject(forKey: "DM_PAD_MAP")
            miaoMergeIntoEnvTxt([:], removeKeys: ["DM_PAD_MAP"])
        } else {
            let val = pairs.joined(separator: ",")
            setenv("DM_PAD_MAP", val, 1)
            UserDefaults.standard.set(val, forKey: "DM_PAD_MAP")
            miaoMergeIntoEnvTxt(["DM_PAD_MAP": val])
        }
    }
}

// MARK: - Kéo thả bố cục nút cảm ứng thật (v2.6: hỗ trợ đủ 14 nút cho cả chế độ 2D và 3D)
private struct MiaoTouchControlItem: Identifiable {
    let id: String      // A, B, X, Y, L, R, ZL, ZR, L3, R3, MINUS, PLUS, STICK, DPAD
    let title: String
    let baseX: CGFloat  // 0..1 tỷ lệ màn hình mặc định (chế độ 3D)
    let baseY: CGFloat
    let base2DX: CGFloat
    let base2DY: CGFloat
    let size: CGFloat
    let only3D: Bool
}

private final class MiaoTouchPosState: ObservableObject {
    static let shared = MiaoTouchPosState()
    private let udKey = "miao_touch_abs_v29"

    static let items: [MiaoTouchControlItem] = [
        .init(id: "ZL",    title: "ZL",    baseX: 0.10, baseY: 0.14, base2DX: 0.10, base2DY: 0.14, size: 46, only3D: false),
        .init(id: "L",     title: "L",     baseX: 0.10, baseY: 0.30, base2DX: 0.10, base2DY: 0.30, size: 46, only3D: false),
        .init(id: "L3",    title: "L3",    baseX: 0.19, baseY: 0.14, base2DX: 0.19, base2DY: 0.14, size: 38, only3D: true),
        .init(id: "MINUS", title: "-",     baseX: 0.44, baseY: 0.12, base2DX: 0.44, base2DY: 0.12, size: 36, only3D: false),
        .init(id: "PLUS",  title: "+",     baseX: 0.56, baseY: 0.12, base2DX: 0.56, base2DY: 0.12, size: 36, only3D: false),
        .init(id: "STICK", title: "Stick", baseX: 0.15, baseY: 0.72, base2DX: 0.15, base2DY: 0.72, size: 84, only3D: true),
        .init(id: "DPAD",  title: "D-Pad", baseX: 0.29, baseY: 0.78, base2DX: 0.16, base2DY: 0.74, size: 68, only3D: false),
        .init(id: "R3",    title: "R3",    baseX: 0.81, baseY: 0.14, base2DX: 0.81, base2DY: 0.14, size: 38, only3D: true),
        .init(id: "ZR",    title: "ZR",    baseX: 0.90, baseY: 0.14, base2DX: 0.90, base2DY: 0.14, size: 46, only3D: false),
        .init(id: "R",     title: "R",     baseX: 0.90, baseY: 0.30, base2DX: 0.90, base2DY: 0.30, size: 46, only3D: false),
        .init(id: "X",     title: "X",     baseX: 0.88, baseY: 0.62, base2DX: 0.88, base2DY: 0.62, size: 46, only3D: false),
        .init(id: "Y",     title: "Y",     baseX: 0.81, baseY: 0.74, base2DX: 0.81, base2DY: 0.74, size: 46, only3D: false),
        .init(id: "A",     title: "A",     baseX: 0.94, baseY: 0.74, base2DX: 0.94, base2DY: 0.74, size: 46, only3D: false),
        .init(id: "B",     title: "B",     baseX: 0.88, baseY: 0.86, base2DX: 0.88, base2DY: 0.86, size: 46, only3D: false),
    ]

    private let scaleUdKey = "miao_touch_scale_str_v32"

    // Lưu TỌA ĐỘ TUYỆT ĐỐI (tx, ty) theo tỷ lệ màn hình (0.03 ... 0.97)
    @Published var positions: [String: [Double]] = [:] {
        didSet { persistAndExport() }
    }

    // Lưu TỶ LỆ KÍCH THƯỚC (0.70 ... 1.60) — lưu dạng String trong UserDefaults + tự lưu vào env.txt sau 0.15s
    @Published var scales: [String: Double] = [:]
    private var scaleSaveWork: DispatchWorkItem?

    static func scaleKey(for id: String) -> String {
        switch id {
        case "A", "B", "X", "Y": return "ABXY"
        case "L3", "R3": return "LR3"
        default: return id
        }
    }

    static func scaleDisplayName(for id: String) -> String {
        switch id {
        case "A", "B", "X", "Y": return "Cụm A/B/X/Y"
        case "L3", "R3": return "Cặp L3/R3"
        case "MINUS": return "Nút -"
        case "PLUS": return "Nút +"
        case "STICK": return "Cần Stick"
        case "DPAD": return "D-Pad"
        default: return "Nút \(id)"
        }
    }

    private static func readEnvValue(_ key: String) -> String? {
        guard let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else { return nil }
        let envURL = docs.appendingPathComponent("env.txt")
        guard let raw = try? String(contentsOf: envURL, encoding: .utf8) else { return nil }
        for ln in raw.components(separatedBy: .newlines) {
            let t = ln.trimmingCharacters(in: .whitespaces)
            if t.hasPrefix("\(key)=") {
                return String(t.dropFirst(key.count + 1)).trimmingCharacters(in: .whitespaces)
            }
        }
        return nil
    }

    private init() {
        if let saved = UserDefaults.standard.dictionary(forKey: udKey) as? [String: [Double]] {
            self.positions = saved
        }
        if let savedStr = UserDefaults.standard.dictionary(forKey: scaleUdKey) as? [String: String] {
            var parsed: [String: Double] = [:]
            for (k, v) in savedStr {
                if let d = Double(v) { parsed[k] = d }
            }
            self.scales = parsed
        } else if let envSc = Self.readEnvValue("DM_MIAO_TOUCH_SCALE"), !envSc.isEmpty {
            var parsed: [String: Double] = [:]
            for part in envSc.split(separator: ";") {
                let kv = part.split(separator: ":")
                if kv.count == 2, let d = Double(kv[1]) {
                    parsed[String(kv[0])] = d
                }
            }
            self.scales = parsed
        }
        persistAndExport()
    }

    func position(for item: MiaoTouchControlItem, is3D: Bool) -> CGPoint {
        if let arr = positions[item.id], arr.count == 2 {
            return CGPoint(x: arr[0], y: arr[1])
        }
        return CGPoint(x: is3D ? item.baseX : item.base2DX, y: is3D ? item.baseY : item.base2DY)
    }

    func setPosition(_ pt: CGPoint, for id: String) {
        let tx = max(0.03, min(0.97, Double(pt.x)))
        let ty = max(0.05, min(0.95, Double(pt.y)))
        var next = positions
        next[id] = [tx, ty]
        positions = next
    }

    func scale(for id: String) -> Double {
        let sk = Self.scaleKey(for: id)
        return scales[sk] ?? 1.0
    }

    func setScale(_ value: Double, for id: String, commit: Bool = false) {
        let sk = Self.scaleKey(for: id)
        let clamped = max(0.70, min(1.60, value))
        var next = scales
        if abs(clamped - 1.0) < 0.02 {
            next.removeValue(forKey: sk)
        } else {
            next[sk] = clamped
        }
        scales = next
        scaleSaveWork?.cancel()
        if commit {
            persistAndExport()
        } else {
            let work = DispatchWorkItem { [weak self] in
                self?.persistAndExport()
            }
            scaleSaveWork = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15, execute: work)
        }
    }

    func resetAll() {
        scales = [:]
        positions = [:]
        persistAndExport()
    }

    var summaryText: String {
        if positions.isEmpty && scales.isEmpty { return "Mặc định" }
        var parts: [String] = []
        if !positions.isEmpty { parts.append("vị trí \(positions.count) nút") }
        if !scales.isEmpty { parts.append("cỡ \(scales.count) nhóm") }
        return "Đã chỉnh " + parts.joined(separator: ", ")
    }

    func persistAndExport() {
        UserDefaults.standard.set(positions, forKey: udKey)
        var scaleStrDict: [String: String] = [:]
        for (k, v) in scales { scaleStrDict[k] = String(format: "%.2f", v) }
        UserDefaults.standard.set(scaleStrDict, forKey: scaleUdKey)
        UserDefaults.standard.synchronize()

        let posParts = Self.items.compactMap { item -> String? in
            guard let arr = positions[item.id], arr.count == 2 else { return nil }
            return String(format: "%@:%.4f,%.4f", item.id, arr[0], arr[1])
        }
        let scaleKeysOrder = ["STICK", "DPAD", "ABXY", "ZL", "L", "ZR", "R", "LR3", "MINUS", "PLUS"]
        let scaleParts = scaleKeysOrder.compactMap { sk -> String? in
            guard let v = scales[sk] else { return nil }
            return String(format: "%@:%.2f", sk, v)
        }

        var toSet: [String: String] = [:]
        var toDel: Set<String> = []
        if posParts.isEmpty {
            unsetenv("DM_MIAO_TOUCH_POS")
            toDel.insert("DM_MIAO_TOUCH_POS")
        } else {
            let val = "ABS;" + posParts.joined(separator: ";")
            setenv("DM_MIAO_TOUCH_POS", val, 1)
            toSet["DM_MIAO_TOUCH_POS"] = val
        }
        if scaleParts.isEmpty {
            unsetenv("DM_MIAO_TOUCH_SCALE")
            toDel.insert("DM_MIAO_TOUCH_SCALE")
        } else {
            let sval = scaleParts.joined(separator: ";")
            setenv("DM_MIAO_TOUCH_SCALE", sval, 1)
            toSet["DM_MIAO_TOUCH_SCALE"] = sval
        }
        miaoMergeIntoEnvTxt(toSet, removeKeys: toDel)
    }
}

private struct MiaoTouchArrangeView: View {
    @ObservedObject private var state = MiaoTouchPosState.shared
    @State private var activeDrag: [String: CGSize] = [:]
    @State private var is3DMode: Bool = true
    @State private var selectedID: String? = nil

    var body: some View {
        ZStack {
            Color(red: 0.06, green: 0.05, blue: 0.08)
                .ignoresSafeArea()
                .onTapGesture { selectedID = nil }

            GeometryReader { geo in
                let w = geo.size.width
                let h = geo.size.height
                let visibleItems = MiaoTouchPosState.items.filter { is3DMode || !$0.only3D }

                // Khung 16:9 mô phỏng màn hình game
                RoundedRectangle(cornerRadius: 12)
                    .stroke(Color(red: 1.0, green: 0.65, blue: 0.84).opacity(0.35), style: StrokeStyle(lineWidth: 1, dash: [6, 4]))
                    .frame(width: min(w * 0.86, h * 16.0 / 9.0), height: min(h * 0.94, w * 9.0 / 16.0))
                    .position(x: w * 0.5, y: h * 0.5)
                    .allowsHitTesting(false)

                // Thanh công cụ trên cùng giữa (có nút chuyển 2D / 3D)
                HStack(spacing: 10) {
                    Button(is3DMode ? "Bố cục: 3D" : "Bố cục: 2D") {
                        is3DMode.toggle()
                    }
                    .font(.system(size: 12, weight: .bold))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Color.white.opacity(0.16), in: Capsule())
                    .foregroundColor(Color(red: 1.0, green: 0.82, blue: 0.92))

                    Button("Đặt lại") {
                        state.resetAll()
                        activeDrag.removeAll()
                        selectedID = nil
                    }
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.orange)

                    Button("Lưu & Đóng") {
                        state.persistAndExport()
                        MiaoToolWindowPresenter.shared.dismiss()
                    }
                    .font(.system(size: 12, weight: .bold))
                    .padding(.horizontal, 12)
                    .padding(.vertical, 6)
                    .background(Color(red: 0.90, green: 0.28, blue: 0.58), in: Capsule())
                    .foregroundColor(.white)
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 7)
                .background(.ultraThinMaterial, in: Capsule())
                .position(x: w * 0.5, y: 24)
                .zIndex(100)

                // Thanh trượt chỉnh kích thước (chỉ hiện khi chạm chọn 1 nút!)
                if let sel = selectedID {
                    let curScale = state.scale(for: sel)
                    HStack(spacing: 10) {
                        Text("\(MiaoTouchPosState.scaleDisplayName(for: sel)): \(Int(round(curScale * 100)))%")
                            .font(.system(size: 12, weight: .bold))
                            .foregroundColor(Color(red: 1.0, green: 0.85, blue: 0.93))
                            .frame(minWidth: 112, alignment: .leading)

                        Slider(
                            value: Binding(
                                get: { state.scale(for: sel) },
                                set: { state.setScale($0, for: sel, commit: false) }
                            ),
                            in: 0.70...1.60,
                            step: 0.05,
                            onEditingChanged: { editing in
                                if !editing { state.persistAndExport() }
                            }
                        )
                        .tint(Color(red: 0.95, green: 0.36, blue: 0.65))
                        .frame(width: 150)

                        Button("100%") {
                            state.setScale(1.0, for: sel, commit: true)
                        }
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundColor(.white.opacity(0.85))
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 6)
                    .background(.ultraThinMaterial, in: Capsule())
                    .overlay(Capsule().stroke(Color(red: 1.0, green: 0.68, blue: 0.85).opacity(0.45), lineWidth: 1))
                    .position(x: w * 0.5, y: 66)
                    .zIndex(100)
                } else {
                    Text("Chạm vào nút để chỉnh kích thước • Kéo thả để đổi vị trí")
                        .font(.system(size: 11, weight: .medium))
                        .foregroundColor(.white.opacity(0.55))
                        .position(x: w * 0.5, y: 58)
                        .allowsHitTesting(false)
                }

                // 14 cụm nút cảm ứng kéo thả tự do + phóng to/thu nhỏ trực tiếp
                ForEach(visibleItems) { item in
                    let basePt = state.position(for: item, is3D: is3DMode)
                    let live = activeDrag[item.id] ?? .zero
                    let sc = CGFloat(state.scale(for: item.id))
                    let drawSize = item.size * sc
                    let isSel = (selectedID != nil && MiaoTouchPosState.scaleKey(for: selectedID!) == MiaoTouchPosState.scaleKey(for: item.id))
                    let px = max(24, min(w - 24, basePt.x * w + live.width))
                    let py = max(50, min(h - 24, basePt.y * h + live.height))

                    ZStack {
                        Circle()
                            .fill(Color(red: 0.90, green: 0.28, blue: 0.58).opacity(isSel ? 0.55 : 0.34))
                            .overlay(
                                Circle().stroke(
                                    isSel ? Color.yellow : Color.white.opacity(0.85),
                                    lineWidth: isSel ? 2.5 : 1.5
                                )
                            )
                        Text(item.title)
                            .font(.system(size: max(11, (item.size > 60 ? 13 : 14) * min(sc, 1.35)), weight: .bold))
                            .foregroundColor(.white)
                    }
                    .frame(width: drawSize, height: drawSize)
                    .position(x: px, y: py)
                    .onTapGesture {
                        selectedID = item.id
                    }
                    .gesture(
                        DragGesture()
                            .onChanged { val in
                                if selectedID != item.id { selectedID = item.id }
                                activeDrag[item.id] = val.translation
                            }
                            .onEnded { val in
                                let finalX = max(24, min(w - 24, basePt.x * w + val.translation.width))
                                let finalY = max(50, min(h - 24, basePt.y * h + val.translation.height))
                                state.setPosition(CGPoint(x: finalX / max(w, 1), y: finalY / max(h, 1)), for: item.id)
                                activeDrag[item.id] = .zero
                            }
                    )
                }
            }
        }
        .onDisappear { state.persistAndExport() }
    }
}

private struct MiaoPadRemapWindowView: View {
    @ObservedObject private var pad = MiaoPadMapState.shared

    var body: some View {
        ZStack {
            Rectangle()
                .fill(.ultraThinMaterial)
                .overlay(Color.black.opacity(0.55))
                .ignoresSafeArea()
                .onTapGesture { MiaoToolWindowPresenter.shared.dismiss() }

            VStack(spacing: 0) {
                HStack {
                    Text("Mapping tay cầm (DM_PAD_MAP)")
                        .font(.system(size: 16, weight: .bold))
                        .foregroundColor(.white)
                    Spacer()
                    Button("Xong") {
                        MiaoToolWindowPresenter.shared.dismiss()
                    }
                    .font(.system(size: 14, weight: .bold))
                    .foregroundColor(Color(red: 1.0, green: 0.65, blue: 0.85))
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
                .background(Color(red: 0.14, green: 0.08, blue: 0.13))

                List {
                    Section {
                        Toggle("Đảo nút A ↔ B (Kiểu Xbox / PS)", isOn: Binding(
                            get: { pad.isSwapAB },
                            set: { _ in pad.toggleSwapAB() }
                        ))
                    } footer: {
                        Text("Áp dụng cho tay cầm Bluetooth/USB.")
                    }

                    Section("Gán lại từng nút") {
                        ForEach(MiaoPadMapState.buttons, id: \.self) { btn in
                            Picker("Nút \(btn)", selection: Binding(
                                get: { pad.target(for: btn) },
                                set: { pad.setTarget($0, for: btn) }
                            )) {
                                ForEach(MiaoPadMapState.buttons, id: \.self) { target in
                                    Text(target == btn ? "\(target) (Mặc định)" : target).tag(target)
                                }
                            }
                        }
                    }

                    Section {
                        Button("Đặt lại mặc định", role: .destructive) {
                            pad.resetAll()
                        }
                    }
                }
            }
            .frame(maxWidth: 460, maxHeight: 340)
            .clipShape(RoundedRectangle(cornerRadius: 16))
            .overlay(
                RoundedRectangle(cornerRadius: 16)
                    .stroke(Color(red: 1.0, green: 0.68, blue: 0.85).opacity(0.45), lineWidth: 1)
            )
            .padding(16)
        }
    }
}

// MARK: - Quản lý Bản quyền Supabase & UIWindow Popup toàn màn hình
private final class MiaoSupporterManager: ObservableObject {
    static let shared = MiaoSupporterManager()

    @Published var emailInput: String = ""
    @Published var isUnlocked: Bool = false
    @Published var isChecking: Bool = false
    @Published var statusText: String = ""
    @Published var isTrialExpired: Bool = false

    private var hasShownInitialPopup = false
    private var trialTimer: Timer?
    private var trialDeadlineMono: TimeInterval?
    private var modalWindow: UIWindow?

    private var supabaseURL: String {
        (Bundle.main.object(forInfoDictionaryKey: "MiaoSupabaseURL") as? String ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
    }
    private var supabaseAnonKey: String {
        (Bundle.main.object(forInfoDictionaryKey: "MiaoSupabaseAnonKey") as? String ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }
    var isConfigured: Bool { !supabaseURL.isEmpty && !supabaseAnonKey.isEmpty }

    private init() {
        self.emailInput = MiaoKeychain.read("supporter_email") ?? ""
        if !isConfigured {
            self.isUnlocked = true
            return
        }

        if let verifiedAtStr = MiaoKeychain.read("verified_at"),
           let verifiedAt = Double(verifiedAtStr),
           Date().timeIntervalSince1970 - verifiedAt < 7 * 86400,
           !self.emailInput.isEmpty {
            self.isUnlocked = true
            verifyEmail(self.emailInput, silent: true)
            return
        }

        if MiaoKeychain.read("trial_expired") == "1" {
            self.isTrialExpired = true
            return
        }
    }

    private func hasGameDataOnDevice() -> Bool {
        let fm = FileManager.default
        if let docs = fm.urls(for: .documentDirectory, in: .userDomainMask).first {
            if fm.fileExists(atPath: docs.appendingPathComponent("romfs.img").path) { return true }
            if fm.fileExists(atPath: docs.appendingPathComponent("romfs").path) { return true }
        }
        if let res = Bundle.main.resourceURL {
            if fm.fileExists(atPath: res.appendingPathComponent("romfs.img").path) { return true }
            if fm.fileExists(atPath: res.appendingPathComponent("romfs").path) { return true }
        }
        return false
    }

    private func startSilentTrialInBackground() {
        guard isConfigured, !isUnlocked else { return }
        // Dự phòng đồng hồ nội bộ lưu Keychain để tắt mạng cũng không lách được 10 phút
        let now = Date().timeIntervalSince1970
        let firstStart: TimeInterval
        if let savedStr = MiaoKeychain.read("trial_started_at"), let saved = Double(savedStr), saved > 0 {
            firstStart = saved
        } else {
            firstStart = now
            MiaoKeychain.write(String(now), for: "trial_started_at")
        }
        let localRemaining = max(0, 600 - Int(now - firstStart))
        if localRemaining <= 0 {
            MiaoKeychain.write("1", for: "trial_expired")
            DispatchQueue.main.async {
                self.isTrialExpired = true
                self.presentModalWindow(expiredMode: true, allowClose: false)
            }
            return
        }
        // Chạy đồng hồ nội bộ trước, rồi đồng bộ thêm với Supabase dưới nền (không bật popup!)
        startSilentCountdown(remainingSeconds: localRemaining)

        guard let url = URL(string: "\(supabaseURL)/rest/v1/rpc/miao_check_trial") else { return }
        var req = URLRequest(url: url, timeoutInterval: 6)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        req.setValue("Bearer \(supabaseAnonKey)", forHTTPHeaderField: "Authorization")
        let body: [String: String] = ["p_device_id": MiaoKeychain.deviceID()]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        URLSession.shared.dataTask(with: req) { data, _, _ in
            guard let data = data,
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
            let allowed = (obj["allowed"] as? Bool) ?? true
            let rem = (obj["remaining_seconds"] as? Int) ?? localRemaining
            DispatchQueue.main.async {
                if self.isUnlocked { return }
                if !allowed || rem <= 0 {
                    MiaoKeychain.write("1", for: "trial_expired")
                    self.isTrialExpired = true
                    self.stopTrialTimer()
                    self.presentModalWindow(expiredMode: true, allowClose: false)
                } else {
                    self.startSilentCountdown(remainingSeconds: min(rem, localRemaining))
                }
            }
        }.resume()
    }

    func presentInitialModalIfNeeded() {
        guard isConfigured else { return }
        // Chưa có romfs.img -> vào bình thường, không popup, không đếm giờ
        guard hasGameDataOnDevice() else { return }
        if isTrialExpired && !isUnlocked {
            presentModalWindow(expiredMode: true, allowClose: false)
            return
        }
        // Lần đầu vào chơi thử: KHÔNG hiện popup chắn màn hình, chỉ chạy đếm ngầm 10 phút!
        if !isUnlocked && !hasShownInitialPopup {
            hasShownInitialPopup = true
            startSilentTrialInBackground()
        }
    }

    func openEmailManagerModal() {
        presentModalWindow(expiredMode: isTrialExpired && !isUnlocked, allowClose: isUnlocked || !isTrialExpired)
    }

    func clearSavedEmail() {
        MiaoKeychain.delete("supporter_email")
        MiaoKeychain.delete("verified_at")
        DispatchQueue.main.async {
            self.emailInput = ""
            self.isUnlocked = false
            self.statusText = "Đã xóa email đã lưu trên máy này."
        }
    }

    func verifyEmail(_ rawEmail: String, silent: Bool = false) {
        let clean = rawEmail.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard !clean.isEmpty, clean.contains("@") else {
            if !silent {
                DispatchQueue.main.async { self.statusText = "Email không hợp lệ, vui lòng kiểm tra lại." }
            }
            return
        }
        guard isConfigured, let url = URL(string: "\(supabaseURL)/rest/v1/rpc/miao_verify_supporter") else { return }

        if !silent {
            DispatchQueue.main.async {
                self.isChecking = true
                self.statusText = "Đang kiểm tra với máy chủ..."
            }
        }

        var req = URLRequest(url: url, timeoutInterval: 6)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        req.setValue("Bearer \(supabaseAnonKey)", forHTTPHeaderField: "Authorization")
        let body: [String: String] = ["p_email": clean, "p_device_id": MiaoKeychain.deviceID()]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)

        URLSession.shared.dataTask(with: req) { data, _, err in
            DispatchQueue.main.async {
                self.isChecking = false
                if err != nil || data == nil {
                    if !silent { self.statusText = "Cần kết nối mạng để xác minh lần đầu." }
                    return
                }
                guard let data = data,
                      let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                    if !silent { self.statusText = "Phản hồi máy chủ không hợp lệ." }
                    return
                }
                let ok = (obj["ok"] as? Bool) ?? false
                let msg = (obj["message"] as? String) ?? ""
                MiaoKeychain.write(clean, for: "supporter_email")
                self.emailInput = clean

                if ok {
                    MiaoKeychain.write(String(Date().timeIntervalSince1970), for: "verified_at")
                    MiaoKeychain.write("0", for: "trial_expired")
                    self.isUnlocked = true
                    self.isTrialExpired = false
                    self.statusText = ""
                    self.stopTrialTimer()
                    self.dismissModalWindow()
                    miaoDismissKeyboard()
                } else {
                    if silent {
                        MiaoKeychain.write("0", for: "verified_at")
                        self.isUnlocked = false
                        self.presentModalWindow(expiredMode: self.isTrialExpired, allowClose: false)
                    } else {
                        self.statusText = msg.isEmpty ? "Đã ghi nhận email! Nhắn Discord miaomiaocutene để duyệt mở khóa." : msg
                    }
                }
            }
        }.resume()
    }

    func skipAndStartSilentTrial() {
        miaoDismissKeyboard()
        guard isConfigured, let url = URL(string: "\(supabaseURL)/rest/v1/rpc/miao_check_trial") else {
            dismissModalWindow()
            return
        }

        DispatchQueue.main.async {
            self.isChecking = true
            self.statusText = "Đang khởi tạo..."
        }

        var req = URLRequest(url: url, timeoutInterval: 6)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        req.setValue("Bearer \(supabaseAnonKey)", forHTTPHeaderField: "Authorization")
        let body: [String: String] = ["p_device_id": MiaoKeychain.deviceID()]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)

        URLSession.shared.dataTask(with: req) { data, _, err in
            DispatchQueue.main.async {
                self.isChecking = false
                if err != nil || data == nil {
                    self.statusText = "Cần kết nối mạng để xác minh lần đầu."
                    return
                }
                guard let data = data,
                      let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                    self.statusText = "Không thể kết nối máy chủ, vui lòng thử lại."
                    return
                }
                let rem = (obj["remaining_seconds"] as? Int) ?? 0
                if rem <= 0 {
                    self.triggerTrialExpired()
                } else {
                    self.statusText = ""
                    self.dismissModalWindow()
                    self.startSilentCountdown(remainingSeconds: rem)
                }
            }
        }.resume()
    }

    private func startSilentCountdown(remainingSeconds: Int) {
        stopTrialTimer()
        let deadline = ProcessInfo.processInfo.systemUptime + TimeInterval(remainingSeconds)
        self.trialDeadlineMono = deadline
        let t = Timer.scheduledTimer(withTimeInterval: 2.0, repeats: true) { [weak self] _ in
            guard let self = self else { return }
            if self.isUnlocked { self.stopTrialTimer(); return }
            if let dl = self.trialDeadlineMono, ProcessInfo.processInfo.systemUptime >= dl {
                self.triggerTrialExpired()
            }
        }
        RunLoop.main.add(t, forMode: .common)
        self.trialTimer = t
    }

    private func stopTrialTimer() {
        trialTimer?.invalidate()
        trialTimer = nil
    }

    func triggerTrialExpired() {
        stopTrialTimer()
        MiaoKeychain.write("1", for: "trial_expired")
        DispatchQueue.main.async {
            self.isTrialExpired = true
            self.presentModalWindow(expiredMode: true, allowClose: false)
        }
    }

    func presentModalWindow(expiredMode: Bool, allowClose: Bool) {
        DispatchQueue.main.async {
            self.dismissModalWindow()
            guard let scene = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene })
                .first(where: { $0.activationState == .foregroundActive })
                ?? UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else {
                return
            }
            let win = UIWindow(windowScene: scene)
            win.windowLevel = .alert + 10
            win.backgroundColor = .clear
            let host = UIHostingController(
                rootView: MiaoGateModalView(isExpiredMode: expiredMode, allowClose: allowClose)
            )
            host.view.backgroundColor = .clear
            win.rootViewController = host
            win.makeKeyAndVisible()
            self.modalWindow = win
        }
    }

    func dismissModalWindow() {
        modalWindow?.isHidden = true
        modalWindow?.rootViewController = nil
        modalWindow = nil
    }
}

// MARK: - Icon mèo hồng custom
private struct MiaoCatIcon: View {
    var size: CGFloat = 18
    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width, h = sz.height
            var path = Path()
            path.move(to: CGPoint(x: w * 0.16, y: h * 0.42))
            path.addLine(to: CGPoint(x: w * 0.22, y: h * 0.12))
            path.addLine(to: CGPoint(x: w * 0.40, y: h * 0.30))
            path.addLine(to: CGPoint(x: w * 0.60, y: h * 0.30))
            path.addLine(to: CGPoint(x: w * 0.78, y: h * 0.12))
            path.addLine(to: CGPoint(x: w * 0.84, y: h * 0.42))
            path.addQuadCurve(to: CGPoint(x: w * 0.50, y: h * 0.88), control: CGPoint(x: w * 0.90, y: h * 0.84))
            path.addQuadCurve(to: CGPoint(x: w * 0.16, y: h * 0.42), control: CGPoint(x: w * 0.10, y: h * 0.84))
            path.closeSubpath()
            ctx.fill(path, with: .color(Color(red: 1.0, green: 0.48, blue: 0.74)))
        }
        .frame(width: size, height: size)
    }
}

// MARK: - Popup Email toàn màn hình
private struct MiaoGateModalView: View {
    let isExpiredMode: Bool
    let allowClose: Bool
    @ObservedObject private var mgr = MiaoSupporterManager.shared

    var body: some View {
        ZStack {
            Rectangle()
                .fill(.ultraThinMaterial)
                .overlay(Color.black.opacity(0.55))
                .ignoresSafeArea()
                .onTapGesture { miaoDismissKeyboard() }

            ScrollView(.vertical, showsIndicators: false) {
                VStack(spacing: 12) {
                    HStack {
                        HStack(spacing: 7) {
                            MiaoCatIcon(size: 20)
                            Text(isExpiredMode ? "Phiên trải nghiệm đã kết thúc" : "Kích hoạt bản quyền")
                                .font(.system(size: 16.5, weight: .bold))
                                .foregroundColor(Color(red: 1.0, green: 0.78, blue: 0.90))
                        }
                        Spacer()
                        if allowClose {
                            Button("Đóng") {
                                miaoDismissKeyboard()
                                mgr.dismissModalWindow()
                            }
                            .font(.system(size: 12.5, weight: .semibold))
                            .foregroundColor(.white.opacity(0.75))
                        }
                    }

                    if isExpiredMode {
                        Text("Bạn đang chơi bản leak vui lòng ủng hộ Dev Miaomiaocutene")
                            .font(.system(size: 13.5, weight: .semibold))
                            .foregroundColor(.white)
                            .multilineTextAlignment(.center)
                            .fixedSize(horizontal: false, vertical: true)
                    } else {
                        Text("Nhập Email để đăng ký hoặc kích hoạt bản quyền vĩnh viễn.")
                            .font(.system(size: 12.5))
                            .foregroundColor(.white.opacity(0.86))
                            .multilineTextAlignment(.center)
                    }

                    TextField("Nhập email (vd: abcd@gmail.com)", text: $mgr.emailInput)
                        .textFieldStyle(.plain)
                        .keyboardType(.emailAddress)
                        .autocorrectionDisabled(true)
                        .textInputAutocapitalization(.never)
                        .submitLabel(.done)
                        .onSubmit {
                            miaoDismissKeyboard()
                            mgr.verifyEmail(mgr.emailInput)
                        }
                        .padding(.horizontal, 12)
                        .padding(.vertical, 10)
                        .background(Color.white.opacity(0.14))
                        .foregroundColor(.white)
                        .cornerRadius(10)
                        .overlay(
                            RoundedRectangle(cornerRadius: 10)
                                .stroke(Color(red: 1.0, green: 0.65, blue: 0.84).opacity(0.55), lineWidth: 1)
                        )

                    if !mgr.statusText.isEmpty {
                        Text(mgr.statusText)
                            .font(.system(size: 12, weight: .medium))
                            .foregroundColor(Color(red: 1.0, green: 0.82, blue: 0.45))
                            .multilineTextAlignment(.center)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    HStack(spacing: 10) {
                        Button(action: {
                            miaoDismissKeyboard()
                            mgr.verifyEmail(mgr.emailInput)
                        }) {
                            HStack(spacing: 6) {
                                if mgr.isChecking { ProgressView().tint(.white).scaleEffect(0.8) }
                                Text("Kích hoạt").font(.system(size: 14, weight: .bold))
                            }
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 10)
                            .background(Color(red: 0.90, green: 0.28, blue: 0.58))
                            .foregroundColor(.white)
                            .cornerRadius(10)
                        }
                        .disabled(mgr.isChecking)

                        Button(action: {
                            miaoDismissKeyboard()
                            UIApplication.shared.open(kMiaoDiscordURL)
                        }) {
                            Text("Discord")
                                .font(.system(size: 13.5, weight: .semibold))
                                .padding(.horizontal, 15)
                                .padding(.vertical, 10)
                                .background(Color(red: 0.34, green: 0.40, blue: 0.95))
                                .foregroundColor(.white)
                                .cornerRadius(10)
                        }
                    }

                    HStack {
                        if !mgr.emailInput.isEmpty {
                            Button("Xóa Email") { mgr.clearSavedEmail() }
                                .font(.system(size: 12, weight: .medium))
                                .foregroundColor(.orange.opacity(0.9))
                        }
                        Spacer()
                        if !isExpiredMode && !mgr.isUnlocked {
                            Button("Bỏ qua") { mgr.skipAndStartSilentTrial() }
                                .font(.system(size: 12, weight: .medium))
                                .foregroundColor(.white.opacity(0.68))
                                .disabled(mgr.isChecking)
                        }
                    }
                    .padding(.top, 2)
                }
                .padding(18)
                .frame(maxWidth: 400)
                .background(
                    RoundedRectangle(cornerRadius: 18)
                        .fill(Color(red: 0.12, green: 0.06, blue: 0.11).opacity(0.94))
                        .overlay(
                            RoundedRectangle(cornerRadius: 18)
                                .stroke(Color(red: 1.0, green: 0.68, blue: 0.85).opacity(0.48), lineWidth: 1.2)
                        )
                )
                .padding(.horizontal, 20)
                .padding(.vertical, 24)
            }
            .toolbar {
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Xong") { miaoDismissKeyboard() }.fontWeight(.semibold)
                }
            }
        }
    }
}

// MARK: - Ảnh nền 1 bên cột cài đặt (kiểu v1 ổn định 100%, không bao giờ lọt vào màn hình game)
private struct MiaoSideBgView: View {
    private static func loadBgImage() -> UIImage? {
        for name in ["miao_bg", "miao_bg.jpg", "miao_bg.png"] {
            if let img = UIImage(named: name) { return img }
        }
        if let p = Bundle.main.path(forResource: "miao_bg", ofType: "jpg")
            ?? Bundle.main.path(forResource: "miao_bg", ofType: "png"),
           let img = UIImage(contentsOfFile: p) {
            return img
        }
        return nil
    }

    var body: some View {
        if let img = Self.loadBgImage() {
            GeometryReader { geo in
                Image(uiImage: img)
                    .resizable()
                    .scaledToFill()
                    .frame(width: geo.size.width, height: geo.size.height)
                    .clipped()
                    .overlay(Color.black.opacity(0.36))
            }
            .ignoresSafeArea()
        } else {
            Color.clear
        }
    }
}

// MARK: - Kính mờ cho từng dòng List
private struct MiaoGlassRowBackground: View {
    var body: some View {
        Rectangle()
            .fill(.ultraThinMaterial)
            .overlay(Color(red: 1.0, green: 0.72, blue: 0.86).opacity(0.11))
    }
}

private struct MiaoListGlassModifier: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 16.0, *) {
            content
                .scrollContentBackground(.hidden)
                .background(MiaoSideBgView())
                .onAppear {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                        MiaoSupporterManager.shared.presentInitialModalIfNeeded()
                    }
                }
        } else {
            content
                .background(MiaoSideBgView())
                .onAppear {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                        MiaoSupporterManager.shared.presentInitialModalIfNeeded()
                    }
                }
        }
    }
}

// MARK: - Section công cụ đầu danh sách: Credit + Email + Preset + Kéo thả nút + Mapping tay cầm + Save
private struct MiaoTopToolsSection: View {
    @ObservedObject private var mgr = MiaoSupporterManager.shared
    @ObservedObject private var presetState = MiaoPresetState.shared
    @ObservedObject private var padState = MiaoPadMapState.shared
    @ObservedObject private var touchState = MiaoTouchPosState.shared
    @State private var showResetConfirm = false
    @State private var saveNotice: String = ""

    private var romfsExists: Bool {
        guard let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else { return false }
        let fm = FileManager.default
        return fm.fileExists(atPath: docs.appendingPathComponent("romfs.img").path)
            || fm.fileExists(atPath: docs.appendingPathComponent("RomFS.img").path)
    }

    private func resetSaveFolder() {
        guard let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else { return }
        let fm = FileManager.default
        for name in ["save", "save.work"] {
            try? fm.removeItem(at: docs.appendingPathComponent(name))
        }
        saveNotice = "Đã xóa Save cũ — vào game sẽ tạo lại sạch sẽ."
    }

    private func installBundledSquad() {
        guard let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first,
              let bundled = Bundle.main.url(forResource: "miao_default_save", withExtension: nil) ?? Bundle.main.url(forResource: "miao_squad", withExtension: nil) else {
            saveNotice = "Bản build này không đính kèm gói Squad."
            return
        }
        let dest = docs.appendingPathComponent("save")
        let fm = FileManager.default
        try? fm.removeItem(at: dest)
        do {
            try fm.copyItem(at: bundled, to: dest)
            saveNotice = "Đã cài Squad thành công!"
        } catch {
            saveNotice = "Lỗi cài Squad: \(error.localizedDescription)"
        }
    }

    var body: some View {
        Section {
            // 1. Header Credit + Nút Email gọn ngay đầu trang
            HStack(spacing: 10) {
                Button(action: { UIApplication.shared.open(kMiaoDiscordURL) }) {
                    HStack(spacing: 6) {
                        MiaoCatIcon(size: 16)
                        Text("Port by miaomiaocutene")
                            .font(.system(size: 13, weight: .bold))
                            .foregroundColor(Color(red: 1.0, green: 0.78, blue: 0.90))
                    }
                }
                .buttonStyle(.plain)

                Spacer()

                Button(action: { mgr.openEmailManagerModal() }) {
                    HStack(spacing: 5) {
                        Image(systemName: mgr.isUnlocked ? "checkmark.seal.fill" : "envelope.fill")
                            .font(.system(size: 11.5))
                        Text(mgr.isUnlocked ? "Email ✓" : "Email")
                            .font(.system(size: 12, weight: .semibold))
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(
                        (mgr.isUnlocked ? Color.green : Color(red: 0.90, green: 0.28, blue: 0.58)).opacity(0.28),
                        in: Capsule()
                    )
                    .foregroundColor(mgr.isUnlocked ? .green : Color(red: 1.0, green: 0.80, blue: 0.90))
                }
                .buttonStyle(.plain)
            }

            // 2. Cấu hình nhanh theo dòng máy
            VStack(alignment: .leading, spacing: 5) {
                Picker("Cấu hình nhanh theo dòng máy", selection: $presetState.preset) {
                    Text("Tùy chỉnh thủ công").tag(0)
                    Text("Máy cũ / Mát máy (13P–14PM)").tag(1)
                    Text("Cân bằng (15P / iPad M1–M2)").tag(2)
                    Text("Đồ họa cao (16P+ / iPad M3–M4)").tag(3)
                }
                .font(.system(size: 14, weight: .semibold))
                Text(presetState.summaryText)
                    .font(.system(size: 11.5))
                    .foregroundColor(presetState.isLocked ? Color(red: 1.0, green: 0.78, blue: 0.90) : .secondary)
            }

            // 3. Kéo thả bố cục nút cảm ứng (mở bằng UIWindow độc lập, không bị đóng nhầm)
            Button(action: {
                MiaoToolWindowPresenter.shared.present(MiaoTouchArrangeView())
            }) {
                HStack {
                    Text("Kéo thả nút cảm ứng")
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(.primary)
                    Spacer()
                    Text(touchState.summaryText)
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                    Image(systemName: "chevron.right")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundColor(.secondary)
                }
            }
            .buttonStyle(.plain)

            // 4. Mapping tay cầm vật lý (mở bằng UIWindow độc lập, bấm lần 1 ăn ngay!)
            Button(action: {
                MiaoToolWindowPresenter.shared.present(MiaoPadRemapWindowView())
            }) {
                HStack {
                    Text("Mapping tay cầm")
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(.primary)
                    Spacer()
                    Text(padState.activeSummary)
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                    Image(systemName: "chevron.right")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundColor(.secondary)
                }
            }
            .buttonStyle(.plain)

            // 5. Trạng thái romfs.img + Quản lý Save an toàn
            HStack(spacing: 8) {
                Circle()
                    .fill(romfsExists ? Color.green : Color.red)
                    .frame(width: 8, height: 8)
                Text(romfsExists ? "Đã nhận romfs.img" : "Chưa thấy romfs.img")
                    .font(.system(size: 12.5))
                Spacer()
                Button("Cài Squad") { installBundledSquad() }
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.cyan)
                Text("·").foregroundColor(.secondary)
                Button("Đặt lại Save") { showResetConfirm = true }
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.orange)
            }

            if !saveNotice.isEmpty {
                Text(saveNotice)
                    .font(.system(size: 11.5))
                    .foregroundColor(Color(red: 1.0, green: 0.85, blue: 0.55))
            }
        }
        .listRowBackground(MiaoGlassRowBackground())
        .alert("Đặt lại dữ liệu Save?", isPresented: $showResetConfirm) {
            Button("Hủy", role: .cancel) {}
            Button("Xóa Save", role: .destructive) { resetSaveFolder() }
        } message: {
            Text("Thao tác này sẽ xóa thư mục Documents/save để khắc phục lỗi kẹt hoặc văng game khi tải save.")
        }
    }
}

private struct MiaoPresetLockModifier: ViewModifier {
    @ObservedObject private var presetState = MiaoPresetState.shared
    func body(content: Content) -> some View {
        content
            .disabled(presetState.isLocked)
            .opacity(presetState.isLocked ? 0.42 : 1.0)
    }
}
'''


def patch_launcher_swift(engine_dir: Path) -> None:
    candidates = [
        engine_dir / "dm/ios/Sources/Launcher.swift",
        engine_dir / "dm/app/ios/Launcher.swift",
    ]
    target = next((p for p in candidates if p.is_file()), None)
    if not target:
        raise RuntimeError("Không tìm thấy Launcher.swift trong engine!")

    orig = target.read_text(encoding="utf-8")
    if "MiaoTouchArrangeView" in orig:
        print(f"[LAUNCHER] {target} đã được vá v2.3 trước đó.")
        return

    src = orig

    src = src.replace('Text("Play")', 'Text("Chơi ngay")')
    src = src.replace('Button("Play"', 'Button("Chơi ngay"')
    src = src.replace('"Version ', '"Phiên bản ')
    src = src.replace('"Reset to tested defaults"', '"Đặt lại mặc định đã kiểm thử"')
    src = src.replace('"Cloud saves"', '"Lưu trữ đám mây (iCloud)"')
    src = src.replace("Color.black", "Color.clear")
    src = src.replace("Color(.systemBackground)", "Color.clear")
    src = src.replace("Color(.systemGroupedBackground)", "Color.clear")

    patched_list = None
    for kind, pat in [
        ("form", r"Form\s*\{"),
        ("list", r"List\s*\{"),
        ("vstack", r"VStack(?:\([^)]*\))?\s*\{"),
    ]:
        m = re.search(pat, src)
        if not m:
            continue
        open_idx = m.end() - 1
        close_idx = find_matching_brace(src, open_idx)
        if close_idx == -1:
            continue

        inner = src[m.end() : close_idx]
        if kind in ("form", "list"):
            out_inner = []
            pos = 0
            sec_idx = 0
            for sm in re.finditer(r"Section\s*(?:\([^)]*\))?\s*\{", inner):
                if sm.start() < pos:
                    continue
                s_open = sm.end() - 1
                s_close = find_matching_brace(inner, s_open)
                if s_close == -1:
                    continue
                while True:
                    m_trail = re.match(r"\s*(?:header|footer)\s*:\s*\{", inner[s_close + 1 :])
                    if not m_trail:
                        break
                    t_open = s_close + 1 + m_trail.end() - 1
                    t_close = find_matching_brace(inner, t_open)
                    if t_close == -1:
                        break
                    s_close = t_close
                sec_body = inner[sm.start() : s_close + 1]
                out_inner.append(inner[pos : s_close + 1])
                out_inner.append("\n            .listRowBackground(MiaoGlassRowBackground())")
                low_sec = sec_body.lower()
                skip_lock = any(k in low_sec for k in ("reset", "cloud", "romfs", "hud", "save", "game data", "icloud"))
                if sec_idx == 0 and not skip_lock:
                    out_inner.append("\n            .modifier(MiaoPresetLockModifier())")
                sec_idx += 1
                pos = s_close + 1
            out_inner.append(inner[pos:])
            inner_glass = "".join(out_inner)

            patched_list = (
                src[: m.end()]
                + "\n            MiaoTopToolsSection()\n"
                + inner_glass
                + src[close_idx : close_idx + 1]
                + "\n        .modifier(MiaoListGlassModifier())"
                + src[close_idx + 1 :]
            )
        else:
            patched_list = (
                src[: m.end()]
                + "\n            MiaoTopToolsSection()\n"
                + inner
                + src[close_idx : close_idx + 1]
                + "\n        .modifier(MiaoListGlassModifier())"
                + src[close_idx + 1 :]
            )
        print(f"[LAUNCHER] Đã tiêm Glass UI v2.3 + Kéo thả nút + Mapping tay cầm vào {kind} của {target}")
        break

    if not patched_list:
        raise RuntimeError("Không tìm thấy Form/List/VStack trong Launcher.swift!")

    header_add = ""
    if "import UIKit" not in patched_list:
        header_add = "import UIKit\n"

    final_swift = header_add + patched_list + "\n" + SWIFT_MIAO_V23

    backup = target.with_suffix(".swift.bak")
    shutil.copy2(target, backup)
    target.write_text(final_swift, encoding="utf-8")

    if shutil.which("xcrun"):
        res = subprocess.run(["xcrun", "swiftc", "-parse", str(target)], capture_output=True, text=True)
        if res.returncode != 0:
            print("ERROR: swiftc -parse lỗi trên Launcher.swift:\n", res.stderr)
            shutil.move(str(backup), str(target))
            raise SystemExit(1)
        print("[LAUNCHER] Kiểm tra cú pháp Launcher.swift (swiftc -parse): OK!")
    backup.unlink(missing_ok=True)


def patch_disable_auto_save(engine_dir: Path) -> None:
    ios_src = engine_dir / "dm/ios/Sources"
    if not ios_src.is_dir():
        return
    for sf in ios_src.rglob("*.swift"):
        txt = sf.read_text(encoding="utf-8")
        if "autoInstallIfEmpty" not in txt or "MIAO_DISABLE_AUTOSAVE" in txt:
            continue
        new_txt = re.sub(
            r"(func\s+autoInstallIfEmpty\s*\([^)]*\)\s*\{)",
            r"\1\n        return // MIAO_DISABLE_AUTOSAVE",
            txt,
        )
        new_txt = re.sub(
            r"^([ \t]*)([A-Za-z0-9_.]+\.autoInstallIfEmpty\s*\(\s*\))",
            r"\1// MIAO_DISABLE_AUTOSAVE: \2",
            new_txt,
            flags=re.MULTILINE,
        )
        if new_txt != txt:
            sf.write_text(new_txt, encoding="utf-8")
            print(f"[LAUNCHER] Đã tắt autoInstallIfEmpty() trong {sf.name}.")


def main():
    ap = argparse.ArgumentParser(description="Đại tu Glass Launcher v2.3 + Kéo thả nút thật + Mapping tay cầm")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    engine_dir = args.engine_dir.resolve()
    patch_settings_tsv(engine_dir)
    patch_main_m_presets(engine_dir)
    patch_launcher_swift(engine_dir)
    patch_disable_auto_save(engine_dir)


if __name__ == "__main__":
    main()