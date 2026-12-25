#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import json
import time
import subprocess
import requests
from seleniumbase import sb_cdp

TG_CHAT_ID   = os.environ.get("TG_CHAT_ID") or ""
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN") or ""

BASE_URL = "https://dashboard.katabump.com"
USING_PURE_CDP = False

def load_accounts():
    raw = os.environ.get("USERS_JSON", "")
    if not raw:
        email = os.environ.get("KATABUMP_EMAIL", "")
        pwd   = os.environ.get("KATABUMP_PASSWORD", "")
        if email:
            return [{"email": email, "password": pwd}]
        print("❌ 未配置 USERS_JSON 或 KATABUMP_EMAIL/KATABUMP_PASSWORD")
        return []
    try:
        users = json.loads(raw)
        accounts = []
        for u in users:
            accounts.append({
                "email": u.get("username") or u.get("email") or "",
                "password": u.get("password") or "",
            })
        return [a for a in accounts if a["email"]]
    except Exception as e:
        print(f"❌ USERS_JSON 解析失败: {e}")
        return []

ACCOUNTS = load_accounts()
CURRENT_EMAIL = ""

def send_tg_message(status_icon, status_text, time_left=""):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        print("ℹ️ 未配置 TG_BOT_TOKEN 或 TG_CHAT_ID，跳过 Telegram 推送。")
        return
    local_time = time.gmtime(time.time() + 8 * 3600)
    current_time_str = time.strftime("%Y-%m-%d %H:%M:%S", local_time)
    email = CURRENT_EMAIL
    if '@' in email:
        name, domain = email.split('@', 1)
        if len(name) > 4:
            masked_email = f"{name[:2]}****{name[-2:]}@{domain}"
        else:
            masked_email = f"{name}@{domain}"
    else:
        masked_email = (email[:2] + '****') if email else "未知"
    detail = (time_left or "").strip()
    text = (
        f"🇫🇷 katabump 续期通知\n\n"
        f"{status_icon} {status_text}\n"
        f"👤 续期账户: {masked_email}\n"
        f"⏱️ 续期时间: {current_time_str}"
    )
    if detail:
        text += f"\n📋 详情: {detail}"
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TG_CHAT_ID, "text": text}
    try:
        r = requests.post(url, json=payload, timeout=10)
        if r.status_code == 200:
            print("📩 Telegram 通知发送成功！")
        else:
            print(f"⚠️ Telegram 通知发送失败: {r.text}")
    except Exception as e:
        print(f"⚠️ Telegram 通知发送异常: {e}")

_EXPAND_JS = """
(function() {
    var ts = document.querySelector('input[name="cf-turnstile-response"]');
    if (!ts) return 'no-turnstile';
    var el = ts;
    for (var i = 0; i < 20; i++) {
        el = el.parentElement;
        if (!el) break;
        var s = window.getComputedStyle(el);
        if (s.overflow === 'hidden' || s.overflowX === 'hidden' || s.overflowY === 'hidden')
            el.style.overflow = 'visible';
        el.style.minWidth = 'max-content';
    }
    document.querySelectorAll('iframe').forEach(function(f){
        if (f.src && f.src.includes('challenges.cloudflare.com')) {
            f.style.width = '300px'; f.style.height = '65px';
            f.style.minWidth = '300px';
            f.style.visibility = 'visible'; f.style.opacity = '1';
        }
    });
    return 'done';
})()
"""

_EXISTS_JS = """
(function(){
    return document.querySelector('input[name="cf-turnstile-response"]') !== null;
})()
"""

_SOLVED_JS = """
(function(){
    var i = document.querySelector('input[name="cf-turnstile-response"]');
    return !!(i && i.value && i.value.length > 20);
})()
"""

_TURNSTILE_FAILED_JS = """
(function(){
    if (document.querySelector('.cf-turnstile-feedback')) return true;
    var frames = document.querySelectorAll('iframe');
    for (var i = 0; i < frames.length; i++){
        var s = frames[i].src || '';
        if (s.indexOf('/failure') > -1 || s.indexOf('feedback') > -1) return true;
    }
    return false;
})()
"""

_WININFO_JS = """
(function(){
    return {
        sx: window.screenX || 0,
        sy: window.screenY || 0,
        oh: window.outerHeight,
        ih: window.innerHeight
    };
})()
"""

_TURNSTILE_BBOX_JS = """
(function(){
    function expand(f){
        f.style.width='300px'; f.style.height='80px';
        f.style.minWidth='300px'; f.style.minHeight='80px';
        f.style.visibility='visible'; f.style.opacity='1';
        f.style.zIndex='9999';
        var p=f.parentElement, guard=0;
        while(p && guard<14){ p.style.overflow='visible'; p=p.parentElement; guard++; }
        var r=f.getBoundingClientRect();
        return { x: Math.round(r.left), y: Math.round(r.top),
                 w: Math.round(r.width), h: Math.round(r.height) };
    }
    if (!window.frames) return null;
    var frames = document.querySelectorAll('iframe');
    for (var i=0;i<frames.length;i++){
        var f=frames[i]; var src=f.src||'';
        if ((f.id && /-fr$/.test(f.id)) || src.indexOf('/failure')>-1 || src.indexOf('feedback')>-1)
            continue;
        if (src.indexOf('challenges.cloudflare.com')>-1 || src.indexOf('/turnstile/')>-1){
            var r=f.getBoundingClientRect();
            if (r.width>0 && r.height>0) return expand(f);
        }
    }
    var q = document.querySelector(
        '[class*="cf-turnstile"] iframe, [id*="turnstile"] iframe, '+
        '[class*="turnstile"] iframe, .cf-turnstile-wrapper iframe'
    );
    if (q && !(q.id && /-fr$/.test(q.id))) return expand(q);
    return null;
})()
"""

# 新版 Turnstile 把 iframe 放进 closed shadow root，顶层 DOM 查不到 iframe，
# 但承载它的 .cf-turnstile 容器仍留在 light DOM，可据此定位复选框。
_TURNSTILE_CONTAINER_BBOX_JS = """
(function(){
    var hosts = document.querySelectorAll('.cf-turnstile, [class*="cf-turnstile"]');
    for (var i = 0; i < hosts.length; i++){
        var el = hosts[i];
        var r = el.getBoundingClientRect();
        if (r.width > 50 && r.height > 20)
            return { x: Math.round(r.left), y: Math.round(r.top),
                     w: Math.round(r.width), h: Math.round(r.height) };
    }
    return null;
})()
"""

_SCROLL_TURNSTILE_JS = """
(function(){
    var el = document.querySelector('.cf-turnstile, [class*="cf-turnstile"]');
    if (el) el.scrollIntoView({block: "center", inline: "center"});
    return !!el;
})()
"""

_IFRAME_MAP_JS = """
(function(){
    var out=[];
    var frames=document.querySelectorAll('iframe');
    for (var i=0;i<frames.length;i++){
        var f=frames[i], r=f.getBoundingClientRect();
        out.push({ src:(f.src||'').slice(0,80),
                   x:Math.round(r.left), y:Math.round(r.top),
                   w:Math.round(r.width), h:Math.round(r.height) });
    }
    return JSON.stringify(out);
})()
"""

def js_fill_input(sb, selector: str, text: str):
    safe_text = text.replace('\\', '\\\\').replace('"', '\\"')
    sb.execute_script(f"""
    (function(){{
        var el = document.querySelector('{selector}');
        if (!el) return;
        var nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
        if (nativeInputValueSetter) {{
            nativeInputValueSetter.call(el, "{safe_text}");
        }} else {{
            el.value = "{safe_text}";
        }}
        el.dispatchEvent(new Event('input', {{ bubbles: true }}));
        el.dispatchEvent(new Event('change', {{ bubbles: true }}));
    }})()
    """)

def _activate_window():
    for cls in ["chrome", "chromium", "Chromium", "Chrome", "google-chrome"]:
        try:
            r = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", cls], capture_output=True, text=True, timeout=3)
            wids = [w for w in r.stdout.strip().split("\n") if w.strip()]
            if wids:
                subprocess.run(["xdotool", "windowactivate", "--sync", wids[0]], timeout=3, stderr=subprocess.DEVNULL)
                time.sleep(0.2)
                return
        except Exception:
            pass
    try:
        subprocess.run(["xdotool", "getactivewindow", "windowactivate"], timeout=3, stderr=subprocess.DEVNULL)
    except Exception:
        pass

def _xdotool_click(x: int, y: int):
    _activate_window()
    try:
        subprocess.run(["xdotool", "mousemove", "--sync", str(x), str(y)], timeout=3, stderr=subprocess.DEVNULL)
        time.sleep(0.15)
        subprocess.run(["xdotool", "click", "1"], timeout=2, stderr=subprocess.DEVNULL)
    except Exception:
        os.system(f"xdotool mousemove {x} {y} click 1 2>/dev/null")

def _wait_turnstile_token(sb, seconds: float) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if sb.execute_script(_SOLVED_JS):
                return True
            if sb.execute_script(_TURNSTILE_FAILED_JS):
                return False
        except Exception:
            return False
        time.sleep(0.4)
    return False

def _turnstile_failed(sb) -> bool:
    try:
        return bool(sb.execute_script(_TURNSTILE_FAILED_JS))
    except Exception:
        return False

def _turnstile_screen_point(sb, bbox, mode: str = "left"):
    try:
        wi = sb.execute_script(_WININFO_JS)
    except Exception:
        wi = {"sx": 0, "sy": 0, "oh": 800, "ih": 768}
    bar = wi.get("oh", 800) - wi.get("ih", 768)
    w = int(bbox["w"])
    # 控件宽度随 data-size=flexible 扩展为整行时，真正的 300px Turnstile 框可能
    # 在容器内左对齐或居中；分别尝试几个候选位置。
    if mode == "left":
        dx = 30
    elif mode == "left300":
        dx = max(10, (w - 300) // 2 + 30)
    elif mode == "mid300":
        dx = max(10, (w - 300) // 2 + 150)
    elif mode == "mid":
        dx = w // 2
    else:
        dx = max(10, w - 30)
    cx = bbox["x"] + wi.get("sx", 0) + dx
    cy = bbox["y"] + wi.get("sy", 0) + bar + max(24, int(bbox["h"]) // 2)
    return cx, cy

def _click_turnstile_container(sb, mode: str = "left", wait_seconds: float = 4.0) -> bool:
    """点击 light DOM 里的 .cf-turnstile 容器，兼容 closed shadow root 内的 iframe。"""
    try:
        sb.execute_script(_SCROLL_TURNSTILE_JS)
        time.sleep(0.4)
        bbox = sb.execute_script(_TURNSTILE_CONTAINER_BBOX_JS)
    except Exception:
        return False
    if not bbox:
        time.sleep(1.5)
        return False
    cx, cy = _turnstile_screen_point(sb, bbox, mode)
    print(f"🖱️ [S] xdotool 点击 Turnstile 容器 ({cx}, {cy}) mode={mode} box={bbox}")
    _xdotool_click(cx, cy)
    return _wait_turnstile_token(sb, wait_seconds)

def _dump_turnstile_diag(sb):
    try:
        os.makedirs("screenshots", exist_ok=True)
        info = sb.execute_script("""
        (function(){
            function rect(el){
                if(!el) return null;
                var r=el.getBoundingClientRect(), s=window.getComputedStyle(el);
                return {tag:el.tagName, cls:String(el.className||'').slice(0,80),
                        x:Math.round(r.left), y:Math.round(r.top),
                        w:Math.round(r.width), h:Math.round(r.height),
                        display:s.display, visibility:s.visibility,
                        opacity:s.opacity, bg:s.backgroundColor, color:s.color};
            }
            var host=document.querySelector('.cf-turnstile');
            var kids=[];
            if(host) for(var i=0;i<host.children.length;i++) kids.push(rect(host.children[i]));
            var probes=[30,300,500,600,640,700,900].map(function(x){
                var el=document.elementFromPoint(x, 380);
                return {x:x, el:el?el.tagName+'.'+String(el.className||'').slice(0,60):null};
            });
            return {url:location.href, title:document.title,
                    iw:innerWidth, ih:innerHeight, sy:window.scrollY,
                    host:rect(host), kids:kids, probes:probes,
                    innerHTML: host?host.innerHTML.slice(0,2000):'',
                    html: document.documentElement.outerHTML.slice(0,30000)};
        })()
        """)
        with open("screenshots/turnstile_diag.json", "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        print("📄 Turnstile 诊断已写入 screenshots/turnstile_diag.json")
    except Exception as e:
        print(f"⚠️ 导出 Turnstile 诊断异常: {e}")

def _restart_proxy():
    if not os.path.exists("sing-box"):
        print("  （本环境无 sing-box 可执行文件，跳过代理节点切换）")
        return
    print("\n🔄 重启 sing-box 以切换代理节点...")
    subprocess.run(["pkill", "-9", "-f", "sing-box"], capture_output=True)
    time.sleep(2)
    log = open("singbox.log", "ab")
    try:
        subprocess.Popen(
            ["./sing-box", "run", "-c", "config.json"],
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )
    finally:
        log.close()
    time.sleep(26)
    try:
        with open("singbox.log", "rb") as f:
            lines = f.read().decode("utf-8", "ignore").splitlines()
        shown = 0
        for ln in lines[-40:]:
            if ("urltest" in ln or "selected" in ln or "node-" in ln) and shown < 5:
                print("   sing-box:", ln.strip())
                shown += 1
    except Exception:
        pass

def _switch_to_turnstile_frame(sb):
    try:
        el = sb.driver.execute_script("""
        (function(){
            var frames = document.querySelectorAll('iframe');
            for (var i = 0; i < frames.length; i++){
                var f = frames[i], s = f.src || '';
                if (s.indexOf('challenges.cloudflare.com') > -1 ||
                    s.indexOf('turnstile') > -1) return f;
            }
            var q = document.querySelector(
                '[class*="cf-turnstile"], [id*="turnstile"]');
            if (q){ var qf = q.querySelector('iframe'); if (qf) return qf; }
            return null;
        })()
        """)
        if el is None:
            return False
        sb.driver.switch_to.frame(el)
        return True
    except Exception:
        return False

def handle_turnstile(sb) -> bool:
    print("🔍 处理 Cloudflare Turnstile 验证...")
    time.sleep(2)
    if sb.execute_script(_SOLVED_JS):
        print("✅ 已静默通过")
        return True
    if _turnstile_failed(sb):
        print("❌ Cloudflare 已返回 Turnstile failure（当前 IP/浏览器被判定为风险环境）")
        return False
    try:
        fm = sb.execute_script(_IFRAME_MAP_JS)
        print(f"  📄 页面 iframe: {fm}")
    except Exception:
        pass
    for _ in range(3):
        try: sb.execute_script(_EXPAND_JS)
        except Exception: pass
        time.sleep(0.5)
    for attempt in range(1):
        for mode in ("left300", "left", "mid", "mid300", "right"):
            if sb.execute_script(_SOLVED_JS):
                print("✅ Turnstile 通过（S 前缀检查）")
                return True
            if _click_turnstile_container(sb, mode=mode):
                print(f"✅ Turnstile 通过（S {mode} 第 {attempt + 1} 轮）")
                return True
            if _turnstile_failed(sb):
                print(f"❌ Turnstile 返回 failure，停止点击（mode={mode}）")
                return False
            print(f"  ⚠️ [S] {mode} 第 {attempt + 1} 轮未通过")
    for attempt in range(2):
        if sb.execute_script(_SOLVED_JS):
            print(f"✅ Turnstile 通过（A 第 {attempt + 1} 次）")
            return True
        in_cdp = USING_PURE_CDP or getattr(sb, "cdp", None) is not None
        print(f"🖱️ [A] 第 {attempt + 1}/2 次调用 {'solve_captcha(CDP)' if in_cdp else 'uc_gui_click_captcha'}...")
        try:
            if in_cdp and hasattr(sb, "solve_captcha"):
                sb.solve_captcha()
            elif attempt == 0:
                sb.uc_gui_click_captcha()
            else:
                sb.uc_gui_click_cf(frame="iframe", retry=True, blind=True)
        except Exception as e:
            print(f"⚠️ [A] 调用异常: {e}")
        solved = False
        for _ in range(8):
            time.sleep(0.5)
            if sb.execute_script(_SOLVED_JS):
                solved = True
                break
        if solved:
            print(f"✅ Turnstile 通过（A 第 {attempt + 1} 次）")
            return True
        if _turnstile_failed(sb):
            print("❌ Turnstile 返回 failure，停止点击")
            return False
    for attempt in range(4):
        if sb.execute_script(_SOLVED_JS):
            print("✅ Turnstile 通过（B 前缀检查）")
            return True
        if _turnstile_failed(sb):
            print("❌ Turnstile 返回 failure，停止点击")
            return False
        bbox = None
        try:
            bbox = sb.execute_script(_TURNSTILE_BBOX_JS)
        except Exception:
            bbox = None
        if not bbox:
            try:
                sb.execute_script(_SCROLL_TURNSTILE_JS)
                time.sleep(0.3)
                bbox = sb.execute_script(_TURNSTILE_CONTAINER_BBOX_JS)
            except Exception:
                bbox = None
        if not bbox:
            print("⚠️ [B] 未定位到 Turnstile 控件，稍等重试...")
            time.sleep(2)
            continue
        try:
            wi = sb.execute_script(_WININFO_JS)
        except Exception:
            wi = {"sx": 0, "sy": 0, "oh": 800, "ih": 768}
        bar = wi.get("oh", 800) - wi.get("ih", 768)
        cx = bbox["x"] + wi.get("sx", 0) + 30
        cy = bbox["y"] + wi.get("sy", 0) + bar + max(28, int(bbox["h"]) // 2)
        print(f"🖱️ [B] xdotool 点击复选框 ({cx}, {cy})  bbox={bbox}")
        _xdotool_click(cx, cy)
        solved = False
        for _ in range(8):
            time.sleep(0.5)
            if sb.execute_script(_SOLVED_JS):
                solved = True
                break
        if solved:
            print(f"✅ Turnstile 通过（B 第 {attempt + 1} 次）")
            return True
        print(f"  ⚠️ [B] 第 {attempt + 1} 次未通过")
    if USING_PURE_CDP or getattr(sb, "cdp", None) is not None:
        print("  ℹ️ CDP 模式下跳过 iframe 切换策略 C")
        return False
    for attempt in range(3):
        if sb.execute_script(_SOLVED_JS):
            print("✅ Turnstile 通过（C 前缀检查）")
            return True
        if _turnstile_failed(sb):
            print("❌ Turnstile 返回 failure，停止点击")
            return False
        print(f"🖱️ [C] 第 {attempt + 1}/3 切入 iframe 尝试...")
        if not _switch_to_turnstile_frame(sb):
            print("  ⚠️ [C] 未找到 Turnstile iframe")
            try:
                sb.driver.switch_to.default_content()
            except Exception:
                return False
            time.sleep(2)
            continue
        try:
            cb = sb.driver.execute_script("""
            (function(){
                var cands = document.querySelectorAll(
                    '[role="checkbox"], input[type="checkbox"],'+
                    '[class*="checkbox"], [class*="btn-check"]'
                );
                for (var i = 0; i < cands.length; i++){
                    var e = cands[i]; var r = e.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) return e;
                }
                return null;
            })()
            """)
            if cb is not None:
                sb.driver.execute_script("arguments[0].focus(); arguments[0].click();", cb)
                print("    [C] 已 click 复选框元素")
            else:
                sb.driver.switch_to.active_element.send_keys(" ")
                print("    [C] 未找到复选框元素，发送空格键")
        except Exception as e:
            print(f"    ⚠️ [C] 异常: {e}")
        finally:
            try:
                sb.driver.switch_to.default_content()
            except Exception:
                return False
        solved = False
        for _ in range(6):
            time.sleep(1)
            if sb.execute_script(_SOLVED_JS):
                solved = True
                break
        if solved:
            print(f"✅ Turnstile 通过（C 第 {attempt + 1} 次）")
            return True
    print("  ❌ Turnstile A/B/C 策略均失败")
    return False

def login(sb, email, password) -> bool:
    print(f"🌐 打开登录页面: {BASE_URL}/auth/login")
    if USING_PURE_CDP:
        sb.goto(BASE_URL + "/auth/login")
    elif hasattr(sb, "activate_cdp_mode"):
        try:
            sb.activate_cdp_mode(BASE_URL + "/auth/login")
            print("✅ 已切换到 CDP 模式")
        except Exception as e:
            print(f"⚠️ CDP 模式启动失败，回退普通 UC 模式: {e}")
            sb.uc_open_with_reconnect(BASE_URL + "/auth/login", reconnect_time=8)
    else:
        sb.open(BASE_URL + "/auth/login")
    time.sleep(6)
    print("⏳ 等待 Cloudflare 验证通过...")
    cf_passed = False
    for i in range(30):
        page_src = sb.get_page_source() or ""
        if 'input[name="email"]' in page_src.lower() or 'name="email"' in page_src.lower():
            cf_passed = True
            print(f"✅ Cloudflare 验证已通过（{i+1}s）")
            break
        time.sleep(1)
    if not cf_passed:
        print("⚠️ Cloudflare 验证可能未通过，继续尝试...")
    try:
        sb.wait_for_element('input[name="email"]', timeout=15)
    except Exception:
        try:
            sb.wait_for_element('input[name="Email"]', timeout=5)
        except Exception:
            print("❌ 页面未加载出登录表单")
            print(f"  当前 URL: {sb.get_current_url()}")
            print(f"  当前标题: {sb.get_title() or ''}")
            sb.save_screenshot("login_load_fail.png")
            return False
    print("🍪 关闭可能的 Cookie 弹窗...")
    try:
        sb.click_if_visible('button:contains("Accept")', timeout=0)
        time.sleep(0.5)
    except Exception:
        pass
    print("📧 填写邮箱...")
    js_fill_input(sb, 'input[name="email"]', email)
    time.sleep(0.3)
    print("🔑 填写密码...")
    js_fill_input(sb, 'input[name="password"]', password)
    time.sleep(1)
    print("⏳ 等待 Turnstile 验证框出现...")
    ts_found = False
    for i in range(10):
        if sb.execute_script(_EXISTS_JS):
            ts_found = True
            print(f"✅ 检测到 Turnstile（{i+1}s）")
            break
        time.sleep(1)
    if ts_found:
        if not handle_turnstile(sb):
            print("❌ 登录界面的 Turnstile 验证失败")
            _dump_turnstile_diag(sb)
            try:
                sb.save_screenshot("login_turnstile_fail.png")
            except Exception as e:
                print(f"⚠️ 保存失败截图异常: {e}")
            return False
    else:
        print("ℹ️ 未检测到 Turnstile")
    print("🖱️ 敲击回车提交表单...")
    sb.press_keys('input[name="password"]', '\n')
    print("⏳ 等待登录跳转...")
    for _ in range(12):
        time.sleep(1)
        cur_url = sb.get_current_url().split('?')[0].lower()
        page_title = sb.get_title() or ""
        if cur_url.startswith(f"{BASE_URL}/dashboard") or "dashboard | katabump" in page_title.lower():
            break
    cur_url = sb.get_current_url().split('?')[0].lower()
    page_title = sb.get_title() or ""
    if cur_url.startswith(f"{BASE_URL}/dashboard") or "dashboard | katabump" in page_title.lower():
        print(f"✅ 登录成功！(URL: {sb.get_current_url()}, Title: {page_title})")
        return True
    print(f"❌ 登录失败，页面未跳转到账户页。(URL: {sb.get_current_url()}, Title: {page_title})")
    sb.save_screenshot("login_failed.png")
    return False

def _read_alert(sb):
    try:
        return (sb.get_text("div.alert", timeout=4) or "").strip()
    except Exception:
        return ""

def _goto_server_detail(sb) -> bool:
    print("\n🖥️  正在进入服务器续期页...")
    time.sleep(5)
    alert_text = _read_alert(sb)
    if alert_text and "can't renew" in alert_text.lower():
        print(f"ℹ️  页面顶部提示: {alert_text}")
        send_tg_message("ℹ️", "⚠️ 未到续期时间", alert_text)
        return False
    see_sel = 'a[href*="/servers/edit?id="]'
    try:
        print(f"✅ 找到链接: {sb.get_attribute(see_sel, 'href', timeout=10)}")
    except Exception:
        print("❌ 未找到 /servers/edit?id= 链接")
        sb.save_screenshot("servers_page_fail.png")
        return False
    sb.click(see_sel, timeout=5)
    time.sleep(5)
    print(f"📄 当前页面: {sb.get_current_url()}")
    return True

def _open_renew_modal(sb) -> bool:
    print("\n🔄 查找 Renew 按钮...")
    renew_sel = None
    for sel, wait in (('button[data-bs-target="#renew-modal"]', 10),
                      ('button.btn.btn-outline-primary', 5)):
        try:
            sb.wait_for_element(sel, timeout=wait)
            renew_sel = sel
            break
        except Exception:
            continue
    if not renew_sel:
        print("  ❌ 未找到 Renew 按钮")
        return False
    sb.execute_script("""
        (function(){
            var btn = document.querySelector('button[data-bs-target="#renew-modal"]')
                     || document.querySelector('button.btn.btn-outline-primary');
            if (btn) btn.scrollIntoView({behavior:'smooth',block:'center'});
        })()
    """)
    time.sleep(0.8)
    sb.click(renew_sel, timeout=2, scroll=False)
    print("🖱️ 已点击 Renew 按钮，等待模态框弹出...")
    time.sleep(3)
    try:
        sb.find_element('div.modal.show', timeout=5)
        print("✅ Renew 模态框已弹出")
        return True
    except Exception:
        print("⚠️ 模态框未弹出")
        return False

def _submit_first_renew(sb):
    """点击模态框内第一次 Renew 按钮"""
    print("🖱️  点击第一次 Renew 按钮...")
    try:
        sb.click('div.modal.show button.btn-primary', timeout=5)
    except Exception:
        sb.execute_script("""
            (function(){
                var m = document.querySelector('div.modal.show');
                if (!m) return;
                var bs = m.querySelectorAll('button');
                for (var i = 0; i < bs.length; i++)
                    if (/renew/i.test(bs[i].textContent)) { bs[i].click(); break; }
            })()
        """)
    time.sleep(3)

def _confirm_second_renew(sb):
    """处理二次确认弹窗：点第二次 Renew，然后等待被动 ALTCHA 自动完成"""
    print("\n🔄 检查是否有二次确认弹窗...")
    alert_text = _read_alert(sb)
    if alert_text and ("changing the server type" in alert_text.lower()
                       or "startup command" in alert_text.lower()):
        print(f"⚠️ 检测到确认弹窗，点击第二次 Renew...")
        clicked = False
        try:
            sb.click('div.modal.show button.btn-primary', timeout=5)
            clicked = True
            print("✅ 第二次点击 btn-primary")
        except Exception:
            pass
        if not clicked:
            sb.execute_script("""
                (function(){
                    var m = document.querySelector('div.modal.show') || document.body;
                    var bs = m.querySelectorAll('button');
                    for (var i = 0; i < bs.length; i++){
                        var t = (bs[i].textContent || '').toLowerCase();
                        if (t.includes('renew') || t.includes('confirm') ||
                            t.includes('ok') || t.includes('continue'))
                            { bs[i].click(); break; }
                    }
                })()
            """)
            print("✅ JS 第二次点击确认按钮")
    else:
        print("ℹ️ 无二次确认弹窗，继续等待...")
    print("⏳ 等待 30 秒（被动 ALTCHA 自动验证中）...")
    time.sleep(30)

def _check_renew_result(sb):
    print("\n📋 检查续期结果...")
    alert_text = _read_alert(sb)
    if not alert_text:
        time.sleep(3)
        alert_text = _read_alert(sb)
    if alert_text:
        print(f"📩 页面提示: {alert_text}")
        low = alert_text.lower()
        if "can't renew" in low or "unable" in low:
            send_tg_message("⏳", "未到续期时间", alert_text)
        elif any(kw in low for kw in ("renewed", "success", "extended")):
            send_tg_message("✅", "续期成功", alert_text)
        else:
            send_tg_message("ℹ️", "续期操作已执行", alert_text)
    else:
        print("ℹ️ 未检测到明确的提示框，可能续期操作未生效")
        send_tg_message("ℹ️", "续期操作已执行", "未检测到明确提示")

def renew_server(sb):
    print("\n" + "#" * 25)
    print("  开始自动续期流程")
    print("#" * 25)
    if not _goto_server_detail(sb):
        return
    if not _open_renew_modal(sb):
        return
    _submit_first_renew(sb)
    _confirm_second_renew(sb)
    _check_renew_result(sb)

def _run_account(sb_kwargs, email, pwd) -> bool:
    global CURRENT_EMAIL, USING_PURE_CDP
    CURRENT_EMAIL = email
    print("🚀 启动浏览器（纯 CDP 模式）...")
    sb = None
    try:
        kwargs = {
            "headless": bool(sb_kwargs.get("headless", False)),
            "browser_args": ["--disable-dev-shm-usage"],
        }
        if sb_kwargs.get("proxy"):
            kwargs["proxy"] = sb_kwargs["proxy"]
        sb = sb_cdp.Chrome(**kwargs)
        USING_PURE_CDP = True
        try:
            sb.goto("https://api.ip.sb/ip")
            print(f"📍  当前出口IP: {sb.get_text('body')}")
        except Exception:
            pass
        if login(sb, email, pwd):
            renew_server(sb)
            return True
        else:
            print("\n❌ 登录失败，终止该账号续期操作。")
            send_tg_message("❌", "登录失败", "未知")
            return False
    except Exception as e:
        print(f"\n❌ 账号 {email} 处理异常: {e}")
        send_tg_message("❌", f"处理异常: {e}", "未知")
        return False
    finally:
        try:
            if sb is not None:
                sb.quit()
        except Exception:
            pass

def main():
    print("#" * 25)
    print("   katabump 自动登录续期")
    print("#" * 25)
    if not ACCOUNTS:
        print("❌ 没有可用的账号，退出。")
        raise SystemExit(1)
    IS_PROXY = os.environ.get("IS_PROXY", "false").lower() == "true"
    proxy_str = os.environ.get("PROXY_SERVER", "").strip() or "http://127.0.0.1:8080"
    sb_kwargs = {"headless": False}
    if IS_PROXY:
        print(f"🔗 挂载代理: {proxy_str}")
        sb_kwargs["proxy"] = proxy_str
    else:
        print("🌐 未使用代理，直连访问（GitHub 机房 IP 容易被 Cloudflare Turnstile 判定失败，建议配置 PROXY_URL）")
    print(f"👥 共 {len(ACCOUNTS)} 个账号待处理")
    ok_count = 0
    max_attempts = int(os.environ.get("NODE_ATTEMPTS", "3"))
    for idx, acc in enumerate(ACCOUNTS, 1):
        email = acc["email"]
        pwd   = acc["password"]
        print("\n" + "=" * 25)
        print(f"  处理账号 {idx}/{len(ACCOUNTS)}: {email}")
        print("=" * 25)
        acc_ok = False
        for attempt in range(1, max_attempts + 1):
            print(f"  ── 节点尝试 {attempt}/{max_attempts} ──")
            if attempt > 1:
                _restart_proxy()
            if _run_account(sb_kwargs, email, pwd):
                acc_ok = True
                break
        if acc_ok:
            ok_count += 1
        else:
            print(f"❌ 账号 {email} 所有节点尝试均失败")
            send_tg_message("❌", "节点尝试均失败", f"{max_attempts} 次不同代理节点")
    print("\n" + "#" * 25)
    print(f"  全部账号处理完毕: {ok_count}/{len(ACCOUNTS)} 成功")
    print("#" * 25)
    if ok_count < len(ACCOUNTS):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
