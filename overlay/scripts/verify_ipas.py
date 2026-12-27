#!/usr/bin/env python3
"""Verification of LiveContainer-JIT.ipa (LiveContainer + built-in StikDebug, no SideStore)."""

import hashlib
import os
import plistlib
import re
import sys
import zipfile

# Only the three stock LiveContainer extensions. The SideStore-derived
# LiveWidgetExtension.appex must NOT be present in this edition.
EXPECTED_PLUGINS = {
    "LaunchAppExtension.appex",
    "LiveProcess.appex",
    "ShareExtension.appex",
}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_ipa(path: str) -> None:
    print(f"\n=== Verifying {os.path.basename(path)} ===")
    if not os.path.isfile(path):
        raise AssertionError(f"Missing IPA: {path}")

    with zipfile.ZipFile(path, "r") as z:
        bad = z.testzip()
        assert bad is None, f"Corrupt zip member: {bad}"
        names = set(z.namelist())
        app = "Payload/LiveContainer.app/"

        # 1. Main Info.plist: version, bundle id, game mode, URL schemes.
        info = plistlib.loads(z.read(app + "Info.plist"))
        assert info["CFBundleIdentifier"] == "com.kdt.livecontainer", info["CFBundleIdentifier"]
        assert info["CFBundleShortVersionString"] == "3.8.15", info["CFBundleShortVersionString"]
        assert info.get("LSSupportsGameMode") is True, "Missing LSSupportsGameMode"
        assert info.get("GCSupportsGameMode") is True, "Missing GCSupportsGameMode"
        # Query schemes may still list sidestore: that only lets the app detect
        # an external SideStore, it does not embed one.
        queries = set(info.get("LSApplicationQueriesSchemes", []))
        assert {"localdevvpn", "stikdebug", "stikjit"}.issubset(queries), queries
        url_schemes = {s for item in info.get("CFBundleURLTypes", []) for s in item.get("CFBundleURLSchemes", [])}
        assert {"livecontainer", "stikdebug", "stikjit"}.issubset(url_schemes), url_schemes
        assert "sidestore" not in url_schemes, f"sidestore scheme must not be registered: {url_schemes}"
        assert not any(s.startswith("sidestore-") for s in url_schemes), url_schemes
        assert "ALTAppGroups" not in info, "ALTAppGroups (built-in SideStore) must not be present"
        print(f"  [OK] Info.plist v{info['CFBundleShortVersionString']} ({info.get('LCVersionInfo')}), schemes={sorted(url_schemes)}")

        # 2. No embedded SideStore, no SideStore widget extension, no theme modules.
        assert not any(n.startswith(app + "Frameworks/SideStoreApp.framework/") for n in names), \
            "SideStoreApp.framework must NOT be embedded in this edition"
        assert not any("LiveWidgetExtension.appex" in n for n in names), \
            "LiveWidgetExtension.appex must NOT be present in this edition"
        for mod in ("LCAnimeTheme.dylib", "LCModHub.dylib", "LCQuickSwitcher.dylib"):
            assert app + "Frameworks/" + mod not in names, f"{mod} must not be present"
        print("  [OK] No SideStoreApp.framework / LiveWidgetExtension / theme modules")

        # 3. PlugIns: exactly the three stock extensions.
        plugins = set()
        prefix = app + "PlugIns/"
        for n in names:
            if n.startswith(prefix):
                rest = n[len(prefix):].split("/")[0]
                if rest.endswith(".appex"):
                    plugins.add(rest)
        assert plugins == EXPECTED_PLUGINS, f"PlugIns mismatch: expected {EXPECTED_PLUGINS}, got {plugins}"
        print(f"  [OK] PlugIns exact match: {sorted(plugins)}")

        # 4. Built-in StikJIT + StikDebug.
        assert any(n.startswith(app + "Frameworks/StikJIT.framework/") for n in names), "Missing StikJIT.framework"
        assert any(n.startswith(app + "Frameworks/StikJITHeadless.framework/") for n in names), "Missing StikJITHeadless.framework"
        assert app + "Frameworks/StikDebugApp.framework/StikDebug" in names, "Missing built-in StikDebug"
        assert not any(n.startswith(app + "Frameworks/StikDebugApp.framework/PlugIns/") for n in names), \
            "PlugIns inside StikDebugApp.framework must be stripped"
        assert app + "Frameworks/StikDebugApp.framework/LCAppInfo.plist" in names, "Missing StikDebug LCAppInfo.plist"
        sd_info = plistlib.loads(z.read(app + "Frameworks/StikDebugApp.framework/Info.plist"))
        assert sd_info.get("CFBundleShortVersionString") == "3.3.0", sd_info.get("CFBundleShortVersionString")
        sd_zh = plistlib.loads(z.read(app + "Frameworks/StikDebugApp.framework/zh-Hans.lproj/Localizable.strings"))
        assert sd_zh.get("Set Up Loopback VPN"), "Missing StikDebug zh-Hans strings"
        print("  [OK] StikJIT + StikJITHeadless + built-in StikDebug 3.3.0")

        # 5. Offline bundled DDI.
        for sub, files in (
            ("Xcode_iOS_DDI_Cryptex", ("BuildManifest.plist", "Image.dmg", "Image.dmg.trustcache",
                                       "Image.dmg.cryptex_info", "Image.dmg.root_hash")),
            ("Xcode_iOS_DDI_Personalized", ("BuildManifest.plist", "Image.dmg", "Image.dmg.trustcache")),
        ):
            for fname in files:
                p = f"{app}BundledDDI/{sub}/{fname}"
                assert p in names, f"Missing bundled DDI file: {p}"
                assert z.getinfo(p).file_size > 0, f"Empty bundled DDI file: {p}"
        print("  [OK] Offline BundledDDI (Cryptex + Personalized)")

        # 6. Base entitlements stay clean.
        lc_bin = z.read(app + "LiveContainer")
        xmls = re.findall(rb"<\?xml.*?</plist>", lc_bin, re.S)
        assert xmls, "No embedded entitlements XML in LiveContainer binary"
        ent_text = xmls[-1].decode("utf-8", "ignore")
        assert "com.apple.developer.kernel.increased-memory-limit" in ent_text
        assert "get-task-allow" in ent_text
        assert "com.apple.developer.kernel.extended-virtual-addressing" not in ent_text
        print("  [OK] Base entitlements clean")

        # 7. JIT center / self-pairing markers.
        ui_bin = z.read(app + "Frameworks/LiveContainerSwiftUI.framework/LiveContainerSwiftUI")
        for marker in (b"LCPerformanceJITCenterView", b"LCOnDevicePairingController",
                       b"_remotepairing-pairable-host._tcp."):
            assert marker in ui_bin, f"Missing {marker!r} in LiveContainerSwiftUI"
        print("  [OK] Performance & JIT Center + on-device self-pairing markers")

    size_mb = os.path.getsize(path) / (1024 * 1024)
    print(f"  [PASS] {os.path.basename(path)} | {size_mb:.2f} MB | SHA-256: {sha256_file(path)}")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: verify_ipas.py <LiveContainer-JIT.ipa>", file=sys.stderr)
        return 2
    verify_ipa(sys.argv[1])
    print("\nVERIFICATION PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
